"""Protege o plano de alta de referências à consulta que acabou de ocorrer."""

import re
from datetime import date

from .safety_router import canonical


APPOINTMENT = re.compile(r"\b(?:teleconsulta|videoconsulta|consulta|retorno presencial|retorno agendado|comparec\w*)\b")
MONTHS = ("janeiro", "fevereiro", "marco", "abril", "maio", "junho",
          "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")
SHORT_DATE = re.compile(r"\b(?P<day>\d{1,2})/(?P<month>\d{1,2})(?:/(?P<year>\d{4}|\d{2}))?\b")
LONG_DATE = re.compile(
    r"\b(?P<day>\d{1,2})\s+de\s+(?P<month>" + "|".join(MONTHS) + r")(?:\s+de\s+(?P<year>\d{4}))?\b"
)
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
TIME = re.compile(r"\b(?P<hour>\d{1,2})(?:(?:[:h]\s*(?P<minute>\d{2})?|\s+horas?)(?!\w))")
PERIOD_TIME = re.compile(r"\bas\s+(\d{1,2})\s+d[ae]\s+(manha|tarde|noite)\b")
DAY = re.compile(r"\bdia\s+0?(\d{1,2})\b")
NEXT_ACTION = re.compile(r"\b(?:agend\w*|comparec\w*|marcad\w*|remarc\w*|retorn\w*)\b")
FUTURE = re.compile(r"\b(?:proxim[ao]|amanha|semana que vem|mes que vem|novo|nova)\b")
SENTENCE = re.compile(r"(?<=[.!?])\s+|[;\n]+")
PLAN_FIELDS = ("orientacao_simples", "pergunta_teach_back", "script_audio_tts")


def named_dates(text, year):
    for pattern in (SHORT_DATE, LONG_DATE):
        for match in pattern.finditer(text):
            day = int(match["day"])
            month = int(match["month"]) if match["month"].isdigit() else MONTHS.index(match["month"]) + 1
            written_year = match["year"]
            if written_year is None:
                match_year = year
            elif len(written_year) == 2:
                match_year = 2000 + int(written_year)
            else:
                match_year = int(written_year)
            yield (match_year, month, day)
    for match in ISO_DATE.finditer(text):
        yield tuple(map(int, match[0].split("-")))


def mentions_completed(sentence, visit):
    text = canonical(sentence)
    if not APPOINTMENT.search(text):
        return False

    visit_date = date.fromisoformat(visit["dia"])
    visit_time = tuple(map(int, visit["hora"].split(":")))
    times = [(int(item["hour"]), int(item["minute"] or 0)) for item in TIME.finditer(text)]
    for hour, period in PERIOD_TIME.findall(text):
        value = int(hour)
        times.append((value % 12 + (12 if period != "manha" else 0), 0))
    if times and visit_time not in times:
        return False

    dates = set(named_dates(text, visit_date.year))
    if dates:
        return (visit_date.year, visit_date.month, visit_date.day) in dates
    if FUTURE.search(text):
        return False
    if re.search(r"\b(?:consulta (?:de hoje|ja realizada|que (?:acabou|terminou))|(?:esta|nesta) teleconsulta)\b", text):
        return True
    days = DAY.findall(text)
    return bool(times and days and visit_date.day in {int(day) for day in days})


def pending_plan(signed, visit):
    if not visit:
        return signed
    sentences = SENTENCE.split(signed)
    remaining = [part.strip() for part in sentences if not mentions_completed(part, visit)]
    if len(remaining) == len(sentences):
        return signed
    return " ".join(part if part.endswith((".", "!", "?")) else part + "." for part in remaining if part)


def safe_message(message, source, visit):
    if not message or not source.strip() or any(not message.get(field) for field in PLAN_FIELDS):
        return False
    if not visit:
        return True
    has_future_appointment = any(
        APPOINTMENT.search(sentence) and (NEXT_ACTION.search(sentence) or FUTURE.search(sentence))
        for sentence in SENTENCE.split(canonical(source))
    )
    return all(
        not mentions_completed(part, visit) and (has_future_appointment or not APPOINTMENT.search(canonical(part)))
        for field in PLAN_FIELDS
        for part in SENTENCE.split(message.get(field) or "")
    )
