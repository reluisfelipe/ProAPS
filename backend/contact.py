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
APPOINTMENT_CANCELLED = "CONSULTA_CANCELADA"
NO_REPLY = "Sem resposta na ligação e no mensageiro."
INCOMPLETE = "A resposta continuou incompleta após o pedido de esclarecimento. A equipe territorial vai revisar o caso."
ROBOT_INTRO = (
    "Olá! Nesta simulação do ProAPS, sou um robô que representa a Secretaria Municipal de Saúde. "
    "Nunca vou pedir dados bancários, Pix, dinheiro ou qualquer informação financeira, "
    "nem outros dados pessoais sensíveis. "
)
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
OptionalNote = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]

CALL_BARRIER_NOTICES = {
    "horario_trabalho": (
        "Barreira de acesso por falta de tempo",
        "Verifique com o paciente horários alternativos ou a possibilidade de agendar o atendimento ou a retirada.",
    ),
    "transporte": (
        "Dificuldade de transporte",
        "Verifique com o paciente opções de atendimento acessíveis a partir do endereço dele.",
    ),
    "efeito_colateral": (
        "Possível efeito colateral relatado",
        "Peça à equipe responsável que revise o relato com o paciente.",
    ),
    "falta_insumo": (
        "Dificuldade para obter medicamento ou insumo",
        "Confira a disponibilidade com a unidade e combine com o paciente como acompanhar a pendência.",
    ),
    "duvida_uso": (
        "Dúvida sobre o uso do medicamento",
        "Combine um contato com a equipe responsável para esclarecer a dúvida.",
    ),
}


class Approval(BaseModel):
    acao: Literal["aprovar_ligacao", "retomar_ligacao"]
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


def clinical_details(action, details):
    keys = {"relato", "evidencias", "leitura", "fonte", "interpretacao_editada"}
    if action in {"REVISAO_INTERPRETACAO", "REVISAO_PENDENCIA"}:
        keys.update(("justificativa", "pendencia"))
    return {k: v for k, v in (details or {}).items() if k in keys}


def record_action(connection, patient_id, step, actor_type, actor, action, details, sanitized=None):
    evidence = clinical_details(action, details)
    metadata = {k: v for k, v in details.items() if k not in evidence} if details else details
    event = connection.execute(
        """INSERT INTO audit_logs (paciente_id, etapa, tipo_ator, identificacao_ator, acao,
                                  detalhes_json, pii_sanitizado_antes_llm)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (patient_id, step, actor_type, actor, action, json.dumps(metadata, ensure_ascii=False), sanitized),
    )
    if any(evidence.values()):
        connection.execute("INSERT INTO evidencias_evento (evento_id, dados) VALUES (?, ?)",
                           (event.lastrowid, json.dumps(evidence, ensure_ascii=False)))


def can_retry_phone(connection, status, call_id, summary):
    if status == WHATSAPP:
        # Ensaios antigos sem vaga continuam sem acesso à ligação até serem concluídos.
        return connection.execute(
            "SELECT 1 FROM conversas_mensageiro WHERE chamada_id = ? AND json_extract(dados, '$.ensaio_sem_vaga')",
            (call_id,),
        ).fetchone() is None
    return (
        summary.get("canal") == "mensageiro"
        and (status == APPOINTMENT_CANCELLED or status == ACS and summary.get("motivo_roteamento") in {NO_REPLY, INCOMPLETE})
        and connection.execute("SELECT 1 FROM visitas_acs WHERE id = ?", (call_id,)).fetchone() is None
    )


def approve(path, patient_id, approval):
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        status, call_id, priority = patient_flow(connection, patient_id)
        if status == APPROVED:
            return {"paciente_id": patient_id, "status_fluxo": status, "chamada_id": call_id}, False
        retry = approval.acao == "retomar_ligacao"
        if retry:
            row = connection.execute("SELECT dados FROM chamadas_live WHERE id = ?", (call_id,)).fetchone()
            summary = json.loads(row[0] or "{}") if row else {}
            if not can_retry_phone(connection, status, call_id, summary):
                raise HTTPException(409, "O caso não permite uma nova tentativa de ligação nesta etapa.")
        elif status != PENDING:
            raise HTTPException(409, "O caso não está aguardando aprovação.")

        # O mensageiro já ocupa um lugar na capacidade de contatos. Trocar seu canal não ocupa outro.
        if status != WHATSAPP:
            patients = load_patients(connection)
            patient = next(item for item in patients if item["id"] == patient_id)
            patient["status_fluxo"] = PENDING
            ordenar_fila(patients, load_slots(connection))
            if not patient["estratificacao"]["elegivel_semana_atual"]:
                raise HTTPException(409, "O caso está fora da capacidade atual. Revise a prioridade ou a agenda.")
        if retry:
            connection.execute("DELETE FROM chamadas_live WHERE id = ? AND conversation_id = ?",
                               (call_id, "mensageiro:" + call_id))
        else:
            call_id = uuid4().hex
        save_flow(connection, patient_id, APPROVED, call_id, priority)
        record_action(
            connection, patient_id, "ETAPA_2", "PROFISSIONAL_SAUDE", approval.profissional_nome,
            "RETOMADA_LIGACAO" if retry else "APROVACAO_BUSCA_ATIVA", {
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
        "trechos_destacados": [], "vaga_id": None, "teleconsulta_bloqueada": False, "aviso_ligacao": None,
    }


def call_barrier_notice(call):
    if call["opt_in_lgpd"] is not True or call["recusa_explicita"] or call.get("canal") == "mensageiro":
        return None
    notice = CALL_BARRIER_NOTICES.get(call.get("barreira_principal"))
    if notice is None:
        return None
    title, support = notice
    report = next((item["citacao_literal"] for item in call["trechos_destacados"] if item["categoria"] == "barreira"), None)
    return {"titulo": title, "relato": report, "sugestao_apoio": support}


def current_call(path, patient_id):
    with connect(path) as connection:
        status, call_id, _ = patient_flow(connection, patient_id)
        if not call_id:
            return {"chamada": None}
        live = connection.execute("SELECT conversation_id, dados FROM chamadas_live WHERE id = ?", (call_id,)).fetchone()
        call = call_response(patient_id, call_id, status)
        data = json.loads(live[1] or "{}") if live else {}
        if live:
            data.pop("vagas_ofertadas", None)
            call.update(data, conversation_id=None if data.get("canal") == "mensageiro" else live[0])
            call["aviso_ligacao"] = call_barrier_notice(call)
        if can_retry_phone(connection, status, call_id, data):
            call["pode_retomar_ligacao"] = True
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


def save_whatsapp_audio(path, call_id, message, media_id, audio):
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        changed = connection.execute(
            """UPDATE whatsapp_demo SET audio_id = ? WHERE chamada_id = ?
               AND mensagem = ? AND audio_id IS NULL
               AND EXISTS (SELECT 1 FROM fluxo_paciente WHERE chamada_id = ? AND status_fluxo = ?)""",
            (media_id, call_id, message, call_id, WHATSAPP),
        ).rowcount
        if changed and audio:
            store_audio(connection, media_id, audio)
        return bool(changed)


def start_messenger(path, call_id, ubs):
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT paciente_id, status_fluxo FROM fluxo_paciente WHERE chamada_id = ?", (call_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Chamada da demonstração não encontrada.")
        patient_id, status = row
        if status not in {APPROVED, WHATSAPP}:
            raise HTTPException(409, "A simulação não corresponde à etapa atual da chamada.")

        text = (ROBOT_INTRO + f"Tentamos ligar há pouco pela {ubs}. "
                "Você confirma que é a pessoa do caso e autoriza conversar sobre seu acompanhamento por aqui?")
        changed = status == APPROVED
        if changed:
            connection.execute("UPDATE fluxo_paciente SET status_fluxo = ? WHERE chamada_id = ?", (WHATSAPP, call_id))
            record_action(
                connection, patient_id, "ETAPA_3", "REGRA_DETERMINISTICA", "Simulação ProAPS",
                WHATSAPP, {"chamada_id": call_id, "acao_simulada": "nao_atendeu"},
            )
            initial = connection.execute(
                "INSERT OR IGNORE INTO whatsapp_demo (chamada_id, mensagem) VALUES (?, ?)", (call_id, text),
            )
            if not initial.rowcount:
                row = connection.execute("SELECT dados FROM conversas_mensageiro WHERE chamada_id = ?", (call_id,)).fetchone()
                if row:
                    history = json.loads(row[0])
                    history["mensagens"].append({"autor": "ubs", "texto": "Nova tentativa de contato. " + text})
                    history.update(
                        etapa="consentimento", versao=history["versao"] + 1, esclarecimento=False,
                        opt_in=False, barreira=None, ofertadas=[], motivo=None, vaga_id=None, ultima_resposta=None,
                    )
                    connection.execute("UPDATE conversas_mensageiro SET dados = ? WHERE chamada_id = ?",
                                       (json.dumps(history, ensure_ascii=False), call_id))

        connection.execute(
            """UPDATE whatsapp_demo SET mensagem = ?, audio_id = NULL
               WHERE chamada_id = ? AND mensagem <> ? AND (? OR audio_id IS NULL)""",
            (text, call_id, text, changed),
        )
        result = call_response(patient_id, call_id, WHATSAPP)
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
        if isinstance(entry["detalhes"], dict):
            for key in clinical_details(entry["acao"], entry["detalhes"]):
                del entry["detalhes"][key]
        pii = entry["pii_sanitizado_antes_llm"]
        if pii is not None:
            entry["pii_sanitizado_antes_llm"] = bool(pii)
    return {"audit_logs": entries}
