"""Conferência dos dados de pós-ligação com a transcrição e a agenda."""

import re
from datetime import date

from . import safety_router


CONDITIONAL_BOOKING = re.compile(r"\b(?:nao|mas|se|so que|cancel\w*|depois que|quando eu|assim que|outro horario|outro dia)\b")


def collected_results(conversation):
    analysis = conversation.get("analysis")
    if not isinstance(analysis, dict):
        return {}
    results = analysis.get("data_collection_results")
    return results if isinstance(results, dict) else {}


def collected_value(conversation, key):
    item = collected_results(conversation).get(key)
    return item.get("value") if isinstance(item, dict) else None


def collection(conversation):
    fields = {}
    for key, entry in collected_results(conversation).items():
        if not key.startswith("proaps_") or not isinstance(entry, dict):
            continue
        value = entry.get("value")
        fields[key] = value.strip() if isinstance(value, str) and len(value) <= 1200 else ""
    return fields


def spoken(text):
    text = re.sub(r"\[[^\]]*\]", "", safety_router.canonical(text))
    return " ".join(text.split()).strip(" .!?;,")


def exchanges(turns):
    meaningful = [(index, turn) for index, turn in enumerate(turns) if spoken(turn["message"])]
    return [
        (index, question["message"], answer["message"])
        for (_, question), (index, answer) in zip(meaningful, meaningful[1:])
        if question["role"] == "agent" and answer["role"] == "user"
    ]


def changed_booking(reply):
    return bool(safety_router.BOOKING_NO.search(reply)) or any(
        term in reply for term in ("pode cancelar", "cancela a", "mudei de ideia", "prefiro outro", "nao quero esse horario")
    )


def booking_matches(turns, fields, slot, offered):
    if not slot:
        return False
    question = spoken(fields.get("proaps_pergunta_vaga", ""))
    answer = spoken(fields.get("proaps_aceite_vaga", ""))
    if not question or not answer or not safety_router.BOOKING_QUESTION.search(question):
        return False
    day, hour, mode = (fields.get(key) for key in ("proaps_dia_vaga", "proaps_hora_vaga", "proaps_modalidade_vaga"))
    matching = [candidate["id"] for candidate in offered if (
        day in (date.fromisoformat(candidate["dia"]).strftime("%d/%m"), candidate["dia"][-2:])
        and hour == candidate["hora"] and mode == candidate["modalidade"]
    )]
    if matching != [slot["id"]]:
        return False
    booking_exchanges = [
        (index, agent, reply) for index, agent, reply in exchanges(turns)
        if "?" in agent and safety_router.BOOKING_QUESTION.search(spoken(agent))
    ]
    if not booking_exchanges:
        return False
    answer_index, agent, reply = booking_exchanges[-1]
    final_question = re.split(r"[.!]\s+", agent.strip())[-1]
    return (
        question in (spoken(agent), spoken(final_question)) and "?" not in reply
        and spoken(reply) == answer and not CONDITIONAL_BOOKING.search(answer) and not changed_booking(answer)
        and agent.count("?") == 1 and "ou" not in question.split()
        and not any(changed_booking(spoken(turn["message"]))
                    for turn in turns[answer_index + 1:] if turn["role"] == "user")
    )
