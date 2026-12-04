"""Conferência dos dados de pós-ligação com a transcrição e a agenda."""

import re
from datetime import date

from . import safety_router


def collection(conversation):
    analysis = conversation.get("analysis")
    if not isinstance(analysis, dict):
        return {}
    results = analysis.get("data_collection_results")
    if not isinstance(results, dict):
        return {}
    fields = {}
    for key, entry in results.items():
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


def positive(reply):
    reply = safety_router.without_opening_interjection(reply)
    return not re.search(r"\bnao\b", reply) and (
        bool(safety_router.AFFIRMATION.search(reply) or safety_router.IDENTITY_YES.search(reply))
        or reply in {"ok", "ta bom", "tudo bem", "claro", "aceito", "permito", "combinado", "ta falando com ele", "ta falando com ela"}
    )


def booking_positive(reply):
    accepted = {"sim", "pode", "pode sim", "pode ser", "ta bom", "ok", "isso mesmo", "confirmo", "aceito", "combinado"}
    if reply in accepted or reply in {"sim, confirmo", "sim confirmo"}:
        return True
    affirmation, _, comment = reply.partition(", ")
    if affirmation in accepted and comment in {"esse horario e bom", "esse horario serve", "esse horario funciona", "obrigado", "obrigada"}:
        return True
    return (
        reply.startswith(("pode marcar", "pode agendar", "sim, pode marcar"))
        and not re.search(r"\b(?:nao|mas|outro|outra)\b", reply)
    )


def changed_booking(reply):
    return bool(safety_router.BOOKING_NO.search(reply)) or any(
        term in reply for term in ("pode cancelar", "cancela a", "mudei de ideia", "prefiro outro", "nao quero esse horario")
    )


def authorized(turns, fields):
    identity = spoken(fields.get("proaps_identidade", ""))
    permission = spoken(fields.get("proaps_autorizacao", ""))
    if not identity or not permission:
        return False
    identity_confirmed = False
    permission_confirmed = False
    for _, question, reply in exchanges(turns):
        question = spoken(question)
        reply_is_question = "?" in reply
        reply = spoken(reply)
        intent = safety_router.without_opening_interjection(reply)
        if intent.startswith(("prefiro nao falar", "quero encerrar")):
            return False
        if safety_router.PERMISSION.search(question):
            if intent.startswith(("nao", "agora nao", "prefiro nao", "quero encerrar")):
                return False
            if identity_confirmed and not reply_is_question and reply == permission and positive(reply):
                permission_confirmed = True
        elif safety_router.IDENTITY.search(question) and not reply_is_question and reply == identity and positive(reply):
            identity_confirmed = True
    return permission_confirmed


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
        and spoken(reply) == answer and booking_positive(answer)
        and agent.count("?") == 1 and "ou" not in question.split()
        and not any(changed_booking(spoken(turn["message"]))
                    for turn in turns[answer_index + 1:] if turn["role"] == "user")
    )
