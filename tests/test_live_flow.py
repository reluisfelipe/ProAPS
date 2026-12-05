import tempfile
import unittest
from contextlib import ExitStack
from datetime import date, datetime
from pathlib import Path
from time import monotonic, sleep
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from backend import consultation, contact, database, messenger
from backend.main import create_app
from backend.providers import ProviderError, ProviderNotConfigured, Providers


def booked_voice_fields(question, answer):
    return {"data_collection_results": {key: {"value": value} for key, value in {
        "proaps_agendamento_confirmado": True, "proaps_pergunta_vaga": question,
        "proaps_aceite_vaga": answer, "proaps_dia_vaga": "04/12", "proaps_hora_vaga": "18:00",
        "proaps_modalidade_vaga": "teleconsulta",
    }.items()}}


class FakeProviders:
    async def conversation_authorized(self, conversation_id, started_at=None):
        return True

    async def voice_token(self):
        return {"token": "token-ficticio", "conversation_id": "conv_ficticia"}

    async def conversation(self, conversation_id):
        offer = "Posso marcar a teleconsulta no dia 4 às 18h?"
        acceptance = "Só posso depois do trabalho. Confirmo a vaga V01."
        return {
            "status": "done",
            "analysis": booked_voice_fields(offer, acceptance),
            "transcript": [
                {"role": "agent", "message": "Você é João e autoriza falar do acompanhamento?", "time_in_call_secs": 0},
                {"role": "user", "message": "Sim, pode conversar.", "time_in_call_secs": 3},
                {"role": "agent", "message": offer, "time_in_call_secs": 5},
                {"role": "user", "message": acceptance, "time_in_call_secs": 7},
            ],
        }

    async def complete(self, prompt, payload):
        if "briefing" in prompt:
            return {
                "soap": {"subjetivo": "Relato fictício", "objetivo": None, "avaliacao": "Para revisão", "plano": "Retorno à equipe"},
                "fontes_soap": [
                    {"campo": field, "origem": "transcricao", "trecho": quote}
                    for field, quote in (("subjetivo", "Relato fictício"), ("avaliacao", "Para revisão"),
                                         ("plano", "Retorno à equipe"))
                ],
                "codigos_ciap2": ["T90"], "briefing": ["Revisar barreiras."],
                "semaforo_clinico": {"cor": "amarelo", "titulo": "Revisar histórico", "justificativa_ms": "Teste", "sugestao_apoio": None},
            }
        if "pergunta_teach_back" in prompt:
            return {"orientacao_simples": "Combine o retorno com a unidade.", "pergunta_teach_back": "Qual será o próximo passo?",
                    "script_audio_tts": "Combine o retorno com a unidade."}
        return {
            "opt_in_lgpd": True, "recusa_explicita": False, "urgencia_detectada": False,
            "exige_procedimento_presencial": False, "modalidade_combinada": "teleconsulta",
            "vaga_id": "V01", "resumo_curto_equipe": "Barreira de horário.", "trechos_destacados": [],
        }

    async def scribe(self, audio, mime):
        return "speaker_1: Relato fictício.\nspeaker_2: Para revisão. Retorno à equipe."

    async def speech(self, text):
        return b"ID3-ficticio", "audio/mpeg"


class MessengerProviderTests(unittest.IsolatedAsyncioTestCase):
    async def test_classification_retries_a_temporary_failure(self):
        responses = iter([
            httpx.Response(503, headers={"Retry-After": "0"}),
            httpx.Response(200, json={"choices": [{"message": {"content": '{"acao":"incompleta"}'}}]}),
        ])
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: next(responses))) as client:
            provider = Providers(client, amd_model="modelo-ficticio")
            provider.amd_key = "chave-ficticia"
            result = await messenger.classify_message(provider, "teste", {"mensagem": "texto sintético"})
        self.assertEqual(result, ({"acao": "incompleta"}, None))

    async def test_long_rate_limit_keeps_the_turn_open_without_retrying(self):
        def respond(request):
            return httpx.Response(429, headers={"Retry-After": "60"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            provider = Providers(client, amd_model="modelo-ficticio")
            provider.amd_key = "chave-ficticia"
            result = await messenger.classify_message(provider, "teste", {"mensagem": "texto sintético"})
        self.assertEqual(result, (None, "limite_requisicoes"))


class VoiceProviderTests(unittest.IsolatedAsyncioTestCase):
    async def test_malformed_transcription_fails_cleanly(self):
        provider = Providers(None)
        provider.eleven_key = "fictício"
        for words in ("formato inválido", [None], [{"text": 17}], [{"text": "", "speaker_id": "A"}]):
            with self.subTest(words=words):
                provider.json_request = AsyncMock(return_value={"words": words})
                with self.assertRaises(ProviderError):
                    await provider.scribe(b"ensaio", "audio/webm")

    async def test_authorization_reads_only_the_requested_flag_for_the_bound_conversation(self):
        def respond(request):
            self.assertEqual(request.url.path, "/v1/convai/conversations")
            self.assertEqual(request.url.params["data_collection_ids"], "proaps_consentimento_final")
            self.assertEqual(request.url.params["summary_mode"], "exclude")
            return httpx.Response(200, json={"conversations": [
                {"agent_id": "agent_demo", "conversation_id": "conv_other", "status": "done",
                 "data_collection_results": {"proaps_consentimento_final": True}},
                {"agent_id": "agent_demo", "conversation_id": "conv_target", "status": "done",
                 "data_collection_results": {"proaps_consentimento_final": False}},
            ]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            provider = Providers(client)
            provider.agent_id = "agent_demo"
            provider.eleven_key = "test"
            self.assertIs(await provider.conversation_authorized("conv_target", 1000), False)

    async def test_an_independent_negative_identity_blocks_positive_permission(self):
        seen_fields = []

        def respond(request):
            self.assertEqual(request.url.path, "/v1/convai/conversations")
            field = request.url.params["data_collection_ids"]
            seen_fields.append(field)
            return httpx.Response(200, json={"conversations": [
                {"agent_id": "agent_demo", "conversation_id": "conv_target", "status": "done",
                 "data_collection_results": {field: field == "proaps_consentimento_final"}},
            ]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            provider = Providers(client)
            provider.agent_id = "agent_demo"
            provider.eleven_key = "test"
            self.assertIs(await provider.conversation_authorized("conv_target", 1000), False)
        self.assertEqual(seen_fields, ["proaps_consentimento_final", "proaps_identidade_confirmada"])


class LiveFlowTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("backend.database.local_now", return_value=datetime(2026, 12, 3, 9)))
        work = self.enterContext(tempfile.TemporaryDirectory())
        self.db_path = Path(work) / "demo.db"
        self.providers = FakeProviders()
        self.server = self.enterContext(ExitStack())
        self.client = self.server.enter_context(TestClient(create_app(
            db_path=self.db_path, credentials=None, providers=self.providers,
        )))
        self.client.headers["X-ProAPS-Audio-Autorizado"] = "sim"
        response = self.client.post("/api/login", json={"usuario": "jardimdopequi", "senha": "pequi123"})
        self.assertEqual(response.status_code, 200)
        sample = self.client.get("/api/importacoes/territorial/exemplo")
        result = self.client.post("/api/importacoes/territorial", content=sample.content, headers={"Content-Type": "text/csv"})
        self.assertEqual(result.status_code, 200, result.text)

    def approve(self, patient="P01"):
        response = self.client.post(f"/api/pacientes/{patient}/aprovar", json={
            "acao": "aprovar_ligacao", "profissional_nome": "Enfermeira demo", "profissional_registro": "DEMO-01",
        })
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["chamada_id"]

    def token(self, patient="P01"):
        return self.client.post("/api/convai/token", json={"paciente_id": patient, "chamada_id": self.approve(patient)})

    def close_call(self, patient="P01", conversation="conv_ficticia"):
        return self.client.post("/api/chamadas/encerrar", json={"paciente_id": patient, "conversation_id": conversation})

    def call(self, patient="P01"):
        return self.client.get(f"/api/pacientes/{patient}/chamada").json()["chamada"]

    def dispatch_d2(self):
        self.assertEqual(self.token().status_code, 200)
        self.assertEqual(self.close_call().status_code, 202)
        response = self.client.post("/api/consultas/P01/sintetizar", files={
            "audio": ("consulta.webm", b"\x1a\x45\xdf\xa3audio-ficticio", "audio/webm"),
        })
        self.assertEqual(response.status_code, 200, response.text)
        draft = response.json()["consulta"]
        sign = self.client.post("/api/consultas/P01/validar", json={
            "consulta_id": draft["id"], "soap": draft["soap"], "codigos_ciap2": ["T90"],
            "profissional_nome": "Médico demo", "profissional_registro": "DEMO-01",
        })
        self.assertEqual(sign.status_code, 200, sign.text)
        result = self.client.post("/api/longitudinal/P01/disparar", json={"marco": "D+2"})
        self.assertEqual(result.status_code, 200, result.text)
        return {"consulta_id": draft["id"], "versao": 0}

    def test_d2_text_clarifies_then_classifies_and_persists_a_typed_reply(self):
        message = self.dispatch_d2()
        route = "/api/longitudinal/P01/mensagem"
        text = "Consegui buscar ontem e já estou seguindo o combinado."
        with patch.object(self.providers, "complete", new=AsyncMock(side_effect=[
            {"acao": "retirei", "trecho": "citação inventada"},
            {"acao": "retirei", "trecho": text},
        ])) as model:
            first = self.client.post(route, json={**message, "texto": "João Silva, ainda estou vendo isso."})
            self.assertEqual(first.status_code, 200, first.text)
            pending = first.json()["marco"]
            self.assertEqual((pending["status"], pending["versao_chat"]), ("ENVIADO", 1))
            self.assertIn("[PACIENTE]", model.await_args.args[1]["mensagem"])
            self.assertNotIn("João Silva", first.text)
            stale = self.client.post(route, json={**message, "texto": text})
            self.assertEqual(stale.status_code, 409, stale.text)
            second = self.client.post(route, json={**message, "versao": 1, "texto": text})
            self.assertEqual(second.status_code, 200, second.text)
            self.assertEqual(model.await_count, 2)
            self.assertEqual(model.await_args.args[1]["historico"], pending["mensagens"])
        answer = second.json()
        self.assertEqual(answer["vinculo"], "em_estabilizacao")
        self.assertEqual(answer["marco"]["resposta"], "retirei")
        self.assertEqual(answer["marco"]["mensagens"][-1]["origem"], "ia")
        state = self.client.get("/api/longitudinal/P01").json()
        self.assertEqual(state["consulta_id"], message["consulta_id"])
        self.assertEqual(state["regua"][0], answer["marco"])
        audit = self.client.get("/api/pacientes/P01/auditoria").json()["audit_logs"]
        self.assertIn("MENSAGEM_LONGITUDINAL_CLASSIFICADA", [event["acao"] for event in audit])
        self.assertFalse(any(text in str(event["detalhes"]) for event in audit))

    def test_original_draft_and_review_remain_available_after_signature_and_followup(self):
        fields = self.dispatch_d2()
        url = "/api/pacientes/P01/raciocinio"
        original = next(i for i in self.client.get(url).json() if i["canal"].endswith("avaliacao"))
        decision = dict(item=original["id"], revisao_anterior=0, decisao="editar", profissional_nome="Equipe sintética",
                        justificativa="Conferência posterior do registro.", interpretacao_editada="Relato a esclarecer.")
        reviewed = self.client.post(url, json=decision).raise_for_status().json()
        item = next(i for i in reviewed if i["id"] == original["id"])
        self.assertEqual(item["interpretacao"], original["interpretacao"])
        self.assertEqual(item["referencia_profissional"], decision["interpretacao_editada"])
        soap = self.client.get("/api/consultas/P01/soap").json()["consulta"]["soap"]
        self.assertEqual(soap["avaliacao"], original["interpretacao"])
        self.client.post("/api/longitudinal/P01/mensagem",
                         json=dict(fields, marco="D+2", texto="Agora estou ficando sem ar.")).raise_for_status()
        followup = self.client.get(url).json()[-1]
        self.assertEqual(followup["origem"], "Regra local")
        self.assertIn("RESPONDIDO", followup["regra"])
        self.assertEqual(followup["leitura"]["evidencias"], [followup["relato"]])

    def test_recording_requires_explicit_attestation_before_transcription(self):
        del self.client.headers["X-ProAPS-Audio-Autorizado"]
        sample = {"audio": ("ensaio.webm", b"\x1a\x45\xdf\xa3ficticio", "audio/webm")}
        with patch.object(self.providers, "scribe", new=AsyncMock()) as scribe:
            for headers in ({}, {"X-ProAPS-Audio-Autorizado": "nao"}):
                with self.subTest(headers=headers):
                    result = self.client.post("/api/consultas/P01/sintetizar", files=sample, headers=headers)
                    self.assertEqual(result.status_code, 409)
            scribe.assert_not_awaited()

    def test_followup_revocation_blocks_other_markers(self):
        fields = self.dispatch_d2()
        route = "/api/longitudinal/P01"
        self.client.post(route + "/disparar", json={"marco": "D+7"}).raise_for_status()
        with patch.object(self.providers, "complete", new=AsyncMock()) as model:
            self.client.post(route + "/mensagem", json=dict(fields, marco="D+2", texto="Revogo meu consentimento.")).raise_for_status()
            for endpoint, payload in (("disparar", {"marco": "D+30"}),
                                      ("resposta", {"marco": "D+7", "resposta": "bem_tolerado"}),
                                      ("mensagem", dict(fields, marco="D+7", texto="Boa tarde"))):
                with self.subTest(endpoint=endpoint):
                    self.assertEqual(self.client.post(route + "/" + endpoint, json=payload).status_code, 409)
            model.assert_not_awaited()

    def test_draft_suppresses_unsupported_facts_even_with_a_real_quote(self):
        for quote in ("Relato fictício", "Exame que ninguém realizou", None):
            with self.subTest(quote=quote):
                draft = {"soap": {"subjetivo": "Relato fictício", "objetivo": "Resultado inventado"},
                         "fontes_soap": [{"campo": "subjetivo", "origem": "transcricao", "trecho": "Relato fictício"}],
                         "codigos_ciap2": ["T90", "X99"]}
                if quote:
                    draft["fontes_soap"].append({"campo": "objetivo", "origem": "transcricao", "trecho": quote})
                consultation.ground_soap(draft, {"transcricao": "Relato fictício", "prontuario": {"problemas_ciap2": ["T90"]}})
                self.assertEqual(draft["soap"], {"subjetivo": "Relato fictício", "objetivo": None})
                self.assertEqual(draft["codigos_ciap2"], ["T90"])

    def test_grounding_preserves_question_and_negation(self):
        for transcript, excerpt, expected in (("Tem dor?", "Tem dor", None),
                                              ("Nego dor.", "dor", None),
                                              ("Nego dor.", "Nego dor", "Nego dor")):
            with self.subTest(transcript=transcript, excerpt=excerpt):
                source = dict(campo="subjetivo", origem="transcricao", trecho=excerpt)
                draft = dict(soap={"subjetivo": excerpt}, fontes_soap=[source], codigos_ciap2=[])
                consultation.ground_soap(draft, {"transcricao": transcript, "prontuario": {}})
                self.assertEqual(draft["soap"]["subjetivo"], expected)

    def test_resolution_requires_separate_team_evidence_and_supports_reopening(self):
        fields = self.dispatch_d2()
        self.assertEqual(self.client.get("/api/indicadores").json()["pendencias_resolvidas"], 0)
        patient = next(p for p in self.client.get("/api/pacientes").json()["pacientes"] if p["id"] == "P01")
        url = "/api/longitudinal/P01/desfecho"
        request = dict(consulta_id=fields["consulta_id"], pendencia=patient["pendencia_resumo"], versao=0,
                       situacao="resolvida", justificativa="Verificação sintética pela equipe.", profissional_nome="Equipe")
        for change in (dict(consulta_id="outra"), dict(pendencia="outra"), dict(versao=9)):
            with self.subTest(change=change):
                self.assertEqual(self.client.post(url, json=request | change).status_code, 409)
        saved = self.client.post(url, json=request).raise_for_status().json()
        self.assertEqual(self.client.post(url, json=request).json(), saved)
        self.assertEqual(self.client.get("/api/indicadores").json()["pendencias_resolvidas"], 1)
        self.client.post(url, json=request | dict(versao=1, situacao="aberta")).raise_for_status()
        self.assertEqual(self.client.get("/api/indicadores").json()["pendencias_resolvidas"], 0)

    def test_sources_require_both_a_claim_and_its_original_input(self):
        draft = dict(soap=dict(objetivo="PA registrada.", subjetivo="Cansaço referido.", avaliacao=None),
                     fontes_soap=[
                         dict(campo="objetivo", origem="prontuario", chave="pa_ultima", trecho="120/80"),
                         dict(campo="subjetivo", origem="transcricao", trecho="cansaço"),
                         dict(campo="avaliacao", origem="transcricao", trecho="cansaço"),
                         dict(campo="objetivo", origem="prontuario", chave="pa_ultima", trecho="120"),
                         dict(campo="subjetivo", origem="transcricao", trecho="sintoma inventado"),
                     ])
        sources = consultation.verified_sources(draft, dict(transcricao="Relatou cansaço.", prontuario={"pa_ultima":"120/80"}))
        self.assertEqual([s["afirmacao"] for s in sources], ["PA registrada.", "Cansaço referido."])

    def test_followup_preserves_partial_answer_and_current_question_during_timeout(self):
        fields = self.dispatch_d2()
        url = "/api/longitudinal/P01/mensagem"
        text = "Voltei da farmácia com a caixinha."
        with patch.object(self.providers, "complete", new=AsyncMock(side_effect=[
            {"acao": "confirmar_uso", "trecho": text}, TimeoutError(), TimeoutError(),
        ])) as model:
            first = self.client.post(url, json={**fields, "texto": text}).raise_for_status().json()["marco"]
            self.assertEqual(first["pergunta_pendente"], "confirmar_uso")
            first_question = first["mensagens"][-1]["texto"]
            next_turn = self.client.post(url, json={**fields, "versao": 1, "texto": "Não sei explicar."})
            self.assertEqual(model.await_args.args[1]["pergunta_ubs"], first_question)
            self.assertEqual(next_turn.json()["marco"]["status"], "ENVIADO")
            done = self.client.post(url, json={**fields, "versao": 2, "texto": "Sim, consegui."})
            self.assertEqual(done.json()["marco"]["resposta"], "retirei")

    def test_followups_are_independent_and_urgency_blocks_renewal(self):
        fields = self.dispatch_d2()
        url = "/api/longitudinal/P01"
        for marker in ("D+7", "D+30", "D-5"):
            self.client.post(url + "/disparar", json={"marco": marker}).raise_for_status()
        uncertain = self.client.post(url + "/mensagem", json={
            **fields, "marco": "D+7", "texto": "Minha mãe teve dor no peito ontem.",
        }).json()["marco"]
        self.assertTrue(uncertain["triagem_pendente"])
        shortcut = self.client.post(url + "/resposta", json={"marco": "D+7", "resposta": "bem_tolerado"})
        self.assertEqual(shortcut.status_code, 409)
        redirected = self.client.post(url + "/mensagem", json={
            **fields, "marco": "D+7", "versao": 1, "texto": "Na verdade é comigo agora.",
        }).json()["marco"]
        self.assertEqual(redirected["triagem_pendente"], "alarme_dor_peito")
        renewal = self.client.post(url + "/resposta", json={"marco": "D-5", "resposta": "quero_renovar"})
        self.assertTrue(renewal.json()["marco"]["requer_revisao"])
        self.assertIsNone(renewal.json()["marco"].get("vaga_id"))
        state = self.client.get(url).json()["regua"]
        self.assertEqual(next(item for item in state if item["marco"] == "D+30")["status"], "ENVIADO")

    def test_partial_plan_and_renewed_prescription_when_ai_times_out(self):
        fields = self.dispatch_d2()
        url = "/api/longitudinal/P01"
        cases = [
            ("D+30", "Entre um plantão e outro só dei conta da metade do combinado.", "dificuldade"),
            ("D-5", "Resolvi isso ontem, a via nova já está comigo.", "ja_renovei"),
        ]
        with patch.object(self.providers, "complete", new=AsyncMock(side_effect=TimeoutError)):
            for marker, text, expected in cases:
                self.client.post(url + "/disparar", json={"marco": marker}).raise_for_status()
                item = self.client.post(url + "/mensagem", json={**fields, "marco": marker, "texto": text})
                self.assertEqual(item.json()["marco"]["resposta"], expected)

    def test_renewal_by_text_requires_explicit_confirmation(self):
        fields = self.dispatch_d2()
        url = "/api/longitudinal/P01"
        self.client.post(url + "/disparar", json={"marco": "D-5"}).raise_for_status()
        with patch.object(self.providers, "complete", new=AsyncMock(side_effect=[
            {"acao": "quero_renovar", "trecho": "via nova"},
            {"acao": "confirmar_pedido", "trecho": "Pode deixar o pedido com a equipe"},
        ])):
            for version, text in enumerate(["Queria uma via nova", "Pode deixar o pedido com a equipe"]):
                item = self.client.post(url + "/mensagem", json={
                    **fields, "marco": "D-5", "versao": version, "texto": text,
                }).raise_for_status().json()["marco"]
                if version == 0:
                    self.assertEqual(item["status"], "ENVIADO")
                    self.assertIsNone(item.get("vaga_id"))
                else:
                    self.assertEqual(item["resposta"], "quero_renovar")

    def test_d2_without_provider_keeps_chat_open_and_preserves_quick_reply(self):
        message = self.dispatch_d2()
        with patch.object(self.providers, "complete", new=AsyncMock(side_effect=ProviderNotConfigured("teste"))):
            result = self.client.post("/api/longitudinal/P01/mensagem", json={
                **message, "texto": "Não consegui entender a orientação.",
            })
        self.assertEqual(result.status_code, 200, result.text)
        marker = result.json()["marco"]
        self.assertEqual(marker["status"], "ENVIADO")
        self.assertIn("indisponível", marker["mensagens"][-1]["texto"])
        quick = self.client.post("/api/longitudinal/P01/resposta", json={"marco": "D+2", "resposta": "duvida"})
        self.assertEqual(quick.status_code, 200, quick.text)
        self.assertTrue(quick.json()["marco"]["requer_revisao"])

    def test_d2_clarifies_third_person_before_flagging_the_patient(self):
        message = self.dispatch_d2()
        path = "/api/longitudinal/P01/mensagem"
        with patch.object(self.providers, "complete", new=AsyncMock()) as model:
            third_person = self.client.post(path, json={
                **message, "texto": "Minha mãe teve dor no peito ontem.",
            }).raise_for_status().json()["marco"]
            self.assertEqual(third_person["status"], "ENVIADO")
            self.assertIn("outra pessoa", third_person["mensagens"][-1]["texto"])
            current_alarm = self.client.post(path, json={
                **message, "versao": 1, "texto": "Agora meu peito está doendo muito.",
            }).raise_for_status().json()["marco"]
            model.assert_not_awaited()
        self.assertEqual(current_alarm["resposta"], "urgencia")
        self.assertTrue(current_alarm["requer_revisao"])

    def test_d2_alarm_is_prioritized_without_sending_it_to_the_model(self):
        message = self.dispatch_d2()
        with patch.object(self.providers, "complete", new=AsyncMock()) as model:
            result = self.client.post("/api/longitudinal/P01/mensagem", json={
                **message, "texto": "Peguei ontem, mas estou com aperto forte no peito agora.",
            })
            model.assert_not_awaited()
        self.assertEqual(result.status_code, 200, result.text)
        marker = result.json()["marco"]
        self.assertEqual(marker["resposta"], "urgencia")
        self.assertTrue(marker["requer_revisao"])
        self.assertIsNone(result.json()["vinculo"])

    def test_token_is_bound_to_the_approved_patient_and_reservation_is_idempotent(self):
        call_id = self.approve()
        denied = self.client.post("/api/convai/token", json={"paciente_id": "P02", "chamada_id": call_id})
        self.assertEqual(denied.status_code, 409)
        token = self.client.post("/api/convai/token", json={"paciente_id": "P01", "chamada_id": call_id})
        self.assertEqual(token.status_code, 200, token.text)
        self.assertEqual(token.json()["conversation_id"], "conv_ficticia")
        self.assertEqual(self.close_call(conversation="irrelevante").status_code, 409)
        self.assertEqual(self.close_call().status_code, 202)
        self.assertEqual(self.call()["status_fluxo"], "AGENDADO_TELECONSULTA")
        self.assertEqual(self.call()["vaga_id"], "V01")
        self.assertEqual(self.close_call().status_code, 200)
        self.assertEqual(sum(vaga.get("ocupada", False) for vaga in self.client.get("/api/vagas").json()["vagas"]), 1)

    def test_voice_receives_structured_gaps_alongside_summary_from_demo_csv(self):
        csv_path = Path(__file__).resolve().parents[1] / "data" / "extracao_sus_100_ubs_jardim_do_pequi_ensaio.csv"
        imported = self.client.post("/api/importacoes/territorial", content=csv_path.read_bytes(),
                                    headers={"Content-Type": "text/csv"})
        self.assertEqual(imported.status_code, 200, imported.text)
        token = self.token()
        self.assertEqual(token.status_code, 200, token.text)
        pending = token.json()["dynamic_variables"]["pendencias_pos_consentimento"]
        self.assertIn("revisar retirada de medicamento", pending)
        self.assertIn("Receita contínua vencida", pending)
        self.assertIn("Farmácia: 20 dias sem retirada", pending)

    def test_authorized_call_shows_a_notice_based_on_the_reported_barrier(self):
        original = self.providers.complete

        async def extract(prompt, payload):
            result = await original(prompt, payload)
            result["barreira_principal"] = "horario_trabalho"
            result["trechos_destacados"] = [
                {"categoria": "barreira", "citacao_literal": "Só posso depois do trabalho."},
            ]
            return result

        self.providers.complete = extract
        self.assertEqual(self.token().status_code, 200)
        self.assertEqual(self.close_call().status_code, 202)
        call = self.call()
        self.assertEqual(call["vaga_id"], "V01")
        self.assertEqual(call["aviso_ligacao"]["titulo"], "Barreira de acesso por falta de tempo")
        self.assertEqual(call["aviso_ligacao"]["relato"], "Só posso depois do trabalho.")

    def test_call_without_a_classified_barrier_has_no_notice(self):
        self.assertEqual(self.token().status_code, 200)
        self.assertEqual(self.close_call().status_code, 202)
        self.assertIsNone(self.call()["aviso_ligacao"])

    def test_resumes_interrupted_processing_on_restart(self):
        self.assertEqual(self.token().status_code, 200)
        with patch("backend.live_call.process", return_value=None):
            self.assertEqual(self.close_call().status_code, 202)
        self.assertEqual(self.call()["status_fluxo"], "POS_CONTATO_ANALISE")
        cookies = self.client.cookies
        self.server.close()

        with TestClient(create_app(db_path=self.db_path, credentials=None, providers=self.providers), cookies=cookies) as client:
            self.client = client
            deadline = monotonic() + 5
            call = self.call()
            while call["status_fluxo"] == "POS_CONTATO_ANALISE" and monotonic() < deadline:
                sleep(0.02)
                call = self.call()
            self.assertEqual(call["status_fluxo"], "AGENDADO_TELECONSULTA")
            self.assertEqual(call["vaga_id"], "V01")
            self.assertEqual(self.close_call().status_code, 200)
            occupied = [slot["id"] for slot in client.get("/api/vagas").json()["vagas"] if slot["ocupada"]]
            self.assertEqual(occupied, ["V01"])

    def test_alarm_in_patient_speech_blocks_booking_even_if_model_misses_it(self):
        original = self.providers.conversation

        async def emergency(conversation_id):
            details = await original(conversation_id)
            details["transcript"].append({"role": "user", "message": "Não tenho tosse e sinto aperto no peito agora.", "time_in_call_secs": 10})
            return details

        self.providers.conversation = emergency
        review = self.client.post("/api/pacientes/P02/governanca", json={
            "acao": "reclassificar", "profissional_nome": "Enfermeira demo",
            "justificativa": "Ensaio de urgência.", "nova_prioridade": 110,
        })
        self.assertEqual(review.status_code, 200, review.text)
        self.assertEqual(self.token("P02").status_code, 200)
        self.assertEqual(self.close_call("P02").status_code, 202)
        call = self.call("P02")
        self.assertTrue(call["teleconsulta_bloqueada"])
        self.assertIsNone(call["vaga_id"])
        patients = self.client.get("/api/pacientes").json()["pacientes"]
        referral = next(patient["encaminhamento_acs"] for patient in patients if patient["id"] == "P02")
        self.assertEqual(referral["prioridade"], "urgente")
        self.assertEqual(referral["id"], call["id"])

    def test_without_explicit_consent_does_not_publish_the_dialogue(self):
        self.providers.conversation_authorized = AsyncMock(return_value=False)
        self.providers.conversation = AsyncMock(side_effect=AssertionError("Não deve buscar a transcrição."))
        self.providers.conversation_audio = AsyncMock(side_effect=AssertionError("Não deve buscar o áudio."))
        async def must_not_use_model(*args):
            self.fail("Uma confirmação de identidade não autoriza o processamento.")
        self.providers.complete = must_not_use_model
        self.assertEqual(self.token().status_code, 200)
        self.assertEqual(self.close_call().status_code, 202)
        call = self.call()
        self.assertFalse(call["opt_in_lgpd"])
        self.assertEqual(call["transcript"], [])
        self.assertIsNone(call["aviso_ligacao"])
        self.assertIsNone(call["audio_url"])
        self.assertIsNone(call["vaga_id"])
        self.providers.conversation.assert_not_awaited()
        self.providers.conversation_audio.assert_not_awaited()
        patient = next(p for p in self.client.get("/api/pacientes").json()["pacientes"] if p["id"] == "P01")
        self.assertEqual(patient["encaminhamento_acs"]["motivo"], "Autorização para o acompanhamento não confirmada na ligação.")

    def test_unavailable_authorization_does_not_download_the_dialogue(self):
        self.providers.conversation_authorized = AsyncMock(side_effect=ProviderError("Resultado pendente"))
        self.providers.conversation = AsyncMock(side_effect=AssertionError("Não deve buscar a transcrição."))
        self.assertEqual(self.token().status_code, 200)
        self.assertEqual(self.close_call().status_code, 202)
        self.assertEqual(self.call()["status_fluxo"], "FALHA_PROCESSAMENTO")
        self.providers.conversation.assert_not_awaited()

    def test_a_conflicting_final_authorization_is_not_processed(self):
        self.providers.conversation = AsyncMock(return_value={"analysis": {
            "data_collection_results": {"proaps_consentimento_final": {"value": False}},
        }})
        self.providers.complete = AsyncMock(side_effect=AssertionError("Não deve analisar a transcrição."))
        self.assertEqual(self.token().status_code, 200)
        self.assertEqual(self.close_call().status_code, 202)
        self.assertFalse(self.call()["opt_in_lgpd"])
        self.providers.complete.assert_not_awaited()

    def test_guest_only_receives_room_when_team_admits_and_old_heartbeat_cannot_reopen(self):
        token = self.token().json()
        self.assertEqual(self.close_call().status_code, 202)
        code = token["chamada_id"]
        route = f"/api/teleconsulta/{code}/sala"
        invite = {"convite": code}
        update = {"sessao": "1" * 32, "estado": "abrir"}
        with TestClient(self.client.app) as guest:
            self.assertEqual(guest.get("/teleconsulta/convidado").status_code, self.client.get("/").status_code)
            self.assertEqual(guest.post("/api/teleconsulta/convite", json=invite).json(), {"estado": "aguardando"})
            self.assertEqual(guest.put(route, json=update).status_code, 401)
            self.assertEqual(self.client.put(route, json=update).status_code, 200)
            cancellation = {"acao": "cancelar", "chamada_id": code}
            self.assertEqual(guest.post("/api/vagas/V01/alterar", json=cancellation).status_code, 401)
            self.assertEqual(self.client.post("/api/vagas/V01/alterar", json=cancellation).status_code, 409)
            self.assertEqual(guest.post("/api/teleconsulta/convite", json=invite).json(),
                             {"estado": "aberta", "sala": f"proaps-demo-{code}"})
            another = {"sessao": "2" * 32, "estado": "abrir"}
            self.assertEqual(self.client.put(route, json=another).status_code, 409)
            self.assertEqual(self.client.put(route, json=dict(update, estado="encerrar")).status_code, 200)
            self.assertEqual(self.client.put(route, json=dict(update, estado="renovar")).status_code, 409)
            self.assertEqual(guest.post("/api/teleconsulta/convite", json=invite).json(), {"estado": "encerrada"})

    def test_soap_signing_followup_and_reset(self):
        synthesize = "/api/consultas/P01/sintetizar"
        sample = {"audio": ("consulta.webm", b"\x1a\x45\xdf\xa3audio-ficticio", "audio/webm")}
        self.assertEqual(self.client.post(synthesize, files=sample).status_code, 409)
        self.assertEqual(self.token().status_code, 200)
        self.assertEqual(self.close_call().status_code, 202)
        draft = self.client.post(synthesize, files=sample)
        self.assertEqual(draft.status_code, 200, draft.text)
        draft = draft.json()["consulta"]
        self.assertEqual(draft["status"], "RASCUNHO")
        saved_audio = self.client.get(draft["audio_consulta_url"])
        self.assertEqual(saved_audio.headers["content-type"], "audio/webm")
        self.assertEqual(saved_audio.content, sample["audio"][1])
        self.assertEqual(self.client.post("/api/longitudinal/P01/preparar", json={}).status_code, 409)

        self.assertEqual(self.client.post("/api/longitudinal/P01/disparar", json={"marco": "D+2"}).status_code, 409)
        data = {"consulta_id": draft["id"], "soap": draft["soap"], "codigos_ciap2": ["T90"],
                "profissional_nome": "Médico demo", "profissional_registro": "DEMO-01", "receita_vence_em": "2026-12-10"}
        signed = self.client.post("/api/consultas/P01/validar", json=data)
        self.assertEqual(signed.status_code, 200, signed.text)
        self.assertEqual(signed.json()["consulta"]["status"], "VALIDADO")
        plan = self.client.get("/api/longitudinal/P01").json()["plano_pos_consulta"]
        for field in ("orientacao_simples", "script_audio_tts"):
            self.assertIn("sou um robô que representa a Secretaria Municipal de Saúde", plan[field])
            self.assertIn("Nunca vou pedir dados bancários, Pix", plan[field])
        self.assertEqual(self.client.get(plan["audio_url"]).content, b"ID3-ficticio")

        self.assertEqual(self.client.post("/api/consultas/P01/validar", json=data).json(), signed.json())
        self.assertEqual(self.client.post(synthesize, files=sample).status_code, 409)
        dispatched = self.client.post("/api/longitudinal/P01/disparar", json={"marco": "D+2"})
        self.assertEqual(dispatched.status_code, 200, dispatched.text)
        reminder = dispatched.json()["marco"]["mensagem"]
        self.assertIn("sou um robô que representa a Secretaria Municipal de Saúde", reminder)
        self.assertIn("Nunca vou pedir dados bancários, Pix", reminder)
        reply = self.client.post("/api/longitudinal/P01/resposta", json={"marco": "D+2", "resposta": "retirei"})
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.json()["vinculo"], "em_estabilizacao")
        self.assertEqual(self.client.get("/api/indicadores").json()["retornos_d2_confirmados"], 1)
        self.assertEqual(self.client.post("/api/longitudinal/P01/disparar", json={"marco": "D-5"}).status_code, 200)
        with patch("backend.consultation.local_date", return_value=date(2026, 12, 4)):
            renewal = self.client.post("/api/longitudinal/P01/resposta", json={"marco": "D-5", "resposta": "quero_renovar"})
        self.assertIsNone(renewal.json()["marco"].get("vaga_id"))
        self.assertTrue(renewal.json()["marco"]["requer_revisao"])
        occupied = [v["id"] for v in self.client.get("/api/vagas").json()["vagas"] if v["ocupada"]]
        self.assertEqual(occupied, ["V01"])
        self.assertEqual(self.client.post("/api/demo/reset", json={"confirmar": True}).status_code, 200)
        self.assertEqual(self.client.get("/api/pacientes/P01/chamada").status_code, 404)
        self.assertEqual(self.client.get("/api/consultas/P01/soap").status_code, 404)
        example = self.client.get("/api/importacoes/territorial/exemplo")
        self.client.post("/api/importacoes/territorial", content=example.content,
                         headers={"Content-Type": "text/csv"}).raise_for_status()
        self.assertIsNone(self.call())
        self.assertIsNone(self.client.get("/api/consultas/P01/soap").json()["consulta"])
        self.assertFalse(any(vaga["ocupada"] for vaga in self.client.get("/api/vagas").json()["vagas"]))

    def test_signing_requires_the_current_plan_to_be_reviewed(self):
        self.token().raise_for_status()
        self.close_call().raise_for_status()
        patient = "/api/consultas/P01"
        audio = {"audio": ("consulta.webm", b"\x1a\x45\xdf\xa3audio-ficticio", "audio/webm")}
        draft = self.client.post(patient + "/sintetizar", files=audio).raise_for_status().json()["consulta"]
        edited = "A equipe vai combinar um retorno na unidade."
        signature = {"consulta_id": draft["id"], "soap": dict(draft["soap"], plano=edited),
                     "codigos_ciap2": draft["codigos_ciap2"], "profissional_nome": "Médico demo",
                     "profissional_registro": "DEMO-01"}
        forbidden = self.client.post(patient + "/validar", json=signature)
        self.assertEqual(forbidden.status_code, 409)
        self.assertIn("Revise o plano atual", forbidden.json()["detail"])
        self.assertEqual(self.client.get(patient + "/soap").json()["consulta"], draft)

        review = {"consulta_id": draft["id"], "plano": edited}
        with patch.object(self.providers, "complete", side_effect=ProviderError("Provedor indisponível")):
            self.assertEqual(self.client.post(patient + "/sintetizar", json=review).status_code, 503)
        self.assertEqual(self.client.post(patient + "/validar", json=signature).status_code, 409)

        complete = self.providers.complete

        async def review_current_plan(prompt, payload):
            result = await complete(prompt, payload)
            if payload.get("plano_proposto") == edited:
                result["semaforo_clinico"]["titulo"] = "Semáforo do plano revisado"
            return result

        with patch.object(self.providers, "complete", side_effect=review_current_plan):
            reviewed = self.client.post(patient + "/sintetizar", json=review).raise_for_status().json()["consulta"]
        self.assertEqual(reviewed["soap"]["plano"], edited)
        self.assertNotEqual(reviewed["semaforo_clinico"], draft["semaforo_clinico"])
        self.assertEqual(self.client.get(patient + "/soap").json()["consulta"], reviewed)
        for stale_plan in (draft["soap"]["plano"], edited + " Atualização posterior."):
            premature = self.client.post(patient + "/validar", json={**signature, "soap": dict(signature["soap"], plano=stale_plan)})
            self.assertEqual(premature.status_code, 409)

        signature["soap"]["subjetivo"] = "Relato sintético editado pela equipe."
        signed = self.client.post(patient + "/validar", json=signature).raise_for_status().json()["consulta"]
        self.assertEqual(signed["status"], "VALIDADO")
        self.assertEqual(signed["soap"], signature["soap"])
        self.assertEqual(signed["semaforo_clinico"], reviewed["semaforo_clinico"])

    def test_rebuilds_cached_orientation_without_the_completed_appointment(self):
        self.assertEqual(self.token().status_code, 200)
        self.assertEqual(self.close_call().status_code, 202)
        sample = {"audio": ("consulta.webm", b"\x1a\x45\xdf\xa3audio-ficticio", "audio/webm")}
        draft = self.client.post("/api/consultas/P01/sintetizar", files=sample).json()["consulta"]
        original = "Teleconsulta agendada para 04/12 às 18h. Renovar receita. Retorno presencial em 09/12 às 08h."
        self.client.post("/api/consultas/P01/sintetizar", json={"consulta_id": draft["id"], "plano": original}).raise_for_status()
        soap = dict(draft["soap"], plano=original)
        signed = self.client.post("/api/consultas/P01/validar", json={
            "consulta_id": draft["id"], "soap": soap, "codigos_ciap2": ["T90"],
            "profissional_nome": "Médico demo", "profissional_registro": "DEMO-01",
        })
        self.assertEqual(signed.status_code, 200, signed.text)
        with database.connect(self.db_path) as connection:
            old = consultation.load_consultation(connection, "P01")
            old.pop("consulta_realizada")
            old["regua"][0]["status"] = "RESPONDIDO"
            old["regua"][0]["resposta"] = "retirei"
            old["plano_pos_consulta"] = {
                "orientacao_simples": "Compareça à teleconsulta em 04 de dezembro às 18 horas.",
                "pergunta_teach_back": "Qual o horário da teleconsulta?",
                "script_audio_tts": "Sua teleconsulta é em 04/12 às 18h.",
                "audio_url": "/api/audio/tts-antigo",
            }
            consultation.save(connection, old)

        current = self.client.get("/api/longitudinal/P01").json()
        self.assertIsNone(current["plano_pos_consulta"])
        with patch.object(self.providers, "speech") as speech:
            repaired = self.client.post("/api/longitudinal/P01/preparar", json={}).json()["consulta"]
        speech.assert_not_called()
        self.assertIsNone(repaired["plano_pos_consulta"])
        for key in ("soap", "validacao", "regua"):
            self.assertEqual(repaired[key], old[key])

    def test_model_cannot_book_without_a_confirmed_slot(self):
        original = self.providers.conversation

        async def no_agreement(conversation_id):
            result = await original(conversation_id)
            result["transcript"][-1]["message"] = "Só posso depois do trabalho."
            return result

        self.providers.conversation = no_agreement
        self.assertEqual(self.token().status_code, 200)
        self.assertEqual(self.close_call().status_code, 202)
        self.assertEqual(self.call()["status_fluxo"], "ENCAMINHADO_ACS")
        self.assertIsNone(self.call()["vaga_id"])

    def test_accepts_explicit_permission_after_identity_and_clear_single_offer(self):
        async def natural_conversation(conversation_id):
            lines = [
                ("agent", "Falo com João, do nosso caso fictício?"),
                ("user", "Fala sim, pode marcar a consulta, eu aceito tudo."),
                ("agent", "Seus dados são protegidos pela Lei Geral de Proteção de Dados, a LGPD. "
                          "Você autoriza que eu fale sobre seu acompanhamento nesta demonstração?"),
                ("user", "Autorizo."),
                ("agent", "Posso marcar para o dia 4 às 18h?"),
                ("user", "Sim, pode marcar."),
            ]
            return {"status": "done", "analysis": booked_voice_fields(lines[-2][1], lines[-1][1]), "transcript": [
                {"role": role, "message": text, "time_in_call_secs": i}
                for i, (role, text) in enumerate(lines)
            ]}

        self.providers.conversation = natural_conversation
        self.assertEqual(self.token().status_code, 200)
        self.assertEqual(self.close_call().status_code, 202)
        self.assertEqual(self.call()["vaga_id"], "V01")

    def use_structured_voice(self, offer, reported_vaga="08:30", answer="Pode sim.", *,
                             reported_answer="Pode sim.", authorization="Tá bom.", withdrawn=False,
                             identity="Sou eu.", refusal=None, granted=True, appointment_granted=True):
        async def conversation(conversation_id):
            lines = [
                ("agent", "Falo com João?"), ("user", identity),
                ("agent", "Suas informações são sigilosas e protegidas por lei. Posso conversar com você agora sobre o seu acompanhamento de saúde?"),
                ("user", authorization), ("agent", "Certo, entendi a escolha. " + offer), ("user", answer),
            ]
            if withdrawn:
                if refusal:
                    lines.append(("agent", "Posso conversar sobre seu acompanhamento?"))
                lines.append(("user", refusal or "Prefiro não falar."))
            fields = {
                "proaps_identidade": identity, "proaps_autorizacao": authorization,
                "proaps_pergunta_vaga": offer, "proaps_aceite_vaga": reported_answer,
                "proaps_dia_vaga": "05/12", "proaps_hora_vaga": reported_vaga,
                "proaps_modalidade_vaga": "presencial",
                "proaps_agendamento_confirmado": appointment_granted,
            }
            return {"transcript": [{"role": role, "message": text} for role, text in lines],
                    "analysis": {"data_collection_results": {key: {"value": value} for key, value in fields.items()}}}

        async def extract(prompt, payload):
            if withdrawn:
                self.fail("Uma recusa explícita deve impedir o envio da transcrição.")
            result = await FakeProviders().complete(prompt, payload)
            return {**result, "modalidade_combinada": "presencial", "vaga_id": "V02"}

        self.providers.conversation = conversation
        self.providers.conversation_authorized = AsyncMock(return_value=granted)
        self.providers.complete = extract
        self.assertEqual(self.token().status_code, 200)
        self.assertEqual(self.close_call().status_code, 202)

    def test_structured_pode_sim_reserves_the_spoken_slot_without_reading_a_code(self):
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?")
        call = self.call()
        self.assertTrue(call["opt_in_lgpd"])
        self.assertEqual(call["status_fluxo"], "AGENDADO_PRESENCIAL")
        self.assertEqual(call["vaga_id"], "V02")

    def test_authorization_with_uai_is_registered_at_the_end_of_the_call(self):
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?",
                                  identity="Sim, é o João.", authorization="Uai, pode.")
        call = self.call()
        self.assertTrue(call["opt_in_lgpd"])
        self.assertTrue(call["transcript"])
        self.assertEqual(call["vaga_id"], "V02")

    def test_repeated_initial_syllable_in_identity_does_not_block_permission(self):
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?",
                                  identity="Fa-fala sim, João.", authorization="Pode sim.")
        call = self.call()
        self.assertTrue(call["opt_in_lgpd"])
        self.assertTrue(call["transcript"])
        self.assertEqual(call["vaga_id"], "V02")

    def test_natural_identity_and_compound_acceptance_reserve_the_slot(self):
        response = "Claro, pode marcar."
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?",
                                  identity="Aham, sou eu mesmo.", authorization="Pode sim.",
                                  answer=response, reported_answer=response)
        call = self.call()
        self.assertTrue(call["opt_in_lgpd"])
        self.assertTrue(call["transcript"])
        self.assertEqual(call["vaga_id"], "V02")

    def test_a_backchannel_alone_does_not_confirm_identity(self):
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?",
                                  identity="Aham.", authorization="Pode sim.", granted=False)
        self.assertFalse(self.call()["opt_in_lgpd"])
        self.assertIsNone(self.call()["vaga_id"])

    def test_a_compound_response_with_a_condition_does_not_reserve_the_slot(self):
        response = "Claro, pode marcar, se for em outro dia."
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?",
                                  answer=response, reported_answer=response)
        self.assertTrue(self.call()["opt_in_lgpd"])
        self.assertIsNone(self.call()["vaga_id"])

    def test_a_greeting_and_a_repeated_time_can_complete_the_call(self):
        response = "Pode sim, cinco às oito e trinta."
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?",
                                  identity="Ééé, olá, sou eu, João.", authorization="Pode sim.",
                                  answer=response, reported_answer=response)
        self.assertTrue(self.call()["opt_in_lgpd"])
        self.assertEqual(self.call()["vaga_id"], "V02")

    def test_a_third_person_reply_does_not_confirm_identity(self):
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?",
                                  identity="Aham, pode falar com ele.", authorization="Pode sim.", granted=False)
        self.assertFalse(self.call()["opt_in_lgpd"])

    def test_future_confirmation_does_not_confirm_the_slot_now(self):
        response = "Claro, pode marcar depois que eu confirmar."
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?",
                                  answer=response, reported_answer=response)
        self.assertTrue(self.call()["opt_in_lgpd"])
        self.assertIsNone(self.call()["vaga_id"])

    def test_repeated_syllable_does_not_hide_an_explicit_no(self):
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?",
                                  authorization="Sim.", withdrawn=True, refusal="N-não.")
        call = self.call()
        self.assertTrue(call["recusa_explicita"])
        self.assertFalse(call["opt_in_lgpd"])
        self.assertIsNone(call["vaga_id"])

    def test_interjection_does_not_hide_a_later_refusal(self):
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?",
                                  authorization="Sim.", withdrawn=True, refusal="Uai, agora não.")
        call = self.call()
        self.assertTrue(call["recusa_explicita"])
        self.assertFalse(call["opt_in_lgpd"])
        self.assertIsNone(call["vaga_id"])

    def test_echoing_a_permission_question_does_not_grant_authorization(self):
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?",
                                  authorization="Pode?", granted=False)
        self.assertFalse(self.call()["opt_in_lgpd"])
        self.assertIsNone(self.call()["vaga_id"])

    def test_structured_voice_does_not_book_when_provider_and_agenda_disagree(self):
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?", reported_vaga="14:00")
        self.assertTrue(self.call()["opt_in_lgpd"])
        self.assertIsNone(self.call()["vaga_id"])

    def test_structured_voice_does_not_book_when_the_reported_acceptance_was_not_said(self):
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?", answer="Esse dia não posso.")
        self.assertTrue(self.call()["opt_in_lgpd"])
        self.assertIsNone(self.call()["vaga_id"])

    def test_structured_voice_does_not_reserve_after_an_interrogative_echo(self):
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?",
                                  answer="Pode marcar?", reported_answer="Pode marcar?")
        self.assertTrue(self.call()["opt_in_lgpd"])
        self.assertIsNone(self.call()["vaga_id"])

    def test_structured_false_prevents_booking_even_if_words_look_affirmative(self):
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?",
                                  appointment_granted=False)
        self.assertTrue(self.call()["opt_in_lgpd"])
        self.assertIsNone(self.call()["vaga_id"])

    def test_true_booking_without_structured_evidence_is_not_reserved(self):
        original = self.providers.conversation

        async def no_evidence(conversation_id):
            result = await original(conversation_id)
            result["analysis"]["data_collection_results"] = {"proaps_agendamento_confirmado": {"value": True}}
            return result

        self.providers.conversation = no_evidence
        self.assertEqual(self.token().status_code, 200)
        self.assertEqual(self.close_call().status_code, 202)
        self.assertIsNone(self.call()["vaga_id"])

    def test_structured_voice_accepts_an_affirmative_reply_with_a_short_comment(self):
        reply = "Pode sim, esse horário é bom."
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?",
                                  answer=reply, reported_answer=reply)
        self.assertEqual(self.call()["vaga_id"], "V02")

    def test_structured_voice_does_not_send_dialogue_after_permission_is_withdrawn(self):
        self.use_structured_voice("Posso marcar presencial, para o dia cinco às oito e trinta?",
                                  authorization="Sim.", withdrawn=True)
        call = self.call()
        self.assertTrue(call["recusa_explicita"])
        self.assertFalse(call["opt_in_lgpd"])
        self.assertEqual(call["transcript"], [])
        self.assertIsNone(call["vaga_id"])

    def test_severe_bleeding_interrupts_a_simulated_call_before_permission(self):
        async def conversation(conversation_id):
            return {"transcript": [{"role": "user", "message": "Estou com sangramento intenso."}]}

        async def extract(prompt, payload):
            self.fail("A detecção local de urgência não deve enviar uma transcrição sem autorização.")

        self.providers.conversation = conversation
        self.providers.conversation_authorized = AsyncMock(return_value=False)
        self.providers.complete = extract
        self.assertEqual(self.token().status_code, 200)
        self.assertEqual(self.close_call().status_code, 202)
        call = self.call()
        self.assertEqual(call["status_fluxo"], "ENCAMINHADO_ACS")
        self.assertFalse(call["opt_in_lgpd"])
        self.assertIsNone(call["vaga_id"])

    def test_preserves_authorized_transcript_and_slot_options_when_analysis_fails(self):
        self.assertEqual(self.token().status_code, 200)
        with patch.object(self.providers, "complete", side_effect=ProviderError("Tempo excedido")):
            self.assertEqual(self.close_call().status_code, 202)
        call = self.call()
        self.assertEqual(call["status_fluxo"], "FALHA_PROCESSAMENTO")
        self.assertTrue(call["opt_in_lgpd"])
        self.assertTrue(call["transcript"])
        self.assertIsNone(call["vaga_id"])
        self.assertNotIn("vagas_ofertadas", call)
        self.assertEqual(self.close_call().status_code, 202)
        self.assertEqual(self.call()["vaga_id"], "V01")
        self.assertEqual(sum(slot["ocupada"] for slot in self.client.get("/api/vagas").json()["vagas"]), 1)

    def test_connection_can_be_reopened_and_sent_to_fallback(self):
        token = self.token().json()
        reopen = self.client.post(f'/api/chamadas/{token["chamada_id"]}/reabrir', json={
            "paciente_id": "P01", "conversation_id": token["conversation_id"],
        })
        self.assertEqual(reopen.status_code, 200, reopen.text)
        self.assertEqual(reopen.json()["status_fluxo"], "APROVADO_DISPARO")
        self.assertEqual(self.close_call().status_code, 409)
        fallback = self.client.post(f'/api/chamadas/{token["chamada_id"]}/simular', json={"acao": "nao_atendeu"})
        self.assertEqual(fallback.status_code, 200)
        self.assertTrue(self.call()["mensagem_whatsapp"]["audio_url"])

    def test_outside_capacity_needs_reclassification_before_approval(self):
        approval = {"acao": "aprovar_ligacao", "profissional_nome": "Enfermeira demo", "profissional_registro": "DEMO-01"}
        self.assertEqual(self.client.post("/api/pacientes/P15/aprovar", json=approval).status_code, 409)
        self.assertEqual(self.client.post("/api/pacientes/P15/governanca", json={
            "acao": "reclassificar", "profissional_nome": "Enfermeira demo", "justificativa": "Cenário sintético.",
            "nova_prioridade": 110,
        }).status_code, 200)
        self.assertEqual(self.client.post("/api/pacientes/P15/aprovar", json=approval).status_code, 200)
