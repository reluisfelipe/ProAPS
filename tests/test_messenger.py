from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient

from backend.main import create_app
from test_live_flow import FakeProviders


class MessengerTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.path = Path(folder) / "messenger.db"
        self.providers = FakeProviders()
        self.client = self.enterContext(TestClient(create_app(
            db_path=self.path, credentials=None, providers=self.providers,
        )))
        self.login(self.client)
        sample = self.client.get("/api/importacoes/territorial/exemplo").content
        self.assertEqual(self.client.post("/api/importacoes/territorial", content=sample,
                                         headers={"Content-Type": "text/csv"}).status_code, 200)

    def login(self, client):
        self.assertEqual(client.post("/api/login", json={"usuario": "jardimdopequi", "senha": "pequi123"}).status_code, 200)

    def start(self, patient):
        approval = self.client.post(f"/api/pacientes/{patient}/aprovar", json={
            "acao": "aprovar_ligacao", "profissional_nome": "Equipe de teste", "profissional_registro": "DEMO-01",
        })
        self.assertEqual(approval.status_code, 200, approval.text)
        call_id = approval.json()["chamada_id"]
        started = self.client.post(f"/api/chamadas/{call_id}/simular", json={"acao": "nao_atendeu"})
        self.assertEqual(started.status_code, 200, started.text)
        return self.get(patient)

    def get(self, patient):
        result = self.client.get(f"/api/mensageiro/{patient}")
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()["conversa"]

    def submit(self, patient, conversation, action, slot=None):
        return self.client.post(f"/api/mensageiro/{patient}/responder", json={
            "chamada_id": conversation["chamada_id"], "versao": conversation["versao"], "acao": action, "vaga_id": slot,
        })

    def answer(self, patient, conversation, action, slot=None):
        result = self.submit(patient, conversation, action, slot)
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()["conversa"]

    def reach_booking(self, patient, conversation):
        consent = self.answer(patient, conversation, "aceitar")
        clear = self.answer(patient, consent, "sem_sinal_alarme")
        return self.answer(patient, clear, "horario_trabalho")

    def test_booking_uses_shared_agenda_and_unlocks_soap_only_after_confirmation(self):
        patient = "P01"
        initial = self.start(patient)
        self.assertEqual(initial["etapa"], "consentimento")
        self.assertEqual(initial["vagas"], [])
        self.assertNotIn("diabetes", initial["mensagem_inicial"]["texto"].lower())
        self.assertEqual(self.submit(patient, initial, "confirmar_vaga", "V01").status_code, 409)
        self.assertEqual(self.submit(patient, initial, "sinal_alarme").status_code, 409)
        offered = self.reach_booking(patient, initial)
        self.assertEqual(self.submit(patient, offered, "confirmar_vaga", "V99").status_code, 409)
        reserved = self.answer(patient, offered, "confirmar_vaga", "V01")
        self.assertEqual(reserved["status_fluxo"], "AGENDADO_TELECONSULTA")
        self.assertEqual(self.answer(patient, offered, "confirmar_vaga", "V01"), reserved)
        call = self.client.get("/api/pacientes/P01/chamada").json()["chamada"]
        self.assertEqual(call["canal"], "mensageiro")
        self.assertIsNone(call["conversation_id"])
        self.assertTrue(call["jitsi_room"])
        self.assertEqual(self.client.post("/api/longitudinal/P01/disparar", json={"marco": "D+2"}).status_code, 409)
        draft = self.client.post("/api/consultas/P01/sintetizar", files={
            "audio": ("consulta.webm", b"\x1a\x45\xdf\xa3audio-sintetico", "audio/webm"),
        })
        self.assertEqual(draft.status_code, 200, draft.text)
        self.assertEqual(draft.json()["consulta"]["status"], "RASCUNHO")

        with TestClient(create_app(db_path=self.path, credentials=None)) as reopened:
            self.login(reopened)
            self.assertEqual(reopened.get("/api/mensageiro/P01").json()["conversa"], reserved)

    def test_presential_rule_and_competing_reservation(self):
        patient = "P03"
        offered = self.reach_booking(patient, self.start(patient))
        self.assertTrue(offered["vagas"])
        self.assertTrue(all(slot["modalidade"] == "presencial" for slot in offered["vagas"]))
        other = self.reach_booking("P01", self.start("P01"))
        slot = offered["vagas"][0]["id"]
        self.assertEqual(self.answer("P01", other, "confirmar_vaga", slot)["status_fluxo"], "AGENDADO_PRESENCIAL")
        self.assertEqual(self.submit(patient, offered, "confirmar_vaga", slot).status_code, 409)
        refreshed = self.get(patient)
        self.assertNotIn(slot, {item["id"] for item in refreshed["vagas"]})
        self.assertEqual(self.answer(patient, refreshed, "nao_posso_agendar")["status_fluxo"], "ENCAMINHADO_ACS")
        self.assertEqual(sum(v["ocupada"] for v in self.client.get("/api/vagas").json()["vagas"]), 1)

    def test_urgency_interrupts_booking_and_blocks_synthesis(self):
        patient = "P02"
        offered = self.reach_booking(patient, self.start(patient))
        urgent = self.answer(patient, offered, "sinal_alarme")
        self.assertEqual(urgent["status_fluxo"], "URGENCIA_SAMU_UPA")
        call = self.client.get(f"/api/pacientes/{patient}/chamada").json()["chamada"]
        self.assertTrue(call["teleconsulta_bloqueada"])
        self.assertIsNone(call["vaga_id"])
        self.assertEqual(self.submit(patient, offered, "confirmar_vaga", offered["vagas"][0]["id"]).status_code, 409)
        synthesis = self.client.post(f"/api/consultas/{patient}/sintetizar", files={
            "audio": ("consulta.webm", b"\x1a\x45\xdf\xa3audio-sintetico", "audio/webm"),
        })
        self.assertEqual(synthesis.status_code, 409)

    def test_incomplete_reply_requests_one_clarification_and_then_routes_to_acs(self):
        patient = "P03"
        initial = self.start(patient)
        self.assertEqual(self.submit("P01", initial, "aceitar").status_code, 404)
        clarification = self.answer(patient, initial, "incompleta")
        self.assertIn("esclarecer", clarification["mensagens"][-1]["texto"])
        self.assertEqual(self.answer(patient, initial, "incompleta"), clarification)
        self.assertEqual(self.submit(patient, initial, "aceitar").status_code, 409)
        referral = self.answer(patient, clarification, "incompleta")
        self.assertEqual(referral["status_fluxo"], "ENCAMINHADO_ACS")
        self.assertIn("incompleta", referral["motivo"])
        self.assertIsNone(referral["vaga_id"])

    def test_opt_out_closes_automatic_contact_and_keeps_audit(self):
        patient = "P01"
        consent = self.answer(patient, self.start(patient), "aceitar")
        ended = self.answer(patient, consent, "recusar")
        self.assertEqual(ended["status_fluxo"], "ENCAMINHADO_ACS")
        self.assertEqual(self.submit(patient, ended, "sem_sinal_alarme").status_code, 409)
        logs = self.client.get(f"/api/pacientes/{patient}/auditoria").json()["audit_logs"]
        self.assertIn("OPT_OUT", [entry["acao"] for entry in logs])
        call = self.client.get(f"/api/pacientes/{patient}/chamada").json()["chamada"]
        self.assertTrue(call["recusa_explicita"])
        self.assertFalse(call["opt_in_lgpd"])
