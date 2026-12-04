"""Minimização de texto para o ensaio com dados sintéticos."""

import re


EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
DOCUMENT = re.compile(r"(?<!\d)(?:\d{3}[.\s]?\d{3}[.\s]?\d{3}[-\s]?\d{2}|\d{3}\s?\d{4}\s?\d{4}\s?\d{4})(?!\d)")
PHONE = re.compile(r"(?<!\d)(?:\+?55[\s.-]*)?(?:\(\d{2}\)|\d{2})[\s.-]*9?\d{4}[\s.-]?\d{4}(?!\d)")


def sanitize(text, names=()):
    text = EMAIL.sub("[EMAIL]", text)
    text = DOCUMENT.sub("[DOCUMENTO]", text)
    text = PHONE.sub("[TELEFONE]", text)
    for name in sorted({name for name in names if name}, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "[PACIENTE]", text, flags=re.IGNORECASE)
    return text
