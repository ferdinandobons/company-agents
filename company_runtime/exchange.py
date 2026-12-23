"""Customer messages. Only an exact second turn can authorize a side effect."""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from . import actions, connectors, dialogue, language, runtime
from .catalog import TEMPLATES
from .identity import digest
from .models import Answer, Capability, Config, Connected, Intake, Json, Problem, Snapshot
from .store import Store, latest

CONTEXT = re.compile(r"cnv_[a-f0-9]{48}")
ACCEPT = re.compile(r"(?i)(?:confirm|confermo) (OK-[A-F0-9]{16})[.!]?")
RECEIPT = re.compile(r"(?i)status ((?:req|op)_[0-9a-f]{40})")
TTL = 3600
MAX_MESSAGES = 24
_inflight = threading.Condition()
_interpreting: set[tuple[str, str]] = set()


@dataclass(frozen=True)
class Exposure:
    """Pin a customer endpoint to the settings that the business reviewed."""

    workspace: str
    revision: int
    allowed: frozenset[str]
    accept: bool
    questions: str = "off"
    actions: bool = False

    @classmethod
    def select(
        cls,
        snapshot: Snapshot,
        names: list[str],
        accept: bool,
        questions: str = "off",
        actions: bool = False,
    ) -> Exposure:
        if actions and not names:
            raise Problem("Name each published tool with --expose when allowing business actions.")
        caps = {
            c.id
            for c in snapshot.config.capabilities
            if c.enabled
            and (accept or not isinstance(c, Intake))
            and (actions or not isinstance(c, Connected) or c.mode == "read")
        }
        public = frozenset(names or caps)
        if not public:
            raise Problem(
                "Select an enabled read tool or explicitly allow staff requests with --accept-requests."
            )
        if not public <= caps:
            raise Problem(
                "Only expose enabled tools. Inbox tools need --accept-requests. Connected actions need --allow-actions."
            )
        return cls(snapshot.workspace, snapshot.revision, public, accept, questions, actions)

    def tools(self, config: Config) -> list[Capability]:
        return [
            c
            for c in config.capabilities
            if c.enabled
            and c.id in self.allowed
            and (self.accept or not isinstance(c, Intake))
            and (self.actions or not isinstance(c, Connected) or c.mode == "read")
        ]

    def catalog(self, config: Config) -> list[Json]:
        rows = runtime.tools(self.tools(config))
        for tool in rows:
            if not tool["readOnly"] and not tool.get("connected"):
                schema = tool["inputSchema"]
                schema["properties"].pop("request_id")
                schema["required"].remove("request_id")
                tool["description"] = (
                    "Prepare a staff request. Review the fields before sending the separate confirmation."
                )
        if any(t.get("connected") == "action" for t in rows):
            rows.append(actions.STATUS)
        return rows


@dataclass(frozen=True)
class Turn:
    channel: str
    actor: str
    message_id: str
    context: str | None
    text: str
    data: Json
    action: str = "message"
    author: str = "agent"
    as_of: str | None = None
    body_hash: str = ""

    @property
    def key(self) -> str:
        return digest(self.actor, self.message_id)

    @property
    def fingerprint(self) -> str:
        return digest(
            self.actor,
            self.channel,
            self.context,
            self.action,
            self.author,
            self.text,
            self.data,
            self.as_of,
            self.body_hash,
        )


def event(kind: str, **fields: Any) -> Json:
    return {
        "id": "evt_" + secrets.token_urlsafe(16),
        "type": kind,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        **fields,
    }


def page(cid: str, doc: Json, cursor: str | None = None) -> Json:
    items = doc["events"]
    offset = 0
    if cursor:
        positions = [i for i, entry in enumerate(items) if entry["id"] == cursor]
        if not positions:
            raise Problem("invalid_cursor")
        offset = positions[0] + 1
    return {
        "conversation_id": cid,
        "cursor": items[-1]["id"] if items else cursor,
        "events": items[offset:],
        "working": False,
        "has_more": False,
        "handoff": "none",
        "closed": doc["closed"],
        "responder": "agent",
    }


def prune(db: sqlite3.Connection, now: int) -> None:
    db.execute(
        "DELETE FROM operations WHERE outcome IS NOT NULL AND created<=?", (now - actions.RETENTION,)
    )
    for table in ("exchanges", "turns", "sessions"):
        db.execute(f"DELETE FROM {table} WHERE expires<=?", (now,))


def load(db: sqlite3.Connection, actor: str, cid: str, now: int) -> Json:
    row = db.execute(
        "SELECT body FROM exchanges WHERE id=? AND actor=? AND expires>?", (cid, actor, now)
    ).fetchone()
    if not row:
        raise Problem("conversation_not_found", 404)
    return dict(json.loads(row["body"]))


def replay(db: sqlite3.Connection, turn: Turn, now: int) -> Json | None:
    row = db.execute("SELECT * FROM turns WHERE id=? AND expires>?", (turn.key, now)).fetchone()
    if not row:
        return None
    if row["fingerprint"] != turn.fingerprint:
        raise Problem("request_id_conflict", 409)
    return dict(json.loads(row["response"]))


def select_request(store: Store, scope: Exposure, config: Config, turn: Turn, draft: Json) -> Json:
    """Free text may suggest inputs. The model never gets to authorize an action."""
    if turn.action != "message":
        return {}
    if turn.data:
        return dialogue.extend(draft, turn.data)
    text = turn.text.strip()
    if text.casefold() in dialogue.RESET:
        return {}
    if match := ACCEPT.fullmatch(text):
        return {"confirm": match[1].upper()}
    if receipt := RECEIPT.fullmatch(text):
        return {
            "tool": "operation_status" if receipt[1].startswith("op_") else "request_status",
            "inputs": {"reference": receipt[1]},
        }
    choices = []
    active: dialogue.DraftTool | None = None
    for cap in scope.tools(config):
        if isinstance(cap, Intake) and cap.paused:
            continue
        if text.casefold() in (cap.id, cap.name.casefold()):
            return {"tool": cap.id, "inputs": {}}
        if cap.id == draft.get("tool") and isinstance(cap, (Connected, Intake)):
            active = cap
        template = TEMPLATES.get(cap.id)
        if template and re.search(template["pattern"], text, re.IGNORECASE):
            choices.append(cap)
    if len(choices) == 1 and isinstance(choices[0], Answer):
        return {"tool": choices[0].id, "inputs": {}}
    if active:
        update = dialogue.short_answer(active, draft["inputs"], text)
        if isinstance(update, list):
            return {"clarify": update}
        if update:
            return dialogue.extend(draft, {"tool": active.id, "inputs": update})
    if scope.questions != "off":
        if len(text) > 240:
            raise Problem("Shorten the question to 240 characters or send structured data.")
        session = language.query(store)
        if bool(session["remote"]) != (scope.questions == "deepseek"):
            raise Problem("Model session changed. Use a structured request.", 409)
        result = language.query(
            store,
            language.Question(
                question=text,
                confirm_paid=scope.questions == "deepseek",
                revision=scope.revision,
                allowed_tools=sorted(scope.allowed),
                expected_provider=scope.questions,
                active_tool=active.id if active else None,
                missing=dialogue.hint(active, draft["inputs"]) if active else [],
            ),
        )
        if result.get("tool") in scope.allowed:
            choice = {"tool": result["tool"], "inputs": result["inputs"]}
            if active and not result.get("uncertain") and dialogue.covers_reply(text, result["inputs"]):
                return dialogue.extend(draft, choice)
            return choice
    if len(choices) == 1:
        return {"tool": choices[0].id, "inputs": {}}
    return {}


def prepare_connected(store: Store, scope: Exposure, config: Config, choice: Json) -> Json | None:
    """Contact an approved adapter without a SQLite write lock. No effects in this phase."""
    name = choice.get("tool")
    if not isinstance(name, str) or name not in scope.allowed or set(choice) - {"tool", "inputs"}:
        return None
    cap = config.find(name, enabled=True)
    if not isinstance(cap, Connected):
        return None
    if cap.mode == "action" and not scope.actions:
        raise Problem("This action is unavailable.", 404)
    inputs = choice.get("inputs", {})
    if not isinstance(inputs, dict):
        raise Problem("Use only the requested fields.")
    clean = runtime.connected_inputs(cap, inputs)
    missing = [field for field in cap.fields if field.key not in clean]
    if missing:
        return {
            "status": "needs_details",
            "tool": name,
            "inputs": clean,
            "missing": [field.key for field in missing],
            "text": "Please provide " + ", ".join(runtime.field_hint(field) for field in missing) + ".",
        }
    return {**connectors.preview(store, cap, clean), "tool": name, "inputs": clean}


def connected_reply(doc: Json, prepared: Json, revision: int, now: int) -> Json:
    if prepared["status"] in {"offered", "unavailable", "needs_details", "answered"}:
        doc["draft"] = {"tool": prepared["tool"], "inputs": prepared["inputs"]}
    if prepared["status"] != "offered":
        return prepared
    ttl = min(900, prepared["expires_at"] - now)
    if ttl <= 0:
        raise Problem("This offer expired. Ask for a new offer.", 409)
    code = "OK-" + secrets.token_hex(8).upper()
    doc["pending"] = {
        "id": secrets.token_hex(24),
        "tool": prepared["tool"],
        "inputs": prepared["inputs"],
        "offer_id": prepared["offer_id"],
        "values": prepared["values"],
        "until": now + ttl,
        "revision": revision,
        "code": code,
    }
    details = json.dumps({"inputs": prepared["inputs"], "terms": prepared["values"]}, ensure_ascii=False)
    return {
        "tool": prepared["tool"],
        "status": "awaiting_confirmation",
        "effect": "action",
        "inputs": prepared["inputs"],
        "values": prepared["values"],
        "confirmation": code,
        "expires_in_seconds": ttl,
        "text": f"{prepared['text']} {details}. Nothing submitted yet. Only with customer approval, reply Confirm {code} in this conversation within {ttl} seconds. This changes business records.",
    }


def process(
    db: sqlite3.Connection,
    scope: Exposure,
    config: Config,
    turn: Turn,
    doc: Json,
    selection: Json,
    now: int,
    prepared: Json | None,
    jobs: list[actions.Job],
) -> Json:
    if turn.action == "close":
        doc.update(closed=True, pending=None)
        doc.pop("draft", None)
        doc["events"].append(event("state", closed=True, handoff="none", responder="agent"))
        return {"status": "closed", "text": "Conversation closed."}
    if "confirm" in selection:
        check = doc.get("pending")
        code = selection["confirm"]
        if (
            set(selection) != {"confirm"}
            or not check
            or not isinstance(code, str)
            or not secrets.compare_digest(check["code"].encode(), code.encode())
            or check["revision"] != scope.revision
        ):
            raise Problem("Confirm the exact current preview in the same conversation.", 409)
        if not check.get("reference") and check["until"] <= now:
            raise Problem("This preview expired. Ask for a new preview.", 409)
        doc.pop("draft", None)
        if "offer_id" in check:
            cap = config.find(check["tool"], enabled=True)
            if (
                not scope.actions
                or not isinstance(cap, Connected)
                or cap.mode != "action"
                or cap.id not in scope.allowed
            ):
                raise Problem("This action is unavailable.", 404)
            if check.get("reference"):
                return actions.lookup(db, config, scope.allowed, {"reference": check["reference"]}, jobs)
            return actions.claim(db, cap, check, jobs)
        if not scope.accept:
            raise Problem("This staff request is unavailable.", 404)
        result = Store.invoke_in(
            db,
            config,
            check["tool"],
            {**check["inputs"], "request_id": check["id"]},
            channel=turn.channel,
            allowed=scope.allowed,
        )
        check["reference"] = result["reference"]
        return {**result, "tool": check["tool"]}
    doc["pending"] = None
    if not turn.data and "clarify" in selection:
        # A bare date could refer to pickup or return. Preserve the draft, never its approval.
        draft = doc["draft"]
        keys = selection["clarify"]
        intro = "Which field did you mean?" if len(keys) > 1 else "Please check this field."
        return {
            "status": "needs_details",
            "tool": draft["tool"],
            "inputs": draft["inputs"],
            "missing": keys,
            "text": f"{intro} Send the field name and value for " + " or ".join(keys) + ".",
        }
    doc.pop("draft", None)
    if not turn.data and turn.text.strip().casefold() in dialogue.RESET:
        return {
            "status": "answered",
            "text": "Draft cleared. Existing orders and requests are unchanged.",
        }
    if prepared is not None:
        return connected_reply(doc, prepared, scope.revision, now)
    tools = {t["name"]: t for t in scope.catalog(config)}
    if not selection:
        return {
            "status": "needs_details",
            "text": "What would you like to do? " + " · ".join(t["title"] for t in tools.values()) + ".",
            "tools": list(tools),
        }
    name = selection.get("tool")
    inputs = selection.get("inputs", {})
    if (
        set(selection) - {"tool", "inputs"}
        or not isinstance(name, str)
        or name not in tools
        or not isinstance(inputs, dict)
    ):
        raise Problem("Choose an available tool and send its inputs object.")
    fields = tools[name]["inputSchema"]["properties"]
    if set(inputs) - set(fields):
        raise Problem("Use only the requested fields.")
    if name not in ("operation_status", "request_status"):
        service = config.find(name, enabled=True)
        if isinstance(service, Intake):
            inputs = runtime.intake_inputs(service, inputs)
            doc["draft"] = {"tool": name, "inputs": inputs}
    missing = [key for key in fields if key not in inputs]
    if missing:
        return {
            "status": "needs_details",
            "tool": name,
            "inputs": inputs,
            "missing": missing,
            "text": "Please provide " + ", ".join(fields[key]["description"] for key in missing) + ".",
        }
    if name == "operation_status":
        return actions.lookup(db, config, scope.allowed, inputs, jobs)
    if tools[name]["readOnly"]:
        return {
            **Store.invoke_in(db, config, name, inputs, channel=turn.channel, allowed=scope.allowed),
            "tool": name,
        }
    cap = config.find(name, enabled=True)
    if not isinstance(cap, Intake) or not scope.accept or cap.paused:
        raise Problem("New requests are closed.", 409)
    clean = runtime.normalized(cap, inputs)
    code = "OK-" + secrets.token_hex(8).upper()
    doc["pending"] = {
        "id": secrets.token_hex(24),
        "code": code,
        "inputs": clean,
        "tool": name,
        "until": now + 900,
        "revision": scope.revision,
    }
    return {
        "status": "awaiting_confirmation",
        "tool": name,
        "inputs": clean,
        "confirmation": code,
        "expires_in_seconds": 900,
        "text": f"{cap.name}. {json.dumps(clean, ensure_ascii=False)}. Nothing sent. With the customer's approval reply Confirm {code} in this conversation within 15 minutes. Staff will review the request.",
    }


def exchange(store: Store, scope: Exposure, turn: Turn) -> Json:
    """Keep simultaneous retries of one model message from spending twice."""
    if scope.questions == "off" or turn.data or not turn.text:
        return _exchange(store, scope, turn)
    key = (str(store.file), turn.key)
    with _inflight:
        duplicate = key in _interpreting
        if duplicate:
            if not _inflight.wait_for(lambda: key not in _interpreting, timeout=35):
                raise Problem("Message still in progress. Retry the identical message.", 503)
        else:
            _interpreting.add(key)
    if duplicate:
        # A failed attempt may already have incurred a cost. Never infer again
        # on behalf of an overlapping retry.
        with store.connect() as db:
            latest(db, scope.workspace, scope.revision)
            if saved := replay(db, turn, int(time.time())):
                return saved
        raise Problem("No saved reply. Check the original request before retrying.", 503)
    try:
        return _exchange(store, scope, turn)
    finally:
        with _inflight:
            _interpreting.remove(key)
            _inflight.notify_all()


def _exchange(store: Store, scope: Exposure, turn: Turn) -> Json:
    """Replay exact retries and atomically save the result with any staff request."""
    now = int(time.time())
    with store.connect() as db:
        snapshot = latest(db, scope.workspace, scope.revision)
        if prior := replay(db, turn, now):
            return prior
        existing: Json = {}
        if turn.context:
            existing = load(db, turn.actor, turn.context, now)
            if existing["closed"]:
                raise Problem("conversation_closed", 409)
            sequence = existing["count"]
            if sequence >= MAX_MESSAGES and turn.action != "close":
                raise Problem("rate_limited", 429)
        else:
            if db.execute("SELECT COUNT(*) FROM exchanges WHERE expires>?", (now,)).fetchone()[0] >= 512:
                raise Problem("rate_limited", 429)
            sequence = 0
    chosen = select_request(store, scope, snapshot.config, turn, existing.get("draft", {}))
    prepared = prepare_connected(store, scope, snapshot.config, chosen)
    jobs: list[actions.Job] = []
    now = int(time.time())
    with store.connect(write=True) as db:
        prune(db, now)
        current = latest(db, scope.workspace, scope.revision)
        if prior := replay(db, turn, now):
            return prior
        cid = turn.context or "cnv_" + secrets.token_hex(24)
        if turn.context:
            doc = load(db, turn.actor, cid, now)
            if doc["closed"] or doc["count"] != sequence:
                raise Problem("The conversation changed. Read the latest reply.", 409)
        else:
            if db.execute("SELECT COUNT(*) FROM exchanges").fetchone()[0] >= 512:
                raise Problem("rate_limited", 429)
            doc = {"count": 0, "events": [], "closed": False, "expires": now + TTL}
        if doc["count"] >= MAX_MESSAGES and turn.action != "close":
            raise Problem("rate_limited", 429)
        if turn.channel == "Poppy" and turn.action == "message":
            msg: Json = {"id": turn.message_id, "role": "user", "author": {"type": turn.author}}
            if turn.text:
                msg["text"] = turn.text
            if turn.data:
                msg["data"] = turn.data
            if turn.as_of:
                msg["as_of_cursor"] = turn.as_of
            doc["events"].append(event("message", message=msg))
        result = process(db, scope, current.config, turn, doc, chosen, now, prepared, jobs)
        output = {"result": result, "context": cid, "message_id": "msg_" + secrets.token_hex(16)}
        if turn.channel == "Poppy" and turn.action == "message":
            doc["events"].append(
                event(
                    "message",
                    message={
                        "id": output["message_id"],
                        "role": "company",
                        "author": {"type": "agent"},
                        "as_of_request": turn.message_id,
                        "text": result["text"],
                        "data": {k: v for k, v in result.items() if k != "text"},
                    },
                )
            )
        doc["count"] += 1
        db.execute(
            "INSERT OR REPLACE INTO exchanges VALUES (?,?,?,?)",
            (cid, turn.actor, doc["expires"], json.dumps(doc)),
        )
        db.execute(
            "INSERT INTO turns VALUES (?,?,?,?,?)",
            (turn.key, turn.fingerprint, cid, doc["expires"], json.dumps(output)),
        )
    if not jobs:
        return output
    # The receipt, confirmation and replay entry are durable before the one allowed dispatch.
    job = jobs[0]
    resolution = job.execute(store)
    with store.connect(write=True) as db:
        outcome = actions.save(db, job, resolution)
        output["result"] = outcome
        db.execute(
            "UPDATE turns SET response=? WHERE id=? AND context=?", (json.dumps(output), turn.key, cid)
        )
        if turn.channel == "Poppy" and outcome["status"] != "verifying":
            # Never overwrite concurrent messages with an older copy of the conversation.
            current_doc = load(db, turn.actor, cid, int(time.time()))
            for item in current_doc["events"]:
                message = item.get("message", {})
                if message.get("role") == "company" and message.get("id") == output["message_id"]:
                    message.update(
                        text=outcome["text"], data={k: v for k, v in outcome.items() if k != "text"}
                    )
            db.execute("UPDATE exchanges SET body=? WHERE id=?", (json.dumps(current_doc), cid))
    return output
