import asyncio
import base64
import binascii
import os
from contextlib import asynccontextmanager, suppress
from datetime import date
from pathlib import Path
from secrets import compare_digest
from time import monotonic
from typing import Annotated

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

from . import agenda, consultation, contact, database, equity, live_call, messenger, presentation_demo, reasoning, risk_engine, sus_csv, synthetic_csv, teleconference, territorial_csv, ubs_auth
from .providers import ProviderError, Providers
from .settings import CSV_EXAMPLE, DATA_DIR, FRONTEND_DIR, TERRITORIAL_EXAMPLE, demo_credentials, hosted_demo


READ_CREDENTIALS = object()
MAX_CSV_BYTES = 16 * 1024
MAX_TERRITORIAL_BYTES = 256 * 1024
PUBLIC_SESSION_ROUTES = frozenset({"/api/login", "/api/logout", "/api/sessao", "/api/teleconsulta/convite"})


async def read_csv(request, size, size_message):
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if media_type != "text/csv":
        raise HTTPException(415, "Envie um arquivo no formato CSV.")
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > size:
            raise HTTPException(413, size_message)
        payload.extend(chunk)
    return payload


def import_territorial(path, payload, *, hosted):
    if payload.removeprefix(b"\xef\xbb\xbf").startswith(synthetic_csv.MARKER[0].encode("utf-8")):
        rows = synthetic_csv.parse(payload)
        result = database.save_import(path, rows)
        return {"pacientes": result["pacientes"], "doses": result["novas_doses"], "mapeamento": "regras"}
    if sus_csv.matches(payload):
        patients, method = sus_csv.parse(payload), "regras"
    else:
        patients, method = territorial_csv.parse(payload, hosted=hosted)
    return dict(database.save_territorial_import(path, patients), mapeamento=method)


class AcsSchedule(BaseModel):
    encaminhamento_id: str = Field(pattern=r"^[a-zA-Z0-9-]{1,100}$")
    paciente_id: str = Field(min_length=1, max_length=100)
    motivo: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    dia: date
    hora: str = Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")


def valid_credentials(authorization, expected):
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "basic":
        return False
    try:
        username, separator, password = base64.b64decode(token, validate=True).partition(b":")
    except (ValueError, binascii.Error):
        return False
    user_matches = compare_digest(username, expected[0].encode("utf-8"))
    password_matches = compare_digest(password, expected[1].encode("utf-8"))
    return bool(separator) and user_matches and password_matches


def create_app(*, db_path=None, credentials=READ_CREDENTIALS, providers=None):
    path = Path(db_path or os.getenv("PROAPS_DB_PATH") or DATA_DIR / "proaps.db")
    hosted = hosted_demo()
    public_demo = os.getenv("PROAPS_DEMO_PUBLIC", "").lower() in {"true", "1"}
    public_origin = os.getenv("PROAPS_PUBLIC_ORIGIN") or None
    if credentials is READ_CREDENTIALS:
        credentials = demo_credentials()

    @asynccontextmanager
    async def lifespan(app):
        app.state.ubs = database.initialize(path)
        async with httpx.AsyncClient(follow_redirects=False) as client:
            app.state.providers = providers if providers is not None else Providers(client)
            messenger_model = os.getenv("AMD_MESSENGER_MODEL", "").strip()
            app.state.messenger_providers = (
                Providers(client, amd_model=messenger_model) if providers is None and messenger_model
                else app.state.providers
            )
            pending = await run_in_threadpool(live_call.pending_processing, path)
            recovery = asyncio.create_task(resume_calls(pending))
            try:
                yield
            finally:
                recovery.cancel()
                with suppress(asyncio.CancelledError):
                    await recovery

    app = FastAPI(title="ProAPS · Demonstração", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    demo_sockets: set[WebSocket] = set()
    event_lock = asyncio.Lock()
    voice_lock = asyncio.Lock()
    voice_tokens = {}
    aftercare_locks = {}

    async def has_demo_access(connection):
        if public_demo or (credentials and valid_credentials(connection.headers.get("authorization", ""), credentials)):
            return True
        return await run_in_threadpool(ubs_auth.authenticated, path, connection)

    async def publish_event(event):
        async def send(websocket):
            try:
                if not await has_demo_access(websocket):
                    demo_sockets.discard(websocket)
                    await websocket.close(code=1008)
                    return
                await asyncio.wait_for(websocket.send_json(event), timeout=1)
            except (OSError, RuntimeError, TimeoutError, WebSocketDisconnect):
                demo_sockets.discard(websocket)

        await asyncio.gather(*(send(websocket) for websocket in tuple(demo_sockets)))

    ubs_auth.register_routes(app, path, credentials, hosted=hosted, public_demo=public_demo)

    @app.middleware("http")
    async def demo_access(request, call_next):
        route = request.url.path
        protected = route.startswith("/api/") and route not in PUBLIC_SESSION_ROUTES
        if protected and (route != "/api/health" or credentials) and not await has_demo_access(request):
            response = JSONResponse({"detail": "Entre com as credenciais da UBS."}, status_code=401)
        else:
            response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/api/health")
    def health():
        return {"status": "ok", "modo": "sintetico"}

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        return JSONResponse({"detail": "Confira os campos exigidos para esta ação."}, status_code=422)

    @app.exception_handler(ProviderError)
    async def provider_unavailable(request, error):
        return JSONResponse({"detail": str(error)}, status_code=503)

    @app.get("/api/pacientes")
    def patients():
        with database.connect(path) as connection:
            connection.execute("BEGIN")
            slots = database.load_slots(connection)
            patients = risk_engine.ordenar_fila(database.load_patients(connection), slots)
        for patient in patients:
            score = patient["estratificacao"]
            score["equidade"] = equity.lens(patient, score["prioridade_final"])
            delay = risk_engine.atraso_seguimento(patient)
            patient["atraso_seguimento"] = delay["fator"] if delay else None
            patient["alerta_revisao_clinica"] = risk_engine.alerta_revisao_clinica(patient)
        equity.decision_ranges(patients, slots)
        return {"ubs": app.state.ubs, "pacientes": patients}

    @app.get("/api/vagas")
    def slots():
        return {"vagas": database.list_slots(path, include_patient=True)}

    @app.get("/api/acs/visitas")
    def acs_visits():
        return {"visitas": database.list_acs_visits(path)}

    @app.get("/api/acs/rota")
    def acs_route():
        return database.list_acs_route(path)

    @app.post("/api/acs/visitas")
    async def schedule_visit(schedule: AcsSchedule):
        try:
            visit = await run_in_threadpool(
                database.schedule_acs_visit, path, schedule.encaminhamento_id, schedule.paciente_id,
                schedule.motivo, schedule.dia.isoformat(), schedule.hora,
            )
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        if visit is None:
            raise HTTPException(404, "Paciente sintético não encontrado.")
        await publish_event({"event": "acs_visit_changed", "paciente_id": visit["paciente_id"]})
        return {"visita": visit}

    @app.post("/api/acs/visitas/{visit_id}/realizar")
    async def complete_visit(visit_id: str):
        visit = await run_in_threadpool(database.complete_acs_visit, path, visit_id)
        if visit is None:
            raise HTTPException(404, "Visita agendada não encontrada.")
        await publish_event({"event": "acs_visit_changed", "paciente_id": visit["paciente_id"]})
        return {"visita": visit}

    @app.get("/api/indicadores")
    def indicators():
        return database.indicators(path)

    @app.websocket("/ws/demo")
    async def demo_events(websocket: WebSocket):
        origin = websocket.headers.get("origin")
        scheme = "https" if websocket.url.scheme == "wss" else "http"
        expected_origin = public_origin or f"{scheme}://{websocket.url.netloc}"
        if origin != expected_origin:
            await websocket.close(code=1008)
            return
        if not await has_demo_access(websocket):
            await websocket.close(code=1008)
            return

        await websocket.accept()
        demo_sockets.add(websocket)
        try:
            while (await websocket.receive())["type"] != "websocket.disconnect":
                pass
        finally:
            demo_sockets.discard(websocket)

    @app.post("/api/pacientes/{paciente_id}/aprovar")
    async def approve_patient(paciente_id: str, approval: contact.Approval):
        async with event_lock:
            result, created = await run_in_threadpool(contact.approve, path, paciente_id, approval)
            if created:
                await publish_event({"event": "incoming_call", **result})
        return result

    @app.post("/api/pacientes/{paciente_id}/governanca")
    async def review_patient(paciente_id: str, review: contact.Review):
        async with event_lock:
            result = await run_in_threadpool(contact.review, path, paciente_id, review)
            await publish_event({"event": "case_reviewed", **result})
        return result

    @app.get("/api/pacientes/{paciente_id}/chamada")
    def patient_call(paciente_id: str):
        return contact.current_call(path, paciente_id)

    @app.get("/api/pacientes/{paciente_id}/raciocinio")
    def patient_reasoning(paciente_id: str):
        return reasoning.read(path, paciente_id)

    @app.post("/api/pacientes/{paciente_id}/raciocinio")
    def review_interpretation(paciente_id: str, decision: reasoning.Decision):
        return reasoning.review(path, paciente_id, decision)

    @app.get("/api/pacientes/{paciente_id}/auditoria")
    def patient_audit(paciente_id: str):
        return contact.audit(path, paciente_id)

    @app.post("/api/convai/token")
    async def token(request: live_call.TokenRequest):
        async with voice_lock:
            status, patient, vagas = live_call.token_context(path, request)
            now = monotonic()
            for call_id in [key for key, entry in voice_tokens.items() if entry[0] <= now]:
                del voice_tokens[call_id]
            cached = voice_tokens.get(request.chamada_id)
            if status == live_call.IN_CALL:
                if not cached:
                    raise HTTPException(409, "A sessão anterior expirou. Use uma nova chamada de demonstração.")
                return cached[1]
            session = await app.state.providers.voice_token()
            async with event_lock:
                live_call.bind_session(path, request, session["conversation_id"], vagas)
                result = {
                    "chamada_id": request.chamada_id, "conversation_id": session["conversation_id"],
                    "token": session["token"], "dynamic_variables": live_call.dynamic_variables(app.state.ubs, patient, vagas),
                }
                voice_tokens[request.chamada_id] = (monotonic() + 35, result)
                await publish_event({
                    "event": "call_status_changed", "paciente_id": request.paciente_id,
                    "chamada_id": request.chamada_id, "status_fluxo": live_call.IN_CALL,
                })
            return result

    async def finish_call(request, call_id):
        result = await live_call.process(path, app.state.providers, request, call_id)
        if result:
            await publish_event({"event": "call_summary_ready", **result})

    async def resume_calls(pending):
        for call_id, request in pending:
            await finish_call(request, call_id)

    @app.post("/api/chamadas/{chamada_id}/reabrir")
    async def reopen_call(chamada_id: str, request: live_call.CloseRequest):
        async with voice_lock, event_lock:
            result = live_call.reopen_session(path, chamada_id, request)
            voice_tokens.pop(chamada_id, None)
            await publish_event({"event": "call_status_changed", **result})
        return result

    @app.post("/api/chamadas/encerrar")
    async def close_call(request: live_call.CloseRequest, background: BackgroundTasks):
        async with event_lock:
            result, started = live_call.begin_processing(path, request)
            voice_tokens.pop(result["chamada_id"], None)
            if started:
                await publish_event({"event": "call_processing", **result})
                background.add_task(finish_call, request, result["chamada_id"])
        return JSONResponse(result, status_code=202 if result["status_fluxo"] == live_call.PROCESSING else 200)

    @app.get("/api/audio/{media_id}")
    def audio(media_id: str):
        result = database.load_audio(path, media_id)
        if result is None:
            raise HTTPException(404, "Áudio da demonstração não encontrado.")
        mime, content = result
        return Response(content, media_type=mime)

    @app.post("/api/teleconsulta/convite")
    def consultation_invite(invite: teleconference.Invite):
        return teleconference.guest_state(path, invite.convite)

    @app.put("/api/teleconsulta/{call_id}/sala")
    def set_consultation_room(call_id: teleconference.RoomCode, update: teleconference.HostState):
        teleconference.set_host_state(path, call_id, update)
        return {"status": "ok"}

    @app.get("/api/consultas/{paciente_id}/soap")
    def consultation_draft(paciente_id: str):
        return {"consulta": consultation.get(path, paciente_id)}

    @app.post("/api/consultas/{paciente_id}/manual")
    async def manual_consultation(paciente_id: str):
        result = consultation.manual_draft(path, paciente_id)
        await publish_event({"event": "consulta_rascunho_pronto", "paciente_id": paciente_id, "consulta_id": result["id"]})
        return {"consulta": result}

    @app.post("/api/consultas/{paciente_id}/sintetizar")
    async def synthesize_consultation(paciente_id: str, request: Request):
        result = await consultation.synthesize(path, app.state.providers, paciente_id, request)
        await publish_event({"event": "consulta_rascunho_pronto", "paciente_id": paciente_id, "consulta_id": result["id"]})
        return {"consulta": result}

    @app.post("/api/consultas/{paciente_id}/validar")
    async def sign_consultation(paciente_id: str, signature: consultation.Signature):
        async with event_lock:
            result, signed = consultation.sign(path, paciente_id, signature)
            if signed:
                await publish_event({
                    "event": "consulta_validada", "paciente_id": paciente_id, "consulta_id": result["id"],
                })
        return await prepare_patient_aftercare(paciente_id, result["id"])

    async def prepare_patient_aftercare(paciente_id, consultation_id=None):
        async with aftercare_locks.setdefault(paciente_id, asyncio.Lock()):
            current = consultation.get(path, paciente_id)
            if not current or current["status"] != "VALIDADO" or (consultation_id and current["id"] != consultation_id):
                raise HTTPException(409, "Assine o prontuário antes de preparar orientações.")
            outcome = await consultation.followup_plan(path, app.state.providers, paciente_id, current)
            if outcome["plano_pos_consulta"] != current["plano_pos_consulta"]:
                await publish_event({"event": "plano_pos_consulta_pronto", "paciente_id": paciente_id, "consulta_id": outcome["id"]})
        return {"consulta": outcome}

    @app.post("/api/longitudinal/{paciente_id}/preparar")
    async def retry_patient_aftercare(paciente_id: str):
        return await prepare_patient_aftercare(paciente_id)

    @app.get("/api/longitudinal/{paciente_id}")
    def patient_followup(paciente_id: str):
        result = consultation.get(path, paciente_id)
        return {
            "consulta_id": result["id"] if result and result["status"] == "VALIDADO" else None,
            "plano_pos_consulta": consultation.patient_message(path, paciente_id, result),
            "acompanhamento_revogado_em": result.get("acompanhamento_revogado_em") if result else None,
            "regua": result.get("regua", []) if result else [],
            "vinculo": result.get("vinculo_pos_consulta") if result else None,
        }

    @app.post("/api/longitudinal/{paciente_id}/desfecho")
    async def outcome(paciente_id: str, body: consultation.Outcome):
        result = consultation.record_outcome(path, paciente_id, body)
        await publish_event({"event": "desfecho_revisado", "paciente_id": paciente_id})
        return result

    @app.post("/api/longitudinal/{paciente_id}/disparar")
    async def dispatch_followup(paciente_id: str, dispatch: consultation.Dispatch):
        result, changed = await consultation.dispatch(path, app.state.providers, paciente_id, dispatch.marco)
        if changed:
            await publish_event({"event": "lembrete_simulado", "paciente_id": paciente_id, "marco": dispatch.marco})
        return {"marco": result}

    @app.post("/api/longitudinal/{paciente_id}/resposta")
    async def followup_reply(paciente_id: str, reply: consultation.Reply):
        result, changed = consultation.reply(path, paciente_id, reply)
        if changed:
            await publish_event({"event": "resposta_longitudinal", "paciente_id": paciente_id, "marco": reply.marco})
        return result

    @app.post("/api/longitudinal/{paciente_id}/mensagem")
    async def followup_message(paciente_id: str, message: consultation.FollowupMessage):
        result = await consultation.followup_message(path, app.state.messenger_providers, paciente_id, message)
        await publish_event({"event": "resposta_longitudinal", "paciente_id": paciente_id, "marco": message.marco})
        return result

    @app.post("/api/demo/reset")
    async def reset_demo(request: consultation.Reset):
        async with event_lock:
            consultation.reset(path)
            voice_tokens.clear()
            await publish_event({"event": "demo_reset"})
        return {"status": "ok"}

    @app.post("/api/demo/apresentacao")
    async def prepare_presentation(request: consultation.Reset):
        async with event_lock:
            call_ids = await run_in_threadpool(presentation_demo.prepare, path, app.state.ubs["nome"])
            for call_id in call_ids:
                voice_tokens.pop(call_id, None)
            await publish_event({"event": "modo_apresentacao"})
        return {"gisele_id": presentation_demo.GISELE, "joao_id": presentation_demo.JOAO}

    async def publish_call_status(call, event):
        await publish_event({
            "event": event, "paciente_id": call["paciente_id"],
            "chamada_id": call["chamada_id"], "status_fluxo": call["status_fluxo"],
        })

    @app.post("/api/vagas/{slot_id}/alterar")
    async def change_booking(slot_id: str, change: agenda.Change):
        async with event_lock:
            result = await run_in_threadpool(agenda.change_booking, path, slot_id, change)
            await publish_call_status(result, "agenda_atualizada")
        return result

    @app.get("/api/mensageiro/{paciente_id}")
    def conversation(paciente_id: str):
        return {"conversa": messenger.get(path, paciente_id)}

    @app.post("/api/mensageiro/{paciente_id}/responder")
    async def messenger_reply(paciente_id: str, reply: messenger.Reply):
        ai_reply = await messenger.converse(path, app.state.messenger_providers, paciente_id, reply)
        async with event_lock:
            result, changed = await run_in_threadpool(
                messenger.respond, path, reply.chamada_id, reply.acao,
                patient_id=paciente_id, version=reply.versao, slot_id=reply.vaga_id, text=reply.texto,
                ai_reply=ai_reply,
            )
            if changed:
                await publish_call_status(result, "mensageiro_atualizado")
        return {"conversa": result}

    @app.post("/api/chamadas/{chamada_id}/simular")
    async def simulate_call(chamada_id: str, simulation: contact.Simulation, background: BackgroundTasks):
        async with event_lock:
            if simulation.acao == "sem_resposta":
                result, changed = await run_in_threadpool(messenger.respond, path, chamada_id, "sem_resposta")
                if changed:
                    await publish_call_status(result, "call_status_changed")
                return await run_in_threadpool(contact.current_call, path, result["paciente_id"])
            call, changed = await run_in_threadpool(contact.start_messenger, path, chamada_id, app.state.ubs["nome"])
            if changed:
                await publish_call_status(dict(call, chamada_id=chamada_id), "call_status_changed")
            message = call["mensagem_whatsapp"]
            if message and not message["audio_url"]:
                background.add_task(add_whatsapp_audio, call, message["texto"])
        return {"chamada": call}

    async def add_whatsapp_audio(call, message):
        media_id, audio = await consultation.prepare_speech(path, app.state.providers, message)
        if media_id and contact.save_whatsapp_audio(path, call["id"], message, media_id, audio):
            await publish_event({
                "event": "whatsapp_audio_ready", "paciente_id": call["paciente_id"],
                "chamada_id": call["id"], "status_fluxo": contact.WHATSAPP,
            })

    @app.get("/api/importacoes/pec/exemplo")
    def example():
        return FileResponse(CSV_EXAMPLE, media_type="text/csv", filename=CSV_EXAMPLE.name)

    @app.post("/api/importacoes/pec")
    async def import_csv(request: Request):
        payload = await read_csv(request, MAX_CSV_BYTES, "O CSV sintético ultrapassa 16 KB.")
        try:
            rows = synthetic_csv.parse(payload)
            return await run_in_threadpool(database.save_import, path, rows)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/api/importacoes/territorial/exemplo")
    def territorial_example():
        return FileResponse(TERRITORIAL_EXAMPLE, media_type="text/csv", filename=TERRITORIAL_EXAMPLE.name)

    @app.post("/api/importacoes/territorial")
    async def territorial_import(request: Request):
        payload = await read_csv(request, MAX_TERRITORIAL_BYTES, "O CSV sintético ultrapassa 256 KB.")
        try:
            return await run_in_threadpool(import_territorial, path, payload, hosted=hosted)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/")
    @app.get("/login")
    def portal_entry():
        if public_demo:
            return RedirectResponse("/inicio")
        return panel()

    @app.get("/inicio")
    @app.get("/painel")
    @app.get("/acs")
    @app.get("/agenda")
    @app.get("/chamada-paciente")
    @app.get("/whatsapp-paciente")
    @app.get("/sms-paciente")
    @app.get("/teleconsulta/convidado")
    def panel():
        entry = FRONTEND_DIR / "index.html"
        if not entry.is_file():
            raise HTTPException(503, "Gere a interface com npm run build na pasta frontend.")
        return FileResponse(entry)

    @app.get("/paciente/{paciente_id}")
    def patient_panel(paciente_id: str):
        return panel()

    assets = FRONTEND_DIR / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")
    return app


app = create_app()
