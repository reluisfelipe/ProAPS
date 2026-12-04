"""Estado persistente da revisão e da chamada sintética."""

import json
import sqlite3
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, Field, StringConstraints, model_validator

from .database import connect, load_patients, load_slots, store_audio
from .risk_engine import ordenar_fila


PENDING = "ESTRATIFICADO"
APPROVED = "APROVADO_DISPARO"
WHATSAPP = "FALLBACK_WHATSAPP"
ACS = "ENCAMINHADO_ACS"
PAUSED = "PAUSADO_EQUIPE"
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
OptionalNote = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class Approval(BaseModel):
    acao: Literal["aprovar_ligacao"]
    profissional_nome: Name
    profissional_registro: Name
    observacao_territorial: OptionalNote | None = None


class Review(BaseModel):
    acao: Literal["pausar", "enviar_acs", "reclassificar"]
    justificativa: Note
    profissional_nome: Name
    nova_prioridade: float | None = Field(default=None, ge=0, le=110, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_priority(self):
        if (self.acao == "reclassificar") != (self.nova_prioridade is not None):
            raise ValueError("Informe nova_prioridade apenas na reclassificação.")
        return self


class Simulation(BaseModel):
    acao: Literal["nao_atendeu", "sem_resposta"]


def patient_flow(connection, patient_id):
    record = connection.execute(
        """SELECT COALESCE(status_fluxo, ?), chamada_id, prioridade_equipe
           FROM fila_territorial f LEFT JOIN fluxo_paciente fl ON fl.paciente_id = f.paciente_id WHERE f.paciente_id = ?""",
        (PENDING, patient_id),
    ).fetchone()
    if record is None:
        raise HTTPException(404, "Caso sintético não encontrado.")
    return record


def save_flow(connection, patient_id, status, call_id, priority):
    connection.execute(
        """INSERT INTO fluxo_paciente (paciente_id, status_fluxo, chamada_id, prioridade_equipe)
           VALUES (?, ?, ?, ?)
           ON CONFLICT (paciente_id) DO UPDATE SET status_fluxo = excluded.status_fluxo,
               chamada_id = excluded.chamada_id, prioridade_equipe = excluded.prioridade_equipe""",
        (patient_id, status, call_id, priority),
    )


def record_action(connection, patient_id, step, actor_type, actor, action, details, sanitized=None):
    connection.execute(
        """INSERT INTO audit_logs (paciente_id, etapa, tipo_ator, identificacao_ator, acao,
                                  detalhes_json, pii_sanitizado_antes_llm)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (patient_id, step, actor_type, actor, action, json.dumps(details, ensure_ascii=False), sanitized),
    )


def approve(path, patient_id, approval):
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        status, call_id, priority = patient_flow(connection, patient_id)
        if status == APPROVED:
            return {"paciente_id": patient_id, "status_fluxo": status, "chamada_id": call_id}, False
        if status != PENDING:
            raise HTTPException(409, "O caso não está aguardando aprovação.")

        queue = ordenar_fila(load_patients(connection), load_slots(connection))
        patient = next(item for item in queue if item["id"] == patient_id)
        if not patient["estratificacao"]["elegivel_semana_atual"]:
            raise HTTPException(409, "O caso está fora da capacidade atual. Revise a prioridade ou a agenda.")
        call_id = uuid4().hex
        save_flow(connection, patient_id, APPROVED, call_id, priority)
        record_action(
            connection, patient_id, "ETAPA_2", "PROFISSIONAL_SAUDE", approval.profissional_nome,
            "APROVACAO_BUSCA_ATIVA", {
                "profissional_registro": approval.profissional_registro,
                "observacao_territorial": approval.observacao_territorial or None,
                "chamada_id": call_id,
            },
        )
        return {"paciente_id": patient_id, "status_fluxo": APPROVED, "chamada_id": call_id}, True


def review(path, patient_id, decision):
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        status, call_id, priority = patient_flow(connection, patient_id)
        if decision.acao == "reclassificar":
            if priority == decision.nova_prioridade:
                return {"paciente_id": patient_id, "status_fluxo": status}
            priority = decision.nova_prioridade
        else:
            final_status = PAUSED if decision.acao == "pausar" else ACS
            if status == final_status:
                return {"paciente_id": patient_id, "status_fluxo": status}
            if status != PENDING:
                raise HTTPException(409, "A ação exige um caso aguardando revisão.")
            status = final_status

        save_flow(connection, patient_id, status, call_id, priority)
        record_action(
            connection, patient_id, "ETAPA_2", "PROFISSIONAL_SAUDE", decision.profissional_nome,
            {"pausar": "PAUSA_BUSCA_ATIVA", "enviar_acs": "ENCAMINHAMENTO_ACS",
             "reclassificar": "RECLASSIFICACAO_PRIORIDADE"}[decision.acao],
            {"justificativa": decision.justificativa, "nova_prioridade": decision.nova_prioridade},
        )
        return {"paciente_id": patient_id, "status_fluxo": status}


def call_response(patient_id, call_id, status):
    return {
        "id": call_id, "paciente_id": patient_id, "status_fluxo": status,
        "conversation_id": None, "opt_in_lgpd": None, "recusa_explicita": False,
        "resumo_curto_equipe": None, "audio_url": None, "transcript": [],
        "trechos_destacados": [], "vaga_id": None, "teleconsulta_bloqueada": False,
    }


def current_call(path, patient_id):
    with connect(path) as connection:
        status, call_id, _ = patient_flow(connection, patient_id)
        if not call_id:
            return {"chamada": None}
        live = connection.execute("SELECT conversation_id, dados FROM chamadas_live WHERE id = ?", (call_id,)).fetchone()
        call = call_response(patient_id, call_id, status)
        if live:
            data = json.loads(live[1] or "{}")
            data.pop("vagas_ofertadas", None)
            call.update(data, conversation_id=live[0])
        if status == WHATSAPP:
            call["mensagem_whatsapp"] = whatsapp_message(connection, call_id)
        return {"chamada": call}


def whatsapp_message(connection, call_id):
    row = connection.execute(
        "SELECT mensagem, audio_id FROM whatsapp_demo WHERE chamada_id = ?", (call_id,),
    ).fetchone()
    if not row:
        return None
    message, audio_id = row
    return {"texto": message, "audio_url": f"/api/audio/{audio_id}" if audio_id else None}


def save_whatsapp_audio(path, call_id, media_id, audio):
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        changed = connection.execute(
            """UPDATE whatsapp_demo SET audio_id = ? WHERE chamada_id = ?
               AND audio_id IS NULL
               AND EXISTS (SELECT 1 FROM fluxo_paciente WHERE chamada_id = ? AND status_fluxo = ?)""",
            (media_id, call_id, call_id, WHATSAPP),
        ).rowcount
        if changed and audio:
            store_audio(connection, media_id, audio)
        return bool(changed)


def simulate(path, call_id, action, ubs):
    expected, target = (APPROVED, WHATSAPP) if action == "nao_atendeu" else (WHATSAPP, ACS)
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT paciente_id, status_fluxo FROM fluxo_paciente WHERE chamada_id = ?", (call_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Chamada da demonstração não encontrada.")
        patient_id, status = row
        if status not in {expected, target}:
            raise HTTPException(409, "A simulação não corresponde à etapa atual da chamada.")

        changed = status != target
        if changed:
            connection.execute("UPDATE fluxo_paciente SET status_fluxo = ? WHERE chamada_id = ?", (target, call_id))
            record_action(
                connection, patient_id, "ETAPA_3", "REGRA_DETERMINISTICA", "Simulação ProAPS",
                target, {"chamada_id": call_id, "acao_simulada": action},
            )
            if target == WHATSAPP:
                text = f"Olá, aqui é da {ubs}. Tentamos ligar há pouco sobre seu acompanhamento. Podemos conversar por aqui?"
                connection.execute(
                    "INSERT INTO whatsapp_demo (chamada_id, mensagem) VALUES (?, ?)", (call_id, text),
                )

        result = call_response(patient_id, call_id, target)
        if target == WHATSAPP:
            result["mensagem_whatsapp"] = whatsapp_message(connection, call_id)
        return result, changed


def audit(path, patient_id):
    with connect(path) as connection:
        patient_flow(connection, patient_id)
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """SELECT id, timestamp_utc, paciente_id, etapa, tipo_ator, identificacao_ator,
                      acao, pii_sanitizado_antes_llm, detalhes_json
               FROM audit_logs WHERE paciente_id = ? ORDER BY timestamp_utc, id""",
            (patient_id,),
        )
        entries = [dict(row) for row in rows]
    for entry in entries:
        entry["detalhes"] = json.loads(entry.pop("detalhes_json") or "null")
        pii = entry["pii_sanitizado_antes_llm"]
        if pii is not None:
            entry["pii_sanitizado_antes_llm"] = bool(pii)
    return {"audit_logs": entries}
