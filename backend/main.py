import base64
import binascii
import os
from contextlib import asynccontextmanager
from pathlib import Path
from secrets import compare_digest

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import database, synthetic_csv, territorial_csv, ubs_auth
from .settings import CSV_EXAMPLE, DATA_DIR, FRONTEND_DIR, demo_credentials


READ_CREDENTIALS = object()
MAX_CSV_BYTES = 16 * 1024
MAX_TERRITORIAL_BYTES = 256 * 1024
PUBLIC_SESSION_ROUTES = frozenset({"/api/login", "/api/logout", "/api/sessao"})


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


def import_territorial(path, payload):
    if payload.removeprefix(b"\xef\xbb\xbf").startswith(synthetic_csv.MARKER[0].encode("utf-8")):
        rows = synthetic_csv.parse(payload)
        result = database.save_import(path, rows)
        return {"pacientes": result["pacientes"], "doses": result["novas_doses"], "mapeamento": "regras"}
    patients, method = territorial_csv.parse(payload, database.demo_seed()["pacientes"])
    return dict(database.save_territorial_import(path, patients), mapeamento=method)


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
    if credentials is READ_CREDENTIALS:
        credentials = demo_credentials()

    @asynccontextmanager
    async def lifespan(app):
        app.state.ubs = database.initialize(path)
        yield

    app = FastAPI(title="ProAPS · Demonstração", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    ubs_auth.register_routes(app, path)

    @app.middleware("http")
    async def demo_access(request, call_next):
        route = request.url.path
        protected = route.startswith("/api/") and route not in PUBLIC_SESSION_ROUTES
        if protected and (route != "/api/health" or credentials):
            basic = credentials and valid_credentials(request.headers.get("authorization", ""), credentials)
            if not basic and not await run_in_threadpool(ubs_auth.authenticated, path, request):
                response = JSONResponse({"detail": "Entre com as credenciais da UBS."}, status_code=401)
            else:
                response = await call_next(request)
        else:
            response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/api/health")
    def health():
        return {"status": "ok", "modo": "sintetico"}

    @app.get("/api/pacientes")
    def patients():
        return {"ubs": app.state.ubs, "pacientes": database.list_patients(path)}

    @app.get("/api/vagas")
    def slots():
        return {"vagas": database.list_slots(path)}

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
        return Response(
            territorial_csv.example(database.demo_seed()["pacientes"]),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="proaps-fila-sintetica.csv"'},
        )

    @app.post("/api/importacoes/territorial")
    async def territorial_import(request: Request):
        payload = await read_csv(request, MAX_TERRITORIAL_BYTES, "O CSV sintético ultrapassa 256 KB.")
        try:
            return await run_in_threadpool(import_territorial, path, payload)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/")
    @app.get("/login")
    @app.get("/inicio")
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
