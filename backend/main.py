import base64
import binascii
import os
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from secrets import compare_digest
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

from . import database, synthetic_csv
from .settings import CSV_EXAMPLE, DATA_DIR, FRONTEND_DIR, demo_credentials


READ_CREDENTIALS = object()
MAX_CSV_BYTES = 16 * 1024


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


def create_app(*, db_path=None, credentials=READ_CREDENTIALS):
    path = Path(db_path or os.getenv("PROAPS_DB_PATH") or DATA_DIR / "proaps.db")
    if credentials is READ_CREDENTIALS:
        credentials = demo_credentials()

    @asynccontextmanager
    async def lifespan(app):
        app.state.ubs = database.initialize(path)
        yield

    app = FastAPI(title="ProAPS · Demonstração", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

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

    @app.get("/api/pacientes")
    def patients():
        return {"ubs": app.state.ubs, "pacientes": database.list_patients(path)}

    @app.get("/api/vagas")
    def slots():
        return {"vagas": database.list_slots(path)}

    @app.get("/api/acs/visitas")
    def acs_visits():
        return {"visitas": database.list_acs_visits(path)}

    @app.post("/api/acs/visitas")
    def schedule_visit(schedule: AcsSchedule):
        try:
            visit = database.schedule_acs_visit(
                path, schedule.encaminhamento_id, schedule.paciente_id,
                schedule.motivo, schedule.dia.isoformat(), schedule.hora,
            )
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        if visit is None:
            raise HTTPException(404, "Paciente sintético não encontrado.")
        return {"visita": visit}

    @app.post("/api/acs/visitas/{visit_id}/realizar")
    def complete_visit(visit_id: str):
        visit = database.complete_acs_visit(path, visit_id)
        if visit is None:
            raise HTTPException(404, "Visita agendada não encontrada.")
        return {"visita": visit}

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
