import asyncio
import base64
import binascii
import os
from contextlib import asynccontextmanager
from pathlib import Path
from secrets import compare_digest
from time import monotonic

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import consultation, contact, database, live_call, risk_engine, synthetic_csv
from .providers import ProviderError, Providers
from .settings import CSV_EXAMPLE, DATA_DIR, FRONTEND_DIR, demo_credentials


READ_CREDENTIALS = object()
MAX_CSV_BYTES = 16 * 1024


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
    public_origin = os.getenv("PROAPS_PUBLIC_ORIGIN") or None
    if credentials is READ_CREDENTIALS:
        credentials = demo_credentials()

    @asynccontextmanager
    async def lifespan(app):
        app.state.ubs = database.initialize(path)
        async with httpx.AsyncClient(follow_redirects=False) as client:
            app.state.providers = providers if providers is not None else Providers(client)
            yield

    app = FastAPI(title="ProAPS · Demonstração", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    demo_sockets: set[WebSocket] = set()
    event_lock = asyncio.Lock()
    voice_lock = asyncio.Lock()
    voice_tokens = {}
    aftercare_locks = {}

    async def publish_event(event):
        async def send(websocket):
            try:
                await asyncio.wait_for(websocket.send_json(event), timeout=1)
            except (OSError, RuntimeError, TimeoutError, WebSocketDisconnect):
                demo_sockets.discard(websocket)

        await asyncio.gather(*(send(websocket) for websocket in tuple(demo_sockets)))

    @app.middleware("http")
    async def demo_access(request, call_next):
        if credentials and not valid_credentials(request.headers.get("authorization", ""), credentials):
            return JSONResponse(
                {"detail": "Use as credenciais da demonstração."},
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="ProAPS", charset="UTF-8"'},
            )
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
        patients = risk_engine.ordenar_fila(database.list_patients(path), database.list_slots(path))
        return {"ubs": app.state.ubs, "pacientes": patients}

    @app.get("/api/vagas")
    def slots():
        return {"vagas": database.list_slots(path)}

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
        if credentials and not valid_credentials(websocket.headers.get("authorization", ""), credentials):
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
    def review_patient(paciente_id: str, review: contact.Review):
        return contact.review(path, paciente_id, review)

    @app.get("/api/pacientes/{paciente_id}/chamada")
    def patient_call(paciente_id: str):
        return contact.current_call(path, paciente_id)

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

    @app.get("/api/consultas/{paciente_id}/soap")
    def consultation_draft(paciente_id: str):
        return {"consulta": consultation.get(path, paciente_id)}

    @app.post("/api/consultas/{paciente_id}/sintetizar")
    async def synthesize_consultation(paciente_id: str, request: Request):
        result = await consultation.synthesize(path, app.state.providers, paciente_id, request)
        return {"consulta": result}

    @app.post("/api/consultas/{paciente_id}/validar")
    async def sign_consultation(paciente_id: str, signature: consultation.Signature):
        async with event_lock:
            result, signed = consultation.sign(path, paciente_id, signature)
            if signed:
                await publish_event({
                    "event": "consulta_validada", "paciente_id": paciente_id, "consulta_id": result["id"],
                })
        async with aftercare_locks.setdefault(paciente_id, asyncio.Lock()):
            current = consultation.get(path, paciente_id)
            if not current or current["id"] != result["id"]:
                raise HTTPException(409, "O ensaio foi reiniciado após a assinatura.")
            outcome = await consultation.followup_plan(path, app.state.providers, paciente_id, current)
            if outcome["plano_pos_consulta"] and outcome["plano_pos_consulta"] != current["plano_pos_consulta"]:
                await publish_event({"event": "plano_pos_consulta_pronto", "paciente_id": paciente_id, "consulta_id": result["id"]})
        return {"consulta": outcome}

    @app.get("/api/longitudinal/{paciente_id}")
    def patient_followup(paciente_id: str):
        result = consultation.get(path, paciente_id)
        return {
            "plano_pos_consulta": result.get("plano_pos_consulta") if result else None,
            "regua": result.get("regua", []) if result else [],
            "vinculo": result.get("vinculo_pos_consulta") if result else None,
        }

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

    @app.post("/api/demo/reset")
    async def reset_demo(request: consultation.Reset):
        async with event_lock:
            consultation.reset(path)
            voice_tokens.clear()
            await publish_event({"event": "demo_reset"})
        return {"status": "ok"}

    @app.post("/api/chamadas/{chamada_id}/simular")
    async def simulate_call(chamada_id: str, simulation: contact.Simulation, background: BackgroundTasks):
        async with event_lock:
            call, changed = await run_in_threadpool(contact.simulate, path, chamada_id, simulation.acao, app.state.ubs["nome"])
            if changed:
                await publish_event({
                    "event": "call_status_changed", "paciente_id": call["paciente_id"],
                    "chamada_id": chamada_id, "status_fluxo": call["status_fluxo"],
                })
            message = call.get("mensagem_whatsapp")
            if message and not message["audio_url"]:
                background.add_task(add_whatsapp_audio, call, message["texto"])
        return {"chamada": call}

    async def add_whatsapp_audio(call, message):
        media_id, audio = await consultation.prepare_speech(path, app.state.providers, message)
        if media_id and contact.save_whatsapp_audio(path, call["id"], media_id, audio):
            await publish_event({
                "event": "whatsapp_audio_ready", "paciente_id": call["paciente_id"],
                "chamada_id": call["id"], "status_fluxo": contact.WHATSAPP,
            })

    @app.get("/api/importacoes/pec/exemplo")
    def example():
        return FileResponse(CSV_EXAMPLE, media_type="text/csv", filename=CSV_EXAMPLE.name)

    @app.post("/api/importacoes/pec")
    async def import_csv(request: Request):
        media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if media_type != "text/csv":
            raise HTTPException(415, "Use o arquivo CSV sintético do ProAPS.")
        payload = bytearray()
        async for chunk in request.stream():
            if len(payload) + len(chunk) > MAX_CSV_BYTES:
                raise HTTPException(413, "O CSV sintético ultrapassa 16 KB.")
            payload.extend(chunk)
        try:
            rows = synthetic_csv.parse(payload)
            return await run_in_threadpool(database.save_import, path, rows)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/")
    @app.get("/painel")
    @app.get("/acs")
    @app.get("/chamada-paciente")
    @app.get("/whatsapp-paciente")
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
