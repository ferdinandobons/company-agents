"""Small, explicit operations. Neither a prompt nor a metadata file can register code."""

from __future__ import annotations

import json
import re
import sqlite3
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

import company_agent as planner

from .catalog import field_format
from .models import (
    PRIVATE_REFERENCE,
    Answer,
    Capability,
    Connected,
    ConnectedField,
    Feed,
    FieldValue,
    Intake,
    Json,
    Lookup,
    Problem,
    Question,
    Source,
    text,
)
from .storage import STATE, private_dir

FORMATS = {
    "date": (r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$", "Use a calendar date in YYYY-MM-DD format."),
    "time": (r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$", "Use a local time in 24-hour HH:MM format."),
    "quantity": (r"^[1-9][0-9]{0,8}$", "Enter a positive whole number of up to nine digits."),
}


def inspect_metadata(name: str, data: Json) -> Source:
    """Reuse the planner. Never use a filename or network address supplied by a browser."""
    private_dir(STATE)
    try:
        with tempfile.TemporaryDirectory(dir=STATE) as folder:
            source = Path(folder) / "inventory.json"
            source.write_bytes(json.dumps(data, allow_nan=False).encode())
            inventory = planner.inspect_source(source)
        return Source.model_validate({"name": name, **inventory})
    except (ValueError, RecursionError, UnicodeError, AttributeError):
        raise Problem(
            "Use an expanded OpenAPI 3 export, a complete MCP tool list or a view inventory. "
            "Check the names and remove duplicate or private fields."
        ) from None


def example(cap: Capability) -> Json:
    if isinstance(cap, Feed):
        return {"key": cap.example_key}
    if isinstance(cap, Lookup):
        return {"key": cap.records[0].key}
    if isinstance(cap, (Intake, Connected)):
        return {field.key: field.example for field in cap.fields}
    return {}


def schema(cap: Capability) -> Json:
    properties: Json = {}
    if isinstance(cap, (Lookup, Feed)):
        properties["key"] = {"type": "string", "description": cap.label, "minLength": 1, "maxLength": 80}
    elif isinstance(cap, (Intake, Connected)):
        for field in cap.fields:
            properties[field.key] = {
                "type": "string",
                "description": field.label,
                "minLength": 1,
                "maxLength": 240,
            }
            if isinstance(field, ConnectedField) and field.choices:
                properties[field.key]["enum"] = field.choices
            rule = FORMATS.get(
                field.format if isinstance(field, ConnectedField) else field_format(cap.id, field.key)
            )
            if rule:
                properties[field.key].update(pattern=rule[0], description=field.label + ". " + rule[1])
    if isinstance(cap, Intake):
        properties["request_id"] = {
            "type": "string",
            "pattern": "^[a-zA-Z0-9_-]{16,96}$",
            "description": "Use a fresh random identifier for each request. Keep it unchanged when retrying.",
        }
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def tools(capabilities: list[Capability]) -> list[Json]:
    result = []
    intake = False
    for item in capabilities:
        if not item.enabled:
            continue
        description = item.description
        if isinstance(item, Intake):
            intake = True
            if item.paused:
                continue
            description += " Saves a request in the local staff inbox. It makes no commitment."
        action = isinstance(item, Connected) and item.mode == "action"
        policy: Json = {}
        if isinstance(item, Connected):
            policy["access"] = item.access
            if item.access != "guest":
                description += (
                    " Requires "
                    + (
                        "a verified contact"
                        if item.access == "verified_contact"
                        else "a signed-in customer"
                    )
                    + " via A2A."
                )
            if item.memory.request_hours:
                policy["requestMemory"] = {
                    "hours": item.memory.request_hours,
                    "fields": item.memory.request_fields,
                }
            if item.memory.preferences:
                policy["customerPreferences"] = item.memory.preferences
        if action:
            description += " Get terms first. Only the customer can authorize the separate confirmation."
        result.append(
            {
                "name": item.id,
                "title": item.name,
                "description": description,
                "inputSchema": schema(item),
                "readOnly": not isinstance(item, Intake) and not action,
                **({"connected": item.mode} if isinstance(item, Connected) else {}),
                **policy,
            }
        )
    if intake:
        result.append(
            {
                "name": "request_status",
                "title": "Check a request",
                "description": "Return the status and staff reply for a private receipt reference.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "reference": {
                            "type": "string",
                            "pattern": r"^req_[0-9a-f]{40}$",
                        }
                    },
                    "additionalProperties": False,
                    "required": ["reference"],
                },
                "readOnly": True,
            }
        )
    return result


def check_format(label: str, kind: str, value: str) -> None:
    rule = FORMATS.get(kind)
    if rule and not re.fullmatch(rule[0], value):
        raise Problem(f"Check {label}. " + rule[1])
    if kind == "date":
        try:
            date.fromisoformat(value)
        except ValueError:
            raise Problem(f"Check {label}. Enter a valid date.") from None


def field_value(value: object) -> str:
    try:
        clean = FieldValue.validate_python(value, strict=True)
    except ValidationError:
        raise Problem("Fill each field with one short line. Leave out credentials.") from None
    if PRIVATE_REFERENCE.search(clean):
        raise Problem("Use private references only with the matching status or memory command.")
    return clean


def connected_inputs(
    cap: Connected, fields: Json, *, suggested: bool = False, edited: frozenset[str] = frozenset()
) -> Json:
    """Keep initial structured input strict. Ask again for rejected edits."""
    if not fields.keys() <= {field.key for field in cap.fields}:
        raise Problem("Use only the requested fields.")
    clean: Json = {}
    for field in cap.fields:
        if field.key not in fields:
            continue
        try:
            value = field_value(fields[field.key])
            if field.choices and value not in field.choices:
                matches = [item for item in field.choices if item.casefold() == value.casefold()]
                if not suggested or len(matches) != 1:
                    raise Problem(f"Choose one of the listed values for {field.label}.")
                value = matches[0]
            check_format(field.label, field.format, value)
        except Problem:
            if suggested or field.key in edited:
                continue
            raise
        clean[field.key] = value
    return clean


def field_hint(field: Question, tool: str = "") -> str:
    if isinstance(field, ConnectedField) and field.choices and len(", ".join(field.choices)) <= 100:
        return field.label + " (" + ", ".join(field.choices) + ")"
    kind = field.format if isinstance(field, ConnectedField) else field_format(tool, field.key)
    formats = {
        "date": "YYYY-MM-DD",
        "time": "HH:MM",
        "quantity": "positive whole number, up to 9 digits",
    }
    return field.label + (f" ({formats[kind]})" if kind in formats else "")


def intake_inputs(
    cap: Intake, fields: Json, *, suggested: bool = False, edited: frozenset[str] = frozenset()
) -> Json:
    """Validate a staff request even when the customer supplies one field at a time."""
    if not fields.keys() <= {field.key for field in cap.fields}:
        raise Problem("Use only the requested fields.")
    clean: Json = {}
    for field in cap.fields:
        if field.key not in fields:
            continue
        try:
            value = field_value(fields[field.key])
            check_format(field.label, field_format(cap.id, field.key), value)
        except Problem:
            if suggested or field.key in edited:
                continue
            raise
        clean[field.key] = value
    if (
        cap.id == "request_rental"
        and "start_date" in clean
        and "end_date" in clean
        and clean["end_date"] < clean["start_date"]
    ):
        # A new boundary supersedes an incompatible old one. If both were
        # supplied together there is no evidence for choosing either one.
        if edited.intersection({"start_date", "end_date"}):
            if "end_date" in edited:
                del clean["start_date"]
            if "start_date" in edited:
                del clean["end_date"]
        elif suggested:
            del clean["end_date"]
        else:
            raise Problem("Choose an end date on or after the rental start date.")
    return clean


def normalized(cap: Capability, fields: Json, *, sending: bool = False) -> Json:
    expected = set(example(cap))
    if sending and isinstance(cap, Intake):
        expected.add("request_id")
    if set(fields) != expected:
        raise Problem("Provide exactly the fields requested by this capability.")
    if isinstance(cap, Connected):
        return connected_inputs(cap, fields)
    if isinstance(cap, Intake):
        clean = intake_inputs(cap, {k: v for k, v in fields.items() if k != "request_id"})
        if sending:
            value = fields["request_id"]
            if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{16,96}", value):
                raise Problem(
                    "Use a fresh random request ID of 16 to 96 letters, digits, dashes or underscores."
                )
            clean["request_id"] = value
        return clean
    clean = {key: field_value(value) for key, value in fields.items()}
    if isinstance(cap, (Lookup, Feed)) and len(clean["key"]) > 80:
        raise Problem("Use a lookup key of 80 characters or fewer.")
    return clean


def answer(cap: Capability, inputs: Json, db: sqlite3.Connection | None = None) -> Json:
    """Use normalized inputs only. Previewing a request cannot write to the inbox."""
    if isinstance(cap, Connected):
        return {
            "status": "preview",
            "text": "The fields are valid. This preview did not contact the business system.",
        }
    if isinstance(cap, Answer):
        return {"status": "answered", "text": cap.answer}
    if isinstance(cap, Feed):
        if db is None:
            raise Problem("Connect a data source before trying this lookup.")
        rule = db.execute("SELECT valid_until FROM refresh_rules WHERE feed=?", (cap.feed,)).fetchone()
        if rule and rule[0] <= datetime.now(UTC).isoformat(timespec="seconds"):
            raise Problem("This information is out of date. Try again later or contact staff.", 503)
        entry = db.execute(
            "SELECT record.value, feeds.updated FROM record JOIN feeds ON feeds.id=record.feed "
            "WHERE record.feed=? AND record.key=?",
            (cap.feed, inputs["key"].casefold()),
        ).fetchone()
        if not entry:
            return {"status": "not_found", "text": "No matching entry in the latest local snapshot."}
        return {"status": "answered", "text": entry["value"], "as_of": entry["updated"]}
    if isinstance(cap, Lookup):
        key = inputs["key"].casefold()
        for row in cap.records:
            if row.key.casefold() == key:
                return {"status": "answered", "text": row.value}
        return {
            "status": "not_found",
            "text": "No matching entry. Check the key or ask a member of staff.",
        }
    return {
        "status": "preview",
        "text": "A member of staff would receive this request. Nothing has been sent.",
    }


def read_reference(fields: Json) -> str:
    reference = fields.get("reference")
    if (
        set(fields) != {"reference"}
        or not isinstance(reference, str)
        or not re.fullmatch(r"req_[0-9a-f]{40}", reference)
    ):
        raise Problem("Provide the original request reference.")
    return reference


def booking_result(row: Any) -> Json:
    reply = row["reply"]
    return {
        "status": row["status"],
        "reference": row["reference"],
        "text": text(reply)
        if reply
        else "Waiting for a staff reply. Nothing has been booked or confirmed.",
    }
