"""Translate two customer protocols into the same local, versioned operations."""

from __future__ import annotations

import re
import time

from . import identity
from .exchange import CONTEXT, Exposure, Turn, exchange, load, page, prune
from .identity import digest
from .models import Json, Problem, text
from .store import Store

BASE = "/poppy/conversations"
AGENT = "/agent"
SEND = AGENT + "/message:send"
CARD = "/.well-known/agent-card.json"
MANIFEST = "/.well-known/poppy.json"
MIME = "application/a2a+json"
NEW_ID = re.compile(r"(?:[a-fA-F0-9]{32}|[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12})")
THREAD = re.compile(r"/poppy/conversations/(cnv_[a-f0-9]{48})/(messages|events|close)")


def require(condition: object, message: str = "invalid_request", code: int = 400) -> None:
    if not condition:
        raise Problem(message, code)


def actor(scope: Exposure, channel: str, subject: str = "") -> str:
    return digest(
        channel,
        subject,
        scope.workspace,
        scope.revision,
        sorted(scope.allowed),
        scope.accept,
        scope.questions,
        *("actions",) if scope.actions else (),
    )


def content(message: Json) -> tuple[str, Json]:
    phrase, structured = message.get("text", ""), message.get("data", {})
    require(isinstance(phrase, str) and len(phrase) <= 1600 and isinstance(structured, dict))
    require(bool(phrase.strip() or structured))
    if phrase:
        phrase = text(phrase)
    if "confirm" in structured and phrase:
        require(
            phrase == "Confirm " + str(structured["confirm"]),
            "Confirm the exact preview without changing its terms.",
        )
    return phrase, structured


def a2a(store: Store, scope: Exposure, body: Json, channel: str) -> Json:
    require(set(body) <= {"message", "configuration", "metadata"})
    options = body.get("configuration", {})
    require(
        isinstance(options, dict)
        and not options.get("returnImmediately")
        and not options.get("pushNotificationConfig")
    )
    accepted = options.get("acceptedOutputModes", [])
    require(
        isinstance(accepted, list) and (not accepted or "text/plain" in accepted),
        "Request text/plain output.",
    )
    msg = body.get("message")
    if not isinstance(msg, dict):
        raise Problem("Send a message object.")
    require(set(msg) <= {"messageId", "contextId", "role", "parts", "metadata"})
    require(msg.get("role") == "ROLE_USER", "Use ROLE_USER.")
    mid, cid = msg.get("messageId"), msg.get("contextId")
    if not isinstance(mid, str) or not NEW_ID.fullmatch(mid):
        raise Problem("Supply a fresh UUID messageId. Keep it unchanged on retries.")
    if cid is not None and (not isinstance(cid, str) or not CONTEXT.fullmatch(cid)):
        raise Problem("invalid_context")
    parts = msg.get("parts")
    if not isinstance(parts, list) or len(parts) != 1 or not isinstance(parts[0], dict):
        raise Problem("Send one text or structured data part.")
    part = parts[0]
    require(set(part) - {"mediaType"} in ({"text"}, {"data"}))
    expected = "application/json" if "data" in part else "text/plain"
    require(part.get("mediaType", expected) == expected)
    phrase, data = content(part)
    packet = exchange(
        store,
        scope,
        Turn(channel, actor(scope, channel), mid, cid, phrase, data, body_hash=digest(body)),
    )
    result = packet["result"]
    return {
        "message": {
            "messageId": packet["message_id"],
            "role": "ROLE_AGENT",
            "contextId": packet["context"],
            "parts": [{"text": result["text"]}],
            "metadata": {"channel": channel, **{k: v for k, v in result.items() if k != "text"}},
        }
    }


def signed_actor(
    store: Store,
    scope: Exposure,
    token: str,
    method: str,
    path: str,
    origin: str,
    clients: frozenset[str],
) -> str:
    now = int(time.time())
    try:
        owner, sid, agent_id, jti = identity.identify(token, method, path, now, origin, clients)
    except identity.BadSession:
        raise Problem("invalid_session", 400) from None
    with store.connect(write=True) as db:
        prune(db, now)
        record = db.execute("SELECT actor FROM sessions WHERE id=?", (sid,)).fetchone()
        require(not record or record["actor"] == agent_id, "invalid_session")
        require(
            not db.execute("SELECT 1 FROM sessions WHERE id=?", (jti,)).fetchone(), "invalid_session"
        )
        require(db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] < 8000, "rate_limited", 429)
        db.execute("INSERT OR REPLACE INTO sessions VALUES (?,?,?)", (sid, agent_id, now + 86400))
        db.execute("INSERT INTO sessions VALUES (?,?,?)", (jti, agent_id, now + 121))
    return actor(scope, "Poppy", owner)


def poppy(
    store: Store,
    scope: Exposure,
    subject: str,
    method: str,
    path: str,
    params: dict[str, str],
    body: Json,
) -> tuple[Json, int]:
    require(set(params) <= {"cursor", "wait"})
    cursor = params.get("cursor")
    require(not cursor or identity.ID.fullmatch(cursor), "invalid_cursor")
    require("wait" not in params or re.fullmatch(r"[0-9]{1,5}", params["wait"]))
    cid = None
    op = "start"
    if path != BASE:
        match = THREAD.fullmatch(path)
        if not match:
            raise Problem("conversation_not_found", 404)
        cid, op = match.groups()
    require(method == ("GET" if op == "events" else "POST"), "invalid_request", 405)
    if op == "events" and cid:
        with store.connect() as db:
            return page(cid, load(db, subject, cid, int(time.time())), cursor), 200
    mid = body.get("id")
    if not isinstance(mid, str) or not identity.ID.fullmatch(mid):
        raise Problem("invalid_request")
    if op == "close":
        require(set(body) == {"id"})
        turn = Turn("Poppy", subject, mid, cid, "", {}, "close")
    else:
        require(set(body) == {"id", "message"})
        msg = body["message"]
        require(
            isinstance(msg, dict)
            and set(msg)
            <= {"id", "role", "author", "text", "data", "context", "as_of_cursor", "extensions"}
        )
        who = msg.get("author")
        require(isinstance(who, dict) and who.get("type") in ("agent", "human"))
        for key in ("context", "extensions"):
            require(key not in msg or isinstance(msg[key], dict))
        as_of = msg.get("as_of_cursor")
        require(
            as_of is None
            or who["type"] == "agent"
            and isinstance(as_of, str)
            and identity.ID.fullmatch(as_of)
        )
        if not ({"text", "data"} & set(msg)) and {"context", "extensions"} & set(msg):
            phrase = ""
            data: Json = {}
        else:
            phrase, data = content(msg)
        turn = Turn(
            "Poppy",
            subject,
            mid,
            cid,
            phrase,
            data,
            author=who["type"],
            as_of=as_of,
            body_hash=digest(body),
        )
    if cursor:
        require(cid, "invalid_cursor")
        with store.connect() as db:
            page(str(cid), load(db, subject, str(cid), int(time.time())), cursor)
    packet = exchange(store, scope, turn)
    code = 201 if op == "start" else 202
    if "wait" not in params:
        return {"conversation_id": packet["context"]}, code
    with store.connect() as db:
        return page(
            packet["context"], load(db, subject, packet["context"], int(time.time())), cursor
        ), code
