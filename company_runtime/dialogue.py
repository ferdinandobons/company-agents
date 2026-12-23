"""Short-lived, typed drafts. A model sees field names, never the saved field values."""

from __future__ import annotations

import re

from . import runtime
from .catalog import field_format
from .models import Connected, ConnectedField, Intake, Json

DraftTool = Connected | Intake
RESET = {"discard draft", "start over", "annulla bozza", "ricomincia"}

# These are complete replies to an unambiguous quantity question, not substitutions
# inside names, dates, prices or longer sentences.
QUANTITIES = {
    word: str(i)
    for i, words in enumerate(
        (
            "one uno una",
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
SHORT_COUNT = re.compile(
    r"(?:(?:make it|just|only|actually|allora|solo|invece|facciamo)[ ,]+)*"
    r"([1-9][0-9]{0,8}|[a-z]+)(?:[ ,]+(?:please|instead|only|thanks|solo|sola|grazie|per favore))*"
)


def hint(cap: DraftTool, prior: Json) -> list[str]:
    return [f.key for f in cap.fields if f.key not in prior]


def short_answer(cap: DraftTool, prior: Json, text: str) -> Json | list[str] | None:
    """Return one validated edit, field names to clarify, or None for a new question."""
    word = text.casefold().rstrip(".! ").strip()
    count = SHORT_COUNT.fullmatch(word)
    number = count[1] if count else ""
    number = QUANTITIES.get(number, number)
    candidates: Json = {}
    for f in cap.fields:
        kind = f.format if isinstance(f, ConnectedField) else field_format(cap.id, f.key)
        field = re.fullmatch(rf"(?:{re.escape(f.key)}|{re.escape(f.label)})\s*[:=]\s*(.+)", text, re.I)
        if field:
            candidates[f.key] = field[1].strip()
        elif isinstance(f, ConnectedField) and f.choices:
            if any(option.casefold() == word for option in f.choices):
                candidates[f.key] = word
        elif kind in runtime.FORMATS:
            value = number if kind == "quantity" else word
            if re.fullmatch(runtime.FORMATS[kind][0], value):
                candidates[f.key] = value
    if len(candidates) > 1:
        # A single date may answer the one outstanding date field. Two equally
        # plausible dates require a label, never an arbitrary first match.
        missing = {k: v for k, v in candidates.items() if k not in prior}
        if len(missing) != 1:
            return list(missing or candidates)
        candidates = missing
    if not candidates:
        return None
    clean = (
        runtime.connected_inputs(cap, candidates, suggested=True)
        if isinstance(cap, Connected)
        else runtime.intake_inputs(cap, candidates, suggested=True)
    )
    return clean or list(candidates)


def covers_reply(text: str, values: Json) -> bool:
    """Reject partial model interpretations of edits before inheriting any old fields.

    Every value must come from this turn and every other word must be harmless
    connective text. A missed new product, date, alternative or negation starts
    a fresh draft instead of silently recycling terms.
    """
    if not values:
        return False
    rest = text.casefold()
    for value in sorted(values.values(), key=len, reverse=True):
        pattern = r"(?<![\w-])" + re.escape(value.casefold()) + r"(?![\w-])"
        rest, matches = re.subn(pattern, " ", rest)
        if matches != 1:
            return False
    return not re.sub(
        r"\b(?:from|to|through|until|and|in|at|please|thanks|instead|only|for|make it|just|"
        r"da|dal|a|al|il|e|per|grazie|solo|invece|allora)\b|[\s,.!]",
        "",
        rest,
    )


def extend(draft: Json, choice: Json) -> Json:
    """Merge a trusted patch for the same operation. The caller validates the full result."""
    if (
        choice.get("tool") == draft.get("tool")
        and draft
        and isinstance(choice.get("inputs"), dict)
        and choice["inputs"]
    ):
        return {**choice, "inputs": {**draft["inputs"], **choice["inputs"]}}
    return choice
