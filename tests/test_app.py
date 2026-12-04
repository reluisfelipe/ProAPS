import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import create_app


SAMPLE = Path(__file__).resolve().parents[1] / "data" / "busca_ativa_pec_exemplo.csv"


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

    def test_acs_visit_persists_until_explicitly_completed(self):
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

        with TestClient(create_app(db_path=self.db, credentials=None)) as reopened:
            self.assertEqual(reopened.get("/api/acs/visitas").json(), {"visitas": [expected]})
            completion = reopened.post("/api/acs/visitas/visita-luzia-1/realizar")
            self.assertEqual(completion.status_code, 200, completion.text)
            completed = completion.json()["visita"]
            self.assertTrue(completed["realizada_em"])
            self.assertEqual(completed, {**expected, "realizada_em": completed["realizada_em"]})
            self.assertEqual(reopened.post("/api/acs/visitas/visita-luzia-1/realizar").json(), {"visita": completed})

        with TestClient(create_app(db_path=self.db, credentials=None)) as reopened:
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
