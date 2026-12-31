"""Search-query redaction: personal data is removed BEFORE a query is stored (Codex 2026-11-25).

Phone numbers, emails, PAN-like ids and street-address patterns become `[phone]`, `[email]`,
`[id]` and `[address]`. Ordinary property searches ("2 bhk flat in bopal", "plot 200 sq yard
thaltej", a PIN code, a budget) are kept: they carry the demand signal and no identity.
"""

import re

MAX_QUERY_CHARS = 120
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PAN = re.compile(r"\b[A-Za-z]{5}\d{4}[A-Za-z]\b")
_PHONE_RUN = re.compile(r"(?<![\w.])\+?\(?\d[\d\s().-]{5,}\d(?![\w])")
# A house number followed by up to three words and a street-type word: "12 Shanti Nagar".
# A number followed by a unit ("2 bhk", "75 lakh", "200 sq yard") is a search, not an address.
_UNIT = r"(?:bhk|rk|bed|beds|bedroom|bedrooms|lakh|lakhs|lac|cr|crore|sq|sqft|sqyd|sqm|yard|yards|k|floor)"
_STREET = (
    r"(?:nagar|road|rd|street|st|marg|society|soc|apartment|apartments|apts?|colony|chowk|lane|"
    r"residency|heights|towers?|avenue|ave|bungalows?|bunglows?|vihar|complex|cross)"
)
_ADDRESS = re.compile(
    rf"\b\d{{1,5}}(?:[/-]\w{{1,3}})?\s+(?!{_UNIT}\b)(?:[a-z.']+\s+){{0,3}}{_STREET}\b",
    re.IGNORECASE,
)
_HOUSE_NO = re.compile(
    r"\b(?:flat|house|plot|door|shop|unit)\s*(?:no\.?|#)\s*[\w/-]+", re.IGNORECASE
)


# ponytail: pattern-based. It catches phones, emails, PAN-like ids and "<number> <words> <street
# word>" addresses; a name or an address with no number and no street word ("Rahul Sharma, Shanti
# Society B wing") passes through. Ceiling: add an NER pass or a stricter allowlist of query
# vocabulary if the search-log audit (admin top searches) ever shows such strings.
def _phone(m: re.Match) -> str:
    digits = sum(ch.isdigit() for ch in m.group())
    return "[phone]" if 8 <= digits <= 15 else m.group()


def query(text: str | None) -> str | None:
    """The redacted, lowercased, whitespace-squashed query, or None when nothing is left."""
    if not isinstance(text, str):
        return None
    out = _CONTROL.sub(" ", text)  # NUL and friends: Postgres jsonb/text would reject them
    out = _EMAIL.sub("[email]", out)
    out = _PAN.sub("[id]", out)
    out = _PHONE_RUN.sub(_phone, out)
    out = _HOUSE_NO.sub("[address]", out)
    out = _ADDRESS.sub("[address]", out)
    out = re.sub(r"\s+", " ", out).strip().lower()
    return out[:MAX_QUERY_CHARS] or None
