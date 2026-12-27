"""Customer-facing details only. Approval always binds the original inputs and terms."""

from __future__ import annotations

import re
from collections import Counter

from .models import Connected, Intake, Json


def _terms(values: Json) -> dict[str, str]:
    """Keep arbitrary public terms. Format an explicit amount in cents without rounding."""
    display = {
        key: ("Yes" if item else "No") if type(item) is bool else str(item)
        for key, item in values.items()
    }
    cents, currency = values.get("total_cents"), values.get("currency")
    if (
        type(cents) is int
        and isinstance(currency, str)
        and re.fullmatch("[A-Z]{3}", currency)
        and "total" not in values
    ):
        units, fraction = divmod(abs(cents), 100)
        del display["total_cents"], display["currency"]
        return {"total": f"{currency} {'-' if cents < 0 else ''}{units}.{fraction:02d}", **display}
    return display


def summary(
    cap: Connected | Intake, inputs: Json, *, offer: Json | None = None, previous: Json | None = None
) -> str:
    """Show every input, the business's own wording and any additional or revised terms."""
    lines = [cap.name]
    if offer:
        lines.append(offer["text"])
    lines.append("")
    labels = Counter(field.label.casefold() for field in cap.fields)
    for field in cap.fields:
        label = field.label
        if labels[label.casefold()] > 1:
            label += f" ({field.key})"
        lines.append(f"{label} · {inputs[field.key]}")
    if offer:
        current = _terms(offer["values"])
        prior = _terms(previous or {})
        terms = []
        for key in dict.fromkeys([*current, *prior]):
            value = current.get(key, "No longer listed")
            changed = key in prior and (key not in current or prior[key] != value)
            raw = offer["values"].get(key)
            if not changed and type(raw) in (str, int) and str(raw) == inputs.get(key):
                continue
            label = key.replace("_", " ").capitalize()
            suffix = f" (was {prior[key]})" if changed else ""
            terms.append(f"{label} · {value}{suffix}")
        if terms:
            lines.extend(["", "Offer", *terms])
    return "\n".join(lines)
