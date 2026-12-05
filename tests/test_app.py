import os
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend import database
from backend.main import create_app


SAMPLE = Path(__file__).resolve().parents[1] / "data" / "busca_ativa_pec_exemplo.csv"
APPROVAL = {
    "acao": "aprovar_ligacao",
    "profissional_nome": "Profissional de demonstração",
    "profissional_registro": "REGISTRO-FICTICIO",
    "observacao_territorial": "Ensaio com dados sintéticos.",
}


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.db = Path(self.temp_dir.name) / "test.sqlite3"
        self.client = self.enterContext(TestClient(create_app(db_path=self.db, credentials=None)))
        self.csv = SAMPLE.read_bytes()
        response = self.login(self.client)
        self.assertEqual(response.status_code, 200, response.text)

    @staticmethod
    def login(client, senha="pequi123"):
        return client.post("/api/login", json={"usuario": "jardimdopequi", "senha": senha})

    def test_messenger_model_override_keeps_the_regular_amd_model(self):
        with patch.dict(os.environ, {"AMD_MODEL": "modelo-geral", "AMD_MESSENGER_MODEL": "modelo-chat"}):
            app = create_app(db_path=self.db, credentials=None)
            with TestClient(app):
                self.assertEqual(app.state.providers.amd_model, "modelo-geral")
                self.assertEqual(app.state.messenger_providers.amd_model, "modelo-chat")
                self.assertIs(app.state.messenger_providers.client, app.state.providers.client)

        with patch.dict(os.environ, {"AMD_MODEL": "modelo-geral", "AMD_MESSENGER_MODEL": " "}):
            app = create_app(db_path=self.db, credentials=None)
            with TestClient(app):
                self.assertIs(app.state.messenger_providers, app.state.providers)

    def patients(self):
        return self.client.get("/api/pacientes").json()["pacientes"]

    def doses(self):
        return next((p["vacinas_importadas"] for p in self.patients() if p["id"] == "P05"), [])

    def import_csv(self, payload):
        return self.client.post("/api/importacoes/pec", content=payload, headers={"Content-Type": "text/csv"})

    def test_initial_queue_is_empty(self):
        self.assertEqual(self.client.get("/api/health").json(), {"status": "ok", "modo": "sintetico"})
        self.assertEqual(self.patients(), [])
        self.assertEqual(len(self.client.get("/api/vagas").json()["vagas"]), 14)
        with closing(sqlite3.connect(self.db)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM pacientes").fetchone()[0], 0)
        example = self.client.get("/api/importacoes/territorial/exemplo")
        self.assertEqual(example.status_code, 200)
        self.assertEqual(self.patients(), [])
        self.assertEqual(self.import_csv(self.csv).status_code, 422)

    def test_demo_reset_clears_imports_and_visits_without_ending_the_session(self):
        self.load_demo_queue()
        self.assertEqual(len(self.patients()), 101)
        self.import_csv(self.csv).raise_for_status()
        self.client.post("/api/acs/visitas", json={
            "encaminhamento_id": "visita-luzia-reset", "paciente_id": "P03",
            "motivo": "Ensaio de reinício",
            "dia": "2026-12-08", "hora": "14:30",
        }).raise_for_status()
        self.client.post("/api/acs/visitas/visita-luzia-reset/realizar").raise_for_status()

        endpoint = "/api/demo/reset"
        self.assertEqual(self.client.post(endpoint, json={"confirmar": False}).status_code, 422)
        self.assertEqual(len(self.patients()), 101)
        self.client.post(endpoint, json={"confirmar": True}).raise_for_status()
        self.client.post(endpoint, json={"confirmar": True}).raise_for_status()

        self.assertTrue(self.client.get("/api/sessao").json()["autenticada"])
        self.assertEqual(self.patients(), [])
        self.assertEqual(self.client.get("/api/acs/visitas").json(), {"visitas": []})
        slots = self.client.get("/api/vagas").json()["vagas"]
        self.assertEqual(len(slots), 14)
        self.assertFalse(any(slot["ocupada"] for slot in slots))
        with closing(sqlite3.connect(self.db)) as connection:
            for table in ("pacientes", "enderecos_ensaio", "vacinas_importadas", "importacoes_auditoria"):
                with self.subTest(table=table):
                    self.assertEqual(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)

        with TestClient(create_app(db_path=self.db, credentials=None)) as reopened:
            self.login(reopened).raise_for_status()
            self.assertEqual(reopened.get("/api/pacientes").json()["pacientes"], [])
        self.load_demo_queue()
        self.assertEqual(len(self.patients()), 101)

    def test_presentation_prepares_a_completed_case_and_a_fresh_call_after_reset(self):
        self.client.post("/api/demo/reset", json={"confirmar": True}).raise_for_status()
        ids = self.client.post("/api/demo/apresentacao", json={"confirmar": True}).raise_for_status().json()
        self.assertEqual(ids, {"joao_id": "P01", "gisele_id": "DEMO-P61"})
        patients = {patient["id"]: patient for patient in self.patients()}
        self.assertEqual(set(patients), set(ids.values()))
        self.assertTrue(patients["DEMO-P61"]["estratificacao"]["elegivel_semana_atual"])
        self.assertIsNone(self.client.get("/api/pacientes/DEMO-P61/chamada").json()["chamada"])

        call = self.client.get("/api/pacientes/P01/chamada").raise_for_status().json()["chamada"]
        conversation = self.client.get("/api/mensageiro/P01").raise_for_status().json()["conversa"]
        self.assertEqual(call["canal"], "mensageiro")
        self.assertTrue(call["resumo_curto_equipe"])
        self.assertEqual(call["vaga_id"], conversation["vaga_id"])
        self.assertTrue(any("Quero marcar" in m["texto"] for m in conversation["mensagens"]))
        soap = self.client.get("/api/consultas/P01/soap").raise_for_status().json()["consulta"]
        self.assertEqual(soap["status"], "VALIDADO")
        self.assertTrue(soap["validacao"] and soap["atendimento_atestado_em"])
        self.assertLess(soap["consulta_realizada"]["dia"], database.local_now().date().isoformat())
        followup = self.client.get("/api/longitudinal/P01").raise_for_status().json()
        self.assertTrue(followup["plano_pos_consulta"]["orientacao_simples"])
        self.assertEqual([item["marco"] for item in followup["regua"]], ["D+2", "D+7", "D+30", "D-5"])

    def test_presentation_can_be_repeated_without_resetting_other_cases(self):
        self.load_demo_queue()
        preserved = self.client.post("/api/pacientes/P03/aprovar", json=APPROVAL).raise_for_status().json()
        self.client.post("/api/demo/apresentacao", json={"confirmar": True}).raise_for_status()
        previous = self.client.post("/api/pacientes/DEMO-P61/aprovar", json=APPROVAL).raise_for_status().json()
        self.client.post("/api/demo/apresentacao", json={"confirmar": True}).raise_for_status()

        self.assertEqual(len(self.patients()), 101)
        luzia = self.client.get("/api/pacientes/P03/chamada").raise_for_status().json()["chamada"]
        self.assertEqual(luzia["id"], preserved["chamada_id"])
        current = self.client.post("/api/pacientes/DEMO-P61/aprovar", json=APPROVAL).raise_for_status().json()
        self.assertNotEqual(current["chamada_id"], previous["chamada_id"])
        slots = self.client.get("/api/vagas").raise_for_status().json()["vagas"]
        self.assertEqual([slot["id"] for slot in slots if slot["ocupada"]], ["APRESENTACAO-JOAO"])

    def load_demo_queue(self):
        sample = self.client.get("/api/importacoes/territorial/exemplo")
        response = self.territorial_import(sample.content)
        self.assertEqual(response.status_code, 200, response.text)

    def load_vaccination_patient(self):
        response = self.territorial_import("ID sintético;Nome sintético;Idade\nDEMO-P05;Pedro Fictício;4\n")
        self.assertEqual(response.status_code, 200, response.text)

    def test_territorial_queue_explains_scores_and_tracks_available_capacity(self):
        self.load_demo_queue()
        patients = self.patients()
        scores = [patient["estratificacao"] for patient in patients]
        self.assertEqual([s["prioridade_final"] for s in scores], sorted(
            (s["prioridade_final"] for s in scores), reverse=True,
        ))
        typical_case = next(patient["estratificacao"] for patient in patients if patient["id"] == "P01")
        self.assertTrue(typical_case["intersecao_critica"])
        self.assertTrue(typical_case["elegivel_semana_atual"])
        self.assertEqual(sum(s["elegivel_semana_atual"] for s in scores), 14)
        self.assertFalse(scores[-1]["elegivel_semana_atual"])
        for score in scores:
            self.assertEqual(sum(f["pontos"] for f in score["fatores_risco"]), score["score_clinico"])
            self.assertEqual(sum(f["pontos"] for f in score["fatores_vinculo"]), score["score_vinculo"])

    def test_imported_doses_update_risk_once_per_patient(self):
        self.load_vaccination_patient()
        def child_score():
            return next(p["estratificacao"]["score_clinico"] for p in self.patients() if p["id"] == "P05")

        self.assertEqual(child_score(), 0)
        self.assertEqual(self.import_csv(self.csv).status_code, 200)
        self.assertEqual(child_score(), 20)
        legacy = self.csv.replace(b"Pedro Sousa Miranda;", b"Pedro;")
        self.assertNotEqual(legacy, self.csv)
        self.assertEqual(self.import_csv(legacy).json()["novas_doses"], 0)
        self.assertEqual(child_score(), 20)

    def test_approval_signals_mobile_and_persists_call_and_audit(self):
        self.load_demo_queue()
        self.assertEqual(self.client.get("/api/pacientes/P01/chamada").json(), {"chamada": None})
        with self.client.websocket_connect("/ws/demo", headers={"Origin": "http://testserver"}) as mobile:
            response = self.client.post("/api/pacientes/P01/aprovar", json=APPROVAL)
            self.assertEqual(response.status_code, 200, response.text)
            approval = response.json()
            self.assertEqual(approval["status_fluxo"], "APROVADO_DISPARO")
            self.assertEqual(mobile.receive_json(), {"event": "incoming_call", **approval})
            self.assertEqual(self.client.post("/api/pacientes/P01/aprovar", json=APPROVAL).json(), approval)
        with TestClient(create_app(db_path=self.db, credentials=None)) as reopened:
            self.assertEqual(self.login(reopened).status_code, 200)
            call = reopened.get("/api/pacientes/P01/chamada").json()["chamada"]
            self.assertEqual(call["id"], approval["chamada_id"])
            self.assertEqual(call["status_fluxo"], "APROVADO_DISPARO")
            self.assertIsNone(call["opt_in_lgpd"])
            self.assertEqual(call["transcript"], [])
            audit = reopened.get("/api/pacientes/P01/auditoria").json()["audit_logs"]
            self.assertEqual([entry["acao"] for entry in audit], ["APROVACAO_BUSCA_ATIVA"])
            self.assertEqual(audit[0]["identificacao_ator"], APPROVAL["profissional_nome"])
            self.assertIsNone(audit[0]["pii_sanitizado_antes_llm"])

    def test_concurrent_approvals_create_one_call(self):
        self.load_demo_queue()
        def approve(_):
            return self.client.post("/api/pacientes/P01/aprovar", json=APPROVAL)

        with ThreadPoolExecutor(max_workers=4) as executor:
            responses = list(executor.map(approve, range(4)))
        self.assertTrue(all(response.status_code == 200 for response in responses))
        self.assertEqual(len({response.json()["chamada_id"] for response in responses}), 1)
        self.assertEqual(len(self.client.get("/api/pacientes/P01/auditoria").json()["audit_logs"]), 1)

    def test_review_can_reclassify_and_route_to_acs_without_call(self):
        self.load_demo_queue()
        base = {"justificativa": "Revisão territorial fictícia.", "profissional_nome": APPROVAL["profissional_nome"]}
        route = "/api/pacientes/P03/governanca"
        self.assertEqual(self.client.post(route, json={**base, "acao": "reclassificar"}).status_code, 422)
        result = self.client.post(route, json={**base, "acao": "reclassificar", "nova_prioridade": 110})
        self.assertEqual(result.json()["status_fluxo"], "ESTRATIFICADO")
        patient = next(patient for patient in self.patients() if patient["id"] == "P03")
        self.assertEqual(patient["prioridade_equipe"], 110)
        self.assertNotEqual(patient["estratificacao"]["prioridade_final"], patient["prioridade_equipe"])
        result = self.client.post(route, json={**base, "acao": "enviar_acs"})
        self.assertEqual(result.json()["status_fluxo"], "ENCAMINHADO_ACS")
        patient = next(patient for patient in self.patients() if patient["id"] == "P03")
        self.assertEqual(patient["encaminhamento_acs"]["motivo"], base["justificativa"])
        self.assertEqual(self.client.get("/api/pacientes/P03/chamada").json(), {"chamada": None})
        self.assertEqual(self.client.post("/api/pacientes/P03/aprovar", json=APPROVAL).status_code, 409)
        self.assertEqual(self.client.post("/api/pacientes/P99/aprovar", json=APPROVAL).status_code, 404)

    def test_fallback_simulation_requires_approval_and_ordered_transitions(self):
        self.load_demo_queue()
        review = self.client.post("/api/pacientes/P03/governanca", json={
            "acao": "reclassificar", "nova_prioridade": 110,
            "justificativa": "Prioridade do ensaio.", "profissional_nome": APPROVAL["profissional_nome"],
        })
        self.assertEqual(review.status_code, 200, review.text)
        self.assertEqual(self.client.post("/api/chamadas/desconhecida/simular", json={"acao": "nao_atendeu"}).status_code, 404)
        approval = self.client.post("/api/pacientes/P03/aprovar", json=APPROVAL).json()
        path = f'/api/chamadas/{approval["chamada_id"]}/simular'
        self.assertEqual(self.client.post(path, json={"acao": "sem_resposta"}).status_code, 409)
        with self.client.websocket_connect("/ws/demo", headers={"Origin": "http://testserver"}) as mobile:
            whatsapp = self.client.post(path, json={"acao": "nao_atendeu"}).json()
            self.assertEqual(whatsapp["chamada"]["status_fluxo"], "FALLBACK_WHATSAPP")
            self.assertEqual(mobile.receive_json(), {
                "event": "call_status_changed", "paciente_id": "P03",
                "chamada_id": approval["chamada_id"], "status_fluxo": "FALLBACK_WHATSAPP",
            })
            acs = self.client.post(path, json={"acao": "sem_resposta"}).json()
            self.assertEqual(acs["chamada"]["status_fluxo"], "ENCAMINHADO_ACS")
            self.assertEqual(mobile.receive_json()["status_fluxo"], "ENCAMINHADO_ACS")
        self.assertEqual(self.client.post(path, json={"acao": "sem_resposta"}).json(), acs)
        self.assertEqual(self.client.get("/api/pacientes/P03/chamada").json(), acs)

    def test_websocket_uses_demo_credentials_and_rejects_cross_origin(self):
        with TestClient(create_app(db_path=self.db, credentials=("equipe", "1234"))) as guarded:
            for headers, auth in (
                ({"Origin": "http://testserver"}, None),
                ({"Origin": "https://outro.example"}, ("equipe", "1234")),
                ({"Origin": "https://testserver"}, ("equipe", "1234")),
                ({}, ("equipe", "1234")),
            ):
                with self.assertRaises(WebSocketDisconnect), guarded.websocket_connect("/ws/demo", headers=headers, auth=auth):
                    pass
            with guarded.websocket_connect("/ws/demo", headers={"Origin": "http://testserver"}, auth=("equipe", "1234")):
                pass

    def test_websocket_requires_a_portal_session_without_basic_credentials(self):
        with TestClient(create_app(db_path=self.db, credentials=None)) as mobile:
            headers = {"Origin": "http://testserver"}
            with self.assertRaises(WebSocketDisconnect), mobile.websocket_connect("/ws/demo", headers=headers):
                pass
            self.assertEqual(self.login(mobile).status_code, 200)
            with mobile.websocket_connect("/ws/demo", headers=headers):
                pass
            self.assertEqual(mobile.post("/api/logout").status_code, 204)
            with self.assertRaises(WebSocketDisconnect), mobile.websocket_connect("/ws/demo", headers=headers):
                pass

    def test_websocket_accepts_the_configured_https_origin_behind_the_proxy(self):
        with patch.dict(os.environ, {"PROAPS_PUBLIC_ORIGIN": "https://demo.example"}):
            proxied_app = create_app(db_path=self.db, credentials=("equipe", "1234"))
        with TestClient(proxied_app) as proxied:
            with proxied.websocket_connect("/ws/demo", headers={"Origin": "https://demo.example"}, auth=("equipe", "1234")):
                pass

    def test_import_groups_doses_by_patient_and_is_idempotent(self):
        self.load_vaccination_patient()
        first = self.import_csv(self.csv)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json(), {"linhas": 3, "pacientes": 1, "novas_doses": 3})
        self.assertEqual(self.import_csv(self.csv).json()["novas_doses"], 0)
        self.assertEqual(len(self.patients()), 1)
        self.assertEqual(len(self.doses()), 3)
        child = next(p for p in self.patients() if p["id"] == "P05")
        self.assertCountEqual(child["clinico"]["vacinas_atrasadas"], ["DTP", "VIP", "SCR"])

    def test_import_survives_restart(self):
        self.load_vaccination_patient()
        self.assertEqual(self.import_csv(self.csv).status_code, 200)
        with TestClient(create_app(db_path=self.db, credentials=None)) as reopened:
            self.assertEqual(self.login(reopened).status_code, 200)
            patients = reopened.get("/api/pacientes").json()["pacientes"]
        self.assertEqual(len(next(p["vacinas_importadas"] for p in patients if p["id"] == "P05")), 3)

    def test_rejects_unknown_identifier_without_importing_earlier_rows(self):
        self.load_vaccination_patient()
        bad_tail = self.csv.splitlines()[-1].replace(b"P05", b"P99")
        response = self.import_csv(self.csv + bad_tail + b"\n")
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("P99", response.text)
        self.assertEqual(self.doses(), [])

    def test_rejects_vaccine_assigned_to_the_wrong_synthetic_patient(self):
        self.assertEqual(self.territorial_import("ID sintético;Nome sintético\nDEMO-P01;Caso Fictício\n").status_code, 200)
        response = self.import_csv(self.csv.replace(b"DEMO-P05", b"DEMO-P01"))
        self.assertEqual(response.status_code, 422)
        self.assertTrue(all(not p["vacinas_importadas"] for p in self.patients()))

    def test_rejects_wrong_format_and_oversized_payload(self):
        self.assertEqual(self.import_csv(b"id;cpf\nP05;123\n").status_code, 422)
        self.assertEqual(self.import_csv(b"x" * 20000).status_code, 413)
        self.assertEqual(self.doses(), [])

    def test_rejects_contact_fields_in_demo_csv(self):
        payload = self.csv.replace(b";Atrasada;DTP;", b"Rua de teste;Atrasada;DTP;")
        self.assertNotEqual(self.csv, payload)
        self.assertEqual(self.import_csv(payload).status_code, 422)
        self.assertEqual(self.doses(), [])

    def test_acs_visit_persists_until_explicitly_completed(self):
        self.load_demo_queue()
        schedule = {
            "encaminhamento_id": "visita-luzia-1", "paciente_id": "P03",
            "motivo": "Sem resposta na ligação e WhatsApp", "dia": "2026-12-08", "hora": "14:30",
        }
        self.assertEqual(self.client.get("/api/acs/visitas").json(), {"visitas": []})
        response = self.client.post("/api/acs/visitas", json=schedule)
        self.assertEqual(response.status_code, 200, response.text)
        expected = {
            "id": "visita-luzia-1", "paciente_id": "P03", "motivo": schedule["motivo"],
            "dia": "2026-12-08", "hora": "14:30", "realizada_em": None,
        }
        self.assertEqual(response.json(), {"visita": expected})
        self.assertEqual(self.client.post("/api/acs/visitas", json=schedule).json(), {"visita": expected})
        self.assertEqual(self.client.post("/api/acs/visitas", json={**schedule, "hora": "15:00"}).status_code, 409)
        substitution = self.territorial_import("id,nome\nDEMO-P03,Outra Pessoa\n")
        self.assertEqual(substitution.status_code, 422)

        with TestClient(create_app(db_path=self.db, credentials=None)) as reopened:
            self.assertEqual(self.login(reopened).status_code, 200)
            self.assertEqual(reopened.get("/api/acs/visitas").json(), {"visitas": [expected]})
            self.assertIn("P03", {patient["id"] for patient in reopened.get("/api/pacientes").json()["pacientes"]})
            completion = reopened.post("/api/acs/visitas/visita-luzia-1/realizar")
            self.assertEqual(completion.status_code, 200, completion.text)
            completed = completion.json()["visita"]
            self.assertTrue(completed["realizada_em"])
            self.assertEqual(completed, {**expected, "realizada_em": completed["realizada_em"]})
            self.assertEqual(reopened.post("/api/acs/visitas/visita-luzia-1/realizar").json(), {"visita": completed})

        with TestClient(create_app(db_path=self.db, credentials=None)) as reopened:
            self.assertEqual(self.login(reopened).status_code, 200)
            self.assertEqual(reopened.get("/api/acs/visitas").json(), {"visitas": [completed]})
            new_schedule = {**schedule, "encaminhamento_id": "visita-luzia-2"}
            self.assertIsNone(reopened.post("/api/acs/visitas", json=new_schedule).json()["visita"]["realizada_em"])

    def test_acs_visit_rejects_invalid_or_unknown_records(self):
        schedule = {
            "encaminhamento_id": "visita-invalida", "paciente_id": "P03",
            "motivo": "Encaminhamento de demonstração", "dia": "2026-12-08", "hora": "14:30",
        }
        self.assertEqual(self.client.post("/api/acs/visitas", json={**schedule, "paciente_id": "P99"}).status_code, 404)
        self.assertEqual(self.client.post("/api/acs/visitas", json={**schedule, "hora": "24:00"}).status_code, 422)
        self.assertEqual(self.client.post("/api/acs/visitas", json={**schedule, "dia": "2026-02-30"}).status_code, 422)
        self.assertEqual(self.client.post("/api/acs/visitas/visita-inexistente/realizar").status_code, 404)
        self.assertEqual(self.client.get("/api/acs/visitas").json(), {"visitas": []})

    def test_upgrading_an_empty_database_from_before_the_portal_keeps_the_queue_empty(self):
        legacy = Path(self.temp_dir.name) / "legacy.sqlite3"
        with closing(sqlite3.connect(legacy)) as connection, connection:
            connection.execute("CREATE TABLE pacientes (id TEXT PRIMARY KEY, dados TEXT NOT NULL)")
        for _ in range(2):
            with TestClient(create_app(db_path=legacy, credentials=None)) as reopened:
                self.assertEqual(self.login(reopened).status_code, 200)
                self.assertEqual(reopened.get("/api/pacientes").json()["pacientes"], [])
                self.assertEqual(len(reopened.get("/api/vagas").json()["vagas"]), 14)

    def test_legacy_migration_excludes_catalog_cases_without_activity(self):
        imported = self.territorial_import("id,nome\nDEMO-P01,João Fictício\nDEMO-P02,Caso sem atividade\nDEMO-P03,Luzia Fictícia\nDEMO-P06,Caso Fictício\n")
        self.assertEqual(imported.status_code, 200, imported.text)
        with closing(sqlite3.connect(self.db)) as connection:
            automatic_rows = connection.execute("SELECT dados FROM pacientes WHERE id IN ('P02', 'P06')")
            fingerprints = {database.patient_fingerprint(record) for record, in automatic_rows}
        self.load_vaccination_patient()
        self.assertEqual(self.client.post("/api/pacientes/P01/aprovar", json=APPROVAL).status_code, 200)
        self.assertEqual(self.import_csv(self.csv).status_code, 200)
        updated = self.territorial_import("id,nome,microárea\nDEMO-P06,Raimundo,09\nDEMO-NOVO,Caso Fictício,\n")
        self.assertEqual(updated.status_code, 200, updated.text)
        visit = self.client.post("/api/acs/visitas", json={
            "encaminhamento_id": "visita-migrada", "paciente_id": "P03",
            "motivo": "Ensaio de migração", "dia": "2026-12-08", "hora": "14:30",
        })
        self.assertEqual(visit.status_code, 200, visit.text)
        with closing(sqlite3.connect(self.db)) as connection, connection:
            connection.execute("DROP TABLE fila_territorial")

        with (patch.object(database, "LEGACY_CATALOG_FINGERPRINTS", fingerprints),
              TestClient(create_app(db_path=self.db, credentials=None)) as reopened):
            self.assertEqual(self.login(reopened).status_code, 200)
            patients = {patient["id"]: patient for patient in reopened.get("/api/pacientes").json()["pacientes"]}
            self.assertEqual(set(patients), {"P01", "P03", "P05", "P06", "DEMO-NOVO"})
            self.assertEqual(patients["P01"]["status_fluxo"], "APROVADO_DISPARO")
            self.assertEqual(len(patients["P05"]["vacinas_importadas"]), 3)
            self.assertEqual(patients["P06"]["microarea"], "09")
            self.assertEqual(reopened.get("/api/acs/visitas").json()["visitas"], [visit.json()["visita"]])

    def test_accepts_utf8_bom_and_download_returns_packaged_example(self):
        self.load_vaccination_patient()
        sample = self.client.get("/api/importacoes/pec/exemplo")
        self.assertEqual(sample.status_code, 200)
        self.assertIn("attachment", sample.headers["content-disposition"])
        payload = b"\xef\xbb\xbf" + sample.content
        self.assertEqual(self.import_csv(payload).status_code, 200)

    def test_parallel_imports_add_each_dose_once(self):
        self.load_vaccination_patient()
        with ThreadPoolExecutor(max_workers=4) as executor:
            results = list(executor.map(self.import_csv, [self.csv] * 4))
        self.assertTrue(all(result.status_code == 200 for result in results))
        self.assertEqual(sum(result.json()["novas_doses"] for result in results), 3)

    def test_configured_basic_auth_preserves_api_access(self):
        with TestClient(create_app(db_path=self.db, credentials=("equipe", "senha-de-teste-segura"))) as guarded:
            self.assertEqual(guarded.get("/api/pacientes").status_code, 401)
            self.assertEqual(guarded.get("/api/pacientes", auth=("equipe", "incorreta")).status_code, 401)
            self.assertEqual(guarded.get("/api/pacientes", auth=("equipe", "senha-de-teste-segura")).status_code, 200)

    def test_frontend_routes_serve_the_login_shell_without_api_access(self):
        build = Path(self.temp_dir.name) / "build"
        build.mkdir()
        entry = "<!doctype html><title>ProAPS</title>"
        (build / "index.html").write_text(entry, encoding="utf-8")
        auth = ("equipe", "senha-de-teste-segura")
        with patch("backend.main.FRONTEND_DIR", build):
            with TestClient(create_app(db_path=self.db, credentials=auth)) as guarded:
                for route in ("/", "/login", "/inicio", "/painel", "/paciente/P01", "/acs", "/agenda", "/chamada-paciente", "/whatsapp-paciente"):
                    with self.subTest(route=route):
                        response = guarded.get(route)
                        self.assertEqual(response.status_code, 200)
                        self.assertEqual(response.text, entry)
                self.assertEqual(guarded.get("/api/pacientes").status_code, 401)
                self.assertEqual(guarded.get("/api/rota-inexistente", auth=auth).status_code, 404)

    def territorial_import(self, value):
        payload = value.encode("utf-8") if isinstance(value, str) else value
        return self.client.post(
            "/api/importacoes/territorial", content=payload, headers={"Content-Type": "text/csv"},
        )

    def test_session_is_required_and_logout_revokes_cookie(self):
        with TestClient(create_app(db_path=self.db, credentials=None), base_url="https://testserver") as client:
            self.assertEqual(client.get("/api/pacientes").status_code, 401)
            self.assertEqual(client.post("/api/importacoes/territorial").status_code, 401)
            self.assertEqual(self.login(client, "incorreta").status_code, 401)
            self.assertFalse(client.get("/api/sessao").json()["autenticada"])
            login = self.login(client)
            self.assertEqual(login.status_code, 200)
            self.assertIn("HttpOnly", login.headers["set-cookie"])
            self.assertIn("Secure", login.headers["set-cookie"])
            self.assertIn("SameSite=lax", login.headers["set-cookie"])
            saved = client.cookies.get("proaps_ubs_session")
            self.assertTrue(client.get("/api/sessao").json()["autenticada"])
            self.assertEqual(client.get("/api/pacientes").status_code, 200)
            self.assertEqual(client.post("/api/logout").status_code, 204)
            client.cookies.set("proaps_ubs_session", saved)
            self.assertEqual(client.get("/api/pacientes").status_code, 401)

    def test_territorial_csv_populates_existing_queue_and_updates_by_id(self):
        first = self.territorial_import(
            "Código;Paciente;Micro área;Grupo;Motivo;Idade;Distância km\n"
            "DEMO-FAM01;Lia Fictícia;04;Vacinação;Revisar cartão;8;2,1\n"
            "DEMO-FAM02;Caio Fictício;;;;;\n"
        )
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json(), {"pacientes": 2, "novos": 2, "atualizados": 0, "mapeamento": "regras"})
        lia, caio = self.patients()
        self.assertEqual((lia["id"], lia["microarea"], lia["distancia_ubs_km"]), ("DEMO-FAM01", "04", 2.1))
        self.assertEqual(lia["pendencia_resumo"], "Revisar cartão")
        self.assertTrue(all(patient["sintetico"] for patient in (lia, caio)))
        self.assertIsNone(caio["idade"])
        self.assertIsNone(caio["clinico"]["hba1c_ultimo"])
        update = self.territorial_import("id,nome,microárea\nDEMO-FAM01,Lia Fictícia,01\n")
        self.assertEqual(update.json()["atualizados"], 1)
        with TestClient(create_app(db_path=self.db, credentials=None)) as reopened:
            self.login(reopened)
            patients = reopened.get("/api/pacientes").json()["pacientes"]
        self.assertEqual([(patient["id"], patient["microarea"]) for patient in patients],
                         [("DEMO-FAM01", "01"), ("DEMO-FAM02", "")])
        self.assertEqual(patients[0]["idade"], 8)
        self.assertEqual(patients[0]["linha_cuidado"], "Vacinação")

    def test_territorial_upload_rejects_invalid_rows_without_partial_writes(self):
        sample = "id;nome;cpf\nDEMO-FAM01;Lu Fictícia;\n"
        for row in ("DEMO-FAM02;Gil Fictício;123456", "X02;Gil Fictício;", "DEMO-FAM01;Lu Fictícia;"):
            with self.subTest(row=row):
                response = self.territorial_import(sample + row)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(self.patients(), [])

    def test_territorial_upload_uses_ai_only_for_unmapped_headers(self):
        with patch("backend.territorial_csv.infer_headers", return_value={
            "0": "id", "1": "nome", "2": "microarea", "3": "nome",
        }) as mapper:
            result = self.territorial_import(
                "chave alternativa;designação fictícia;setor assistido;outra coluna\nDEMO-FAM01;Lia Fictícia;03;ignorar\n"
            )
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["mapeamento"], "ia")
        self.assertEqual(self.patients()[0]["nome"], "Lia Fictícia")
        self.assertEqual(self.patients()[0]["microarea"], "03")
        self.assertEqual(mapper.call_args.args[0], {
            "0": "chave alternativa", "1": "designação fictícia",
            "2": "setor assistido", "3": "outra coluna",
        })

    def test_territorial_upload_accepts_the_download_and_legacy_pec_fixture(self):
        sample = self.client.get("/api/importacoes/territorial/exemplo")
        self.assertIn("attachment", sample.headers["content-disposition"])
        first = self.territorial_import(sample.content)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json()["pacientes"], 101)
        self.assertEqual(len(self.patients()), 101)
        self.assertEqual(self.territorial_import(self.csv).json()["doses"], 3)
        self.assertEqual(len(self.doses()), 3)

    def test_hosted_demo_requires_complete_authentication_configuration(self):
        with patch.dict(os.environ, {"PROAPS_HOSTED": "true", "DEMO_USER": "equipe", "DEMO_PASSWORD": ""}, clear=False):
            with self.assertRaises(RuntimeError):
                create_app(db_path=self.db)

    def test_hosted_demo_accepts_configured_pin_and_still_requires_authentication(self):
        with patch.dict(os.environ, {"PROAPS_HOSTED": "true", "DEMO_USER": "equipe", "DEMO_PASSWORD": "1234"}, clear=False):
            with TestClient(create_app(db_path=self.db)) as hosted:
                self.assertEqual(hosted.get("/api/health").status_code, 401)
                self.assertEqual(hosted.get("/api/health", auth=("equipe", "0000")).status_code, 401)
                self.assertEqual(hosted.get("/api/health", auth=("equipe", "1234")).status_code, 200)

    def test_public_demo_opens_without_a_session(self):
        build = Path(self.temp_dir.name) / "public-build"
        build.mkdir()
        (build / "index.html").write_text("<!doctype html><title>ProAPS</title>", encoding="utf-8")
        with patch.dict(os.environ, {
            "PROAPS_HOSTED": "true", "PROAPS_DEMO_PUBLIC": "true", "PROAPS_PUBLIC_ORIGIN": "https://demo.example",
            "PROAPS_UBS_USER": "", "PROAPS_UBS_PASSWORD": "",
        }), patch("backend.main.FRONTEND_DIR", build):
            app = create_app(db_path=self.db, credentials=("equipe", "1234"))
        with TestClient(app, base_url="https://demo.example") as visitor:
            for route in ("/", "/login"):
                response = visitor.get(route, follow_redirects=False)
                self.assertEqual(response.status_code, 307)
                self.assertEqual(response.headers["location"], "/inicio")
            for route in ("/inicio", "/agenda", "/paciente/P01", "/chamada-paciente?paciente=P01"):
                self.assertEqual(visitor.get(route).status_code, 200)
            session = visitor.get("/api/sessao")
            self.assertEqual(session.json(), {"autenticada": False, "publica": True, "ubs": app.state.ubs})
            self.assertNotIn("set-cookie", session.headers)
            self.assertEqual(visitor.get("/api/pacientes").status_code, 200)
            self.assertEqual(len(visitor.get("/api/vagas").json()["vagas"]), 14)
            sample = visitor.get("/api/importacoes/territorial/exemplo")
            upload = visitor.post("/api/importacoes/territorial", content=sample.content, headers={"Content-Type": "text/csv"})
            self.assertEqual(upload.status_code, 200)
            self.assertEqual(len(visitor.get("/api/pacientes").json()["pacientes"]), 101)
            with visitor.websocket_connect("/ws/demo", headers={"Origin": "https://demo.example"}):
                pass
            with self.assertRaises(WebSocketDisconnect), visitor.websocket_connect("/ws/demo", headers={"Origin": "https://outro.example"}):
                pass

    def test_hosted_portal_loads_patients_only_from_the_uploaded_sheets(self):
        with patch.dict(os.environ, {
            "PROAPS_HOSTED": "true", "DEMO_USER": "equipe", "DEMO_PASSWORD": "1234",
            "PROAPS_UBS_USER": "", "PROAPS_UBS_PASSWORD": "",
        }):
            app = create_app(db_path=self.db)
        with TestClient(app, base_url="https://testserver") as hosted:
            self.assertEqual(self.login(hosted).status_code, 401)
            login = hosted.post("/api/login", json={"usuario": "equipe", "senha": "1234"})
            self.assertEqual(login.status_code, 200, login.text)
            self.assertEqual(hosted.get("/api/pacientes").json()["pacientes"], [])
            self.assertEqual(len(hosted.get("/api/vagas").json()["vagas"]), 14)
            example = hosted.get("/api/importacoes/territorial/exemplo").content
            self.assertEqual(hosted.get("/api/pacientes").json()["pacientes"], [])
            headers = {"Content-Type": "text/csv"}
            with patch("backend.territorial_csv.infer_headers") as mapper:
                upload = "/api/importacoes/territorial"
                self.assertEqual(hosted.post(upload, content=example, headers=headers).status_code, 200)
                new_case = "ID sintético;Nome sintético\nDEMO-EXTRA;Caso Fictício\n".encode()
                self.assertEqual(hosted.post(upload, content=new_case, headers=headers).status_code, 200)
                changed = "ID sintético;Nome sintético;Pendência\nDEMO-P01;João;Texto fora do cadastro\n".encode()
                self.assertEqual(hosted.post(upload, content=changed, headers=headers).status_code, 200)
                mapper.assert_not_called()
            patients = {patient["id"]: patient for patient in hosted.get("/api/pacientes").json()["pacientes"]}
            self.assertEqual(len(patients), 102)
            self.assertEqual(patients["P01"]["pendencia_resumo"], "Texto fora do cadastro")
            self.assertIsNone(patients["DEMO-EXTRA"]["clinico"]["pa_ultima"])

    def test_invalid_rows_are_rejected_before_contacting_the_mapping_service(self):
        with patch("backend.territorial_csv.infer_headers") as mapper:
            malformed = "coluna desconhecida;nome\nSEM-PREFIXO;Nome Fictício\n"
            self.assertEqual(self.territorial_import(malformed).status_code, 422)
            mapper.assert_not_called()


if __name__ == "__main__":
    unittest.main()
