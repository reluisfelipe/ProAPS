import itertools
import unittest
from copy import deepcopy

from backend.aftercare_message import safe_message, signed_message
from backend.equity import lens
from backend.risk_engine import calcular_estratificacao


def priority(record):
    return calcular_estratificacao(record)["prioridade_final"]


def complete():
    return dict(idade=40, sexo="M", linha_cuidado="Diabetes", distancia_ubs_km=1,
                clinico=dict(hba1c_ultimo=6, pa_ultima="120/80", comorbidades_ciap2=["T90"],
                             internacao_12m=0, idas_upa_90d=0, receita_vencida=False, dias_atraso_farmacia=0,
                             doenca_renal_cronica=False, lesao_orgao_alvo=False),
                vinculo=dict(no_shows_12m=0, dias_sem_consulta_aps=0, ultimo_lead_time_dias=0),
                vulnerabilidade=dict(bolsa_familia_ou_bpc=False, area_vulneravel_svi="baixo", dificuldade_locomocao=False))


class EquityTests(unittest.TestCase):
    def test_joint_bounds_match_exhaustive_admissible_scores(self):
        p = complete()
        p["vinculo"]["ultimo_lead_time_dias"] = 46
        p["clinico"]["internacao_12m"] = 1
        domains = [("clinico", "hba1c_ultimo", [6, 8, 9]), ("clinico", "pa_ultima", ["120/80", "145/90", "160/100"]),
                   ("vinculo", "no_shows_12m", [0, 1, 2]), ("clinico", "receita_vencida", [False, True]),
                   ("clinico", "dias_atraso_farmacia", [0, 16])]
        for section, field, _ in domains:
            p[section][field] = None
        before = deepcopy(p)
        bounds = lens(p, priority(p))
        scores = []
        for values in itertools.product(*(d[2] for d in domains)):
            trial = deepcopy(p)
            for (section, field, _), value in zip(domains, values):
                trial[section][field] = value
            scores.append(priority(trial))
        self.assertEqual((bounds["inferior"], bounds["superior"]), (min(scores), max(scores)))
        self.assertEqual(p, before)
        self.assertGreater(bounds["lacunas"][0]["variacao"], 0)

    def test_absent_negative_and_inapplicable(self):
        p = complete()
        self.assertEqual(lens(p, 0)["lacunas"], [])
        p.update(idade=5, linha_cuidado="Vacinação")
        p["clinico"].update(pa_ultima=None, hba1c_ultimo=None, comorbidades_ciap2=[], comorbidades_informadas=True)
        self.assertEqual(lens(p, 0)["superior"], 12)
        p["clinico"].update(vacinas_atrasadas=[], situacao_vacinal_informada=True)
        self.assertEqual(lens(p, 0)["amplitude"], 0)

    def test_joint_obstetric_line_respects_documented_phase(self):
        p = complete()
        p.update(idade=30, sexo="F", linha_cuidado="Gestantes/Puérperas")
        p["clinico"].update(ccu_meses_desde_ultimo=0)
        self.assertEqual(lens(p, 0)["superior"], 21)
        p["clinico"]["dias_pos_parto"] = 12
        self.assertEqual(lens(p, 0)["superior"], 15)
        p["clinico"].update(dias_pos_parto=None, gestante_semanas=18)
        self.assertEqual(lens(p, 0)["superior"], 0)
        p["clinico"]["gestante_semanas"] = 28
        self.assertEqual(lens(p, 0)["superior"], 21)

    def test_documented_pregnancy_can_raise_minimum_above_observed(self):
        p = complete()
        p.update(sexo="F", linha_cuidado="Pré-natal")
        p["clinico"].update(comorbidades_ciap2=[], comorbidades_informadas=True, ccu_meses_desde_ultimo=0)
        p["vinculo"]["dias_sem_consulta_aps"] = 200
        bounds = lens(p, priority(p))
        self.assertEqual((bounds["observada"], bounds["inferior"]), (0, 10))

    def test_unknown_demographics_do_not_combine_child_and_adult_controls(self):
        p = complete()
        p.update(idade=None, sexo=None)
        p["clinico"].update(ccu_meses_desde_ultimo=48, vacinas_atrasadas=["dose"])
        self.assertEqual(lens(p, 0)["superior"], 15)


class SignedPlanTests(unittest.TestCase):
    def test_every_patient_field_is_bound_to_signature(self):
        source = "A equipe agendará o retorno. Não iniciar medicamento."
        message = signed_message(source, None)
        self.assertTrue(safe_message(message, source, None))
        for field in ("orientacao_simples", "script_audio_tts", "pergunta_teach_back"):
            for extra in (" Inicie remédio X.", " 10 mg.", " A cada hora.", " Hoje.", " Agende você.", " Faça exame."):
                self.assertFalse(safe_message(dict(message, **{field: message[field]+extra}), source, None))
        self.assertIsNone(signed_message("Na consulta de hoje, não suspender o cuidado.", {"dia":"2026-12-04","hora":"18:00"}))
