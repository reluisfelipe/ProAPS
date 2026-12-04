import unittest

from backend.risk_engine import calcular_estratificacao, ordenar_fila


def patient(patient_id="P01", clinico=None, vinculo=None, **fields):
    return {
        "id": patient_id,
        "clinico": clinico or {},
        "vinculo": vinculo or {},
        "vulnerabilidade": {},
        **fields,
    }


class RiskEngineTests(unittest.TestCase):
    def test_explicit_postpartum_gap_and_chronic_condition_do_not_need_other_fields(self):
        data = patient(
            clinico={"consulta_puerperal_pendente": True, "doenca_renal_cronica": True},
            vinculo={"dias_sem_consulta_aps": 181, "ultimo_lead_time_dias": None},
        )
        score = calcular_estratificacao(data)
        self.assertEqual(score["score_clinico"], 35)
        self.assertEqual(score["score_vinculo"], 25)

    def test_only_qualifying_emergency_unit_visits_count(self):
        data = patient(clinico={"idas_upa_90d": 2, "idas_upa_csap_90d": 0})
        self.assertEqual(calcular_estratificacao(data)["score_clinico"], 0)
        data["clinico"]["idas_upa_csap_90d"] = 1
        self.assertEqual(calcular_estratificacao(data)["score_clinico"], 25)

    def test_capacity_uses_open_slots_breaks_ties_and_ignores_reviewed_cases(self):
        patients = [patient("P04"), patient("P03"), patient("P02"), patient("P01", status_fluxo="PAUSADO_EQUIPE")]
        slots = [{"id": "V01", "ocupada": True}, {"id": "V02"}, {"id": "V03", "ocupada": True}]
        queue = ordenar_fila(patients, slots)
        self.assertEqual([item["id"] for item in queue if item["estratificacao"]["elegivel_semana_atual"]], ["P02"])
        slots[1]["ocupada"] = True
        self.assertFalse(any(item["estratificacao"]["elegivel_semana_atual"] for item in ordenar_fila(patients, slots)))
