"""Explicit customer memory. Store a few reviewed inputs, never an offer or permission."""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
import time
from typing import TYPE_CHECKING

from . import runtime
from .identity import digest
from .models import Config, Connected, Json, Problem
from .store import Store

if TYPE_CHECKING:
    from .exchange import Exposure, Turn

REFERENCE = re.compile(r"draft_[a-f0-9]{48}")
UNAVAILABLE = "This saved request is unavailable. Start a new request."
INVALID = "Use one memory operation in a separate data part."
MAX_ENTRIES = 5000
PREFERENCE_DAYS = 90


def overview(store: Store, *, purge: bool = False) -> Json:
    """Operational counters only. A maintenance check must not reveal a customer's fields."""
    with store.connect(write=purge) as db:
        now = int(time.time())
        removed = prune(db, now) if purge else 0
        counts = {}
        for table, label in (
            ("exchanges", "conversation_memory"),
            ("saved_requests", "request_memory"),
            ("preferences", "customer_preferences"),
        ):
            total, expired = db.execute(
                f"SELECT COUNT(*), COUNT(*) FILTER (WHERE expires<=?) FROM {table}", (now,)
            ).fetchone()
            counts[label] = {"unexpired": total - expired, "expired": expired}
        return {"workspace": store.key, "counts": counts, "removed": removed}


def prune(db: sqlite3.Connection, now: int) -> int:
    removed = 0
    for table in ("exchanges", "turns", "sessions", "saved_requests", "preferences"):
        removed += db.execute(f"DELETE FROM {table} WHERE expires<=?", (now,)).rowcount
    return removed


def command(turn: Turn) -> Json:
    if turn.action != "message":
        return {}
    if "memory" in turn.data:
        if turn.text or not isinstance(turn.data["memory"], str):
            raise Problem(INVALID)
        return turn.data
    if not turn.data:
        # Exact commands bypass model inference, including when a reference is malformed.
        if turn.text.casefold() in {"save draft", "salva bozza"}:
            return {"memory": "save_request"}
        match = re.fullmatch(r"(?i)(resume|forget|riprendi|elimina) (draft_\S+)", turn.text)
        if match:
            name = (
                "resume_request" if match[1].casefold() in ("resume", "riprendi") else "forget_request"
            )
            return {"memory": name, "reference": match[2]}
    return {}


def _tool(config: Config, scope: Exposure, name: object) -> Connected:
    if isinstance(name, str) and name in scope.candidates:
        cap = config.find(name, enabled=True)
        if isinstance(cap, Connected):
            return cap
    raise Problem("Choose a published tool that supports this memory option.", 403)


def _saved(db: sqlite3.Connection, scope: Exposure, turn: Turn, cmd: Json, now: int) -> sqlite3.Row:
    ref = cmd.get("reference")
    if set(cmd) != {"memory", "reference"} or not isinstance(ref, str) or not REFERENCE.fullmatch(ref):
        raise Problem(INVALID)
    row = db.execute(
        "SELECT * FROM saved_requests WHERE id=? AND actor=? AND revision=? AND expires>?",
        (digest(ref), turn.actor, scope.revision, now),
    ).fetchone()
    if not row or row["tool"] not in scope.candidates:
        raise Problem(UNAVAILABLE, 404)
    return row


def resume(db: sqlite3.Connection, scope: Exposure, turn: Turn, cmd: Json, now: int) -> Json:
    if turn.context:
        raise Problem("Resume a saved request in a new conversation.")
    row = _saved(db, scope, turn, cmd, now)
    return {"tool": row["tool"], "inputs": json.loads(row["fields"])}


def _save(
    db: sqlite3.Connection, scope: Exposure, config: Config, turn: Turn, doc: Json, now: int
) -> Json:
    draft = doc.get("draft") or {}
    cap = _tool(config, scope, draft.get("tool"))
    policy = cap.memory
    values = {k: v for k, v in draft["inputs"].items() if k in policy.request_fields}
    if not policy.request_hours or not values:
        raise Problem("There are no approved fields to save for this request.")
    values = runtime.connected_inputs(cap, values)
    if db.execute("SELECT COUNT(*) FROM saved_requests").fetchone()[0] >= MAX_ENTRIES:
        raise Problem("Saved requests are full. Try again later.", 503)
    ref = "draft_" + secrets.token_hex(24)
    ttl = policy.request_hours * 3600
    db.execute(
        "INSERT INTO saved_requests (id,actor,revision,tool,fields,expires) VALUES (?,?,?,?,?,?)",
        (digest(ref), turn.actor, scope.revision, cap.id, json.dumps(values), now + ttl),
    )
    doc.pop("draft")
    doc["pending"] = None
    return {
        "status": "saved",
        "tool": cap.id,
        "reference": ref,
        "saved_fields": list(values),
        "expires_in_seconds": ttl,
        "text": f"Draft saved for {policy.request_hours} hours. Nothing ordered. Keep {ref} private. "
        "Resume it once in a new conversation to check current terms.",
    }


def _preferences(db: sqlite3.Connection, scope: Exposure, cap: Connected, now: int) -> Json:
    customer = scope.customer
    if not customer or customer.level != "signed_in" or not cap.memory.preferences:
        raise Problem("Sign in with the business and choose a tool that supports preferences.", 403)
    customer.require(cap)
    row = db.execute(
        "SELECT fields FROM preferences WHERE customer=? AND tool=? AND revision=? AND expires>?",
        (customer.key, cap.id, scope.revision, now),
    ).fetchone()
    return dict(json.loads(row["fields"])) if row else {}


def defaults(db: sqlite3.Connection, scope: Exposure, config: Config, choice: Json, now: int) -> Json:
    """Use a customer's choices only for missing fields in a new structured request."""
    name = choice.get("tool")
    if not scope.customer or not isinstance(name, str) or name not in scope.allowed:
        return {}
    cap = config.find(name, enabled=True)
    inputs = choice.get("inputs", {})
    if not isinstance(cap, Connected) or not cap.memory.preferences or not isinstance(inputs, dict):
        return {}
    saved = _preferences(db, scope, cap, now)
    return {k: v for k, v in saved.items() if k in cap.memory.preferences and k not in inputs}


def _manage_preferences(
    db: sqlite3.Connection, scope: Exposure, config: Config, cmd: Json, now: int
) -> Json:
    name = cmd["memory"]
    if name not in ("set_preferences", "show_preferences", "forget_preferences"):
        raise Problem(INVALID)
    keys = {"memory", "tool"}
    if name == "set_preferences":
        keys.add("inputs")
    if set(cmd) != keys:
        raise Problem(INVALID)
    cap = _tool(config, scope, cmd["tool"])
    current = _preferences(db, scope, cap, now)
    assert scope.customer
    owner = scope.customer.key
    result: Json = {"status": "answered", "tool": cap.id}
    if name == "forget_preferences":
        db.execute("DELETE FROM preferences WHERE customer=? AND tool=?", (owner, cap.id))
        return {**result, "text": "Preferences removed. Existing requests are unchanged."}
    if name == "show_preferences":
        return {**result, "preferences": current, "text": "Saved choices: " + json.dumps(current)}
    values = cmd["inputs"]
    if not isinstance(values, dict) or not values or not values.keys() <= set(cap.memory.preferences):
        raise Problem("Choose only the listed preference fields.")
    clean = runtime.connected_inputs(cap, values)
    if not current and db.execute("SELECT COUNT(*) FROM preferences").fetchone()[0] >= MAX_ENTRIES:
        raise Problem("Preferences are full. Try again later.", 503)
    db.execute(
        "INSERT OR REPLACE INTO preferences (customer,tool,revision,fields,expires) VALUES (?,?,?,?,?)",
        (owner, cap.id, scope.revision, json.dumps(clean), now + PREFERENCE_DAYS * 86400),
    )
    return {
        **result,
        "preferences": clean,
        "text": f"Preferences saved for {PREFERENCE_DAYS} days. "
        "You can change or remove them at any time.",
    }


def apply(
    db: sqlite3.Connection, scope: Exposure, config: Config, turn: Turn, doc: Json, cmd: Json, now: int
) -> Json | None:
    """Consume references under the same lock as the new preview and replay receipt."""
    match cmd["memory"]:
        case "save_request":
            if set(cmd) != {"memory"}:
                raise Problem(INVALID)
            return _save(db, scope, config, turn, doc, now)
        case "resume_request" | "forget_request":
            row = _saved(db, scope, turn, cmd, now)
            db.execute("DELETE FROM saved_requests WHERE id=?", (row["id"],))
            if cmd["memory"] == "resume_request":
                return None  # The caller records a fresh preview inside this transaction.
            return {"status": "answered", "text": "Saved draft removed. Existing orders are unchanged."}
        case _:
            if turn.context:
                raise Problem("Manage preferences in a separate new conversation.")
            return _manage_preferences(db, scope, config, cmd, now)
