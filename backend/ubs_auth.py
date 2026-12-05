import hashlib
import os
from secrets import compare_digest, token_urlsafe
import time

from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.requests import HTTPConnection

from . import database


COOKIE = "proaps_ubs_session"
SESSION_SECONDS = 8 * 60 * 60
SALT = b"proaps-jardim-do-pequi-demo-v1"
DEMO_DIGEST = bytes.fromhex("72bdc0d29d0519f0b488f47428104bc249a81b9a6e10be66fbf5e3235b7cb521")


class Login(BaseModel):
    usuario: str = Field(min_length=1, max_length=80)
    senha: str = Field(min_length=1, max_length=256)


def password_digest(password: str):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), SALT, 120_000)


def session_hash(request: HTTPConnection):
    token = request.cookies.get(COOKIE, "")
    if len(token) != 43 or not token.isascii():
        return None
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def authenticated(path, request: HTTPConnection):
    digest = session_hash(request)
    return digest is not None and database.active_ubs_session(path, digest, int(time.time()))


def register_routes(app: FastAPI, path, credentials, *, hosted, public_demo):
    username = os.getenv("PROAPS_UBS_USER")
    password = os.getenv("PROAPS_UBS_PASSWORD")
    if bool(username) != bool(password):
        raise RuntimeError("Configure PROAPS_UBS_USER e PROAPS_UBS_PASSWORD juntos.")
    if not username and credentials:
        username, password = credentials
    if hosted and not username:
        raise RuntimeError("O portal hospedado exige credenciais próprias da demonstração.")
    username = username or "jardimdopequi"
    expected = password_digest(password) if password else DEMO_DIGEST
    if hosted and username == "jardimdopequi" and compare_digest(expected, DEMO_DIGEST):
        raise RuntimeError("Use uma credencial da equipe para hospedar a demonstração.")

    @app.get("/api/sessao")
    def session(request: Request):
        active = authenticated(path, request)
        if public_demo:
            return {"autenticada": active, "publica": True, "ubs": app.state.ubs}
        return {"autenticada": active, "ubs": app.state.ubs if active else None}

    @app.post("/api/login")
    def login(body: Login, request: Request, response: Response):
        user_matches = compare_digest(body.usuario.strip().encode("utf-8"), username.encode("utf-8"))
        password_matches = compare_digest(password_digest(body.senha), expected)
        if not (user_matches and password_matches):
            raise HTTPException(401, "Usuário ou senha inválidos.")

        token = token_urlsafe(32)
        digest = hashlib.sha256(token.encode("ascii")).hexdigest()
        now = int(time.time())
        database.create_ubs_session(path, digest, now, now + SESSION_SECONDS, session_hash(request))
        secure = request.url.scheme == "https" or hosted
        response.set_cookie(
            COOKIE, token, max_age=SESSION_SECONDS, httponly=True, secure=secure, samesite="lax", path="/",
        )
        return {"autenticada": True, "ubs": app.state.ubs}

    @app.post("/api/logout", status_code=204)
    def logout(request: Request):
        digest = session_hash(request)
        if digest:
            database.delete_ubs_session(path, digest)
        response = Response(status_code=204)
        response.delete_cookie(COOKIE, path="/")
        return response
