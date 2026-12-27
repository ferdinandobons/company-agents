"""Short-lived, typed drafts. A model sees field names, never the saved field values."""

from __future__ import annotations

import re

from . import field_text, runtime
from .catalog import field_format
from .models import Config, Connected, ConnectedField, Intake, Json

DraftTool = Connected | Intake
RESET = {"discard draft", "start over", "annulla bozza", "ricomincia"}

SHORT_COUNT = re.compile(
    r"(?:(?:make it|just|only|actually|allora|solo|invece|facciamo)[ ,]+)*"
    r"(-?[0-9]+|[a-z]+)(?:[ ,]+(?:please|instead|only|thanks|solo|sola|grazie|per favore))*"
)


_REFERENCE = re.compile(
    r"\b(?:same|those|these|that|them|as before|previous|stess[aoei]|quell[aeoi]|quei|"
    r"quest[aeoi]|precedent[ei]|come prima)\b",
    re.I,
)


def refers_back(target: Connected, text: str, supplied: Json) -> bool:
    """Only reuse fields for a clear follow-up. Unexplained words may be a missed edit."""
    grounded, rest = field_text.extract(target, text, supplied)
    if grounded != supplied or not _REFERENCE.search(rest) or field_text.unclaimed_option(target, rest):
        return False
    remaining = _REFERENCE.sub(" ", rest.casefold())
    return not re.sub(
        r"\b(?:what|how|much|would|do|does|are|can|could|i|you|get|give|me|a|the|price|quote|cost|"
        r"for|in|at|please|thanks|quanto|costano|costa|prezzo|preventivo|per|a|mi|fai|puoi|"
        r"fare|un preventivo|un prezzo|gli|le|lo|la|il|vorrei|grazie)\b|[\s,.!?]",
        "",
        remaining,
    )


def _quantity(text: str) -> str:
    word = text.casefold()
    return "1" if word in ("un", "una") else field_text.QUANTITIES.get(word, text)


def hint(cap: DraftTool, prior: Json) -> list[str]:
    return [f.key for f in cap.fields if f.key not in prior]


def _date_fields(cap: DraftTool) -> list[str]:
    return [
        f.key
        for f in cap.fields
        if (f.format if isinstance(f, ConnectedField) else field_format(cap.id, f.key)) == "date"
    ]


def prompt(cap: DraftTool, inputs: Json, *, clarify: list[str] | None = None) -> str:
    """Repeat the known date when asking for another, without inferring an interval."""
    if clarify and len(clarify) > 1:
        names = [f.label for f in cap.fields if f.key in clarify]
        if len({name.casefold() for name in names}) < len(names):
            names = clarify
        options = " or ".join(f"“{name}”" for name in names)
        return f"Which field did you mean? Reply with {options} and the new value."
    missing = clarify or hint(cap, inputs)
    labels = [runtime.field_hint(f, cap.id) for f in cap.fields if f.key in missing]
    dates = _date_fields(cap)
    asking_for_date = bool(set(dates).intersection(missing))
    lines = [
        f"{f.label} · {inputs[f.key]}"
        for f in cap.fields
        if asking_for_date and f.key in dates and f.key in inputs
    ]
    return "\n".join([*lines, "Please provide " + ", ".join(labels) + "."])


def short_answer(
    cap: DraftTool, prior: Json, text: str, *, labelled_only: bool = False
) -> Json | list[str] | None:
    """Return one validated edit, field names to clarify, or None for a new question."""
    word = text.casefold().rstrip(".! ").strip()
    count = SHORT_COUNT.fullmatch(word)
    number = _quantity(count[1]) if count else ""
    candidates: Json = {}
    invalid_counts = []
    for f in cap.fields:
        kind = f.format if isinstance(f, ConnectedField) else field_format(cap.id, f.key)
        field = re.fullmatch(rf"(?:{re.escape(f.key)}|{re.escape(f.label)})\s*[:=]\s*(.*)", text, re.I)
        if field:
            value = field[1].strip()
            if isinstance(f, ConnectedField) and f.choices and kind == "text":
                value = field_text.choice(f, value) or value
            elif kind == "quantity":
                value = _quantity(value)
            elif kind == "date":
                value = field_text.calendar_text(value)
            candidates[f.key] = value
        elif labelled_only:
            continue
        elif isinstance(f, ConnectedField) and f.choices and kind == "text":
            if selected := field_text.choice(f, word):
                candidates[f.key] = selected
        elif kind in runtime.FORMATS:
            value = number if kind == "quantity" else word
            if kind == "date":
                date = re.sub(r"^(?:please|grazie|per favore)[, ]+", "", word)
                date = re.sub(r"[, ]+(?:please|thanks|grazie|per favore)$", "", date)
                value = field_text.calendar_text(re.sub(r"^(?:on|il)\s+", "", date))
            if re.fullmatch(runtime.FORMATS[kind][0], value):
                candidates[f.key] = value
            elif kind == "quantity" and re.fullmatch(r"-?[0-9]+|zero", value):
                invalid_counts.append(f.key)
    if len(candidates) > 1:
        # A single date may answer the one outstanding date field. Two equally
        # plausible dates require a label, never an arbitrary first match.
        missing = {k: v for k, v in candidates.items() if k not in prior}
        if len(missing) != 1:
            return list(missing or candidates)
        candidates = missing
    if not candidates:
        # A valid product code such as "0" wins over a possible invalid count.
        return invalid_counts or None
    clean = (
        runtime.connected_inputs(cap, candidates, suggested=True)
        if isinstance(cap, Connected)
        else runtime.intake_inputs(cap, candidates, suggested=True)
    )
    return clean or list(candidates)


def ambiguous_dates(cap: DraftTool, draft: Json, values: Json) -> list[str]:
    """A model suggestion alone cannot decide which of two known dates changed."""
    dates = _date_fields(cap)
    if len(dates) < 2 or len(values.keys() & set(dates)) != 1:
        return []
    missing = [key for key in dates if key not in draft["inputs"]]
    if len(missing) == 1 and missing[0] in values:
        return []
    return dates


def covers_reply(cap: DraftTool, text: str, values: Json, prior: Json) -> bool:
    """Reject partial model interpretations of edits before inheriting any old fields.

    Every value must come from this turn and every other word must be harmless
    connective text. A missed new product, date, alternative or negation starts
    a fresh draft instead of silently recycling terms.
    """
    if not values or field_text.negated(text):
        return False
    # A correction can repeat an already selected option. Only exact options
    # and approved aliases may serve as context, never arbitrary saved text.
    options = {
        f.key: prior[f.key]
        for f in cap.fields
        if isinstance(f, ConnectedField) and f.format == "text" and f.choices and f.key in prior
    }
    grounded, rest = field_text.extract(cap, text, {**options, **values})
    if field_text.unclaimed_option(cap, rest) or not values.items() <= grounded.items():
        return False
    return not re.sub(
        r"\b(?:from|to|through|until|and|in|at|please|thanks|instead|only|for|make it|just|inclusive|"
        r"i(?: would|'d) like to|pick (?:it|them) up|pickup|collect|"
        r"da|dal|a|al|e|per|grazie|solo|invece|allora|inclus[ie]|rettifico|il preventivo|il|"
        r"mi serv(?:e|ono)|lascia(?:mo)? invariat[ei] (?:le date|la sede)(?: e (?:la sede|le date))?)\b|"
        r"\b(?:dall|all)['’](?=\s)|(?<=\s)[–-](?=\s)|[\s,.!]",
        "",
        rest.casefold(),
    )


def clarify(draft: Json, keys: list[str]) -> None:
    """Keep ambiguous values out of quotes, saved requests and handoffs between tools."""
    inputs = draft["inputs"]
    if len(keys) == 1:
        inputs.pop(keys[0], None)
        if keys[0] in draft.get("held", {}):
            draft.pop("held")
        return
    if set(keys) != draft.get("held", {}).keys():
        draft.pop("held", None)
        if all(key in inputs for key in keys):
            draft["held"] = {key: inputs[key] for key in keys}
    for key in keys:
        inputs.pop(key, None)


def extend(cap: DraftTool, draft: Json, patch: Json) -> Json:
    """Keep compatible values only. A rejected edit leaves that field unanswered."""
    edited = frozenset(patch)
    held = draft.get("held", {})
    # Only an explicit correction can disambiguate a previously withheld field.
    other = held if edited.intersection(held) else {}
    merged = {**draft["inputs"], **other, **patch}
    clean = (
        runtime.connected_inputs(cap, merged, edited=edited)
        if isinstance(cap, Connected)
        else runtime.intake_inputs(cap, merged, edited=edited)
    )
    return {"tool": cap.id, "inputs": clean}


def structured(config: Config, allowed: frozenset[str], draft: Json, choice: Json) -> Json:
    if (
        draft
        and set(choice) == {"tool", "inputs"}
        and choice["tool"] == draft["tool"]
        and draft["tool"] in allowed
        and isinstance(choice["inputs"], dict)
        and choice["inputs"]
    ):
        cap = config.find(draft["tool"], enabled=True)
        if isinstance(cap, (Connected, Intake)):
            return extend(cap, draft, choice["inputs"])
    return carry(config, allowed, draft, choice)


def carry(
    config: Config, allowed: frozenset[str], draft: Json, choice: Json, *, text: str | None = None
) -> Json:
    """Translate only reviewed fields. Never reuse an offer, a receipt or a confirmation."""
    origin, name = draft.get("tool"), choice.get("tool")
    supplied = choice.get("inputs", {})
    if (
        not origin
        or not isinstance(name, str)
        or name == origin
        or name not in allowed
        or origin not in allowed
        or not isinstance(supplied, dict)
        or set(choice) - {"tool", "inputs"}
    ):
        return choice
    target = config.find(name, enabled=True)
    previous = config.find(origin, enabled=True)
    if (
        not isinstance(target, Connected)
        or not isinstance(previous, Connected)
        or target.connector != previous.connector
        or target.build != previous.build
        or target.access != previous.access
    ):
        return choice
    mapping = target.memory.carry_from.get(origin)
    if not mapping or (text is not None and not refers_back(target, text, supplied)):
        return choice
    known = draft["inputs"]
    fields = {dest: known[key] for dest, key in mapping.items() if key in known}
    return {"tool": name, "inputs": runtime.connected_inputs(target, {**fields, **supplied})}
