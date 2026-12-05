import itertools
import unittest
from copy import deepcopy

from backend.aftercare_message import safe_message, signed_message
from backend.equity import decision_ranges, lens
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
    def test_clinical_sufficiency_is_independent_of_bond_and_score(self):
        for section, field, label in (("clinico", "receita_vencida", "Retirada na farmácia ou receita"),
                                      ("clinico", "hba1c_ultimo", "HbA1c"), ("vinculo", "no_shows_12m", None)):
            with self.subTest(field=field):
                p = complete()
                score = priority(p)
                self.assertEqual(lens(p, score)["lacunas_clinicas"], [])
                p[section][field] = None
                self.assertEqual(priority(p), score)
                self.assertEqual(lens(p, score)["lacunas_clinicas"], [label] if label else [])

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


class DecisionRangeTests(unittest.TestCase):
    def test_attainable_ranks_match_every_joint_completion_and_capacity(self):
        patients = []
        for key, low, high, fixed, status in [
            ("A", 5, 15, None, "ESTRATIFICADO"), ("B", 10, 15, None, "ESTRATIFICADO"),
            ("C", 2, 18, 10, "ESTRATIFICADO"), ("D", 1, 4, None, "ESTRATIFICADO"),
            ("E", 0, 20, None, "EM_LIGACAO_WIFI"), ("F", 0, 20, None, "AGENDADO_PRESENCIAL"),
        ]:
            patients.append(dict(id=key, prioridade_equipe=fixed, status_fluxo=status,
                                 estratificacao={"equidade": {"inferior": low, "superior": high}}))
        ranks = {p["id"]: [] for p in patients[:4]}
        for values in itertools.product(range(5, 16), range(10, 16), [10], range(1, 5)):
            order = sorted(zip(values, ranks), key=lambda pair: (-pair[0], pair[1]))
            for rank, (_, key) in enumerate(order, start=1):
                ranks[key].append(rank)
        for capacity in range(5):
            slots = [{"ocupada": True}] + [{"ocupada": False}] * (capacity + 1)
            decision_ranges(patients, slots)
            for p in patients:
                result = p["estratificacao"]["equidade"]["decisao"]
                self.assertEqual(result["capacidade"], capacity)
                if p["id"] not in ranks:
                    self.assertEqual(result["situacao"], "fora_do_fluxo")
                    continue
                observed = ranks[p["id"]]
                self.assertEqual((result["melhor"], result["pior"]), (min(observed), max(observed)))
                eligible = {rank <= capacity for rank in observed}
                self.assertEqual(result["situacao"], {frozenset({True}): "dentro", frozenset({False}): "fora",
                                                       frozenset({False, True}): "variavel"}[frozenset(eligible)])


class SignedPlanTests(unittest.TestCase):
    def test_every_patient_field_is_bound_to_signature(self):
        source = "A equipe agendará o retorno. Não iniciar medicamento."
        message = signed_message(source, None)
        self.assertTrue(safe_message(message, source, None))
        for field in ("orientacao_simples", "script_audio_tts", "pergunta_teach_back"):
            for extra in (" Inicie remédio X.", " 10 mg.", " A cada hora.", " Hoje.", " Agende você.", " Faça exame."):
                self.assertFalse(safe_message(dict(message, **{field: message[field]+extra}), source, None))
        self.assertIsNone(signed_message("Na consulta de hoje, não suspender o cuidado.", {"dia":"2026-12-04","hora":"18:00"}))
