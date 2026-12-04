"""Admissão de convidados na sala de teleconsulta da demonstração."""

from time import time
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, StringConstraints

from . import database


RoomCode = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]
LEASE_SECONDS = 18


class Invite(BaseModel):
    convite: RoomCode


class HostState(BaseModel):
    sessao: RoomCode
    estado: Literal["abrir", "renovar", "encerrar"]


def room(connection, call_id):
    return connection.execute(
        """SELECT f.status_fluxo, t.sessao, t.expira_em, t.encerrada
           FROM fluxo_paciente f
           JOIN chamadas_live c ON c.id = f.chamada_id
           LEFT JOIN teleconsulta_salas t ON t.chamada_id = c.id
           WHERE c.id = ? AND json_extract(c.dados, '$.jitsi_room') = ?""",
        (call_id, "proaps-demo-" + call_id),
    ).fetchone()


def guest_state(path, call_id):
    with database.connect(path) as connection:
        current = room(connection, call_id)
    if current is None:
        raise HTTPException(404, "Convite de teleconsulta indisponível.")
    flow, _, expires, closed = current
    if closed or flow != "AGENDADO_TELECONSULTA":
        return {"estado": "encerrada"}
    if expires and time() < expires:
        return {"estado": "aberta", "sala": "proaps-demo-" + call_id}
    return {"estado": "aguardando"}


def set_host_state(path, call_id, update):
    with database.connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        current = room(connection, call_id)
        if current is None:
            raise HTTPException(404, "Convite de teleconsulta indisponível.")
        flow, owner, expires, closed = current
        if update.estado == "encerrar":
            if owner == update.sessao or owner is None:
                connection.execute(
                    """INSERT INTO teleconsulta_salas (chamada_id, sessao, expira_em, encerrada)
                       VALUES (?, ?, 0, 1)
                       ON CONFLICT(chamada_id) DO UPDATE SET expira_em = 0, encerrada = 1""",
                    (call_id, update.sessao),
                )
            return
        now = int(time())
        if flow != "AGENDADO_TELECONSULTA" or (owner == update.sessao and closed):
            raise HTTPException(409, "A sessão da teleconsulta foi encerrada.")
        if update.estado == "renovar" and owner != update.sessao:
            raise HTTPException(409, "Esta equipe não controla mais a sala.")
        if owner and owner != update.sessao and expires > now and not closed:
            raise HTTPException(409, "A equipe já está atendendo nesta sala.")
        connection.execute(
            """INSERT INTO teleconsulta_salas (chamada_id, sessao, expira_em, encerrada) VALUES (?, ?, ?, 0)
               ON CONFLICT(chamada_id) DO UPDATE SET
                   sessao = excluded.sessao, expira_em = excluded.expira_em, encerrada = 0""",
            (call_id, update.sessao, now + LEASE_SECONDS),
        )
