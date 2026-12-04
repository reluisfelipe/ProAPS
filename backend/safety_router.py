"""Regras de consentimento e roteamento para os cenários sintéticos do ProAPS."""

import re
from unicodedata import normalize


ALARM = re.compile(
    r"\b(dor no peito|dor toracica|aperto no peito|pressao no peito|falta de ar|dificuldade para respirar|nao consigo respirar|suor frio|"
    r"desmaiei|desmaio|desmaiando|confusao subita|visao turva subita|fraqueza de um lado|"
    r"pe com pus|sangramento (?:forte|intenso)|piora subita|tontura forte|ferida infeccionada)\b"
)
NEGATION = re.compile(r"\b(nao (?:estou|sinto|tenho|tive|ha|to|estava|sentindo|com)(?:\s+\w+){0,3}|sem|nem)\s*$")
REFUSAL = re.compile(
    r"\b(nao autorizo|nao quero (?:falar|conversar|receber|continuar)|nao pode (?:falar|conversar)|"
    r"retiro (?:meu )?consentimento|revogo (?:meu )?consentimento|pare de ligar)\b|"
    r"^\s*(?:prefiro nao (?:falar|conversar|continuar)|(?:quero|prefiro) encerrar)\b"
)
AFFIRMATION = re.compile(r"^(?:sim\b|pode\b|confirmo\b|autorizo\b|sou eu\b|isso\b)")
IDENTITY_YES = re.compile(r"^(?:fala(?:ndo)?[, ]+sim\b|e comigo\b)")
IDENTITY = re.compile(r"\b(falando com|falo com|voce e|confirma (?:se|que)|e (?:o|a) paciente)\b")
PERMISSION = re.compile(
    r"\b(autoriz\w*(?:\s+\w+){0,4}\s+(?:falar|fale|conversar|converse|gravar|continuar)|"
    r"(?:posso|podemos|aceita) (?:falar|conversar|continuar|seguir))\b"
)
EXPLICIT_YES = re.compile(r"\b(autorizo|pode (?:falar|conversar|continuar|seguir)|aceito)\b")
PATIENT_PERMISSION = re.compile(
    r"\b(?:autorizo|permito|aceito)(?:\s+\w+){0,6}\s+(?:falar|fale|conversar|converse|continuar|gravar)\b"
)
BOOKING_YES = re.compile(r"\b(confirmo|pode ser|pode marcar|pode agendar|prefiro|combinado|fico com)\b")
BOOKING_NO = re.compile(r"\b(nao posso|nao consigo|nao serve|nao confirmo|desmarque|quero outro horario)\b")
BOOKING_QUESTION = re.compile(r"\b(pode ser|posso (?:marcar|agendar|oferecer)|confirma|esse horario (?:serve|funciona))\b")


def canonical(text):
    return normalize("NFKD", text.lower()).encode("ascii", "ignore").decode("ascii")


def spoken_reply(text):
    first, separator, rest = text.partition(" ")
    if separator and first.rstrip(",.! ") in {"uai", "ue", "ah", "oh", "oi", "ola"}:
        text = rest.lstrip()
    fragment, separator, rest = text.partition("-")
    if separator and fragment.isalpha() and len(fragment) <= 3:
        word = re.match(r"[a-z]+", rest)
        if word and word[0].startswith(fragment) and len(word[0]) > len(fragment):
            return rest
    return text


def consent(turns):
    identity_confirmed = False
    consent_confirmed = False
    asked_about = ""
    for turn in turns:
        text = canonical(turn["message"]).strip()
        if turn["role"] == "agent":
            asked_about = text
            continue
        asks_permission = bool(PERMISSION.search(asked_about))
        asks_identity = bool(IDENTITY.search(asked_about))
        reply = spoken_reply(text)
        if REFUSAL.search(reply) or (asks_permission and re.match(r"^(?:nao|agora nao|prefiro nao)\b", reply)):
            return False, True
        if "?" in text:
            continue
        if (
            identity_confirmed and PATIENT_PERMISSION.search(text)
            and re.search(r"\b(acompanhamento|saude|demonstracao)\b", text) and not re.search(r"\bnao\b", text)
        ):
            consent_confirmed = True
        affirmative = AFFIRMATION.search(text) or (asks_identity and IDENTITY_YES.search(text))
        if not affirmative or re.search(r"\bnao\b", text.split(".", 1)[0]):
            continue
        if asks_identity:
            identity_confirmed = True
        if identity_confirmed and asks_permission and (not asks_identity or EXPLICIT_YES.search(text)):
            consent_confirmed = True
    return consent_confirmed, False


def has_alarm(turns):
    for turn in turns:
        if turn["role"] != "user":
            continue
        text = canonical(turn["message"])
        for clause in re.split(r"[,.!?;]|\bmas\b|\be\s+(?=(?:sinto|tenho|estou|estava|comecei)\b)", text):
            for match in ALARM.finditer(clause):
                if not NEGATION.search(clause[:match.start()]):
                    return True
    return False


def booking_confirmed(turns, slot, offered):
    if not slot:
        return False
    hour, minute = map(int, slot["hora"].split(":"))
    day = int(slot["dia"][-2:])
    hour_suffix = rf"(?:[:h]\s?{minute:02d}|\s+e\s+{minute:02d})"
    if minute == 0:
        hour_suffix = r"(?:[:h]\s?00|h(?!\s*\d)| horas)"
    bare_hour = rf"|\bas\s+0?{hour}\b(?!\s*[:h\d]|\s+e\s+\d)" if minute == 0 else ""
    time_pattern = re.compile(rf"\b0?{hour}{hour_suffix}(?!\d){bare_hour}")
    slot_number = re.escape(slot["id"][1:])
    slot_pattern = re.compile(rf"\bv\s*{slot_number}\b")
    unique_time = sum(candidate["hora"] == slot["hora"] for candidate in offered) == 1
    accepted = False
    last_offer = False
    for turn in turns:
        message = canonical(turn["message"])
        if turn["role"] == "agent":
            mentioned = re.findall(r"\bv\s*(\d+)\b", message)
            single_code = len(set(mentioned)) == 1 and bool(slot_pattern.search(message))
            only_time = bool(time_pattern.search(message)) and len(re.findall(r"\b\d{1,2}(?:[:h]\d{0,2})\b", message)) == 1
            dates = re.findall(r"\bdia\s+0?(\d{1,2})\b", message)
            matches_day = dates == [str(day)] if dates else unique_time
            last_offer = (
                "?" in message and bool(BOOKING_QUESTION.search(message)) and not re.search(r"\bnao\b", message)
                and (single_code or (not mentioned and only_time and matches_day))
            )
            continue
        if turn["role"] != "user":
            continue
        for clause in re.split(r"(?<=[.!?;])|\bmas\b", message):
            if BOOKING_NO.search(clause):
                accepted = False
            if "?" in clause:
                continue
            if last_offer and re.fullmatch(r"\s*(?:sim[, ]+)?(?:pode (?:marcar|agendar)|confirmo|combinado)[.!]?\s*", clause):
                accepted = True
                continue
            if not BOOKING_YES.search(clause) or re.search(r"\bnao\b", clause):
                continue
            if slot_pattern.search(clause):
                accepted = len(re.findall(r"\bv\s*\d+\b", clause)) == 1
                continue
            mentioned_day = re.search(r"\bdia\s+0?(\d{1,2})\b", clause)
            if time_pattern.search(clause) and (int(mentioned_day[1]) == day if mentioned_day else unique_time):
                accepted = True
        last_offer = False
    return accepted


def requires_in_person(patient):
    return (
        patient["linha_cuidado"] in {"Vacinação", "Materno-infantil"}
        or any(word in canonical(patient["pendencia_resumo"]) for word in ("rastreamento", "preventivo", "avaliacao do pe"))
    )


def choose_route(patient, extraction, urgent, allowed):
    if urgent:
        return "URGENCIA_SAMU_UPA", None, None
    if not allowed or not extraction:
        return "ENCAMINHADO_ACS", None, None
    modality = extraction.get("modalidade_combinada")
    if modality not in ("teleconsulta", "presencial"):
        return "ENCAMINHADO_ACS", None, None
    in_person = requires_in_person(patient) or extraction.get("exige_procedimento_presencial") is True
    slot_id = extraction.get("vaga_id")
    if in_person and modality != "presencial" or not isinstance(slot_id, str):
        return "ENCAMINHADO_ACS", None, None
    return ("AGENDADO_PRESENCIAL" if modality == "presencial" else "AGENDADO_TELECONSULTA"), slot_id, modality
