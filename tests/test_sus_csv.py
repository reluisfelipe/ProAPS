import csv
import unittest
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import create_app


HEADERS = [
    "ID_Registro", "Nome do cidadão", "Nome social (PEC v5.3)", "Data de nascimento", "Idade (PEC)",
    "Idade (Anos)", "Sexo", "CPF", "CNS", "Telefone celular", "Telefone residencial", "Telefone de contato",
    "Microárea", "Endereço", "Distância UBS (km)", "Bolsa Família / BPC", "SVI Microárea",
    "Dificuldade de locomoção", "Grupo-alvo (PEC)", "Status da vacina (PEC)", "Imunobiológico(s) e Dose(s) (PEC)",
    "Qtd. doses atrasadas (PEC)", "Problemas / CIAP-2 registrados (PEC)", "Última HbA1c (%)",
    "Última PA aferida (mmHg)", "Idade gestacional (sem)", "Dias pós-parto", "Meses desde último CCU",
    "Faltas em 12m (no-shows)", "Dias sem consulta APS", "Lead time último agendamento (d)",
    "Receita contínua vencida", "Dias sem retirada na farmácia", "Passagens UPA (90d)", "Internações hospitalares (12m)",
]
ROUTE = "/api/importacoes/territorial"
ACS_ROUTE = "/api/acs/rota"
CONTENT_TYPE = {"Content-Type": "text/csv"}
ENSAIO = Path(__file__).resolve().parents[1] / "data" / "extracao_sus_100_ubs_jardim_do_pequi_ensaio.csv"


def record(identifier, name, **fields):
    return {"ID_Registro": identifier, "Nome do cidadão": name, "CNS": "DEMO-" + identifier, **fields}


def export_csv(records, *, delimiter=";", headers=HEADERS):
    buffer = StringIO(newline="")
    writer = csv.writer(buffer, delimiter=delimiter)
    writer.writerow(["PROAPS — EXTRAÇÃO BRUTA SIMULADA DOS SISTEMAS DO SUS (100% SINTÉTICO / EDITAL ITEM 14)"])
    writer.writerow(["UNIDADE", "UBS Jardim do Pequi (Goiânia-GO)"])
    writer.writerow(["FONTES BRUTAS", "e-SUS PEC, e-SUS AF/HÓRUS e RNDS"])
    writer.writerow([])
    writer.writerow(headers)
    writer.writerows([[entry.get(header, "") for header in headers] for entry in records])
    return buffer.getvalue().encode("utf-8-sig")


class SusImportTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.db_path = Path(directory) / "test.db"
        self.client = self.enterContext(TestClient(create_app(db_path=self.db_path, credentials=None)))
        self.assertEqual(self.client.post("/api/login", json={"usuario": "jardimdopequi", "senha": "pequi123"}).status_code, 200)

    def upload(self, records, **options):
        return self.client.post(ROUTE, content=export_csv(records, **options), headers=CONTENT_TYPE)

    def patients(self):
        return self.client.get("/api/pacientes").json()["pacientes"]

    def test_ensaio_sus_fixture_contains_the_three_demo_cases(self):
        response = self.client.post(ROUTE, content=ENSAIO.read_bytes(), headers=CONTENT_TYPE)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["novos"], 101)
        patients = {patient["id"]: patient for patient in self.patients()}
        self.assertEqual(len(patients), 101)
        names = {patient["nome"] for patient in patients.values()}
        self.assertEqual(len(names), 101)
        self.assertTrue(all(len(name.split()) >= 2 for name in names))
        self.assertEqual(sum(case["estratificacao"]["elegivel_semana_atual"] for case in patients.values()), 14)
        joao, sebastiana, luzia = (patients[patient_id] for patient_id in ("P01", "P02", "P03"))
        self.assertEqual([case["primeiro_nome"] for case in (joao, sebastiana, luzia)], ["João", "Sebastiana", "Luzia"])
        self.assertTrue(joao["estratificacao"]["elegivel_semana_atual"])
        self.assertFalse(sebastiana["estratificacao"]["elegivel_semana_atual"])
        self.assertEqual(sebastiana["alerta_revisao_clinica"]["pressao"], "172/104")
        self.assertTrue(luzia["estratificacao"]["elegivel_semana_atual"])
        self.assertEqual(luzia["estratificacao"]["prioridade_final"], 87)
        self.assertIsNone(luzia["prioridade_equipe"])
        self.assertEqual(luzia["microarea"], "04")
        self.assertIsNone(luzia["clinico"]["pa_ultima"])
        self.assertIsNone(luzia["vinculo"]["ultimo_lead_time_dias"])
        self.assertIsNone(luzia["vulnerabilidade"]["dificuldade_locomocao"])
        luis = patients["DEMO-P00"]
        self.assertEqual((luis["nome"], luis["idade"]), ("Luis Felipe dos Reis", 29))
        self.assertEqual(luis["clinico"]["vacinas_atrasadas"], ["dT (Dupla adulto)", "Hepatite B"])
        self.assertEqual(luis["clinico"]["problemas_ciap2"], [])
        self.assertEqual(luis["vinculo"]["no_shows_12m"], 1)

    def test_acs_route_exposes_only_the_street_of_referred_patients(self):
        with TestClient(self.client.app) as anonymous:
            self.assertEqual(anonymous.get(ACS_ROUTE).status_code, 401)
        self.assertEqual(self.client.get(ACS_ROUTE).json(), {"visitas": [], "logradouros": {}})
        response = self.client.post(ROUTE, content=ENSAIO.read_bytes(), headers=CONTENT_TYPE)
        self.assertEqual(response.status_code, 200, response.text)
        patients = self.patients()
        self.assertEqual(len(patients), 101)
        self.assertEqual(self.client.get(ACS_ROUTE).json()["logradouros"], {})

        for patient in patients:
            response = self.client.post(f"/api/pacientes/{patient['id']}/governanca", json={
                "acao": "enviar_acs", "justificativa": "Encaminhamento simulado",
                "profissional_nome": "Profissional fictício",
            })
            self.assertEqual(response.status_code, 200, response.text)
        response = self.client.get(ACS_ROUTE)
        self.assertEqual(response.status_code, 200, response.text)
        streets = response.json()["logradouros"]
        self.assertEqual(set(streets), {patient["id"] for patient in patients} - {"DEMO-P00"})
        self.assertEqual(streets["P01"], "Avenida Comercial do Pequi")
        self.assertEqual(streets["P03"], "Rua das Lobeiras")
        self.assertIn("Rua C-14", streets.values())
        streets_by_microarea = {
            (patient["microarea"], streets[patient["id"]])
            for patient in patients
            if patient["id"] in streets
        }
        self.assertEqual(len(streets_by_microarea), 20)
        self.assertNotIn("Qd.", response.text)
        self.assertNotIn("Lt.", response.text)
        self.assertNotIn("Comercial do Pequi", self.client.get("/api/pacientes").text)

    def test_adscribed_address_requires_the_synthetic_marker(self):
        label = "Endereço adscrito simulado"
        data = record("P20", "Caso Fictício", **{label: "Rua do Ensaio, 12"})
        response = self.upload([data], headers=[*HEADERS, label])
        self.assertEqual(response.status_code, 422)
        self.assertIn("[SINTÉTICO]", response.json()["detail"])
        self.assertEqual(self.patients(), [])

    def test_luzia_rehearsal_uses_normal_approval_and_reaches_acs_without_booking(self):
        imported = self.client.post(ROUTE, content=ENSAIO.read_bytes(), headers=CONTENT_TYPE)
        self.assertEqual(imported.status_code, 200, imported.text)
        before = self.patients()
        eligible = {p["id"] for p in before if p["estratificacao"]["elegivel_semana_atual"]}
        self.assertEqual(len(eligible), 14)
        self.assertIn("P03", eligible)
        self.assertEqual(self.client.post("/api/mensageiro/P03/ensaiar-sem-vaga", json={}).status_code, 404)
        approved = self.client.post("/api/pacientes/P03/aprovar", json={
            "acao": "aprovar_ligacao", "profissional_nome": "Equipe de teste", "profissional_registro": "DEMO-01",
        })
        self.assertEqual(approved.status_code, 200, approved.text)
        call_id = approved.json()["chamada_id"]
        started = self.client.post(f"/api/chamadas/{call_id}/simular", json={"acao": "nao_atendeu"})
        self.assertEqual(started.status_code, 200, started.text)
        self.assertEqual(self.client.get("/api/mensageiro/P03").json()["conversa"]["etapa"], "consentimento")
        self.assertEqual({p["id"] for p in self.patients() if p["estratificacao"]["elegivel_semana_atual"]}, eligible - {"P03"})
        ended = self.client.post(f"/api/chamadas/{call_id}/simular", json={"acao": "sem_resposta"})
        self.assertEqual(ended.status_code, 200, ended.text)
        self.assertEqual(ended.json()["chamada"]["status_fluxo"], "ENCAMINHADO_ACS")
        acs_route = self.client.get(ACS_ROUTE).json()
        self.assertEqual(acs_route["logradouros"]["P03"], "Rua das Lobeiras")
        visit = self.client.post("/api/acs/visitas", json={
            "encaminhamento_id": call_id, "paciente_id": "P03",
            "motivo": ended.json()["chamada"]["motivo_roteamento"], "dia": "2026-12-07", "hora": "10:30",
        })
        self.assertEqual(visit.status_code, 200, visit.text)
        self.assertEqual(sum(p["estratificacao"]["elegivel_semana_atual"] for p in self.patients()), 14)
        self.assertTrue(all(not slot["ocupada"] for slot in self.client.get("/api/vagas").json()["vagas"]))

    def test_raw_sus_normalizes_facts_and_preserves_the_capacity(self):
        names = ("Alpha", "Beta", "Gama", "Delta", "Epsilon", "Zeta", "Eta", "Teta", "Iota", "Kapa")
        records = [record(f"P{index + 20:02}", names[index % len(names)]) for index in range(100)]
        records[0].update({
            "Idade (Anos)": "49", "Sexo": "Feminino", "Microárea": "04", "Distância UBS (km)": "3,8",
            "Nome social (PEC v5.3)": "Campo descartado", "Data de nascimento": "01/01/1900",
            "Endereço": "Endereço fictício a descartar", "Telefone celular": "(62) 99999-0000 [SINTÉTICO]",
            "Problemas / CIAP-2 registrados (PEC)": "T90, K86, R05",
            "Última HbA1c (%)": "9,2", "Última PA aferida (mmHg)": "154 / 94",
            "Meses desde último CCU": "42", "Passagens UPA (90d)": "2",
            "Dias sem retirada na farmácia": "20", "Faltas em 12m (no-shows)": "2",
            "Dias sem consulta APS": "1100", "Lead time último agendamento (d)": "58",
            "Bolsa Família / BPC": "Não", "SVI Microárea": "medio", "Dificuldade de locomoção": "Não",
            "Idade gestacional (sem)": "28", "Dias pós-parto": "-",
        })
        with patch("backend.territorial_csv.infer_headers", side_effect=AssertionError("O formato conhecido não usa IA")):
            response = self.upload(records)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"pacientes": 100, "novos": 100, "atualizados": 0, "mapeamento": "regras"})
        data = self.patients()
        self.assertEqual(len(data), 100)
        self.assertEqual(sum(case["estratificacao"]["elegivel_semana_atual"] for case in data), 14)
        patient = data[0]
        self.assertEqual((patient["id"], patient["microarea"]), ("DEMO-P20", "04"))
        self.assertEqual(patient["clinico"]["pa_ultima"], "154/94")
        self.assertEqual(patient["clinico"]["ccu_meses_desde_ultimo"], 42)
        self.assertEqual(patient["clinico"]["problemas_ciap2"], ["T90", "K86", "R05"])
        self.assertEqual(patient["clinico"]["comorbidades_ciap2"], ["T90", "K86"])
        self.assertEqual(patient["clinico"]["idas_upa_90d"], 2)
        self.assertIsNone(patient["clinico"]["idas_upa_csap_90d"])
        self.assertIsNone(patient["clinico"]["pre_natal_atrasado"])
        self.assertEqual(patient["estratificacao"]["score_clinico"], 75)
        self.assertEqual(patient["estratificacao"]["score_vinculo"], 85)
        for private in ("Endereço fictício a descartar", "Campo descartado", "01/01/1900", "99999-0000"):
            self.assertNotIn(private, str(patient))

    def test_patient_outside_weekly_capacity_still_gets_clinical_review_flag(self):
        priority_cases = [
            record(f"P{i}", "Caso Fictício", **{
                "Idade (Anos)": "70", "Última HbA1c (%)": "9.5", "Última PA aferida (mmHg)": "160/100",
                "Internações hospitalares (12m)": "1", "Dias sem retirada na farmácia": "22",
                "Problemas / CIAP-2 registrados (PEC)": "T90, K86", "Faltas em 12m (no-shows)": "2",
                "Dias sem consulta APS": "400", "Lead time último agendamento (d)": "52",
                "Distância UBS (km)": "4", "Bolsa Família / BPC": "Sim",
            }) for i in range(20, 34)
        ]
        sebastiana = record("P02", "Sebastiana", **{
            "Idade (Anos)": "67", "Última PA aferida (mmHg)": "172/104",
            "Dias sem retirada na farmácia": "30", "Problemas / CIAP-2 registrados (PEC)": "K86",
            "Dias sem consulta APS": "185", "Faltas em 12m (no-shows)": "2",
        })
        imported = self.upload([sebastiana, *priority_cases])
        self.assertEqual(imported.status_code, 200, imported.text)
        patients = self.patients()
        self.assertEqual(len(patients), 15)
        self.assertEqual(sum(p["estratificacao"]["elegivel_semana_atual"] for p in patients), 14)
        last = patients[-1]
        self.assertEqual(last["id"], "P02")
        self.assertEqual(last["estratificacao"]["prioridade_final"], 70)
        self.assertFalse(last["estratificacao"]["elegivel_semana_atual"])
        self.assertEqual(last["alerta_revisao_clinica"], {"codigo": "PA_ELEVADA_REGISTRADA", "pressao": "172/104"})
        self.assertEqual(self.client.get("/api/pacientes/P02/chamada").json(), {"chamada": None})
        self.assertTrue(all(not slot["ocupada"] for slot in self.client.get("/api/vagas").json()["vagas"]))

    def test_reimport_accepts_reordered_comma_headers_and_preserves_existing_acs_visit(self):
        patient = record("P03", "Luzia", **{
            "Sexo": "Feminino", "Idade (Anos)": "49", "Microárea": "04", "Meses desde último CCU": "42",
        })
        response = self.upload([patient])
        self.assertEqual(response.status_code, 200, response.text)
        governance = self.client.post("/api/pacientes/P03/governanca", json={
            "acao": "enviar_acs", "justificativa": "Encaminhamento simulado", "profissional_nome": "Profissional fictício",
        })
        self.assertEqual(governance.status_code, 200, governance.text)
        referral = self.patients()[0]["encaminhamento_acs"]
        visit = {"encaminhamento_id": referral["id"], "paciente_id": "P03", "motivo": referral["motivo"],
                 "dia": "2026-12-07", "hora": "10:30"}
        scheduled = self.client.post("/api/acs/visitas", json=visit)
        self.assertEqual(scheduled.status_code, 200, scheduled.text)
        self.assertEqual(self.client.get(ACS_ROUTE).json(), {"visitas": [scheduled.json()["visita"]], "logradouros": {}})

        patient["Microárea"] = "05"
        patient["Meses desde último CCU"] = ""
        update = self.upload([patient], delimiter=",", headers=list(reversed(HEADERS)))
        self.assertEqual(update.status_code, 200, update.text)
        self.assertEqual(update.json()["novos"], 0)
        self.assertEqual(len(self.patients()), 1)
        updated = self.patients()[0]
        self.assertEqual((updated["microarea"], updated["status_fluxo"]), ("05", "ENCAMINHADO_ACS"))
        self.assertIsNone(updated["clinico"]["ccu_meses_desde_ultimo"])
        self.assertEqual(self.client.get("/api/acs/visitas").json()["visitas"], [scheduled.json()["visita"]])

    def test_only_overdue_doses_count_and_legacy_import_stays_independent(self):
        patient = record("P05", "Pedro", **{
            "Idade (Anos)": "4", "Status da vacina (PEC)": "Atrasada",
            "Imunobiológico(s) e Dose(s) (PEC)": "DTP (D2 - Atrasada); Influenza (D - No prazo)",
            "Qtd. doses atrasadas (PEC)": "1",
        })
        self.assertEqual(self.upload([patient]).status_code, 200)
        child = self.patients()[0]
        self.assertEqual(child["estratificacao"]["score_clinico"], 20)
        self.assertEqual(child["clinico"]["vacinas_atrasadas"], ["DTP"])
        example = self.client.get("/api/importacoes/pec/exemplo").content
        self.assertEqual(self.client.post("/api/importacoes/pec", content=example, headers=CONTENT_TYPE).status_code, 200)
        self.assertCountEqual(self.patients()[0]["clinico"]["vacinas_atrasadas"], ["DTP", "SCR", "VIP"])
        self.assertEqual(len(self.patients()[0]["vacinas_importadas"]), 3)

    def test_invalid_rows_and_duplicates_do_not_write_part_of_the_file(self):
        good = record("P20", "Alpha")
        bad_records = [
            dict(record("P21", "Beta"), CNS="DEMO-P22"),
            dict(record("P21", "Beta"), CPF="123"),
            record("P21", "Beta", **{"Telefone celular": "99999-0000"}),
            record("P21", "Beta", **{"Última PA aferida (mmHg)": "inválida"}),
            record("P21", "Beta", **{"Qtd. doses atrasadas (PEC)": "2"}),
            good,
        ]
        for bad in bad_records:
            with self.subTest(fields=list(bad)):
                response = self.upload([good, bad])
                self.assertEqual(response.status_code, 422, response.text)
                self.assertEqual(self.patients(), [])

    def test_hosted_login_accepts_the_declared_sus_profile(self):
        with patch.dict("os.environ", {"PROAPS_HOSTED": "true", "PROAPS_UBS_USER": "teste", "PROAPS_UBS_PASSWORD": "teste-ubs"}):
            app = create_app(db_path=self.db_path, credentials=("equipe", "teste-api"))
        with TestClient(app, base_url="https://testserver") as hosted:
            self.assertEqual(hosted.post("/api/login", json={"usuario": "teste", "senha": "teste-ubs"}).status_code, 200)
            response = hosted.post(ROUTE, content=export_csv([record("P20", "Alpha")]), headers=CONTENT_TYPE)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(hosted.get("/api/pacientes").json()["pacientes"][0]["id"], "DEMO-P20")
