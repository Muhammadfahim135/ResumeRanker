"""Removes personal details from text before it is scored, embedded or sent to an LLM.

This is what keeps names, contact details and protected characteristics out of the ranking.
"""

import re

from app.nlp.parser import EMAIL, LINK, PHONE

_PERSONAL_LINE = re.compile(
    r"^\s*•?\s*(?:date of birth|d\.?o\.?b\.?|birth\s?date|born|age|gender|sex|marital status|"
    r"religion|nationality|citizenship|ethnicity|race|caste|father'?s? name|mother'?s? name|"
    r"spouse|children|dependents|cnic|national id|passport|photo|pronouns|disability|"
    r"blood group|height|weight|political affiliation)\s*(?:no\.?|number)?\s*[:\-].*$",
    re.IGNORECASE | re.MULTILINE,
)
# The same labels inside a sentence, up to the end of the value ("Nationality: Kenyan.").
_PERSONAL_INLINE = re.compile(
    r"\b(?:date of birth|d\.?o\.?b\.?|birth\s?date|age|gender|sex|marital status|religion|nationality|"
    r"citizenship|ethnicity|race|caste|pronouns|disability|blood group|political affiliation)\s*:\s*"
    r"[^.;,|\n]*(?:[.;,|]|$)", re.IGNORECASE | re.MULTILINE)
_BIRTH = re.compile(r"\b(?:born|date of birth)\b[^.;,|\n]{0,40}\d{2,4}", re.IGNORECASE)
_PERSONAL_PHRASE = re.compile(
    r"\b(?:male|female|non-binary|transgender|married|single mother|single father|unmarried|"
    r"divorced|widowed|muslim|christian|hindu|jewish|buddhist|sikh|atheist|pregnant|"
    r"he/him|she/her|they/them|\d{1,2}[- ]years?[- ]old)\b",
    re.IGNORECASE,
)


def redact(text: str, *names: str | None) -> str:
    text = LINK.sub(" ", EMAIL.sub(" ", text))
    text = _PERSONAL_LINE.sub("", text)
    text = _BIRTH.sub(" ", _PERSONAL_INLINE.sub(" ", text))
    text = _PERSONAL_PHRASE.sub(" ", text)
    text = re.sub(PHONE, lambda m: " " if len(re.sub(r"\D", "", m.group(0))) >= 9 else m.group(0), text)
    for name in names:
        for part in (name or "").split():
            if len(part) > 1:
                text = re.sub(rf"\b{re.escape(part)}\b", " ", text, flags=re.IGNORECASE)
    return re.sub(r"[ \t]{2,}", " ", text)
