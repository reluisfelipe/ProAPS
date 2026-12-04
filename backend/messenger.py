"""Roteiro guiado e persistente do mensageiro sintético."""

import json
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, model_validator

from . import contact, database, safety_router


CONSENT = "consentimento"
ALARM = "sinais"
BARRIER = "barreira"
BOOKING = "agendamento"
CLOSED = "encerrado"
URGENT = "URGENCIA_SAMU_UPA"

BARRIERS = {
    "horario_trabalho": "Horário de trabalho",
    "transporte": "Dificuldade de transporte",
    "efeito_colateral": "Efeito colateral",
    "falta_insumo": "Faltou na farmácia",
    "duvida_uso": "Dúvida sobre o uso",
    "nenhuma": "Nenhuma dessas barreiras",
}
PROMPTS = {
    CONSENT: "Você confirma que é a pessoa do caso e autoriza conversar por aqui?",
    ALARM: "Neste cenário, você sente algum sinal forte agora, como aperto no peito ou falta de ar?",
    BARRIER: "O que dificultou continuar o acompanhamento ou retirar a medicação?",
    BOOKING: "Selecione um horário para confirmar com a UBS.",
}
NO_REPLY = "Sem resposta na ligação e no mensageiro."
REFUSED = "Recusa registrada. Contato automático encerrado. A equipe territorial pode avaliar o caso."
INCOMPLETE = "A resposta continuou incompleta após o pedido de esclarecimento. A equipe territorial vai revisar o caso."
NO_SLOT = "A agenda não tem vaga compatível. A equipe territorial vai acompanhar o caso."


class Reply(BaseModel):
    chamada_id: contact.Name
    versao: int = Field(ge=0)
    acao: Literal[
        "aceitar", "recusar", "sinal_alarme", "sem_sinal_alarme", "incompleta", "sem_resposta",
        "horario_trabalho", "transporte", "efeito_colateral", "falta_insumo", "duvida_uso", "nenhuma",
        "confirmar_vaga", "sem_vaga", "nao_posso_agendar",
    ]
    vaga_id: contact.Name | None = None

    @model_validator(mode="after")
    def require_slot(self):
        if (self.acao == "confirmar_vaga") != (self.vaga_id is not None):
            raise ValueError("Informe a vaga apenas na confirmação do agendamento.")
        return self


def load_state(connection, call_id):
    row = connection.execute("SELECT dados FROM conversas_mensageiro WHERE chamada_id = ?", (call_id,)).fetchone()
    return json.loads(row[0]) if row else {
        "versao": 0, "etapa": CONSENT, "mensagens": [], "esclarecimento": False,
        "opt_in": False, "barreira": None, "ofertadas": [], "motivo": None, "vaga_id": None,
        "ultima_resposta": None,
    }


def append(state, author, text):
    state["mensagens"].append({"autor": author, "texto": text})


def options(connection, state):
    if state["etapa"] != BOOKING:
        return []
    offered = set(state["ofertadas"])
    return [slot for slot in database.load_slots(connection) if slot["id"] in offered and not slot["ocupada"]]


def conversation(connection, patient_id, call_id, status, state, initial):
    if status != contact.WHATSAPP:
        state["etapa"] = CLOSED
        if state["motivo"] is None and status == contact.ACS:
            state["motivo"] = NO_REPLY
    return {
        "paciente_id": patient_id, "chamada_id": call_id, "status_fluxo": status, "versao": state["versao"],
        "etapa": state["etapa"], "mensagem_inicial": initial, "mensagens": state["mensagens"],
        "vagas": options(connection, state), "vaga_id": state["vaga_id"], "motivo": state["motivo"],
    }


def get(path, patient_id):
    with database.connect(path) as connection:
        connection.execute("BEGIN")
        status, call_id, _ = contact.patient_flow(connection, patient_id)
        initial = contact.whatsapp_message(connection, call_id)
        if not initial:
            return None
        return conversation(connection, patient_id, call_id, status, load_state(connection, call_id), initial)


def finish(connection, patient_id, call_id, state, status, reason, *, slot=None, refused=False):
    state["etapa"] = CLOSED
    state["motivo"] = reason
    allowed = state["opt_in"] and not refused
    summary = {
        "canal": "mensageiro",
        "opt_in_lgpd": allowed, "recusa_explicita": refused,
        "teleconsulta_bloqueada": status == URGENT,
        "paciente_respondeu": any(message["autor"] == "paciente" for message in state["mensagens"]),
        "barreira_principal": state["barreira"] if allowed else None,
        "motivo_roteamento": reason, "vaga_id": None,
        "resumo_curto_equipe": reason if allowed else None,
    }
    if allowed and state["barreira"]:
        summary["resumo_curto_equipe"] += f' Barreira relatada: {BARRIERS[state["barreira"]]}.'
    # A chave interna contém ":" e não pode ser usada nas rotas de conversa da ElevenLabs.
    connection.execute(
        "INSERT INTO chamadas_live (id, conversation_id, dados) VALUES (?, ?, NULL)",
        (call_id, "mensageiro:" + call_id),
    )
    if slot:
        database.reserve_slot(connection, patient_id, call_id, slot, summary)
        state["vaga_id"] = slot["id"]
    connection.execute("UPDATE chamadas_live SET dados = ? WHERE id = ?", (json.dumps(summary, ensure_ascii=False), call_id))
    return status


def advance(connection, patient_id, call_id, state, action, slot_id):
    stage = state["etapa"]
    if action == "sem_resposta":
        return finish(connection, patient_id, call_id, state, contact.ACS, NO_REPLY)
    if action == "recusar":
        append(state, "paciente", "Não autorizo continuar o contato.")
        contact.record_action(connection, patient_id, "ETAPA_3", "PACIENTE", "Paciente sintético", "OPT_OUT", {
            "chamada_id": call_id, "canal": "mensageiro",
        })
        return finish(connection, patient_id, call_id, state, contact.ACS, REFUSED, refused=True)
    if action == "sinal_alarme" and state["opt_in"]:
        append(state, "paciente", "Estou com aperto no peito e suor frio agora.")
        return finish(connection, patient_id, call_id, state, URGENT,
                      "Sinal de alarme no cenário. Agendamento bloqueado. Acione o fluxo de urgência SAMU / UPA.")
    if action == "incompleta" and stage != BOOKING:
        append(state, "paciente", "Não consigo informar.")
        if state["esclarecimento"]:
            return finish(connection, patient_id, call_id, state, contact.ACS, INCOMPLETE)
        state["esclarecimento"] = True
        append(state, "ubs", "Você pode esclarecer? " + PROMPTS[stage])
        return contact.WHATSAPP

    next_stage = None
    if stage == CONSENT and action == "aceitar":
        append(state, "paciente", "Sou a pessoa do caso e autorizo conversar.")
        state["opt_in"] = True
        contact.record_action(connection, patient_id, "ETAPA_3", "PACIENTE", "Paciente sintético", "CONSENTIMENTO_REGISTRADO", {
            "chamada_id": call_id, "canal": "mensageiro",
        })
        next_stage = ALARM
    elif stage == ALARM and action == "sem_sinal_alarme":
        append(state, "paciente", "Não tenho sinais de alarme neste cenário.")
        next_stage = BARRIER
    elif stage == BARRIER and action in BARRIERS:
        append(state, "paciente", BARRIERS[action])
        state["barreira"] = action
        (raw,) = connection.execute("SELECT dados FROM pacientes WHERE id = ?", (patient_id,)).fetchone()
        in_person = safety_router.requires_in_person(json.loads(raw))
        state["ofertadas"] = [
            slot["id"] for slot in database.load_slots(connection)
            if not slot["ocupada"] and (not in_person or slot["modalidade"] == "presencial")
        ]
        if not state["ofertadas"]:
            return finish(connection, patient_id, call_id, state, contact.ACS, NO_SLOT)
        next_stage = BOOKING
    elif stage == BOOKING and action == "confirmar_vaga":
        if slot_id not in state["ofertadas"]:
            raise HTTPException(409, "Selecione uma das vagas oferecidas pelo mensageiro.")
        slot = next((candidate for candidate in options(connection, state) if candidate["id"] == slot_id), None)
        if not slot:
            raise HTTPException(409, "Esta vaga foi ocupada. Confira os horários ainda disponíveis.")
        append(state, "paciente", f'Confirmo a vaga {slot_id}.')
        status = "AGENDADO_TELECONSULTA" if slot["modalidade"] == "teleconsulta" else "AGENDADO_PRESENCIAL"
        return finish(connection, patient_id, call_id, state, status,
                      "Vaga confirmada pelo mensageiro da UBS.", slot=slot)
    elif stage == BOOKING and action == "sem_vaga" and not options(connection, state):
        return finish(connection, patient_id, call_id, state, contact.ACS, NO_SLOT)
    elif stage == BOOKING and action == "nao_posso_agendar":
        append(state, "paciente", "Nenhum desses horários serve para mim.")
        return finish(connection, patient_id, call_id, state, contact.ACS,
                      "A pessoa não pôde confirmar os horários oferecidos. A equipe territorial vai acompanhar o caso.")
    if next_stage is None:
        raise HTTPException(409, "Esta resposta não pertence à etapa atual da conversa.")
    state.update(etapa=next_stage, esclarecimento=False)
    append(state, "ubs", PROMPTS[next_stage])
    return contact.WHATSAPP


def respond(path, call_id, action, *, patient_id=None, version=None, slot_id=None):
    with database.connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT paciente_id, status_fluxo, prioridade_equipe FROM fluxo_paciente WHERE chamada_id = ?", (call_id,),
        ).fetchone()
        if not row or (patient_id is not None and row[0] != patient_id):
            raise HTTPException(404, "Conversa da demonstração não encontrada.")
        patient_id, status, priority = row
        initial = contact.whatsapp_message(connection, call_id)
        if not initial:
            raise HTTPException(409, "Inicie o contato pelo mensageiro antes de responder.")
        state = load_state(connection, call_id)
        key = [action, slot_id]
        is_retry = version == state["versao"] - 1 and state["ultima_resposta"] == key
        legacy_retry = version is None and action == "sem_resposta" and status == contact.ACS
        if is_retry or legacy_retry:
            return conversation(connection, patient_id, call_id, status, state, initial), False
        if status != contact.WHATSAPP or (version is not None and version != state["versao"]):
            raise HTTPException(409, "A conversa foi atualizada. Confira a etapa atual antes de responder.")
        new_status = advance(connection, patient_id, call_id, state, action, slot_id)
        state.update(versao=state["versao"] + 1, ultima_resposta=key)
        connection.execute(
            """INSERT INTO conversas_mensageiro (chamada_id, dados) VALUES (?, ?)
               ON CONFLICT(chamada_id) DO UPDATE SET dados = excluded.dados""",
            (call_id, json.dumps(state, ensure_ascii=False)),
        )
        if new_status != status:
            contact.save_flow(connection, patient_id, new_status, call_id, priority)
        contact.record_action(connection, patient_id, "ETAPA_3", "REGRA_DETERMINISTICA", "Mensageiro demo",
                              "RESPOSTA_MENSAGEIRO" if new_status == status else new_status,
                              {"chamada_id": call_id, "acao_simulada": action, "vaga_id": state["vaga_id"]})
        return conversation(connection, patient_id, call_id, new_status, state, initial), True
