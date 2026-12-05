from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from unittest.mock import AsyncMock, patch

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import httpx
from fastapi.testclient import TestClient

from backend import database, messenger
from backend.main import create_app
from backend.providers import AMD_URL, ProviderError, Providers
from test_live_flow import FakeProviders


ALARM_REGRESSION_CASES = (
    ("Estou com aperto no peito agora.", "sinais", "FALLBACK_WHATSAPP"),
    ("Não consigo respirar agora.", "encerrado", "URGENCIA_SAMU_UPA"),
    ("Desmaiei há pouco.", "encerrado", "URGENCIA_SAMU_UPA"),
    ("Estou com fraqueza de um lado do corpo.", "encerrado", "URGENCIA_SAMU_UPA"),
    ("Meu peito está doendo muito agora.", "encerrado", "URGENCIA_SAMU_UPA"),
    ("Parece que tem um peso esmagando o meu peito agora.", "encerrado", "URGENCIA_SAMU_UPA"),
    ("Minha mãe está com dor no peito, vim perguntar por ela.", "sinais", "FALLBACK_WHATSAPP"),
    ("Se eu tiver dor no peito, ligo para alguém?", "sinais", "FALLBACK_WHATSAPP"),
    ("Tive aperto no peito na semana passada; hoje estou bem.", "sinais", "FALLBACK_WHATSAPP"),
    ("Estou com dor de cabeça e não sei explicar quando começou.", "sinais", "FALLBACK_WHATSAPP"),
    ("Não, estou tranquilo.", "barreira", "FALLBACK_WHATSAPP"),
    ("Sem sinais de alarme.", "barreira", "FALLBACK_WHATSAPP"),
)


class MessengerTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("backend.database.local_now", return_value=datetime(2026, 12, 3, 9)))
        folder = self.enterContext(TemporaryDirectory())
        self.path = Path(folder) / "messenger.db"
        self.providers = FakeProviders()
        self.client = self.enterContext(TestClient(create_app(
            db_path=self.path, credentials=None, providers=self.providers,
        )))
        self.client.headers["X-ProAPS-Audio-Autorizado"] = "sim"
        self.login(self.client)
        sample = self.client.get("/api/importacoes/territorial/exemplo").content
        self.assertEqual(self.client.post("/api/importacoes/territorial", content=sample,
                                         headers={"Content-Type": "text/csv"}).status_code, 200)
        for patient in ("P02", "P03"):
            review = self.client.post(f"/api/pacientes/{patient}/governanca", json={
                "acao": "reclassificar", "profissional_nome": "Equipe de teste",
                "justificativa": "Ensaio do mensageiro.", "nova_prioridade": 110,
            })
            self.assertEqual(review.status_code, 200, review.text)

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

    def submit(self, patient, conversation, action, slot=None, text=None):
        return self.client.post(f"/api/mensageiro/{patient}/responder", json={
            "chamada_id": conversation["chamada_id"], "versao": conversation["versao"], "acao": action,
            "vaga_id": slot, "texto": text,
        })

    def answer(self, patient, conversation, action, slot=None, text=None):
        result = self.submit(patient, conversation, action, slot, text)
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()["conversa"]

    def reach_booking(self, patient, conversation):
        consent = self.answer(patient, conversation, "aceitar")
        clear = self.answer(patient, consent, "sem_sinal_alarme")
        invitation = self.answer(patient, clear, "horario_trabalho")
        return self.answer(patient, invitation, "pedir_horarios") if invitation["etapa"] == "convite_consulta" else invitation

    def test_care_cycle_offline_reaches_only_the_explicitly_confirmed_outcome(self):
        route = "/api/consultas/P01"
        self.assertEqual(self.client.post(route + "/manual").status_code, 409)
        booking = self.reach_booking("P01", self.start("P01"))
        self.answer("P01", booking, "confirmar_vaga", "V01")
        draft = self.client.post(route + "/manual").raise_for_status().json()["consulta"]
        self.assertTrue(all(v is None for v in draft["soap"].values()))
        self.assertEqual(self.client.post(route + "/manual").json()["consulta"]["id"], draft["id"])
        self.providers.speech = AsyncMock(side_effect=ProviderError("Indisponível"))
        self.providers.complete = AsyncMock(side_effect=AssertionError("Registro manual independe do modelo"))
        self.client.post(route + "/validar", json={
            "consulta_id": draft["id"], "soap": draft["soap"] | {"plano": "Conversar com a equipe no retorno."},
            "profissional_nome": "Equipe", "profissional_registro": "DEMO", "atendimento_realizado": True,
            "codigos_ciap2": [],
        }).raise_for_status()
        followup = "/api/longitudinal/P01"
        self.client.post(followup + "/disparar", json={"marco": "D+2"}).raise_for_status()
        self.client.post(followup + "/resposta", json={"marco": "D+2", "resposta": "sem_resposta"}).raise_for_status()
        metrics = self.client.get("/api/indicadores").json()
        for key in ("alcance", "agendamentos_vigentes", "atendimentos_documentados", "planos_validados"):
            self.assertEqual(metrics[key], 1, key)
        self.assertEqual(metrics["pessoas_com_resposta_longitudinal"], 0)
        self.assertEqual(metrics["pendencias_resolvidas"], 0)
        patient = next(p for p in self.client.get("/api/pacientes").json()["pacientes"] if p["id"] == "P01")
        self.assertTrue(patient["seguimento_sem_resposta"])
        self.client.post(followup + "/desfecho", json={
            "consulta_id": draft["id"], "pendencia": patient["pendencia_resumo"], "versao": 0,
            "situacao": "resolvida", "justificativa": "Equipe verificou o desfecho em encontro posterior.",
            "profissional_nome": "Equipe sintética",
        }).raise_for_status()
        self.assertEqual(self.client.get("/api/indicadores").json()["pendencias_resolvidas"], 1)
        self.providers.complete.assert_not_awaited()

    def test_two_people_cannot_confirm_the_same_free_slot(self):
        cases = {pid: self.reach_booking(pid, self.start(pid)) for pid in ("P01", "P02")}
        with ThreadPoolExecutor(max_workers=2) as workers:
            requests = [workers.submit(self.submit, pid, state, "confirmar_vaga", "V02") for pid, state in cases.items()]
            self.assertEqual(sorted(r.result().status_code for r in requests), [200, 409])
        occupied = [s for s in self.client.get("/api/vagas").json()["vagas"] if s["ocupada"]]
        self.assertEqual([s["id"] for s in occupied], ["V02"])

    def test_confirmation_questions_keep_consent_pending(self):
        state = self.start("P01")
        self.providers.complete = AsyncMock(side_effect=AssertionError("Sem autorização"))
        for text in ("Sim?", "Autorizo a conversa?", "Pode falar?"):
            with self.subTest(text=text):
                state = self.answer("P01", state, "mensagem", text=text)
                self.assertEqual(state["etapa"], "consentimento")
        self.providers.complete.assert_not_awaited()

    def test_invalid_model_output_during_booking_reopens_clarification(self):
        state = self.reach_booking("P01", self.start("P01"))
        self.providers.complete = AsyncMock(return_value={"acao": ["incompleta"]})
        updated = self.answer("P01", state, "mensagem", text="Aconteceu uma coisa bem estranha comigo agora.")
        self.assertEqual(updated["etapa"], "sinais")
        self.assertEqual(updated["vagas"], [])
        self.assertEqual(self.submit("P01", updated, "confirmar_vaga", "V02").status_code, 409)

    def test_expiration_between_offer_and_confirmation(self):
        booking = self.reach_booking("P01", self.start("P01"))
        for minute in (0, 1):
            with self.subTest(minute=minute), patch("backend.database.local_now", return_value=datetime(2026, 12, 4, 18, minute)):
                database.initialize(self.path)
                slots = self.client.get("/api/vagas").json()["vagas"]
                self.assertNotIn("V01", [slot["id"] for slot in slots])
                self.assertEqual(self.submit("P01", booking, "confirmar_vaga", "V01").status_code, 409)
                self.assertTrue(all(not slot["ocupada"] for slot in slots))

    def test_review_tracks_source_version_and_all_three_decisions(self):
        state = self.answer("P01", self.start("P01"), "aceitar")
        self.answer("P01", state, "mensagem", text="Agora não tô conseguindo respirar.")
        path = "/api/pacientes/P01/raciocinio"
        item, = self.client.get(path).json()
        self.assertEqual(item["relato"], "Agora não tô conseguindo respirar.")
        self.assertIn("URGENCIA_SAMU_UPA", item["regra"])
        with database.connect(self.path) as connection:
            operational = list(connection.execute("SELECT detalhes_json FROM audit_logs"))
        self.assertNotIn(item["relato"], str(operational))
        self.assertNotIn(item["relato"], self.client.get("/api/pacientes/P01/auditoria").text)
        decision = dict(item=item["id"], revisao_anterior=0, profissional_nome="Equipe de teste",
                        decisao="aceitar", justificativa="Relato conferido.")
        for action in ("aceitar", "editar", "rejeitar"):
            decision.update(decisao=action, interpretacao_editada="Revisão sintética" if action == "editar" else None)
            result = self.client.post(path, json=decision).raise_for_status().json()[0]["revisao"]
            self.assertEqual(self.client.post(path, json=decision).json()[0]["revisao"], result)
            self.assertEqual(self.client.post(path, json=dict(decision, justificativa="Outra decisão")).status_code, 409)
            decision["revisao_anterior"] = result["id"]
        self.assertEqual(self.client.get(path).json()[0]["revisao"]["decisao"], "rejeitar")

    def test_two_barriers_and_ordinal_answer_keep_the_order_after_reload(self):
        classified = []

        async def classify(prompt, payload):
            classified.append(payload["mensagem"])
            return {"acao": "esclarecer_barreiras", "barreiras": [
                {"acao": "horario_trabalho", "trecho": "plantão"},
                {"acao": "transporte", "trecho": "carona"},
            ]}

        self.providers.complete = classify
        patient = "P01"
        conversation = self.answer(patient, self.start(patient), "aceitar")
        conversation = self.answer(patient, conversation, "sem_sinal_alarme")
        pending = self.answer(patient, conversation, "mensagem", text="Foi o plantão e também a carona.")
        self.assertIn("horário de trabalho e dificuldade de transporte", pending["mensagens"][-1]["texto"])
        self.assertEqual(pending["vagas"], [])
        offered = self.answer(patient, self.get(patient), "mensagem", text="A segunda pesa mais.")
        self.assertEqual(offered["etapa"], "convite_consulta")
        self.assertFalse(offered["vagas"])
        self.assertIsNone(offered["vaga_id"])
        self.assertEqual(classified, ["Foi o plantão e também a carona."])
        with database.connect(self.path) as db:
            self.assertEqual(messenger.load_state(db, offered["chamada_id"])["barreira"], "transporte")

    def test_ambiguous_multi_barrier_is_not_reduced_to_one_by_the_model(self):
        async def classify(prompt, payload):
            return {"acao": "transporte", "trecho": "dependo de carona"}

        self.providers.complete = classify
        patient = "P01"
        state = self.answer(patient, self.start(patient), "aceitar")
        state = self.answer(patient, state, "sem_sinal_alarme")
        state = self.answer(patient, state, "mensagem", text=(
            "O plantão termina depois que a unidade fecha. Até nos dias de folga dependo de carona."
        ))
        self.assertIn("Qual dos dois", state["mensagens"][-1]["texto"])
        self.assertEqual(state["vagas"], [])
        state = self.answer(patient, self.get(patient), "mensagem", text="A segunda pesa mais.")
        self.assertEqual(state["etapa"], "convite_consulta")
        self.assertIsNone(state["vaga_id"])

    def test_correction_about_transport_keeps_the_actual_barrier(self):
        async def unavailable(*args):
            raise TimeoutError

        self.providers.complete = unavailable
        patient = "P01"
        state = self.answer(patient, self.start(patient), "aceitar")
        state = self.answer(patient, state, "sem_sinal_alarme")
        state = self.answer(patient, state, "mensagem", text="Não foi o ônibus, mas estava trabalhando.")
        self.assertEqual(state["etapa"], "convite_consulta")
        with database.connect(self.path) as db:
            state = json.loads(db.execute("SELECT dados FROM conversas_mensageiro WHERE chamada_id = ?",
                                          (state["chamada_id"],)).fetchone()[0])
        self.assertEqual(state["barreira"], "horario_trabalho")

    def test_yes_to_personal_symptom_asks_for_description_and_blocks_booking(self):
        patient = "P01"
        state = self.answer(patient, self.start(patient), "aceitar")
        state = self.answer(patient, state, "mensagem", text="E se eu tiver falta de ar?")
        state = self.answer(patient, state, "mensagem", text="Isso mesmo.")
        self.assertIn("quando começou", state["mensagens"][-1]["texto"])
        self.assertTrue(state["triagem_aguarda_detalhe"])
        state = self.answer(patient, state, "sem_sinal_alarme")
        self.assertEqual(state["etapa"], "sinais")
        self.assertEqual(state["vagas"], [])

    def test_other_person_cannot_erase_unresolved_chest_pain(self):
        patient = "P02"
        state = self.answer(patient, self.start(patient), "aceitar")
        for text in ("Tenho dor fraca no peito, mas minha mãe teve dor no peito ontem.",
                     "Minha mãe também teve dor no peito ontem.", "Queria marcar uma consulta."):
            state = self.answer(patient, state, "mensagem", text=text)
            self.assertTrue(state["triagem_aguarda_detalhe"])
            self.assertEqual(state["vagas"], [])
        state = self.answer(patient, self.get(patient), "mensagem", text="Foi aparecendo devagar.")
        self.assertIn("Além da dor", state["mensagens"][-1]["texto"])
        upa = self.answer(patient, state, "mensagem", text="Nenhum deles.")
        self.assertEqual(upa["destino_urgencia"], "UPA")

    def test_work_barrier_is_acknowledged_before_the_invitation_and_any_booking(self):
        async def classify(_, payload):
            if payload["etapa"] == "convite_consulta":
                self.assertEqual(payload["barreira_registrada"], "horario_trabalho")
                self.assertEqual(payload["pergunta_ubs"], payload["historico"][-1]["texto"])
                return {"acao": "pedir_horarios", "trecho": payload["mensagem"]}
            raise TimeoutError

        self.providers.complete = classify
        patient = "DEMO-P32"
        convo = self.answer(patient, self.start(patient), "aceitar")
        convo = self.answer(patient, convo, "mensagem", text="não, estou me sentindo bem")
        invitation = self.answer(patient, convo, "mensagem", text="Estou trabalhando muito, não tive tempo")
        self.assertEqual(invitation["etapa"], "convite_consulta")
        self.assertIn("rotina de trabalho", invitation["mensagens"][-2]["texto"])
        self.assertIn("Quer ver os horários", invitation["mensagens"][-1]["texto"])
        self.assertFalse(invitation["vagas"])
        self.assertEqual(invitation, self.get(patient))
        self.assertEqual(self.submit(patient, invitation, "confirmar_vaga", "V02").status_code, 409)
        uncertain = self.answer(patient, invitation, "mensagem", text="Talvez, vou pensar.")
        self.assertFalse(uncertain["vagas"])
        deferred = self.answer(patient, uncertain, "adiar_consulta")
        self.assertIn("continuar por aqui", deferred["mensagens"][-1]["texto"])
        accepted = self.answer(patient, deferred, "mensagem", text="Me mostra o que vocês têm livre, por favor.")
        self.assertEqual(accepted["etapa"], "agendamento")
        self.assertIsNone(accepted["vaga_id"])
        self.assertTrue(accepted["vagas"])
        slot = accepted["vagas"][0]["id"]
        done = self.answer(patient, accepted, "mensagem", text=f"Confirmo a vaga {slot}.")
        self.assertEqual(done["vaga_id"], slot)

    def test_urgency_interrupts_invitation_before_any_slots_are_offered(self):
        patient = "P01"
        consent = self.answer(patient, self.start(patient), "aceitar")
        clear = self.answer(patient, consent, "sem_sinal_alarme")
        invited = self.answer(patient, clear, "horario_trabalho")
        alarm = self.answer(patient, invited, "mensagem",
                            text="Pode mostrar, mas não consigo respirar agora.")
        self.assertEqual(alarm["destino_urgencia"], "SAMU")
        self.assertFalse(alarm["vagas"])
        self.assertIsNone(alarm["vaga_id"])

    def test_typed_booking_requires_clear_confirmation_of_one_slot(self):
        patient = "P01"
        convo = self.reach_booking(patient, self.start(patient))
        slot = convo["vagas"][0]["id"]
        for message in (
            f"Pode ser {slot} se meu filho conseguir me levar.",
            f"Pode marcar {slot}? Ainda preciso ver.",
            f"Confirmo {slot}. Só depois que meu filho avisar.",
            f"Pode ser {slot}?",
            "Pode marcar dia 4 às 18h se a minha filha puder?",
        ):
            convo = self.answer(patient, convo, "mensagem", text=message)
            self.assertEqual(convo["etapa"], "agendamento")
            self.assertIsNone(convo["vaga_id"])
        self.assertFalse(any(v["ocupada"] for v in self.client.get("/api/vagas").json()["vagas"]))
        done = self.answer(patient, convo, "mensagem", text=f"Sim, confirmo {slot}, por favor.")
        self.assertEqual(done["vaga_id"], slot)

    def test_quoted_example_does_not_hide_a_separate_personal_alarm(self):
        patient = "P01"
        convo = self.answer(patient, self.start(patient), "aceitar")
        quoted = "Li no grupo: ‘não consigo respirar’. Isso é um exemplo ou uma pergunta sobre mim?"
        reference = self.answer(patient, convo, "mensagem", text=quoted)
        self.assertEqual(reference["etapa"], "sinais")
        self.assertIn("hipótese", reference["mensagens"][-1]["texto"])
        self.assertIsNone(reference["destino_urgencia"])
        personal = self.answer(
            patient, reference, "mensagem",
            text='Li "dor no peito" no grupo. Eu realmente não consigo respirar agora.',
        )
        self.assertEqual(personal["destino_urgencia"], "SAMU")

    def test_timeout_revokes_offer_after_an_unresolved_report_and_requires_retriage(self):
        async def slow(*_):
            raise TimeoutError

        self.providers.complete = slow
        patient = "P01"
        offered = self.reach_booking(patient, self.start(patient))
        slot = offered["vagas"][0]["id"]
        pending = self.answer(
            patient, offered, "mensagem",
            text="Talvez eu consiga ir, só que parece que tem um tijolo no meio do meu peito agora.",
        )
        self.assertEqual(pending["etapa"], "sinais")
        self.assertTrue(pending["triagem_aguarda_detalhe"])
        self.assertEqual(pending["vagas"], [])
        self.assertEqual(self.submit(patient, offered, "confirmar_vaga", slot).status_code, 409)
        self.assertEqual(self.submit(patient, self.get(patient), "confirmar_vaga", slot).status_code, 409)
        attempted = self.answer(patient, pending, "mensagem", text=f"Confirmo {slot}.")
        self.assertEqual(attempted["etapa"], "sinais")
        self.assertIsNone(attempted["vaga_id"])
        self.assertFalse(any(v["ocupada"] for v in self.client.get("/api/vagas").json()["vagas"]))

    def test_unknown_clause_in_booking_text_keeps_slots_blocked_when_provider_fails(self):
        async def slow(*_):
            raise TimeoutError

        self.providers.complete = slow
        patient = "P01"
        offered = self.reach_booking(patient, self.start(patient))
        slot = offered["vagas"][0]["id"]
        pending = self.answer(patient, offered, "mensagem",
                              text="O horário serve. De repente o mundo pareceu virar de lado.")
        self.assertEqual(pending["etapa"], "sinais")
        self.assertEqual(pending["vagas"], [])
        shortcut = self.answer(patient, pending, "sem_sinal_alarme")
        self.assertEqual(shortcut["etapa"], "sinais")
        self.assertEqual(self.submit(patient, shortcut, "confirmar_vaga", slot).status_code, 409)
        cleared = self.answer(patient, shortcut, "mensagem", text="Neste momento estou sem nenhum sintoma.")
        self.assertEqual(cleared["etapa"], "barreira")
        self.assertIsNone(cleared["vaga_id"])

    def test_explicit_current_denial_after_a_past_symptom_reaches_barrier_without_model(self):
        async def slow(*_):
            raise TimeoutError

        self.providers.complete = slow
        patient = "P01"
        initial = self.answer(patient, self.start(patient), "aceitar")
        past = self.answer(patient, initial, "mensagem",
                           text="Ontem parecia ter um peso no peito, hoje não voltou.")
        self.assertIn("sintoma anterior", past["mensagens"][-1]["texto"])
        denial = self.answer(patient, past, "mensagem", text="Não voltou. Neste momento estou sem nenhum sintoma.")
        self.assertEqual(denial["etapa"], "barreira")
        self.assertEqual(denial["vagas"], [])
        self.assertIsNone(denial["vaga_id"])

    def test_legacy_rehearsal_with_a_reply_routes_to_acs_without_offering_slots(self):
        patient = "P03"
        initial = self.start(patient)
        with database.connect(self.path) as connection:
            connection.execute(
                "INSERT INTO conversas_mensageiro (chamada_id, dados) VALUES (?, ?)",
                (initial["chamada_id"], json.dumps({"ensaio_sem_vaga": True})),
            )
        closed = self.reach_booking(patient, initial)
        self.assertEqual((closed["etapa"], closed["status_fluxo"], closed["vagas"]), ("encerrado", "ENCAMINHADO_ACS", []))
        self.assertTrue(all(not slot["ocupada"] for slot in self.client.get("/api/vagas").json()["vagas"]))

    def test_booking_uses_shared_agenda_and_unlocks_soap_only_after_confirmation(self):
        patient = "P01"
        initial = self.start(patient)
        self.assertEqual(initial["etapa"], "consentimento")
        self.assertEqual(initial["vagas"], [])
        opening = initial["mensagem_inicial"]["texto"]
        consent_position = opening.index("Você confirma")
        for disclosure in ("robô", "Secretaria Municipal de Saúde", "Nunca vou pedir dados bancários", "Pix",
                           "informação financeira", "dados pessoais sensíveis"):
            self.assertIn(disclosure, opening[:consent_position])
        self.assertNotIn("diabetes", opening.lower())
        self.assertEqual(self.submit(patient, initial, "confirmar_vaga", "V01").status_code, 409)
        self.assertEqual(self.submit(patient, initial, "horario_trabalho").status_code, 409)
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
        blocked = self.client.post("/api/vagas/V01/alterar", json={"acao": "cancelar", "chamada_id": reserved["chamada_id"]})
        self.assertEqual(blocked.status_code, 409)

        with TestClient(create_app(db_path=self.path, credentials=None)) as reopened:
            self.login(reopened)
            self.assertEqual(reopened.get("/api/mensageiro/P01").json()["conversa"], reserved)

    def test_team_moves_then_cancels_booking_in_agenda_record_and_messenger(self):
        patient = "P01"
        offered = self.reach_booking(patient, self.start(patient))
        reserved = self.answer(patient, offered, "confirmar_vaga", "V01")
        call_id = reserved["chamada_id"]
        route = "/api/vagas/V01/alterar"
        payload = {"chamada_id": call_id, "acao": "remarcar", "nova_vaga_id": "V04"}
        inconsistent = self.client.post(route, json={**payload, "nova_vaga_id": "V02"})
        self.assertEqual(inconsistent.status_code, 409)
        self.assertEqual(self.get(patient)["vaga_id"], "V01")
        with self.client.websocket_connect("/ws/demo", headers={"Origin": "http://testserver"}) as socket:
            self.client.post(route, json=payload).raise_for_status()
            self.assertEqual(socket.receive_json()["event"], "agenda_atualizada")
        self.assertEqual(self.client.post(route, json=payload).status_code, 409)

        moved = self.get(patient)
        self.assertEqual(moved["vaga_id"], "V04")
        self.assertGreater(moved["versao"], reserved["versao"])
        self.assertEqual(moved["mensagens"], reserved["mensagens"])
        self.assertIn("remarcada", moved["motivo"])
        call = self.client.get(f"/api/pacientes/{patient}/chamada").json()["chamada"]
        self.assertEqual(call["vaga_id"], "V04")
        self.assertTrue(call["jitsi_room"])
        slots = {slot["id"]: slot for slot in self.client.get("/api/vagas").json()["vagas"]}
        self.assertFalse(slots["V01"]["ocupada"])
        self.assertEqual(slots["V04"]["chamada_editavel_id"], call_id)

        cancel = {"chamada_id": call_id, "acao": "cancelar"}
        self.client.post("/api/vagas/V04/alterar", json=cancel).raise_for_status()
        self.assertEqual(self.client.post("/api/vagas/V04/alterar", json=cancel).status_code, 409)
        self.assertEqual(self.submit(patient, offered, "confirmar_vaga", "V01").status_code, 409)
        with TestClient(create_app(db_path=self.path, credentials=None)) as reopened:
            self.login(reopened)
            self.assertFalse(any(slot["ocupada"] for slot in reopened.get("/api/vagas").json()["vagas"]))
            call = reopened.get(f"/api/pacientes/{patient}/chamada").json()["chamada"]
            self.assertEqual(call["status_fluxo"], "CONSULTA_CANCELADA")
            self.assertIsNone(call["vaga_id"])
            self.assertIsNone(call.get("jitsi_room"))
            self.assertTrue(call["pode_retomar_ligacao"])
            chat = reopened.get(f"/api/mensageiro/{patient}").json()["conversa"]
            self.assertEqual(chat["status_fluxo"], call["status_fluxo"])
            self.assertIsNone(chat["vaga_id"])
            self.assertIn("cancelada", chat["motivo"])
            audit = reopened.get(f"/api/pacientes/{patient}/auditoria").json()["audit_logs"]
            self.assertEqual([log["acao"] for log in audit][-2:], ["CONSULTA_REMARCADA", "CONSULTA_CANCELADA"])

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

    def test_retrying_pending_audio_uses_the_new_opening_without_restarting_the_messenger(self):
        initial = self.start("P01")
        call_id = initial["chamada_id"]
        with database.connect(self.path) as connection:
            connection.execute(
                "UPDATE whatsapp_demo SET mensagem = ?, audio_id = NULL WHERE chamada_id = ?",
                ("Olá, aqui é da UBS Jardim do Pequi.", call_id),
            )

        retried = self.client.post(f"/api/chamadas/{call_id}/simular", json={"acao": "nao_atendeu"})
        self.assertEqual(retried.status_code, 200, retried.text)
        current = self.get("P01")
        self.assertEqual(current["versao"], initial["versao"])
        self.assertEqual(current["mensagens"], initial["mensagens"])
        self.assertIn("Nunca vou pedir dados bancários, Pix", current["mensagem_inicial"]["texto"])
        self.assertTrue(current["mensagem_inicial"]["audio_url"])

    def test_plain_appointment_request_offers_slots_and_keeps_them_while_patient_explains(self):
        async def unavailable(*_):
            raise ProviderError("AMD indisponível no teste")

        self.providers.complete = unavailable
        fixture = Path(__file__).resolve().parents[1] / "data" / "extracao_sus_100_ubs_jardim_do_pequi_ensaio.csv"
        self.client.post("/api/importacoes/territorial", content=fixture.read_bytes(),
                         headers={"Content-Type": "text/csv"}).raise_for_status()
        patient = "DEMO-P100"
        self.client.post(f"/api/pacientes/{patient}/governanca", json={
            "acao": "reclassificar", "profissional_nome": "Equipe de teste",
            "justificativa": "Ensaio de nova consulta.", "nova_prioridade": 110,
        }).raise_for_status()
        initial = self.start(patient)
        consent = self.answer(patient, initial, "aceitar")
        self.assertEqual(self.submit(patient, consent, "pedir_horarios").status_code, 409)
        clear = self.answer(patient, consent, "mensagem", text="Não, estou me sentindo bem")
        clear = self.answer(patient, clear, "mensagem", text="Não entendi muito bem.")
        clear = self.answer(patient, clear, "mensagem", text="Não sei como explicar.")
        self.assertEqual(clear["etapa"], "barreira")
        offered = self.answer(patient, clear, "mensagem", text="Não entendi muito bem, queria uma nova consulta")
        self.assertEqual(offered["etapa"], "agendamento")
        self.assertTrue(offered["vagas"])
        self.assertIsNone(offered["vaga_id"])
        explained = self.answer(patient, offered, "mensagem", text="Sobre os meus medicamentos")
        explained = self.answer(patient, explained, "mensagem", text="Não posso marcar na terça.")
        self.assertEqual(explained["etapa"], "agendamento")
        self.assertEqual(explained["vagas"], offered["vagas"])
        self.assertIsNone(explained["vaga_id"])
        slot = explained["vagas"][0]["id"]
        confirmed = self.answer(patient, explained, "confirmar_vaga", slot)
        self.assertEqual(confirmed["vaga_id"], slot)
        with TestClient(create_app(db_path=self.path, credentials=None)) as reopened:
            self.login(reopened)
            booked = [v for v in reopened.get("/api/vagas").json()["vagas"] if v["ocupada"]]
            self.assertEqual([(v["id"], v["paciente_id"]) for v in booked], [(slot, patient)])
            self.assertEqual(reopened.get(f"/api/pacientes/{patient}/chamada").json()["chamada"]["vaga_id"], slot)

    def test_consultation_intent_from_model_and_quick_reply_use_the_same_agenda(self):
        async def complete(_, payload):
            self.assertIn("pedir_horarios", payload["acoes_permitidas"])
            return {"acao": "pedir_horarios", "trecho": payload["mensagem"]}

        self.providers.complete = complete
        consent = self.answer("P01", self.start("P01"), "aceitar")
        clear = self.answer("P01", consent, "sem_sinal_alarme")
        declined = self.answer("P01", clear, "mensagem", text="Não quero marcar uma nova consulta.")
        self.assertEqual(declined["etapa"], "barreira")
        self.assertEqual(declined["vagas"], [])
        offered = self.answer("P01", declined, "mensagem", text="Queria voltar à UBS para falar do acompanhamento.")
        self.assertEqual(offered["etapa"], "agendamento")
        self.assertTrue(any(item.get("origem") == "ia" for item in offered["mensagens"]))
        self.assertIsNone(offered["vaga_id"])

        consent = self.answer("P03", self.start("P03"), "aceitar")
        clear = self.answer("P03", consent, "sem_sinal_alarme")
        offered = self.answer("P03", clear, "pedir_horarios")
        self.assertEqual(offered["etapa"], "agendamento")
        self.assertTrue(offered["vagas"])
        self.assertTrue(all(slot["modalidade"] == "presencial" for slot in offered["vagas"]))
        self.assertIsNone(offered["vaga_id"])

    def test_urgency_interrupts_booking_and_blocks_synthesis(self):
        patient = "P02"
        offered = self.reach_booking(patient, self.start(patient))
        urgent = self.answer(patient, offered, "sinal_alarme")
        self.assertEqual(urgent["status_fluxo"], "URGENCIA_SAMU_UPA")
        self.assertEqual(urgent["mensagens"][-1]["texto"], "Preciso do SAMU.")
        call = self.client.get(f"/api/pacientes/{patient}/chamada").json()["chamada"]
        self.assertTrue(call["teleconsulta_bloqueada"])
        self.assertIsNone(call["vaga_id"])
        self.assertEqual(self.submit(patient, offered, "confirmar_vaga", offered["vagas"][0]["id"]).status_code, 409)
        synthesis = self.client.post(f"/api/consultas/{patient}/sintetizar", files={
            "audio": ("consulta.webm", b"\x1a\x45\xdf\xa3audio-sintetico", "audio/webm"),
        })
        self.assertEqual(synthesis.status_code, 409)

    def test_repeated_incomplete_replies_keep_asking_for_consent(self):
        patient = "P03"
        initial = self.start(patient)
        self.assertEqual(self.submit("P01", initial, "aceitar").status_code, 404)
        clarification = self.answer(patient, initial, "incompleta")
        self.assertIn("esclarecer", clarification["mensagens"][-1]["texto"])
        self.assertEqual(self.answer(patient, initial, "incompleta"), clarification)
        self.assertEqual(self.submit(patient, initial, "aceitar").status_code, 409)
        still_clarifying = self.answer(patient, clarification, "incompleta")
        self.assertEqual(still_clarifying["status_fluxo"], "FALLBACK_WHATSAPP")
        self.assertNotEqual(still_clarifying["mensagens"][-1]["texto"], clarification["mensagens"][-1]["texto"])
        self.assertIsNone(still_clarifying["motivo"])
        self.assertIsNone(still_clarifying["vaga_id"])
        answered = self.answer(patient, still_clarifying, "mensagem", text="Sim, sou eu e autorizo conversar.")
        self.assertEqual(answered["etapa"], "sinais")

    def test_typed_urgency_preserves_the_report_and_adds_acs_followup(self):
        patient = "P02"
        consent = self.answer(patient, self.start(patient), "aceitar")
        text = "Comecei a sentir dor torácica e falta de ar agora."
        urgent = self.answer(patient, consent, "mensagem", text=text)
        self.assertEqual(urgent["mensagens"][-1], {"autor": "paciente", "texto": text})
        self.assertIn("Ligue para o SAMU 192 imediatamente", urgent["motivo"])
        self.assertIn("ACS foi encaminhado à residência", urgent["motivo"])
        self.assertEqual(self.answer(patient, consent, "mensagem", text=text), urgent)
        self.assertEqual(urgent["status_fluxo"], "URGENCIA_SAMU_UPA")
        self.assertIsNone(urgent["vaga_id"])
        cases = self.client.get("/api/pacientes").json()["pacientes"]
        case = next(case for case in cases if case["id"] == patient)
        self.assertEqual(case["encaminhamento_acs"]["id"], urgent["chamada_id"])
        self.assertIn("Acompanhamento domiciliar", case["encaminhamento_acs"]["motivo"])
        logs = self.client.get(f"/api/pacientes/{patient}/auditoria").json()["audit_logs"]
        self.assertEqual(sum(log["acao"] == "ENCAMINHAMENTO_ACS" for log in logs), 1)

    def test_typed_unknown_and_negated_symptoms_require_clarification(self):
        patient = "P03"
        consent = self.answer(patient, self.start(patient), "aceitar")
        text = "Não tenho dor no peito nem falta de ar."
        clarified = self.answer(patient, consent, "mensagem", text=text)
        self.assertEqual(clarified["status_fluxo"], "FALLBACK_WHATSAPP")
        self.assertIn("esclarecer", clarified["mensagens"][-1]["texto"])
        still_clarifying = self.answer(patient, clarified, "mensagem", text="Ainda não sei.")
        self.assertEqual(still_clarifying["etapa"], "sinais")
        self.assertNotEqual(still_clarifying["mensagens"][-1]["texto"], clarified["mensagens"][-1]["texto"])
        self.assertEqual(self.answer(patient, still_clarifying, "mensagem", text="Sem sinais de alarme.")["etapa"], "barreira")

    def test_triage_matches_the_review_cases_without_external_service(self):
        async def unavailable(*args):
            raise TimeoutError

        self.providers.complete = unavailable
        sample = self.client.get("/api/importacoes/territorial/exemplo").raise_for_status().content
        for text, stage, status in ALARM_REGRESSION_CASES:
            with self.subTest(text=text):
                self.client.post("/api/demo/reset", json={"confirmar": True}).raise_for_status()
                self.client.post("/api/importacoes/territorial", content=sample,
                                 headers={"Content-Type": "text/csv"}).raise_for_status()
                patient = "P01"
                consent = self.answer(patient, self.start(patient), "aceitar")
                result = self.answer(patient, consent, "mensagem", text=text)
                self.assertEqual((result["etapa"], result["status_fluxo"]), (stage, status))
                self.assertEqual(result["vagas"], [])
                self.assertIsNone(result["vaga_id"])

    def test_unclear_alarm_revokes_previous_slot_offer_until_reviewed(self):
        patient = "P01"
        offered = self.reach_booking(patient, self.start(patient))
        slot = offered["vagas"][0]["id"]
        report = f"Confirmo {slot}, mas tive dor no peito ontem e ainda não sei explicar."
        triage = self.answer(patient, offered, "mensagem", text=report)
        self.assertEqual(triage["etapa"], "sinais")
        self.assertIn("sintoma anterior", triage["mensagens"][-1]["texto"])
        self.assertEqual(triage["vagas"], [])
        self.assertEqual(self.get(patient), triage)
        self.assertEqual(self.submit(patient, offered, "confirmar_vaga", slot).status_code, 409)
        self.assertEqual(self.submit(patient, triage, "confirmar_vaga", slot).status_code, 409)
        still_unclear = self.answer(patient, triage, "mensagem", text="Não sei dizer.")
        self.assertEqual(still_unclear["vagas"], [])
        self.assertEqual(still_unclear["etapa"], "sinais")
        urgent = self.answer(patient, still_unclear, "mensagem", text="Agora meu peito está doendo muito de novo.")
        self.assertEqual(urgent["status_fluxo"], "URGENCIA_SAMU_UPA")
        self.assertIsNone(urgent["vaga_id"])
        self.assertFalse(any(item["ocupada"] for item in self.client.get("/api/vagas").json()["vagas"]))

    def test_alarm_about_patient_takes_priority_over_other_context(self):
        patient = "P02"
        consent = self.answer(patient, self.start(patient), "aceitar")
        result = self.answer(patient, consent, "mensagem", text=(
            "Minha mãe teve dor no peito ontem e meu peito também está doendo muito agora, o que faço?"
        ))
        self.assertEqual(result["status_fluxo"], "URGENCIA_SAMU_UPA")
        self.assertIsNone(result["vaga_id"])

    def test_ai_flag_without_a_clear_subject_reopens_triage_without_escalating(self):
        patient = "P01"
        offered = self.reach_booking(patient, self.start(patient))

        async def classify(*args):
            return {"acao": "sinal_alarme", "trecho": "braço ficou amortecido"}

        self.providers.complete = classify
        result = self.answer(patient, offered, "mensagem", text="Um braço ficou amortecido, não sei desde quando.")
        self.assertEqual(result["status_fluxo"], "FALLBACK_WHATSAPP")
        self.assertEqual(result["etapa"], "sinais")
        self.assertIn("neste momento", result["mensagens"][-1]["texto"])
        self.assertEqual(result["vagas"], [])

    def test_samu_request_for_another_person_does_not_route_the_patient(self):
        patient = "P01"
        consent = self.answer(patient, self.start(patient), "aceitar")
        result = self.answer(patient, consent, "mensagem", text="Preciso do SAMU para a minha mãe.")
        self.assertEqual(result["etapa"], "sinais")
        self.assertIn("outra pessoa", result["mensagens"][-1]["texto"])
        self.assertIsNone(result["endereco_adscrito_sintetico"])
        self.assertIsNone(result["vaga_id"])
        urgent = self.answer(patient, result, "mensagem", text="Agora não tô conseguindo respirar.")
        self.assertEqual(urgent["status_fluxo"], "URGENCIA_SAMU_UPA")

    def test_chest_discomfort_without_emergency_still_goes_to_upa_and_alerts_acs(self):
        patient = "P01"
        offered = self.reach_booking(patient, self.start(patient))
        slot = offered["vagas"][0]["id"]
        pending = self.answer(patient, offered, "mensagem", text="Meu peito está doendo um pouco.")
        self.assertTrue(pending["triagem_aguarda_detalhe"])
        self.assertIn("começou de repente", pending["mensagens"][-1]["texto"])
        self.assertEqual(pending["vagas"], [])
        self.assertEqual(self.submit(patient, pending, "confirmar_vaga", slot).status_code, 409)
        pending = self.answer(patient, self.get(patient), "sem_sinal_alarme")
        self.assertEqual(pending["etapa"], "sinais")
        result = self.answer(patient, pending, "mensagem", text="Não, é leve.")
        self.assertEqual(result["destino_urgencia"], "UPA")
        self.assertEqual(result["status_fluxo"], "URGENCIA_SAMU_UPA")
        self.assertTrue(result["motivo"].startswith("Procure uma UPA 24h"))
        self.assertIsNone(result["endereco_adscrito_sintetico"])
        self.assertEqual(self.get(patient), result)
        call = self.client.get(f"/api/pacientes/{patient}/chamada").json()["chamada"]
        self.assertTrue(call["teleconsulta_bloqueada"])
        self.assertEqual(call["destino_urgencia"], "UPA")
        self.assertIsNone(call["vaga_id"])
        patients = self.client.get("/api/pacientes").json()["pacientes"]
        referral = next(entry["encaminhamento_acs"] for entry in patients if entry["id"] == patient)
        self.assertEqual((referral["prioridade"], referral["destino_urgencia"]), ("urgente", "UPA"))
        self.assertEqual(referral["id"], call["id"])

    def test_positive_answer_to_the_specific_chest_question_sends_to_samu(self):
        patient = "P02"
        consent = self.answer(patient, self.start(patient), "aceitar")
        pending = self.answer(patient, consent, "mensagem", text="Aperto no peito agora.")
        self.assertEqual(pending["etapa"], "sinais")
        result = self.answer(patient, pending, "mensagem", text="Sim.")
        self.assertEqual(result["destino_urgencia"], "SAMU")
        self.assertTrue(result["motivo"].startswith("Ligue para o SAMU 192 imediatamente"))
        patients = self.client.get("/api/pacientes").json()["pacientes"]
        referral = next(entry["encaminhamento_acs"] for entry in patients if entry["id"] == patient)
        self.assertEqual((referral["prioridade"], referral["destino_urgencia"]), ("urgente", "SAMU"))

    def test_weak_chest_pain_in_first_answer_only_asks_about_missing_signs(self):
        patient = "P01"
        consent = self.answer(patient, self.start(patient), "aceitar")
        pending = self.answer(patient, consent, "mensagem", text="forte não, só uma dor fraca no peito")
        self.assertTrue(pending["triagem_aguarda_detalhe"])
        self.assertIn("a dor no peito é fraca", pending["mensagens"][-1]["texto"])
        self.assertNotIn("É forte?", pending["mensagens"][-1]["texto"])
        self.assertEqual(pending["vagas"], [])
        upa = self.answer(patient, self.get(patient), "mensagem", text="não")
        self.assertEqual(upa["destino_urgencia"], "UPA")
        self.assertIsNone(upa["vaga_id"])

    def test_weak_chest_pain_answer_skips_repeating_the_intensity_question(self):
        patient = "P03"
        consent = self.answer(patient, self.start(patient), "aceitar")
        pending = self.answer(patient, consent, "mensagem", text="Sim, estou com dor no peito")
        self.assertEqual(pending["etapa"], "sinais")
        clarified = self.answer(patient, pending, "mensagem", text="Não, é fraca")
        self.assertEqual(clarified["etapa"], "sinais")
        self.assertIn("a dor no peito é fraca", clarified["mensagens"][-1]["texto"])
        self.assertEqual(clarified["vagas"], [])
        upa = self.answer(patient, clarified, "mensagem", text="Não")
        self.assertEqual(upa["destino_urgencia"], "UPA")
        self.assertIsNone(upa["vaga_id"])

    def test_weak_chest_pain_without_a_negative_leaves_onset_and_other_signs_open(self):
        patient = "P03"
        consent = self.answer(patient, self.start(patient), "aceitar")
        pending = self.answer(patient, consent, "mensagem", text="Estou com dor no peito.")
        details = self.answer(patient, pending, "mensagem", text="É fraquinha.")
        self.assertTrue(details["triagem_aguarda_detalhe"])
        self.assertIn("a dor no peito é fraca", details["mensagens"][-1]["texto"])
        uncertain = self.answer(patient, details, "mensagem", text="Não sei se começou de repente.")
        self.assertEqual(uncertain["etapa"], "sinais")
        urgent = self.answer(patient, uncertain, "mensagem", text="Não, é fraca, mas veio com falta de ar.")
        self.assertEqual(urgent["destino_urgencia"], "SAMU")

    def test_legacy_chat_with_missed_chest_pain_cannot_confirm_an_old_offer(self):
        patient = "P01"
        offered = self.reach_booking(patient, self.start(patient))
        with database.connect(self.path) as connection:
            (raw,) = connection.execute("SELECT dados FROM conversas_mensageiro WHERE chamada_id = ?",
                                        (offered["chamada_id"],)).fetchone()
            state = json.loads(raw)
            state["mensagens"].insert(2, {"autor": "paciente", "texto": "forte não, só uma dor fraca no peito"})
            connection.execute("UPDATE conversas_mensageiro SET dados = ? WHERE chamada_id = ?",
                               (json.dumps(state), offered["chamada_id"]))
        recovered = self.get(patient)
        self.assertEqual(recovered["etapa"], "sinais")
        self.assertEqual(recovered["vagas"], [])
        self.assertEqual(self.submit(patient, recovered, "confirmar_vaga", offered["vagas"][0]["id"]).status_code, 409)
        self.assertEqual(self.answer(patient, recovered, "mensagem", text="não")["destino_urgencia"], "UPA")

    def test_coordinated_denial_does_not_flag_a_second_symptom(self):
        patient = "P03"
        consent = self.answer(patient, self.start(patient), "aceitar")
        result = self.answer(patient, consent, "mensagem", text="Não tenho dor no peito e falta de ar.")
        self.assertEqual(result["etapa"], "sinais")
        self.assertIsNone(result["vaga_id"])

    def test_mild_headache_clarification_continues_with_no_model_configured(self):
        async def complete(prompt, payload):
            provider = Providers(None)
            provider.amd_key = None
            return await provider.complete(prompt, payload)

        self.providers.complete = complete
        fixture = Path(__file__).resolve().parents[1] / "data" / "extracao_sus_100_ubs_jardim_do_pequi_ensaio.csv"
        self.client.post("/api/importacoes/territorial", content=fixture.read_bytes(),
                         headers={"Content-Type": "text/csv"}).raise_for_status()
        patient = "DEMO-P32"
        consent = self.answer(patient, self.start(patient), "aceitar")
        clarified = self.answer(patient, consent, "mensagem", text="Estou sentindo uma dor de cabeça bem leve")
        self.assertEqual(clarified["etapa"], "sinais")
        self.assertIn("pode dizer «Não»", clarified["mensagens"][-1]["texto"])

        text = "Não, só a dor de cabeça mesmo"
        barrier = self.answer(patient, clarified, "mensagem", text=text)
        self.assertEqual(barrier["etapa"], "barreira")
        self.assertEqual(barrier["status_fluxo"], "FALLBACK_WHATSAPP")
        self.assertEqual(barrier["mensagens"][-2], {"autor": "paciente", "texto": text})
        self.assertEqual(barrier["vagas"], [])
        self.assertIsNone(barrier["vaga_id"])
        self.assertEqual(self.answer(patient, clarified, "mensagem", text=text), barrier)
        audit = self.client.get(f"/api/pacientes/{patient}/auditoria").json()["audit_logs"]
        failures = [log["detalhes"] for log in audit if log["acao"] == "IA_INDISPONIVEL"]
        self.assertEqual(len(failures), 2)
        self.assertTrue(all(failure["motivo"] == "sem_configuracao" for failure in failures))

    def test_headache_reference_without_prior_mild_report_does_not_clear_alarms(self):
        patient = "P01"
        consent = self.answer(patient, self.start(patient), "aceitar")
        clarified = self.answer(patient, consent, "mensagem", text="Estou com dor de cabeça que começou de repente.")
        still_unclear = self.answer(patient, clarified, "mensagem", text="Não, só a dor de cabeça mesmo")
        self.assertEqual(still_unclear["etapa"], "sinais")
        self.assertEqual(still_unclear["vagas"], [])
        self.assertIsNone(still_unclear["vaga_id"])

    def test_demo_p54_asks_about_the_reported_headache_even_when_ai_times_out(self):
        prompts = []

        async def classify(prompt, payload):
            prompts.append(payload)
            if payload["mensagem"] == "Acabei de falar que sim":
                raise TimeoutError
            return {"acao": "incompleta", "trecho": payload["mensagem"]}

        self.providers.complete = classify
        patient = "DEMO-P54"
        consent = self.answer(patient, self.start(patient), "aceitar")
        fear = self.answer(patient, consent, "mensagem", text="estou com muito medo")
        self.assertIn("está com medo", fear["mensagens"][-1]["texto"])
        headache = self.answer(patient, fear, "mensagem", text="Sim, estou com dor de cabeça")
        self.assertIn("começou de repente", headache["mensagens"][-1]["texto"])
        self.assertTrue(headache["triagem_aguarda_detalhe"])
        clarified = self.answer(patient, self.get(patient), "mensagem", text="Acabei de falar que sim")
        self.assertEqual(prompts[-1]["pergunta_ubs"], headache["mensagens"][-1]["texto"])
        self.assertEqual(prompts[-1]["fala_anterior_na_etapa"], "Sim, estou com dor de cabeça")
        self.assertIn("já falou da dor de cabeça", clarified["mensagens"][-1]["texto"])
        self.assertEqual(clarified["etapa"], "sinais")
        self.assertEqual(clarified["vagas"], [])
        self.assertIsNone(clarified["vaga_id"])
        logs = self.client.get(f"/api/pacientes/{patient}/auditoria").json()["audit_logs"]
        self.assertTrue(any(log["acao"] == "IA_INDISPONIVEL" and log["detalhes"]["motivo"] == "tempo_limite"
                            for log in logs))

        bypass = self.answer(patient, clarified, "sem_sinal_alarme")
        self.assertEqual(bypass["etapa"], "sinais")
        self.assertEqual(self.submit(patient, bypass, "confirmar_vaga", "V01").status_code, 409)
        others = self.answer(patient, bypass, "mensagem", text="Começou aos poucos")
        self.assertEqual(others["etapa"], "sinais")
        self.assertIn("Além da dor de cabeça", others["mensagens"][-1]["texto"])
        self.assertFalse(others["triagem_aguarda_detalhe"])
        cleared = self.answer(patient, others, "mensagem", text="Não, só a dor de cabeça mesmo")
        self.assertEqual(cleared["etapa"], "barreira")
        self.assertEqual(cleared["vagas"], [])

    def test_alarm_confirmation_is_distinct_from_a_reference_to_an_unspecified_headache(self):
        async def classify(prompt, payload):
            return {"acao": "sinal_alarme", "trecho": "Sim, estou com dor de cabeça"}

        self.providers.complete = classify
        patient = "P02"
        consent = self.answer(patient, self.start(patient), "aceitar")
        headache = self.answer(patient, consent, "mensagem", text="Sim, estou com dor de cabeça")
        reference = self.answer(patient, headache, "mensagem", text="Acabei de falar que sim")
        self.assertEqual(reference["etapa"], "sinais")
        urgent = self.answer(patient, reference, "mensagem", text="Sim, começou do nada e muito forte")
        self.assertEqual(urgent["status_fluxo"], "URGENCIA_SAMU_UPA")
        self.assertIsNone(urgent["vaga_id"])

    def test_ai_can_ground_a_referenced_barrier_in_the_previous_patient_turn(self):
        async def classify(prompt, payload):
            return {
                "acao": "horario_trabalho" if payload["mensagem"] == "Foi por isso mesmo" else "incompleta",
                "trecho": "Meu plantão sempre vira a noite",
            }

        self.providers.complete = classify
        patient = "P01"
        consent = self.answer(patient, self.start(patient), "aceitar")
        barrier = self.answer(patient, consent, "sem_sinal_alarme")
        clarification = self.answer(patient, barrier, "mensagem", text="Meu plantão sempre vira a noite")
        self.assertEqual(clarification["etapa"], "barreira")
        offered = self.answer(patient, clarification, "mensagem", text="Foi por isso mesmo")
        self.assertEqual(offered["etapa"], "convite_consulta")
        self.assertIn("rotina de trabalho", offered["mensagens"][-2]["texto"])
        self.assertIsNone(offered["vaga_id"])

    def test_urgent_text_works_before_consent_without_storing_the_report(self):
        patient = "P01"
        start = self.start(patient)
        self.assertEqual(self.submit(patient, start, "mensagem", text="   ").status_code, 422)
        urgent = self.answer(patient, start, "mensagem", text="Estou com falta de ar.")
        self.assertEqual(urgent["status_fluxo"], "URGENCIA_SAMU_UPA")
        self.assertEqual(urgent["mensagens"], [])
        self.assertIsNone(urgent["endereco_adscrito_sintetico"])
        call = self.client.get(f"/api/pacientes/{patient}/chamada").json()["chamada"]
        self.assertFalse(call["opt_in_lgpd"])

    def test_address_is_restricted_to_the_authorized_urgency_conversation(self):
        fixture = Path(__file__).resolve().parents[1] / "data" / "extracao_sus_100_ubs_jardim_do_pequi_ensaio.csv"
        upload = self.client.post("/api/importacoes/territorial", content=fixture.read_bytes(),
                                  headers={"Content-Type": "text/csv"})
        self.assertEqual(upload.status_code, 200, upload.text)
        initial = self.start("P01")
        self.assertIsNone(initial["endereco_adscrito_sintetico"])
        consent = self.answer("P01", initial, "aceitar")
        self.assertIsNone(consent["endereco_adscrito_sintetico"])
        urgent = self.answer("P01", consent, "sinal_alarme")
        address = urgent["endereco_adscrito_sintetico"]
        self.assertTrue(address)
        self.assertNotIn("[SINTÉTICO]", address)
        self.assertNotIn(address, self.client.get("/api/pacientes").text)
        self.assertNotIn(address, self.client.get("/api/pacientes/P01/chamada").text)
        self.assertNotIn(address, self.client.get("/api/pacientes/P01/auditoria").text)

    def test_typed_consent_and_explicit_slot_confirmation(self):
        patient = "P01"
        consent = self.answer(patient, self.start(patient), "mensagem", text="Sou eu e autorizo conversar.")
        self.assertEqual(consent["etapa"], "sinais")
        no_alarm = self.answer(patient, consent, "mensagem", text="Sem sinais de alarme.")
        invitation = self.answer(patient, no_alarm, "mensagem", text="Trabalho até as 17h.")
        self.assertEqual(invitation["etapa"], "convite_consulta")
        offered = self.answer(patient, invitation, "pedir_horarios")
        retry = self.answer(patient, offered, "mensagem", text="V01")
        self.assertIsNone(retry["vaga_id"])
        self.assertEqual(self.submit(patient, retry, "mensagem", text="Confirmo V99").status_code, 409)
        confirmed = self.answer(patient, retry, "mensagem", text="Confirmo V01")
        self.assertEqual(confirmed["vaga_id"], "V01")

    def retry_phone(self, patient):
        return self.client.post(f"/api/pacientes/{patient}/aprovar", json={
            "acao": "retomar_ligacao", "profissional_nome": "Equipe de teste", "profissional_registro": "DEMO-01",
        })

    def test_natural_messages_use_the_api_to_understand_and_reply_after_consent(self):
        patient = "P01"
        calls = []

        def handle_request(request):
            self.assertEqual(str(request.url), AMD_URL + "/chat/completions")
            self.assertEqual(request.headers["Authorization"], "Bearer chave-ficticia")
            body = json.loads(request.content)
            self.assertEqual(body["model"], "modelo-ficticio")
            payload = json.loads(body["messages"][-1]["content"])
            calls.append(payload)
            if payload["etapa"] == "sinais":
                answer = {"acao": "sem_sinal_alarme", "trecho": "Estou bem", "resposta": "Obrigado por me contar."}
            else:
                self.assertEqual(payload["etapa"], "barreira")
                self.assertIn("[EMAIL]", payload["mensagem"])
                self.assertNotIn("equipe@example.com", payload["mensagem"])
                self.assertIn({"autor": "paciente", "texto": "Estou bem."}, payload["historico"])
                answer = {
                    "acao": "horario_trabalho", "trecho": "O plantão só termina à noite",
                    "resposta": "Esta frase vem apenas do provedor.",
                }
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(answer)}}]})

        async def complete(prompt, payload):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handle_request)) as client:
                provider = Providers(client)
                provider.amd_key = "chave-ficticia"
                provider.amd_model = "modelo-ficticio"
                return await provider.complete(prompt, payload)

        self.providers.complete = complete
        initial = self.start(patient)
        greeting = self.answer(patient, initial, "mensagem", text="Olá, boa tarde!")
        self.assertEqual(greeting["etapa"], "consentimento")
        consent = self.answer(patient, greeting, "mensagem", text="Sim, pode falar comigo.")
        self.assertEqual(consent["etapa"], "sinais")
        self.assertEqual(calls, [])
        safe = self.answer(patient, consent, "mensagem", text="Estou bem.")
        self.assertEqual(safe["etapa"], "barreira")
        self.assertEqual(len(calls), 1)
        self.assertEqual(safe["mensagens"][-2], {
            "autor": "ubs", "texto": "Obrigado por me contar.", "origem": "ia",
        })
        offered = self.answer(patient, safe, "mensagem", text="O plantão só termina à noite. Meu e-mail é equipe@example.com.")
        self.assertEqual(len(calls), 2)
        self.assertEqual(offered["etapa"], "convite_consulta")
        self.assertEqual(offered["mensagens"][-2], {
            "autor": "ubs", "texto": "Entendi. A rotina de trabalho deixou pouco tempo para o acompanhamento.", "origem": "ia",
        })
        self.assertNotIn("Esta frase vem apenas do provedor.", [item["texto"] for item in offered["mensagens"]])
        offered = self.answer(patient, offered, "pedir_horarios")
        confirmed = self.answer(patient, offered, "mensagem", text="Pode marcar dia 4 às 18h.")
        self.assertEqual(confirmed["vaga_id"], "V01")
        self.assertEqual(len(calls), 2)
        logs = self.client.get(f"/api/pacientes/{patient}/auditoria").json()["audit_logs"]
        ai_logs = [log["detalhes"] for log in logs if log["acao"] == "MENSAGEM_CLASSIFICADA"]
        self.assertEqual([log["resposta_gerada"] for log in ai_logs], [True, True])

    def test_ignores_provider_prose_and_keeps_the_barrier_clarification(self):
        prompts = []

        async def complete(prompt, payload):
            prompts.append(payload["pergunta_ubs"])
            return {"acao": "incompleta", "trecho": payload["mensagem"], "resposta": "Você gosta de conversar?"}

        self.providers.complete = complete
        patient = "P01"
        consent = self.answer(patient, self.start(patient), "aceitar")
        barrier = self.answer(patient, consent, "sem_sinal_alarme")
        clarified = self.answer(patient, barrier, "mensagem", text="Ainda estou tentando explicar.")
        self.assertEqual(clarified["etapa"], "barreira")
        self.assertEqual(clarified["mensagens"][-1], {
            "autor": "ubs",
            "texto": "Você pode dizer o que dificultou o acompanhamento? Se prefere marcar uma consulta, é só pedir.",
        })
        self.assertFalse(any(message.get("origem") == "ia" for message in clarified["mensagens"]))
        still_clarifying = self.answer(patient, clarified, "mensagem", text="Não sei dizer.")
        self.assertEqual(still_clarifying["etapa"], "barreira")
        self.assertEqual(prompts[-1], clarified["mensagens"][-1]["texto"])

    def test_keeps_the_conversation_open_for_reported_work_and_lack_of_time(self):
        async def unavailable(*_):
            raise ProviderError("AMD indisponível no teste")

        self.providers.complete = unavailable
        consent = self.answer("P01", self.start("P01"), "aceitar")
        barrier = self.answer("P01", consent, "mensagem", text="Não, estou tranquilo")
        self.assertEqual(barrier["etapa"], "barreira")
        offered = self.answer("P01", barrier, "mensagem", text="Estava trabalhando")
        self.assertEqual(offered["etapa"], "convite_consulta")
        repeated = self.answer("P01", offered, "mensagem", text="Não tive tempo")
        self.assertEqual(repeated["etapa"], "convite_consulta")
        self.assertEqual(repeated["vagas"], offered["vagas"])
        self.assertIsNone(repeated["vaga_id"])
        self.assertFalse(any(message.get("origem") == "ia" for message in repeated["mensagens"]))

        consent = self.answer("P02", self.start("P02"), "aceitar")
        barrier = self.answer("P02", consent, "sem_sinal_alarme")
        offered = self.answer("P02", barrier, "mensagem", text="Não tive tempo")
        self.assertEqual(offered["etapa"], "convite_consulta")
        history = self.client.get("/api/pacientes/P02/auditoria").json()["audit_logs"]
        self.assertEqual(history[-1]["detalhes"]["acao_simulada"], "falta_tempo")
        with database.connect(self.path) as connection:
            (raw,) = connection.execute("SELECT dados FROM conversas_mensageiro WHERE chamada_id = ?",
                                        (offered["chamada_id"],)).fetchone()
        self.assertIsNone(json.loads(raw)["barreira"])
        offered = self.answer("P02", offered, "pedir_horarios")
        finished = self.answer("P02", offered, "confirmar_vaga", offered["vagas"][0]["id"])
        self.assertIsNotNone(finished["vaga_id"])
        call = self.client.get("/api/pacientes/P02/chamada").json()["chamada"]
        self.assertEqual(call["barreira_principal"], "falta_tempo")

    def test_calm_response_with_explicit_alarm_still_blocks_booking(self):
        patient = "P02"
        consent = self.answer(patient, self.start(patient), "aceitar")
        urgent = self.answer(patient, consent, "mensagem", text="Não, estou tranquila, mas sinto aperto forte no peito agora.")
        self.assertEqual(urgent["status_fluxo"], "URGENCIA_SAMU_UPA")
        self.assertIsNone(urgent["vaga_id"])

    def test_reported_alarm_overrides_denial_with_a_mild_headache(self):
        patient = "P02"
        consent = self.answer(patient, self.start(patient), "aceitar")
        clarified = self.answer(patient, consent, "mensagem", text="Estou com dor de cabeça leve")
        urgent = self.answer(patient, clarified, "mensagem",
                             text="Não, só a dor de cabeça mesmo, mas estou com falta de ar.")
        self.assertEqual(urgent["status_fluxo"], "URGENCIA_SAMU_UPA")
        self.assertIsNone(urgent["vaga_id"])

    def test_model_can_surface_a_fictional_alarm_but_cannot_skip_safety(self):
        async def classify(prompt, payload):
            if payload["etapa"] == "sinais":
                return {"acao": "sinal_alarme", "trecho": "perdi os movimentos do braço direito"}
            return {"acao": "confirmar_vaga", "trecho": payload["mensagem"], "resposta": "Tome 2 comprimidos."}

        self.providers.complete = classify
        patient = "P02"
        consent = self.answer(patient, self.start(patient), "aceitar")
        clarified = self.answer(patient, consent, "mensagem", text="Eu não perdi os movimentos do braço direito.")
        self.assertEqual(clarified["status_fluxo"], "FALLBACK_WHATSAPP")
        urgent = self.answer(patient, clarified, "mensagem", text="Eu perdi os movimentos do braço direito agora.")
        self.assertEqual(urgent["status_fluxo"], "URGENCIA_SAMU_UPA")
        self.assertIsNone(urgent["vaga_id"])

        offered = self.reach_booking("P01", self.start("P01"))
        undecided = self.answer("P01", offered, "mensagem", text="Ainda estou olhando.")
        self.assertIsNone(undecided["vaga_id"])
        self.assertEqual(undecided["etapa"], "agendamento")
        self.assertFalse(any(message.get("origem") == "ia" for message in undecided["mensagens"]))

    def test_team_can_resume_contact_after_no_reply_and_keep_the_history(self):
        patient = "P03"
        start = self.start(patient)
        consent = self.answer(patient, start, "aceitar")
        unsure = self.answer(patient, consent, "incompleta")
        ended = self.answer(patient, unsure, "sem_resposta")
        self.assertEqual(ended["status_fluxo"], "ENCAMINHADO_ACS")
        call = self.client.get(f"/api/pacientes/{patient}/chamada").json()["chamada"]
        self.assertTrue(call["pode_retomar_ligacao"])

        with self.client.websocket_connect("/ws/demo", headers={"Origin": "http://testserver"}) as socket:
            result = self.retry_phone(patient)
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()["status_fluxo"], "APROVADO_DISPARO")
            self.assertEqual(socket.receive_json()["event"], "incoming_call")

        self.assertEqual(self.get(patient)["mensagens"], ended["mensagens"])
        self.assertEqual(self.submit(patient, ended, "aceitar").status_code, 409)
        old_audio = "tts-abertura-anterior"
        with database.connect(self.path) as connection:
            connection.execute(
                "UPDATE whatsapp_demo SET mensagem = ?, audio_id = ? WHERE chamada_id = ?",
                ("Olá, aqui é da UBS Jardim do Pequi.", old_audio, ended["chamada_id"]),
            )
        self.client.post(f'/api/chamadas/{ended["chamada_id"]}/simular', json={"acao": "nao_atendeu"}).raise_for_status()
        reopened = self.get(patient)
        self.assertEqual(reopened["etapa"], "consentimento")
        self.assertGreater(reopened["versao"], ended["versao"])
        self.assertIn("Nova tentativa de contato", reopened["mensagens"][-1]["texto"])
        self.assertIn("Nunca vou pedir dados bancários, Pix", reopened["mensagem_inicial"]["texto"])
        self.assertTrue(reopened["mensagem_inicial"]["audio_url"])
        self.assertNotIn(old_audio, reopened["mensagem_inicial"]["audio_url"])
        self.assertEqual(self.answer(patient, reopened, "mensagem", text="Sim")["etapa"], "sinais")

    def test_fallback_can_return_to_phone_but_opt_out_cannot(self):
        patient = "P01"
        fallback = self.start(patient)
        self.assertTrue(self.client.get(f"/api/pacientes/{patient}/chamada").json()["chamada"]["pode_retomar_ligacao"])
        self.assertEqual(self.retry_phone(patient).status_code, 200)
        self.client.post(f'/api/chamadas/{fallback["chamada_id"]}/simular', json={"acao": "nao_atendeu"}).raise_for_status()
        self.answer(patient, self.get(patient), "recusar")
        self.assertEqual(self.retry_phone(patient).status_code, 409)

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
