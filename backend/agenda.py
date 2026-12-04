"""Alterações de reservas confirmadas pela equipe da UBS."""

import json
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, model_validator

from . import contact, database, messenger


class Change(BaseModel):
    chamada_id: contact.Name
    acao: Literal["remarcar", "cancelar"]
    nova_vaga_id: contact.Name | None = None

    @model_validator(mode="after")
    def validate_slot(self):
        if (self.acao == "remarcar") != (self.nova_vaga_id is not None):
            raise ValueError("Informe o novo horário somente para remarcação.")
        return self


def change_booking(path, slot_id, change: Change):
    with database.connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        slots = {slot["id"]: slot for slot in database.load_slots(connection, include_patient=True)}
        previous = slots.get(slot_id)
        if not previous or previous["chamada_editavel_id"] != change.chamada_id:
            raise HTTPException(409, "A reserva mudou ou a consulta já foi iniciada. Atualize a agenda.")

        patient_id = previous["paciente_id"]
        call_id = change.chamada_id
        status, _, priority = contact.patient_flow(connection, patient_id)
        (raw,) = connection.execute("SELECT dados FROM chamadas_live WHERE id = ?", (call_id,)).fetchone()
        summary = json.loads(raw)

        if change.acao == "remarcar":
            target = slots.get(change.nova_vaga_id)
            if not target or target["ocupada"] or target["modalidade"] != previous["modalidade"]:
                raise HTTPException(409, "Escolha um horário livre da mesma modalidade.")
            connection.execute("UPDATE reservas SET vaga_id = ? WHERE chamada_id = ?", (target["id"], call_id))
            new_slot = target["id"]
            notice = "Consulta remarcada pela equipe da UBS."
            action = "CONSULTA_REMARCADA"
        else:
            connection.execute("DELETE FROM reservas WHERE chamada_id = ?", (call_id,))
            new_slot = None
            status = contact.APPOINTMENT_CANCELLED
            summary.pop("jitsi_room", None)
            notice = "Consulta cancelada pela equipe da UBS. O horário foi liberado."
            action = "CONSULTA_CANCELADA"

        if summary.get("canal") == "mensageiro" and summary.get("opt_in_lgpd"):
            barrier = messenger.BARRIERS.get(summary.get("barreira_principal"))
            summary["resumo_curto_equipe"] = notice + (f" Barreira relatada: {barrier}." if barrier else "")
        summary.update(vaga_id=new_slot, motivo_roteamento=notice, atualizacao_agenda=notice)
        connection.execute("UPDATE chamadas_live SET dados = ? WHERE id = ?",
                           (json.dumps(summary, ensure_ascii=False), call_id))
        contact.save_flow(connection, patient_id, status, call_id, priority)
        if contact.whatsapp_message(connection, call_id):
            state = messenger.load_state(connection, call_id)
            state.update(etapa=messenger.CLOSED, motivo=notice, vaga_id=new_slot,
                         versao=state["versao"] + 1, ultima_resposta=None)
            connection.execute(
                """INSERT INTO conversas_mensageiro (chamada_id, dados) VALUES (?, ?)
                   ON CONFLICT(chamada_id) DO UPDATE SET dados = excluded.dados""",
                (call_id, json.dumps(state, ensure_ascii=False)),
            )
        contact.record_action(connection, patient_id, "ETAPA_4", "PROFISSIONAL_SAUDE", "Equipe da UBS",
                              action, {"chamada_id": call_id, "vaga_anterior_id": slot_id, "vaga_id": new_slot})
        return {"paciente_id": patient_id, "chamada_id": call_id, "status_fluxo": status, "vaga_id": new_slot}
