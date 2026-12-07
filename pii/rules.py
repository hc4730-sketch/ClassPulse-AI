"""Traditional Masking: fixed regular-expression rules only (no model)."""
import re

from .spans import Span

EMAIL_RE = re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w-])")

# North American numbers: 555-123-4567, (555) 123-4567, 555.123.4567, +1 555 123 4567, 5551234567
NANP_PHONE_RE = re.compile(
    r"(?<![\w+])(?:\+?1[\s.-]?)?(?:\(\d{3}\)\s?|\d{3}[\s.-]?)\d{3}[\s.-]?\d{4}(?![\w])"
)
# International numbers that start with "+": +44 20 7946 0958, +61-2-9876-5432
INTL_PHONE_RE = re.compile(r"(?<![\w+])\+\d{1,3}(?:[\s.-]?\(?\d{1,4}\)?){2,5}(?![\w])")

# A name = 1-3 capitalised words on one line (spaces/tabs only, never a line break).
_NAME_WORD = r"[A-Z][a-z]+(?:['-][A-Z]?[a-z]+)?"
_NAME = rf"{_NAME_WORD}(?:[ \t]+{_NAME_WORD}){{0,2}}"

NAME_RULES = {
    # "Ms. Rivera", "Dr Alan Brooks" -> only the name part is masked, the title stays.
    "honorific": re.compile(rf"\b(?:Mr|Mrs|Ms|Miss|Mx|Dr|Prof)\.?[ \t]+(?P<name>{_NAME})"),
    # "My name is Dana Whitfield", "This is Omar", "speak with Lena Park"
    "intro phrase": re.compile(
        rf"(?i:\bmy name is|\bthis is|\bspeak (?:to|with)|\bask for|\bcontact person:?|\bname:)[ \t]+(?P<name>{_NAME})"
    ),
    # Sign-offs: "Regards,\nDana Whitfield"
    "sign-off": re.compile(
        rf"(?i:\b(?:best regards|kind regards|regards|sincerely|thanks|thank you|best|cheers)),?[ \t]*\r?\n?[ \t]*(?P<name>{_NAME})"
    ),
}


def _digits(s: str) -> int:
    return sum(c.isdigit() for c in s)


def detect(text: str) -> list[Span]:
    spans: list[Span] = []
    for m in EMAIL_RE.finditer(text):
        spans.append(Span(m.start(), m.end(), "EMAIL", "rules", "email pattern"))
    for m in NANP_PHONE_RE.finditer(text):
        spans.append(Span(m.start(), m.end(), "PHONE", "rules", "North American phone pattern"))
    for m in INTL_PHONE_RE.finditer(text):
        if 8 <= _digits(m.group()) <= 15:
            spans.append(Span(m.start(), m.end(), "PHONE", "rules", "international phone pattern"))
    for rule, rx in NAME_RULES.items():
        for m in rx.finditer(text):
            spans.append(Span(m.start("name"), m.end("name"), "NAME", "rules", rule))
    return sorted(spans, key=lambda s: (s.start, s.end))
