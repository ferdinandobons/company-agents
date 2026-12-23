"""Verify proposed values against the customer's words. No model or business I/O."""

from __future__ import annotations

import re
from datetime import date
from typing import NamedTuple

from .catalog import field_format
from .models import Capability, Connected, ConnectedField, Intake, Json

QUANTITIES = {
    word: str(i)
    for i, words in enumerate(
        (
            "one uno",
            "two due",
            "three tre",
            "four quattro",
            "five cinque",
            "six sei",
            "seven sette",
            "eight otto",
            "nine nove",
            "ten dieci",
        ),
        1,
    )
    for word in words.split()
}
QUANTITIES.update({"un solo": "1", "una sola": "1"})
_MONTHS = {
    name: i
    for i, names in enumerate(
        (
            "january gennaio",
            "february febbraio",
            "march marzo",
            "april aprile",
            "may maggio",
            "june giugno",
            "july luglio",
            "august agosto",
            "september settembre",
            "october ottobre",
            "november novembre",
            "december dicembre",
        ),
        1,
    )
    for name in names.split()
}
_MONTH = "(?ai:" + "|".join(_MONTHS) + ")"
_DAY = r"[0-9]{1,2}"
_DAYS = rf"(?:(?P<first>{_DAY})(?P<sep> (?:al|to|through) | all['’] *| *[-–] *))?(?P<last>{_DAY})"
_NAMED = [
    re.compile(rf"(?<![\w-]){body},? (?P<year>[0-9]{{4}})(?![\w-])", re.I)
    for body in (rf"{_DAYS} (?P<month>{_MONTH})", rf"(?P<month>{_MONTH}) {_DAYS}")
]
_ISO = re.compile(r"(?<![\w-])[0-9]{4}-[0-9]{2}-[0-9]{2}(?![\w-])")
_COUNT = re.compile(r"(?<!\w)(?ai:[1-9][0-9]{0,8}|" + "|".join(QUANTITIES) + r")(?!\w)")
# Exclude dates, hours, prices, fractions, ranges and parts of compound numbers.
_BEFORE = re.compile(
    rf"(?:[$€£/+\-–—−]|\d\s*:|\d(?:st|nd|rd|th),?|\b(?:eur|usd|gbp|payment|amount|balance|price|alle|ore|per le|"
    rf"twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|{_MONTH}))\s*$|\d[.,]$",
    re.I,
)
_AFTER = re.compile(
    rf"(?:[.,]\d|\s*(?:[$€£%/+\-–—−]|:\s*\d|(?:{_MONTH}|(?:a|p)\.?m|eur|usd|gbp|"
    r"euros?|dollars?|hundred|thousand|million|mila|cento|and a half|e mezz[oa]|"
    r"days?|hours?|weeks?|months?|minutes?|giorn[io]|or[ae]|settiman[ae]|mes[ei]|minut[io])\b))",
    re.I,
)
_NEGATIVE = re.compile(r"\b(?:not|don['’]t|never|non|nessun[ao]?)\b|^\s*no\b", re.I)


class Mention(NamedTuple):
    value: str
    start: int
    end: int

    def overlaps(self, other: Mention) -> bool:
        return self.start < other.end and other.start < self.end


def negated(question: str) -> bool:
    """Ask for clarification instead of acting on a potentially negated request."""
    return bool(_NEGATIVE.search(question))


def _dates(text: str) -> list[Mention]:
    """Keep offsets in the original text. A date must never rewrite a note or an item."""
    found = [Mention(m[0], *m.span()) for m in _ISO.finditer(text)]
    for pattern in _NAMED:
        for m in pattern.finditer(text):
            year, month = int(m["year"]), _MONTHS[m["month"].lower()]
            try:
                last = date(year, month, int(m["last"]))
                if not m["first"]:
                    found.append(Mention(last.isoformat(), *m.span()))
                    continue
                first = date(year, month, int(m["first"]))
                if first <= last:
                    found.append(Mention(first.isoformat(), m.start(), m.start("sep")))
                    found.append(Mention(last.isoformat(), m.end("sep"), m.end()))
            except ValueError:
                continue
    return found


def calendar_text(text: str) -> str:
    """Normalize a single explicit date supplied as one field."""
    found = _dates(text)
    if len(found) == 1 and (found[0].start, found[0].end) == (0, len(text)):
        return found[0].value
    return text


def choice(field: ConnectedField, value: str) -> str | None:
    options = {v: v for v in field.choices} | field.aliases
    hits = [target for key, target in options.items() if key.casefold() == value.casefold()]
    return hits[0] if len(hits) == 1 else None


def _options(field: ConnectedField, text: str) -> list[Mention]:
    # Match the longest approved name at each position. In prose a one-letter
    # code can be an article or conjunction. Allow it only as a direct answer.
    names = sorted([*field.choices, *field.aliases], key=len, reverse=True)
    # "Mi serve" and "I want to" must not imply city codes MI or TO.
    tokens = [
        rf"(?-i:{re.escape(name)})"
        if 1 < len(name) <= 3 and name.isupper() and len(text) > len(name)
        else re.escape(name)
        for name in names
    ]
    pattern = r"(?<![\w-])(?:" + "|".join(tokens) + r")(?![\w-])"
    return [
        Mention(target, *m.span())
        for m in re.finditer(pattern, text, re.I)
        if (len(m[0]) > 1 or m[0] == text) and (target := choice(field, m[0])) is not None
    ]


def unclaimed_option(cap: Connected | Intake, rest: str) -> bool:
    """Look for missed edits before treating words such as MI and TO as filler."""
    for field in cap.fields:
        if not isinstance(field, ConnectedField) or field.format != "text" or not field.choices:
            continue
        if _options(field, rest):
            return True
        # A lower-case code after a location cue is too ambiguous to infer a
        # city, but it is also unsafe to silently reuse the previous city.
        for match in re.finditer(
            r"(\b(?:in|at|a|da|from|to|per|for)\s+|,\s*)([a-z]{2,3})\b", rest, re.I
        ):
            if match[1].startswith(",") and rest[match.end() :].strip(" \t.!?"):
                continue
            if choice(field, match[2]):
                return True
    return False


def _counts(text: str, reserved: list[Mention]) -> list[Mention]:
    hits = []
    for m in _COUNT.finditer(text):
        left, right = text[: m.start()], text[m.end() :]
        if _BEFORE.search(left) or _AFTER.match(right):
            continue
        word = m[0].casefold()
        if word == "due" and re.match(r"\s+(?:date|on|by|to|today|tomorrow|at|in)\b", right, re.I):
            continue
        if word == "sei" and re.match(r"\s+(?:a|al|in|di|tu|un|una)\b", right, re.I):
            continue
        hit = Mention(QUANTITIES.get(word, word), *m.span())
        if not any(hit.overlaps(part) for part in reserved):
            hits.append(hit)
    return hits


def _literal(text: str, value: str) -> Mention | None:
    pattern = r"(?<![\w-])(?<!\d[.,])" + re.escape(value) + r"(?![\w-]|[.,]\d)"
    m = re.search(pattern, text, re.I)
    return Mention(m[0], *m.span()) if m else None


def extract(cap: Capability, question: str, proposed: Json) -> tuple[Json, str]:
    """Verify proposed fields independently, then discard any overlapping matches."""
    fields = {f.key: f for f in cap.fields} if isinstance(cap, (Connected, Intake)) else {}
    options = {
        f.key: _options(f, question)
        for f in fields.values()
        if isinstance(f, ConnectedField) and f.format == "text" and f.choices
    }
    dates = _dates(question)
    reserved = [*dates, *(part for group in options.values() for part in group)]
    matches: dict[str, Mention] = {}
    for key, value in proposed.items():
        if not isinstance(value, str) or not value.strip():
            continue
        f = fields.get(key)
        kind = f.format if isinstance(f, ConnectedField) else field_format(cap.id, key)
        if kind == "quantity":
            counts = _counts(question, reserved)
            if len(counts) == 1 and counts[0].value == QUANTITIES.get(value.casefold(), value):
                matches[key] = counts[0]
        elif kind == "date":
            iso = calendar_text(value)
            if hit := next((d for d in dates if d.value == iso), None):
                matches[key] = hit
        elif key in options and isinstance(f, ConnectedField):
            hits = options[key]
            if len(hits) == 1 and hits[0].value == choice(f, value):
                matches[key] = hits[0]
        elif literal := _literal(question, value):
            matches[key] = literal

    values: Json = {}
    rest = list(question)
    for key, found in matches.items():
        if any(other != key and found.overlaps(other_hit) for other, other_hit in matches.items()):
            continue
        values[key] = found.value
        rest[found.start : found.end] = " " * (found.end - found.start)
    return values, "".join(rest)
