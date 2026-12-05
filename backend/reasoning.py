"""Vincula as revisões da equipe às interpretações registradas no caso."""

import hashlib
import json
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, model_validator

from . import contact, database
from .semantics import Interpretation, reading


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
    items, reviews, rules, snapshots = [], {}, {}, {}
    for event_id, instant, action, raw, evidence in connection.execute(
        """SELECT a.id, a.timestamp_utc, a.acao, a.detalhes_json, e.dados FROM audit_logs a
           LEFT JOIN evidencias_evento e ON e.evento_id=a.id WHERE a.paciente_id=? ORDER BY a.id""", (patient_id,)
    ):
        detail = json.loads(raw or "{}") or {}
        detail.update(json.loads(evidence or "{}"))
        if action == "REVISAO_INTERPRETACAO":
            decision = {key: value for key, value in detail.items() if key != "fonte"}
            reviews.setdefault(detail["item"], []).append(dict(decision, id=event_id, instante=instant))
            if detail.get("fonte"):
                snapshots[detail["item"]] = detail["fonte"]
        elif detail.get("relato") and detail.get("acao_simulada"):
            items.append(dict(id=f"mensagem-{event_id}", origem=detail["origem"], canal="Mensageiro",
                              leitura=detail.get("leitura"), relato=detail["relato"], evidencia=" / ".join(detail.get("evidencias", [])) or detail["relato"],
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
                                  evidencia=quote, interpretacao=interpretation, regra=rules.get(call_id),
                                  leitura=Interpretation(fato=interpretation, origem="modelo", evidencias=(quote,),
                                                         pergunta_pendente=None, acao_sugerida=None).model_dump(mode="json")))
    consultation = connection.execute("SELECT dados FROM consultas WHERE paciente_id=?", (patient_id,)).fetchone()
    if consultation:
        items.extend(json.loads(consultation[0]).get("leituras", []))
    active = {item["id"] for item in items}
    items.extend(item for key, item in snapshots.items() if key not in active)
    for item in items:
        history = reviews.get(item["id"], [])
        last = history[-1] if history else None
        item.update(historico=history, revisao=last, referencia_profissional=None)
        if last and last["decisao"] != "rejeitar":
            item["referencia_profissional"] = last["interpretacao_editada"] or item["interpretacao"]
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
                                  "REVISAO_INTERPRETACAO", dict(values, fonte={k: v for k, v in item.items()
                                          if k not in {"revisao", "historico", "referencia_profissional"}}
                                       if item["canal"] == "Ligação" else None))
        return trace(connection, patient_id)
