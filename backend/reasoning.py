"""Vincula as revisões da equipe às interpretações registradas no caso."""

import hashlib
import json
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, model_validator

from . import contact, database


class Decision(BaseModel):
    item: contact.Name
    revisao_anterior: int = Field(ge=0)
    decisao: Literal["aceitar", "editar", "rejeitar"]
    interpretacao_editada: contact.Note | None = None
    justificativa: contact.Note
    profissional_nome: contact.Name

    @model_validator(mode="after")
    def edited_text(self):
        if (self.decisao == "editar") != bool(self.interpretacao_editada):
            raise ValueError("Confira a interpretação editada.")
        return self


def trace(connection, patient_id):
    _, call_id, _ = contact.patient_flow(connection, patient_id)
    items, reviews, rules = [], {}, {}
    for event_id, instant, action, raw in connection.execute(
        "SELECT id,timestamp_utc,acao,detalhes_json FROM audit_logs WHERE paciente_id=? ORDER BY id", (patient_id,)
    ):
        detail = json.loads(raw or "{}") or {}
        if action == "REVISAO_INTERPRETACAO":
            reviews[detail["item"]] = dict(detail, id=event_id, instante=instant)
        elif detail.get("relato") and detail.get("acao_simulada"):
            items.append(dict(id=f"mensagem-{event_id}", origem=detail["origem"], canal="Mensageiro",
                              relato=detail["relato"], evidencia=" / ".join(detail.get("evidencias", [])) or detail["relato"],
                              interpretacao=detail.get("interpretacao") or detail["acao_simulada"],
                              regra=f'{detail["etapa_origem"]} → {detail["etapa_resultante"]} · {detail["acao_simulada"]} · {action}'))
        elif detail.get("chamada_id") == call_id and action in {
            "AGENDADO_TELECONSULTA", "AGENDADO_PRESENCIAL", "URGENCIA_SAMU_UPA", "ENCAMINHADO_ACS"
        }:
            rules[call_id] = action
    row = connection.execute("SELECT dados FROM chamadas_live WHERE id=?", (call_id,)).fetchone()
    call = json.loads(row[0] or "{}") if row else {}
    if call.get("opt_in_lgpd") and call.get("canal") != "mensageiro":
        speech = [t["message"] for t in call.get("transcript", []) if t["role"] == "user"]
        for highlight in call.get("trechos_destacados", []):
            quote = highlight["citacao_literal"]
            turn = next((t for t in speech if quote and quote in t), None)
            if turn:
                interpretation = highlight["categoria"]
                if interpretation == "barreira" and call.get("barreira_principal"):
                    interpretation += " · " + call["barreira_principal"]
                key = hashlib.sha256(json.dumps([call_id, turn, quote, interpretation]).encode()).hexdigest()
                items.append(dict(id=key, origem="IA de voz e linguagem", canal="Ligação", relato=turn,
                                  evidencia=quote, interpretacao=interpretation, regra=rules.get(call_id)))
    for item in items:
        item["revisao"] = reviews.get(item["id"])
    return items


def read(path, patient_id):
    with database.connect(path) as connection:
        connection.execute("BEGIN")
        return trace(connection, patient_id)


def review(path, patient_id, decision):
    with database.connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        item = next((i for i in trace(connection, patient_id) if i["id"] == decision.item), None)
        if not item:
            raise HTTPException(409, "A interpretação já não está disponível.")
        values = decision.model_dump()
        previous = item["revisao"] or {}
        if any(previous.get(k) != v for k, v in values.items()):
            if previous.get("id", 0) != decision.revisao_anterior:
                raise HTTPException(409, "Outra revisão foi registrada. Atualize a ficha.")
            contact.record_action(connection, patient_id, "REVISAO", "PROFISSIONAL_SAUDE", decision.profissional_nome,
                                  "REVISAO_INTERPRETACAO", dict(values, fonte={k:v for k,v in item.items() if k != "revisao"}))
        return trace(connection, patient_id)
