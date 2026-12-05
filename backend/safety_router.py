"""Regras de consentimento e roteamento para os cenários sintéticos do ProAPS."""

import re
from unicodedata import normalize


ALARM = re.compile(
    r"\b(dor no peito|dor toracica|aperto no peito|pressao no peito|falta de ar|dificuldade para respirar|nao consigo respirar|suor frio|"
    r"desmaiei|desmaio|desmaiando|confusao subita|visao turva subita|fraqueza de um lado|"
    r"pe com pus|sangramento (?:forte|intenso)|piora subita|tontura forte|ferida infeccionada)\b"
)
NEGATION = re.compile(r"\b(nao (?:estou|sinto|tenho|tive|ha|to|estava|sentindo|com)(?:\s+\w+){0,3}|sem|nem)\s*$")
LOW_INTENSITY = r"(?:leve|levinha|frac[ao]|fraquinh[ao])"
CHEST_INTENSITY = rf"(?:(?:bem |muito )?{LOW_INTENSITY}|forte|intensa|moderada)"
CHEST_QUESTIONS = {"alarme_dor_peito", "alarme_peito_leve", "alarme_peito_associados"}
TEXT_ALARM = re.compile(
    r"(?P<chest>\b(?:dor toracica|peito (?:tambem )?(?:esta |ta |ficou )?(?:doendo|doi|apertando)|"
    r"(?:peso|aperto|pressao|opressao) (?:forte )?(?:esmagando|apertando|sobre|no|em) "
    rf"(?:(?:o |meu |meu proprio )+)?peito|dor(?:zinha)? (?:{CHEST_INTENSITY} )?(?:no|em meu) peito)\b)|"
    r"(?P<in_person>\b(?:pe com pus|ferida infeccionada)\b)|"
    + r"\b(?:perdi os movimentos|nao consigo mexer) (?:do |o |no )(?:braco|lado do corpo)\b|"
    + ALARM.pattern
    + r"|\b(?:(?:ficando|estou|to|fiquei) sem ar|nao (?:estou|to) conseguindo respirar)\b|"
    r"^\s*(?:eu )?(?:preciso (?:do samu|de ajuda urgente|chamar o samu)|cham(?:e|em) o samu|"
    r"ligue (?:para )?(?:o )?(?:samu|192))\b|"
    r"(?P<vague>\b(?:peito (?:esta |ta )?estranho|(?:algo|uma coisa|um incomodo) (?:estranho )?no peito)\b)"
)
LOW_CHEST_REPORT = re.compile(
    rf"\b(?:dorzinha (?:no|em meu) peito|dor (?:bem |muito )?{LOW_INTENSITY} (?:no|em meu) peito|"
    rf"peito (?:e |esta )?(?:bem )?{LOW_INTENSITY}|"
    r"peito (?:esta |ta )?(?:doendo|doi) (?:so )?um pouco)\b"
)
CHEST_SEVERITY = re.compile(
    r"\b(?:esmagando|de repente|subit[ao](?:mente)?|do nada|"
    r"(?:dor|pressao|peso|aperto) (?:muito )?(?:forte|intens[ao])|"
    r"(?:forte|intens[ao]) (?:dor|pressao|peso|aperto)|"
    r"(?:doendo|doi|apertando) (?:muito|demais)|(?:esta|e) muito forte)\b"
)
CHEST_LOCATION = re.compile(r"\b(?:peito|torax|toracic[ao])\b")
THIRD_PERSON = re.compile(
    r"\b(?:el[ae]s?|outra pessoa|(?:o meu|a minha|meu|minha|o|a) (?:mae|pai|ir[mn][a-z]+|filh[oa]|av[oa]|"
    r"marido|esposa|companheir[oa]|amig[oa]|vizinh[oa]|colega|paciente))\b"
)
THIRD_PERSON_AFTER_SIGN = re.compile(r"^\s*(?:(?:para|d[oa])\s+|p/\s*)")
THIRD_PERSON_VERB = re.compile(r"\b(?:esta|ta|sente|tem|teve)\s+(?:com\s+)?$")
HYPOTHETICAL = re.compile(
    r"\b(?:se (?:eu |ele |ela )?(?:tiver|tivesse|sentir|sentisse|estiver|estivesse|for|acontecer)|"
    r"e se|caso (?:eu |ele |ela )?(?:sinta|tenha|esteja|aconteca)|por exemplo|hipoteticamente|"
    r"o que (?:e|significa)|como (?:sei|saber|reconheco))\b"
)
PAST_TIME = re.compile(
    r"\b(?:ontem|anteontem|no passado|na (?:ultima|outra) (?:semana|segunda|terca|quarta|quinta|sexta)|"
    r"(?:semana|mes|ano) passad[oa]|ha (?:\d+|um|uma|dois|duas|tres|alguns|algumas) "
    r"(?:dia|semana|mes|mese|ano)s?|(?:dias|semanas|meses|anos) atras)\b"
)
RECENT = re.compile(r"\b(?:agora|neste momento|ha pouco|agorinha|continua|voltou|ainda (?:sinto|estou|tenho))\b")
CONTINUED = re.compile(r"\b(?:ainda (?:sinto|estou com|tenho)|continua (?:forte|agora)|voltou (?:agora|ha pouco))\b")
PRESENT_DURATION = re.compile(r"\b(?:estou|to|sinto|tenho|esta doendo)\b.*\b(?:desde|ha)\b|"
                              r"\b(?:desde|ha)\b.*\b(?:estou|to|sinto|tenho|esta doendo)\b")
RETURNED = re.compile(r"(?:agora |hoje )?(?:a dor |o sintoma )?voltou(?: agora| hoje| ha pouco)?[.!]?")
RESOLVED = re.compile(r"\b(?:passou|cessou|sumiu|parou de doer|ja estou bem)\b")
PAST_VERB = re.compile(r"\b(?:tive|sentia|estava|teve|estava sentindo)\b")
UNCERTAIN_REPORT = re.compile(r"\b(?:nao sei se|nao sei dizer se|nao tenho certeza se|sera que)\b")
SELF_REPORT = re.compile(
    r"\b(?:eu|comigo|estou|to|sinto|senti|tenho|perdi|desmaiei|nao consigo|"
    r"meu (?:peito|corpo|braco|rosto)|minha (?:respiracao|perna|cabeca))\b"
)
TEXT_CLAUSES = re.compile(
    r"(?<=[.!?;\n])|\b(?:mas|porem|contudo|so que)\b|"
    r"[, ]+e\s+(?=(?:eu|agora|hoje|sinto|tenho|estou|meu|minha|ele|ela|comecou|veio|voltou)\b)|"
    r",\s*(?=(?:agora|hoje|eu|meu|minha|ele|ela|estou|to|sinto|tenho|passei|isso|"
    r"o que (?:eu )?(?:faco|devo|posso)|devo|preciso (?:chamar|ligar)|posso (?:ligar|chamar))\b)"
)
NEGATED_COORDINATION = re.compile(r"^\s*(?:,\s*)?(?:nem|e|ou)\s*$|^\s*,\s*$")
NEGATED_EVIDENCE = re.compile(r"^(?:eu )?nao (?!consigo respirar)")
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


GRADUAL_ONSET = re.compile(r"\b(?:aos poucos|(?:comecou|veio|apareceu|foi aparecendo) (?:bem )?(?:devagar|lentamente)|nao comecou de repente)\b")


def chest_severity(clause):
    for match in CHEST_SEVERITY.finditer(clause):
        if not re.search(r"\b(?:nao|nem|sem)(?: (?:e|foi|comecou|veio|esta|era|uma|dor|ta)){0,3}\s*$", clause[:match.start()]):
            return True
    return False


QUOTED_TEXT = re.compile(r"""(?<!\w)'[^'\n]+'(?!\w)|"[^"\n]+"|“[^”\n]+”|‘[^’\n]+’|«[^»\n]+»""")
QUOTING_CONTEXT = re.compile(r"\b(?:li|vi|ouvi|disseram|falou|escreveu|citou|copiei|frase|exemplo|significa)\b")


def unquoted_reports(text, pattern):
    quoted_sign = False

    def remove_citation(match):
        nonlocal quoted_sign
        before = TEXT_CLAUSES.split(canonical(text[:match.start()]))[-1]
        after = re.match(r"\s*[.!?]?\s*(?:isso|isto|essa frase|essa mensagem)\b[^.!?]*", canonical(text[match.end():]))
        if QUOTING_CONTEXT.search(before) or (after and QUOTING_CONTEXT.search(after[0])):
            quoted_sign |= bool(pattern.search(canonical(match[0])))
            return " " * len(match[0])
        return match[0]

    return QUOTED_TEXT.sub(remove_citation, text), quoted_sign


def text_alarm(text, *, evidence=None, answering_about_own_symptom=False):
    """Evaluate the context of each mentioned sign in a synthetic chat."""
    pattern = TEXT_ALARM if evidence is None else re.compile(re.escape(canonical(evidence)))
    outside, quoted_sign = unquoted_reports(text, pattern)
    pending = "alarme_hipotetico" if quoted_sign else None
    personal = None
    for clause in TEXT_CLAUSES.split(canonical(outside)):
        if evidence is None and RETURNED.fullmatch(clause.strip()) and pending == "alarme_passado":
            pending = "alarme_incerto"
        last_negated_end = None
        for match in pattern.finditer(clause):
            prefix = clause[:match.start()]
            if UNCERTAIN_REPORT.search(prefix):
                pending = "alarme_incerto"
                continue
            if (NEGATION.search(prefix) or (match[0].startswith("perdi ") and re.search(r"\bnao\s+$", prefix))
                    or (evidence is not None and (
                    re.search(r"\bnao\s*$", prefix) or NEGATED_EVIDENCE.match(match[0])))
                    or (last_negated_end is not None and NEGATED_COORDINATION.fullmatch(
                        clause[last_negated_end:match.start()]))):
                last_negated_end = match.end()
                continue
            last_negated_end = None
            suffix = clause[match.end():]
            recipient = THIRD_PERSON_AFTER_SIGN.match(suffix)
            if (THIRD_PERSON.search(prefix) or THIRD_PERSON.search(match[0])
                    or (recipient and THIRD_PERSON.match(suffix, recipient.end()))):
                pending = "alarme_terceiro"
            elif HYPOTHETICAL.search(clause) or clause.rstrip().endswith("?"):
                pending = "alarme_hipotetico"
            elif (PAST_TIME.search(clause) and not CONTINUED.search(clause)
                  and not PRESENT_DURATION.search(clause)):
                pending = "alarme_passado"
            elif (relief := RESOLVED.search(clause, match.end())) and not (
                re.search(r"\b(?:nao|nunca)\s+(?:ja\s+)?$", clause[match.end():relief.start()])
                or CONTINUED.search(clause)
            ):
                pending = "alarme_passado"
            elif PAST_VERB.search(prefix) and not RECENT.search(clause):
                pending = "alarme_incerto"
            elif THIRD_PERSON_VERB.search(prefix) and not SELF_REPORT.search(clause):
                pending = "alarme_incerto"
            elif evidence is not None and not (answering_about_own_symptom or SELF_REPORT.search(clause)):
                pending = "alarme_incerto"
            elif match.lastgroup == "vague":
                pending = "alarme_incerto"
            elif match.lastgroup == "in_person":
                pending = "avaliacao_upa"
            elif (match.lastgroup == "chest" or (evidence is not None and CHEST_LOCATION.search(match[0]))) \
                    and not chest_severity(clause):
                pending = "alarme_peito_leve" if LOW_CHEST_REPORT.search(clause) else "alarme_dor_peito"
            else:
                return "sinal_alarme"
            if pending == "avaliacao_upa" or (pending in CHEST_QUESTIONS and personal != "avaliacao_upa"):
                personal = pending
    pending = personal or pending
    if pending == "alarme_peito_leve" and GRADUAL_ONSET.search(canonical(text)) and not UNCERTAIN_REPORT.search(canonical(text)):
        return "alarme_peito_associados"
    return pending


def clarify_referenced_alarm(text, pending, patient_history):
    """Resolve a referência sem transformar uma confirmação vaga em diagnóstico."""
    if pending not in {"alarme_terceiro", "alarme_hipotetico", "alarme_passado", "alarme_incerto"}:
        return None
    current = canonical(text).strip()
    if re.fullmatch(r"(?:sim|isso mesmo|sou eu mesmo|sou eu mesma)[.!]?", current):
        return "alarme_descrever"
    if ("?" in current or re.search(r"\b(?:nao|nem|sem|talvez|se|ontem)\b", current)
            or not re.search(r"\b(?:eu (?:que |tambem |estou|sinto)|comigo|meu caso|voltou|estou sentindo)\b", current)):
        return None
    for earlier in patient_history:
        if text_alarm(earlier) == pending:
            if CHEST_LOCATION.search(canonical(earlier)):
                return "alarme_dor_peito"
            break
    return "alarme_descrever"


def answer_chest_question(text, *, question="alarme_dor_peito"):
    answer = canonical(text).strip().rstrip(".!")
    if "?" in answer:
        return question
    if re.fullmatch(r"sim|(?:agora )?(?:a dor )?(?:e|esta|ficou) (?:muito )?(?:forte|intensa)(?: agora)?|comecou de repente", answer):
        return "sinal_alarme"
    for clause in TEXT_CLAUSES.split(answer):
        severity = CHEST_SEVERITY.search(clause)
        if severity and not re.search(r"\bnao\b", clause) and text_alarm(
            clause, evidence=severity[0], answering_about_own_symptom=True,
        ) == "sinal_alarme":
            return "sinal_alarme"
    if re.fullmatch(r"(?:nao[, ]+)?(?:nenhum (?:deles|desses(?: sinais)?)|nao tenho nenhum desses sinais)|nao", answer):
        return "avaliacao_upa"
    if re.match(rf"nao (?:e|esta|ta) (?:bem |muito )?{LOW_INTENSITY}\b", answer):
        return "alarme_dor_peito"
    if question == "alarme_peito_leve" and GRADUAL_ONSET.search(answer) and not UNCERTAIN_REPORT.search(answer):
        return "alarme_peito_associados"
    mild = re.match(rf"(?P<negative>nao\s*[,;]\s*)?(?:e|esta|ta) (?:bem |muito )?{LOW_INTENSITY}\b", answer)
    if mild:
        if question == "alarme_peito_leve" and mild["negative"] and mild.end() == len(answer):
            return "avaliacao_upa"
        return "alarme_peito_leve"
    return question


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
