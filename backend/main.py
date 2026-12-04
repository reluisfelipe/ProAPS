import asyncio
import base64
import binascii
import os
from contextlib import asynccontextmanager
from pathlib import Path
from secrets import compare_digest

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import contact, database, risk_engine, synthetic_csv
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


def create_app(*, db_path=None, credentials=READ_CREDENTIALS):
    path = Path(db_path or os.getenv("PROAPS_DB_PATH") or DATA_DIR / "proaps.db")
    public_origin = os.getenv("PROAPS_PUBLIC_ORIGIN") or None
    if credentials is READ_CREDENTIALS:
        credentials = demo_credentials()

    @asynccontextmanager
    async def lifespan(app):
        app.state.ubs = database.initialize(path)
        yield

    app = FastAPI(title="ProAPS · Demonstração", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    demo_sockets: set[WebSocket] = set()
    event_lock = asyncio.Lock()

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

    @app.get("/api/pacientes")
    def patients():
        patients = risk_engine.ordenar_fila(database.list_patients(path), database.list_slots(path))
        return {"ubs": app.state.ubs, "pacientes": patients}

    @app.get("/api/vagas")
    def slots():
        return {"vagas": database.list_slots(path)}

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

    @app.post("/api/chamadas/{chamada_id}/simular")
    async def simulate_call(chamada_id: str, simulation: contact.Simulation):
        async with event_lock:
            call, changed = await run_in_threadpool(contact.simulate, path, chamada_id, simulation.acao)
            if changed:
                await publish_event({
                    "event": "call_status_changed", "paciente_id": call["paciente_id"],
                    "chamada_id": chamada_id, "status_fluxo": call["status_fluxo"],
                })
        return {"chamada": call}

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
