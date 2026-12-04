import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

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

    def patients(self):
        return self.client.get("/api/pacientes").json()["pacientes"]

    def doses(self):
        return next(p["vacinas_importadas"] for p in self.patients() if p["id"] == "P05")

    def import_csv(self, payload):
        return self.client.post("/api/importacoes/pec", content=payload, headers={"Content-Type": "text/csv"})

    def test_initial_counts_and_no_personal_contact_fields(self):
        self.assertEqual(self.client.get("/api/health").json(), {"status": "ok", "modo": "sintetico"})
        self.assertEqual(len(self.patients()), 15)
        self.assertEqual(len(self.client.get("/api/vagas").json()["vagas"]), 14)
        self.assertEqual(self.doses(), [])
        for patient in self.patients():
            self.assertTrue(patient["sintetico"])
            self.assertFalse({"cpf", "cns", "telefone", "endereco"} & patient.keys())

    def test_territorial_queue_explains_scores_and_tracks_available_capacity(self):
        patients = self.patients()
        self.assertEqual(patients[0]["id"], "P01")
        scores = [patient["estratificacao"] for patient in patients]
        self.assertEqual([s["prioridade_final"] for s in scores], sorted(
            (s["prioridade_final"] for s in scores), reverse=True,
        ))
        first = scores[0]
        self.assertEqual((first["score_clinico"], first["score_vinculo"], first["prioridade_final"]), (100, 85, 104.0))
        self.assertTrue(first["intersecao_critica"])
        self.assertEqual([f["pontos"] for f in first["fatores_risco"]], [35, 5, 25, 25, 10])
        self.assertEqual(sum(s["elegivel_semana_atual"] for s in scores), 14)
        self.assertFalse(scores[-1]["elegivel_semana_atual"])
        for score in scores:
            self.assertEqual(sum(f["pontos"] for f in score["fatores_risco"]), score["score_clinico"])
            self.assertEqual(sum(f["pontos"] for f in score["fatores_vinculo"]), score["score_vinculo"])

    def test_imported_doses_update_risk_once_per_patient(self):
        def child_score():
            return next(p["estratificacao"]["score_clinico"] for p in self.patients() if p["id"] == "P05")

        self.assertEqual(child_score(), 0)
        self.assertEqual(self.import_csv(self.csv).status_code, 200)
        self.assertEqual(child_score(), 20)
        self.assertEqual(self.import_csv(self.csv).json()["novas_doses"], 0)
        self.assertEqual(child_score(), 20)

    def test_approval_signals_mobile_and_persists_call_and_audit(self):
        self.assertEqual(self.client.get("/api/pacientes/P01/chamada").json(), {"chamada": None})
        with self.client.websocket_connect("/ws/demo", headers={"Origin": "http://testserver"}) as mobile:
            response = self.client.post("/api/pacientes/P01/aprovar", json=APPROVAL)
            self.assertEqual(response.status_code, 200, response.text)
            approval = response.json()
            self.assertEqual(approval["status_fluxo"], "APROVADO_DISPARO")
            self.assertEqual(mobile.receive_json(), {"event": "incoming_call", **approval})
            self.assertEqual(self.client.post("/api/pacientes/P01/aprovar", json=APPROVAL).json(), approval)
        with TestClient(create_app(db_path=self.db, credentials=None)) as reopened:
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
        def approve(_):
            return self.client.post("/api/pacientes/P01/aprovar", json=APPROVAL)

        with ThreadPoolExecutor(max_workers=4) as executor:
            responses = list(executor.map(approve, range(4)))
        self.assertTrue(all(response.status_code == 200 for response in responses))
        self.assertEqual(len({response.json()["chamada_id"] for response in responses}), 1)
        self.assertEqual(len(self.client.get("/api/pacientes/P01/auditoria").json()["audit_logs"]), 1)

    def test_review_can_reclassify_and_route_to_acs_without_call(self):
        base = {"justificativa": "Revisão territorial fictícia.", "profissional_nome": APPROVAL["profissional_nome"]}
        route = "/api/pacientes/P03/governanca"
        self.assertEqual(self.client.post(route, json={**base, "acao": "reclassificar"}).status_code, 422)
        result = self.client.post(route, json={**base, "acao": "reclassificar", "nova_prioridade": 110})
        self.assertEqual(result.json()["status_fluxo"], "ESTRATIFICADO")
        patient = self.patients()[0]
        self.assertEqual(patient["id"], "P03")
        self.assertEqual(patient["prioridade_equipe"], 110)
        self.assertNotEqual(patient["estratificacao"]["prioridade_final"], patient["prioridade_equipe"])
        result = self.client.post(route, json={**base, "acao": "enviar_acs"})
        self.assertEqual(result.json()["status_fluxo"], "ENCAMINHADO_ACS")
        self.assertEqual(self.client.get("/api/pacientes/P03/chamada").json(), {"chamada": None})
        self.assertEqual(self.client.post("/api/pacientes/P03/aprovar", json=APPROVAL).status_code, 409)
        self.assertEqual(self.client.post("/api/pacientes/P99/aprovar", json=APPROVAL).status_code, 404)

    def test_fallback_simulation_requires_approval_and_ordered_transitions(self):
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

    def test_websocket_accepts_the_configured_https_origin_behind_the_proxy(self):
        with patch.dict(os.environ, {"PROAPS_PUBLIC_ORIGIN": "https://demo.example"}):
            proxied_app = create_app(db_path=self.db, credentials=("equipe", "1234"))
        with TestClient(proxied_app) as proxied:
            with proxied.websocket_connect("/ws/demo", headers={"Origin": "https://demo.example"}, auth=("equipe", "1234")):
                pass

    def test_import_groups_doses_by_patient_and_is_idempotent(self):
        first = self.import_csv(self.csv)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json(), {"linhas": 3, "pacientes": 1, "novas_doses": 3})
        self.assertEqual(self.import_csv(self.csv).json()["novas_doses"], 0)
        self.assertEqual(len(self.patients()), 15)
        self.assertEqual(len(self.doses()), 3)
        child = next(p for p in self.patients() if p["id"] == "P05")
        self.assertCountEqual(child["clinico"]["vacinas_atrasadas"], ["DTP", "VIP", "SCR"])

    def test_import_survives_restart(self):
        self.assertEqual(self.import_csv(self.csv).status_code, 200)
        with TestClient(create_app(db_path=self.db, credentials=None)) as reopened:
            patients = reopened.get("/api/pacientes").json()["pacientes"]
        self.assertEqual(len(next(p["vacinas_importadas"] for p in patients if p["id"] == "P05")), 3)

    def test_rejects_unknown_identifier_without_importing_earlier_rows(self):
        bad_tail = self.csv.splitlines()[-1].replace(b"P05", b"P99")
        response = self.import_csv(self.csv + bad_tail + b"\n")
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("P99", response.text)
        self.assertEqual(self.doses(), [])

    def test_rejects_vaccine_assigned_to_the_wrong_synthetic_patient(self):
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

    def test_accepts_utf8_bom_and_download_returns_packaged_example(self):
        sample = self.client.get("/api/importacoes/pec/exemplo")
        self.assertEqual(sample.status_code, 200)
        self.assertIn("attachment", sample.headers["content-disposition"])
        payload = b"\xef\xbb\xbf" + sample.content
        self.assertEqual(self.import_csv(payload).status_code, 200)

    def test_parallel_imports_add_each_dose_once(self):
        with ThreadPoolExecutor(max_workers=4) as executor:
            results = list(executor.map(self.import_csv, [self.csv] * 4))
        self.assertTrue(all(result.status_code == 200 for result in results))
        self.assertEqual(sum(result.json()["novas_doses"] for result in results), 3)

    def test_authentication_protects_panel_and_data_when_configured(self):
        with TestClient(create_app(db_path=self.db, credentials=("equipe", "senha-de-teste-segura"))) as guarded:
            self.assertEqual(guarded.get("/api/pacientes").status_code, 401)
            self.assertEqual(guarded.get("/painel", auth=("equipe", "incorreta")).status_code, 401)
            self.assertEqual(guarded.get("/api/pacientes", auth=("equipe", "senha-de-teste-segura")).status_code, 200)

    def test_frontend_routes_serve_the_build_and_require_demo_access(self):
        build = Path(self.temp_dir.name) / "build"
        build.mkdir()
        entry = "<!doctype html><title>ProAPS</title>"
        (build / "index.html").write_text(entry, encoding="utf-8")
        auth = ("equipe", "senha-de-teste-segura")
        with patch("backend.main.FRONTEND_DIR", build):
            with TestClient(create_app(db_path=self.db, credentials=auth)) as guarded:
                for route in ("/", "/painel", "/paciente/P01", "/acs", "/chamada-paciente", "/whatsapp-paciente"):
                    with self.subTest(route=route):
                        self.assertEqual(guarded.get(route).status_code, 401)
                        response = guarded.get(route, auth=auth)
                        self.assertEqual(response.status_code, 200)
                        self.assertEqual(response.text, entry)
                self.assertEqual(guarded.get("/api/rota-inexistente", auth=auth).status_code, 404)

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


if __name__ == "__main__":
    unittest.main()
