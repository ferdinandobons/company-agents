"""Customer messages. Only an exact second turn can authorize a side effect."""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from . import actions, connectors, customer_memory, dialogue, language, runtime
from .catalog import TEMPLATES
from .customer_access import DENIED, Customer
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
    customer: Customer | None = None
    model_service: language.ServicePolicy | None = None

    @property
    def candidates(self) -> frozenset[str]:
        # A grant can span tools. One message, including model inference and
        # draft management, is limited to the caller's explicit selection.
        return frozenset([self.customer.selected]) if self.customer else self.allowed

    def for_customer(self, config: Config, customer: Customer | None = None) -> Exposure:
        """Only published operations in the current authorization may run or reach the model."""
        allowed = set()
        for cap in self.tools(config):
            if customer is None:
                if not isinstance(cap, Connected) or cap.access == "guest":
                    allowed.add(cap.id)
            elif (
                isinstance(cap, Connected)
                and cap.id in customer.allowed
                and cap.connector == customer.connector
                and cap.build == customer.build
                and cap.access == customer.level
            ):
                allowed.add(cap.id)
        if not allowed:
            raise Problem(DENIED, 403)
        return replace(self, allowed=frozenset(allowed), customer=customer)

    @classmethod
    def select(
        cls,
        snapshot: Snapshot,
        names: list[str],
        accept: bool,
        questions: str = "off",
        actions: bool = False,
        *,
        model_service: language.ServicePolicy | None = None,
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
        return cls(
            snapshot.workspace,
            snapshot.service_revision,
            public,
            accept,
            questions,
            actions,
            model_service=model_service,
        )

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
                    config.find(tool["name"], enabled=True).description
                    + " Only a separate confirmation sends the request to staff for review."
                )
        if any(t.get("connected") == "action" for t in rows):
            rows.append(
                {
                    **actions.STATUS,
                    "description": actions.STATUS["description"]
                    + " Use the same access as the original action.",
                }
            )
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
    poppy_context: Json | None = None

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


def _poppy_reply(turn: Turn, message_id: str, result: Json) -> Json:
    return event(
        "message",
        message={
            "id": message_id,
            "role": "company",
            "author": {"type": "agent"},
            "as_of_request": turn.message_id,
            "text": result["text"],
            "data": {k: v for k, v in result.items() if k != "text"},
        },
    )


def _poppy_pending(doc: Json, now: int, *, closing: bool = False) -> None:
    """Keep the original receipt readable even if the worker stops during dispatch."""
    jobs = doc.get("poppy_jobs", {})
    for key, job in list(jobs.items()):
        if closing or now >= job["until"]:
            doc["events"].append(job["receipt"])
            del jobs[key]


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
        "working": bool(doc.get("poppy_jobs")) and not doc["closed"],
        "has_more": False,
        "handoff": "none",
        "closed": doc["closed"],
        "responder": "agent",
    }


def prune(db: sqlite3.Connection, now: int) -> None:
    db.execute(
        "DELETE FROM operations WHERE outcome IS NOT NULL AND resolved_at<=?", (now - actions.RETENTION,)
    )
    customer_memory.prune(db, now)


def load(db: sqlite3.Connection, actor: str, cid: str, now: int) -> Json:
    row = db.execute(
        "SELECT body FROM exchanges WHERE id=? AND actor=? AND expires>?", (cid, actor, now)
    ).fetchone()
    if not row:
        raise Problem("conversation_not_found", 404)
    return dict(json.loads(row["body"]))


def read_poppy_page(store: Store, scope: Exposure, actor: str, cid: str, cursor: str | None) -> Json:
    """A delivered cursor must still exist if a concurrent dispatch finishes."""
    with store.connect() as db:
        latest(db, scope.workspace, service_revision=scope.revision)
        now = int(time.time())
        doc = load(db, actor, cid, now)
        if not any(now >= item["until"] for item in doc.get("poppy_jobs", {}).values()):
            return page(cid, doc, cursor)
    # Only delayed replies need a writer. Recheck after obtaining the lock.
    with store.connect(write=True) as db:
        latest(db, scope.workspace, service_revision=scope.revision)
        now = int(time.time())
        doc = load(db, actor, cid, now)
        _poppy_pending(doc, now)
        db.execute("UPDATE exchanges SET body=? WHERE id=?", (json.dumps(doc), cid))
        return page(cid, doc, cursor)


def replay(db: sqlite3.Connection, turn: Turn, now: int) -> Json | None:
    row = db.execute("SELECT * FROM turns WHERE id=? AND expires>?", (turn.key, now)).fetchone()
    if not row:
        return None
    if row["fingerprint"] != turn.fingerprint:
        raise Problem("request_id_conflict", 409)
    return dict(json.loads(row["response"]))


def select_request(
    store: Store,
    scope: Exposure,
    config: Config,
    turn: Turn,
    draft: Json,
    *,
    before_inference: Callable[[], None] | None = None,
    after_inference: Callable[[Json], None] | None = None,
) -> Json:
    """Free text may suggest inputs. The model never gets to authorize an action."""
    if turn.action != "message":
        return {}
    if turn.data:
        return dialogue.structured(config, scope.allowed, draft, turn.data)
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
    named = []
    normalized = text.casefold()
    active: dialogue.DraftTool | None = None
    for cap in scope.tools(config):
        if cap.id not in scope.candidates:
            continue
        if isinstance(cap, Intake) and cap.paused:
            continue
        if normalized == cap.id:
            return dialogue.carry(config, scope.allowed, draft, {"tool": cap.id, "inputs": {}})
        if normalized == cap.name.casefold():
            named.append(cap.id)
        if cap.id == draft.get("tool") and isinstance(cap, (Connected, Intake)):
            active = cap
        template = TEMPLATES.get(cap.id)
        if template and re.search(template["pattern"], text, re.IGNORECASE):
            choices.append(cap)
    answer = len(choices) == 1 and isinstance(choices[0], Answer)
    if active:
        # A labelled edit like "Location: West" answers the current question.
        # An unlabelled request for locations can still switch services.
        update = dialogue.short_answer(
            active, draft["inputs"], text, labelled_only=bool(named) or answer
        )
        if isinstance(update, list):
            return {"clarify": update}
        if update:
            return dialogue.extend(active, draft, update)
    if len(named) > 1:
        return {"alternatives": named}
    if named:
        return dialogue.carry(config, scope.allowed, draft, {"tool": named[0], "inputs": {}})
    if answer:
        return {"tool": choices[0].id, "inputs": {}}
    if scope.questions != "off":
        if len(text) > 240:
            raise Problem("Shorten the question to 240 characters or send structured data.")
        session = language.query(store)
        if bool(session["remote"]) != (scope.questions == "deepseek"):
            raise Problem("Model session changed. Use a structured request.", 409)
        if scope.model_service:
            scope.model_service.check(session)
        if before_inference:
            before_inference()
        question = language.RouteOnly if after_inference else language.Question
        result = language.query(
            store,
            question(
                question=text,
                confirm_paid=scope.questions == "deepseek",
                service_revision=scope.revision,
                allowed_tools=sorted(scope.candidates),
                expected_provider=scope.questions,
                expected_model=session.get("model"),
                expected_service=scope.model_service,
                active_tool=active.id if active else None,
                missing=dialogue.hint(active, draft["inputs"]) if active else [],
            ),
        )
        if after_inference:
            after_inference(result)
        if result.get("tool") in scope.candidates:
            choice = {"tool": result["tool"], "inputs": result["inputs"]}
            if active and not result.get("uncertain"):
                if choice["tool"] == active.id:
                    covered = dialogue.covers_reply(active, text, result["inputs"], draft["inputs"])
                    if unclear := dialogue.ambiguous_dates(active, draft, result["inputs"]):
                        # A mixed correction may also replace a quantity or a
                        # destination. Keep only the explicit, unambiguous fields.
                        other = {k: v for k, v in result["inputs"].items() if k not in unclear}
                        if other or not covered:
                            return {"tool": active.id, "inputs": other}
                        return {"clarify": unclear}
                    if covered:
                        # Only an explicit field label or a structured edit may
                        # resolve ambiguous fields withheld from a previous turn.
                        return dialogue.extend(active, {"inputs": draft["inputs"]}, choice["inputs"])
                elif result.get("continue_draft") is True:
                    return dialogue.carry(config, scope.allowed, draft, choice, text=text)
            return choice
    if len(choices) == 1:
        return {"tool": choices[0].id, "inputs": {}}
    return {}


def connected_fields(scope: Exposure, config: Config, choice: Json) -> tuple[Connected, Json] | None:
    """Validate the selected operation and fields without contacting the adapter."""
    name = choice.get("tool")
    if not isinstance(name, str) or name not in scope.allowed or set(choice) - {"tool", "inputs"}:
        return None
    cap = config.find(name, enabled=True)
    if not isinstance(cap, Connected):
        return None
    if scope.customer:
        scope.customer.require(cap)
    if cap.mode == "action" and not scope.actions:
        raise Problem("This action is unavailable.", 404)
    inputs = choice.get("inputs", {})
    if not isinstance(inputs, dict):
        raise Problem("Use only the requested fields.")
    return cap, runtime.connected_inputs(cap, inputs)


def prepare_connected(store: Store, scope: Exposure, cap: Connected, clean: Json) -> Json:
    """Contact an approved adapter without a SQLite write lock. No effects in this phase."""
    missing = [field for field in cap.fields if field.key not in clean]
    if missing:
        return {
            "status": "needs_details",
            "tool": cap.id,
            "inputs": clean,
            "missing": [field.key for field in missing],
            "text": dialogue.prompt(cap, clean),
        }
    return {
        **connectors.preview(store, cap, clean, customer=scope.customer),
        "tool": cap.id,
        "inputs": clean,
    }


def confirmation_window(doc: Json, now: int) -> int:
    if doc["count"] + 1 >= MAX_MESSAGES or doc["expires"] <= now:
        raise Problem("Start a new conversation so there is time to confirm the request.", 409)
    return min(900, doc["expires"] - now)


def deadline(until: int, ttl: int) -> str:
    """A replay of a preview must show the original deadline, even after expiry."""
    stop = datetime.fromtimestamp(until, UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return f"{stop} ({ttl} seconds from issue)"


def connected_reply(doc: Json, prepared: Json, revision: int, now: int) -> Json:
    if prepared["status"] in {"offered", "unavailable", "needs_details", "answered"}:
        doc["draft"] = {"tool": prepared["tool"], "inputs": prepared["inputs"]}
    if prepared["status"] != "offered":
        return prepared
    ttl = min(confirmation_window(doc, now), prepared["expires_at"] - now)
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
        "expires_at": now + ttl,
        "expires_in_seconds": ttl,
        "text": (
            f"{prepared['text']} {details}. Nothing submitted yet. Only with customer approval, "
            f"reply Confirm {code} in this conversation before {deadline(now + ttl, ttl)}. "
            "This changes business records."
        ),
    }


def _confirmation(
    doc: Json, selection: Json, scope: Exposure, config: Config, now: int
) -> tuple[Json, Connected | None]:
    """Check the same conditions before adapter I/O and again under the claim lock."""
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
    if "offer_id" not in check:
        if not scope.accept:
            raise Problem("This staff request is unavailable.", 404)
        return check, None
    cap = config.find(check["tool"], enabled=True)
    if (
        not scope.actions
        or not isinstance(cap, Connected)
        or cap.mode != "action"
        or cap.id not in scope.allowed
    ):
        raise Problem("This action is unavailable.", 404)
    if scope.customer:
        scope.customer.require(cap)
    return check, cap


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
        if not doc["closed"]:
            _poppy_pending(doc, now, closing=True)
            doc.update(closed=True, pending=None)
            doc.pop("draft", None)
            doc["events"].append(event("state", closed=True, handoff="none", responder="agent"))
        return {"status": "closed", "text": "Conversation closed."}
    if turn.channel == "Poppy" and turn.action != "message":
        if turn.action == "handoff":
            for state in ("pending", "none"):
                doc["events"].append(event("state", closed=False, handoff=state, responder="agent"))
            return {"status": "unavailable", "text": "No staff are available for live chat here."}
        # A context update or a handoff cancellation never edits a quote or calls a tool.
        return {"status": "acknowledged"}
    if "confirm" in selection:
        check, operation = _confirmation(doc, selection, scope, config, now)
        doc.pop("draft", None)
        if operation:
            if check.get("reference"):
                return actions.lookup(
                    db, config, scope.allowed, {"reference": check["reference"]}, jobs, scope.customer
                )
            return actions.claim(db, operation, check, jobs, scope.customer)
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
        dialogue.clarify(draft, keys)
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
    if not turn.data and "alternatives" in selection:
        options = selection["alternatives"]
        return {
            "status": "needs_details",
            "tools": options,
            "text": "Which service did you mean? Reply with its ID.\n"
            + "\n".join(f"{key} · {tools[key]['description']}" for key in options),
        }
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
    service = None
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
            "text": dialogue.prompt(service, inputs)
            if isinstance(service, Intake)
            else "Please provide " + ", ".join(fields[key]["description"] for key in missing) + ".",
        }
    if name == "operation_status":
        return actions.lookup(db, config, scope.allowed, inputs, jobs, scope.customer)
    if tools[name]["readOnly"]:
        return {
            **Store.invoke_in(db, config, name, inputs, channel=turn.channel, allowed=scope.allowed),
            "tool": name,
        }
    cap = config.find(name, enabled=True)
    if not isinstance(cap, Intake) or not scope.accept or cap.paused:
        raise Problem("New requests are closed.", 409)
    clean = runtime.normalized(cap, inputs)
    ttl = confirmation_window(doc, now)
    code = "OK-" + secrets.token_hex(8).upper()
    doc["pending"] = {
        "id": secrets.token_hex(24),
        "code": code,
        "inputs": clean,
        "tool": name,
        "until": now + ttl,
        "revision": scope.revision,
    }
    return {
        "status": "awaiting_confirmation",
        "tool": name,
        "inputs": clean,
        "confirmation": code,
        "expires_at": now + ttl,
        "expires_in_seconds": ttl,
        "text": (
            f"{cap.name}. {json.dumps(clean, ensure_ascii=False)}. Nothing sent. With the customer's "
            f"approval reply Confirm {code} in this conversation before {deadline(now + ttl, ttl)}. "
            "Staff will review the request."
        ),
    }


def _saved_reply(store: Store, scope: Exposure, turn: Turn) -> Json | None:
    """Another request with the same ID may have completed while we were waiting."""
    with store.connect() as db:
        latest(db, scope.workspace, service_revision=scope.revision)
        if scope.customer:
            scope.customer.check_time()
        return replay(db, turn, int(time.time()))


def exchange(store: Store, scope: Exposure, turn: Turn) -> Json:
    """Keep simultaneous retries of one model message from spending twice."""
    if scope.customer:
        scope.customer.check_time()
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
        if saved := _saved_reply(store, scope, turn):
            return saved
        raise Problem("No saved reply. Check the original request before retrying.", 503)
    try:
        return _exchange(store, scope, turn)
    finally:
        with _inflight:
            _interpreting.remove(key)
            _inflight.notify_all()


def _continue(
    db: sqlite3.Connection, turn: Turn, previous: Json, now: int, *, edit: Json | None = None
) -> Json:
    """Only finish work for the conversation and draft that started it."""
    assert turn.context
    doc = load(db, turn.actor, turn.context, now)
    if doc["closed"] and turn.action != "close":
        raise Problem("conversation_closed", 409)
    if turn.action == "message":
        changed = doc.get("draft") != previous.get("draft")
        same_edit = edit is not None and doc.get("draft") == edit
        if doc["count"] != previous["count"] or (changed and not same_edit):
            raise Problem("The conversation changed. Read the latest reply.", 409)
    return doc


def _remember_edit(store: Store, scope: Exposure, turn: Turn, existing: Json, edit: Json) -> Json | None:
    """Preserve corrected fields even on an outage, without a price or approval."""
    with store.connect(write=True) as db:
        now = int(time.time())
        latest(db, scope.workspace, service_revision=scope.revision)
        if scope.customer:
            scope.customer.check_time()
        if prior := replay(db, turn, now):
            return prior
        doc = _continue(db, turn, existing, now, edit=edit)
        doc["draft"] = edit
        db.execute("UPDATE exchanges SET body=? WHERE id=?", (json.dumps(doc), turn.context))
    return None


def _exchange(store: Store, scope: Exposure, turn: Turn) -> Json:
    """Replay exact retries and atomically save the result with any staff request."""
    cmd = customer_memory.command(turn)
    restored: Json = {}
    defaults: Json = {}
    # Retire an outstanding approval before an edit can block on inference or
    # the adapter. A failed quote must not leave the old confirmation usable.
    editing = bool(
        turn.context
        and turn.action == "message"
        and not cmd
        and not (set(turn.data) == {"confirm"} if turn.data else ACCEPT.fullmatch(turn.text.strip()))
    )
    with store.connect(write=editing) as db:
        now = int(time.time())
        snapshot = latest(db, scope.workspace, service_revision=scope.revision)
        if scope.customer:
            scope.customer.check_time()
        if prior := replay(db, turn, now):
            return prior
        existing: Json = {}
        if turn.context:
            existing = load(db, turn.actor, turn.context, now)
            if existing["closed"] and turn.action != "close":
                raise Problem("conversation_closed", 409)
            if existing["count"] >= MAX_MESSAGES and turn.action == "message":
                raise Problem("rate_limited", 429)
            pending = existing.get("pending")
            if editing and pending and not pending.get("reference"):
                existing["pending"] = None
                db.execute(
                    "UPDATE exchanges SET body=? WHERE id=?", (json.dumps(existing), turn.context)
                )
        else:
            if db.execute("SELECT COUNT(*) FROM exchanges WHERE expires>?", (now,)).fetchone()[0] >= 512:
                raise Problem("rate_limited", 429)
        if cmd.get("memory") == "resume_request":
            restored = customer_memory.resume(db, scope, turn, cmd, now)
        if not cmd and not turn.context and turn.data:
            defaults = customer_memory.defaults(db, scope, snapshot.config, turn.data, now)
    chosen = (
        restored
        if cmd
        else select_request(store, scope, snapshot.config, turn, existing.get("draft", {}))
    )
    if defaults:
        chosen = {**chosen, "inputs": {**defaults, **chosen.get("inputs", {})}}
    if "confirm" in chosen:
        check, operation = _confirmation(existing, chosen, scope, snapshot.config, now)
        if operation and not check.get("reference"):
            # A failed preflight cannot have changed a business record. Do not
            # issue an unresolvable receipt or hold the write lock across I/O.
            try:
                connectors.checked(store, operation)
            except Problem as error:
                if saved := _saved_reply(store, scope, turn):
                    return saved
                if error.status == 503:
                    raise Problem(
                        "The business system is unavailable. This attempt did not submit the action. "
                        "Retry the same confirmation before it expires.",
                        503,
                    ) from None
                raise
    prepared = None
    fields = connected_fields(scope, snapshot.config, chosen)
    if fields:
        cap, inputs = fields
        edited = {"tool": cap.id, "inputs": inputs}
        if (
            editing
            and existing.get("draft")
            and edited != existing["draft"]
            and len(inputs) == len(cap.fields)
        ):
            if prior := _remember_edit(store, scope, turn, existing, edited):
                return prior
            existing["draft"] = edited
        try:
            prepared = prepare_connected(store, scope, cap, inputs)
        except Problem:
            if saved := _saved_reply(store, scope, turn):
                return saved
            raise
    jobs: list[actions.Job] = []
    with store.connect(write=True) as db:
        now = int(time.time())
        prune(db, now)
        current = latest(db, scope.workspace, service_revision=scope.revision)
        if scope.customer:
            scope.customer.check_time()
        if prior := replay(db, turn, now):
            return prior
        cid = turn.context or "cnv_" + secrets.token_hex(24)
        if turn.context:
            doc = _continue(db, turn, existing, now)
            if turn.channel == "Poppy":
                _poppy_pending(doc, now)
        else:
            if db.execute("SELECT COUNT(*) FROM exchanges").fetchone()[0] >= 512:
                raise Problem("rate_limited", 429)
            doc = {"count": 0, "events": [], "closed": False, "expires": now + TTL}
        counter = "count" if turn.action == "message" else "poppy_controls"
        if doc.get(counter, 0) >= MAX_MESSAGES and turn.action != "close":
            raise Problem("rate_limited", 429)
        if turn.channel == "Poppy" and turn.action in ("message", "context"):
            msg: Json = {"id": turn.message_id, "role": "user", "author": {"type": turn.author}}
            if turn.text:
                msg["text"] = turn.text
            if turn.data:
                msg["data"] = turn.data
            if turn.as_of:
                msg["as_of_cursor"] = turn.as_of
            if turn.action == "context" and turn.poppy_context is None:
                # Keep the field for an extension-only message, ignoring unsupported content.
                msg["extensions"] = {}
            if turn.poppy_context is not None:
                msg["context"] = turn.poppy_context
                hints = doc.setdefault("poppy_context", {})
                for key, value in turn.poppy_context.items():
                    if value is None:
                        hints.pop(key, None)
                    else:
                        hints[key] = value
            doc["events"].append(event("message", message=msg))
        if defaults and defaults != customer_memory.defaults(db, scope, current.config, turn.data, now):
            raise Problem("Preferences changed. Ask again for the current terms.", 409)
        memory_result = (
            customer_memory.apply(db, scope, current.config, turn, doc, cmd, now) if cmd else None
        )
        result = memory_result or process(
            db, scope, current.config, turn, doc, chosen, now, prepared, jobs
        )
        if defaults:
            result["applied_preferences"] = list(defaults)
        if restored:
            result["resumed"] = True
        output: Json = {"result": result, "context": cid, "message_id": "msg_" + secrets.token_hex(16)}
        if turn.channel == "Poppy" and turn.action in ("message", "handoff"):
            if jobs:
                # Only expose a provisional receipt if dispatch is interrupted or delayed.
                # Each remaining adapter request has a four-second deadline.
                doc.setdefault("poppy_jobs", {})[turn.message_id] = {
                    "until": now + 30,
                    "receipt": _poppy_reply(turn, "msg_" + secrets.token_hex(16), result),
                }
            else:
                doc["events"].append(_poppy_reply(turn, output["message_id"], result))
        if turn.action != "close":
            doc[counter] = doc.get(counter, 0) + 1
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
    resolution = job.execute(store, scope.customer)
    with store.connect(write=True) as db:
        outcome = actions.save(db, job, resolution)
        output["result"] = outcome
        db.execute(
            "UPDATE turns SET response=? WHERE id=? AND context=?", (json.dumps(output), turn.key, cid)
        )
        if turn.channel == "Poppy":
            # A slow dispatch can outlive the conversation. Preserve the receipt and
            # answer the accepted request without re-creating an expired conversation.
            now = int(time.time())
            row = db.execute(
                "SELECT body FROM exchanges WHERE id=? AND actor=? AND expires>?",
                (cid, turn.actor, now),
            ).fetchone()
            current_doc = json.loads(row["body"]) if row else doc
            if not current_doc["closed"]:
                _poppy_pending(current_doc, now)
                pending = current_doc["poppy_jobs"].pop(turn.message_id, None)
                if pending or outcome["status"] != "verifying":
                    current_doc["events"].append(_poppy_reply(turn, output["message_id"], outcome))
                if row:
                    db.execute("UPDATE exchanges SET body=? WHERE id=?", (json.dumps(current_doc), cid))
            # Transient only. Never put this page into the replay record.
            output["poppy_page"] = current_doc
    return output
