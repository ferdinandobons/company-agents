"""Translate two customer protocols into the same local, versioned operations."""

from __future__ import annotations

import re
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import identity
from .a2a_binding import MIME as MIME
from .a2a_binding import ProtocolError
from .customer_access import DENIED
from .exchange import CONTEXT, Exposure, Turn, exchange, page, prune, read_poppy_page
from .identity import digest
from .models import Json, Problem, text
from .store import Store

BASE = "/poppy/conversations"
AGENT = "/agent"
SEND = AGENT + "/message:send"
CARD = "/.well-known/agent-card.json"
MANIFEST = "/.well-known/poppy.json"
NEW_ID = re.compile(
    r"(?:msg[-_])?(?:[a-fA-F0-9]{32}|[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12})"
)
THREAD = re.compile(
    r"/poppy/conversations/(cnv_[a-f0-9]{48})/(messages|events|close|handoff(?:/cancel)?)"
)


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


def _media_type(value: object) -> str:
    if not isinstance(value, str):
        return ""
    match = re.fullmatch(
        r'(application/json|text/plain)(?:\s*;\s*charset\s*=\s*(?:utf-8|"utf-8"))?',
        value.strip(),
        re.IGNORECASE | re.ASCII,
    )
    return match[1].lower() if match else ""


def a2a(
    store: Store, scope: Exposure, body: Json, channel: str, *, published: frozenset[str] | None = None
) -> Json:
    require(
        set(body) <= {"message", "configuration", "metadata", "tenant"} and body.get("tenant", "") == ""
    )
    require(isinstance(body.get("metadata", {}), dict))
    options = body.get("configuration", {})
    require(isinstance(options, dict))
    if "taskPushNotificationConfig" in options or "pushNotificationConfig" in options:
        raise ProtocolError(
            "PUSH_NOTIFICATION_NOT_SUPPORTED", "Use a direct reply without push notifications."
        )
    history = options.get("historyLength", 0)
    require(
        set(options) <= {"returnImmediately", "historyLength", "acceptedOutputModes"}
        and type(options.get("returnImmediately", False)) is bool
        and type(history) is int
        and 0 <= history <= 2**31 - 1
    )
    accepted = options.get("acceptedOutputModes", [])
    require(isinstance(accepted, list) and all(isinstance(mode, str) for mode in accepted))
    output = next((mode for value in accepted or ["text/plain"] if (mode := _media_type(value))), None)
    if output is None:
        raise ProtocolError("CONTENT_TYPE_NOT_SUPPORTED", "Request text/plain or application/json.")
    msg = body.get("message")
    if not isinstance(msg, dict):
        raise Problem("Send a message object.")
    if msg.get("taskId"):
        raise ProtocolError(
            "TASK_NOT_FOUND", "This agent returns direct messages. Continue with contextId."
        )
    require(
        set(msg)
        <= {
            "messageId",
            "contextId",
            "role",
            "parts",
            "metadata",
            "extensions",
            "referenceTaskIds",
            "taskId",
        }
    )
    require(isinstance(msg.get("metadata", {}), dict) and msg.get("taskId", "") == "")
    if msg.get("extensions", []) != [] or msg.get("referenceTaskIds", []) != []:
        raise ProtocolError(
            "UNSUPPORTED_OPERATION", "Use a direct message without task references or extensions."
        )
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
    require(isinstance(part.get("metadata", {}), dict))
    if set(part) - {"mediaType", "metadata"} not in ({"text"}, {"data"}):
        raise ProtocolError(
            "CONTENT_TYPE_NOT_SUPPORTED", "Send one text or data part without attachments."
        )
    expected = "application/json" if "data" in part else "text/plain"
    if _media_type(part.get("mediaType", expected)) != expected:
        raise ProtocolError(
            "CONTENT_TYPE_NOT_SUPPORTED", "Use the media type matching the message part."
        )
    phrase, data = content(part)
    requested = data.get("tool")
    if (
        published
        and isinstance(requested, str)
        and requested in published
        and requested not in scope.allowed
    ):
        raise Problem(DENIED, 403)
    packet = exchange(
        store,
        scope,
        Turn(
            channel,
            actor(scope, channel, scope.customer.session if scope.customer else ""),
            mid,
            cid,
            phrase,
            data,
            body_hash=digest(body, scope.customer.selected) if scope.customer else digest(body),
        ),
    )
    result = packet["result"]
    return {
        "message": {
            "messageId": packet["message_id"],
            "role": "ROLE_AGENT",
            "contextId": packet["context"],
            "parts": [{"data": result, "mediaType": "application/json"}]
            if output == "application/json"
            else [{"text": result["text"]}],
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


def _poppy_context(context: Json) -> Json:
    """Keep only the three standard hints in this conversation. Null clears a hint."""
    hints: Json = {k: context[k] for k in ("locale", "time_zone", "user_available") if k in context}
    language = hints.get("locale")
    if language is not None:
        require(
            isinstance(language, str)
            and len(language) <= 255
            and re.fullmatch(r"(?:[a-zA-Z]{2,8}|[iIxX](?=-))(?:-[a-zA-Z0-9]{1,8})*", language)
        )
    zone = hints.get("time_zone")
    if zone is not None:
        require(isinstance(zone, str) and len(zone) <= 128 and re.fullmatch(r"[a-zA-Z0-9_+/-]+", zone))
        try:
            ZoneInfo(zone)
        except (ValueError, ZoneInfoNotFoundError):
            raise Problem("invalid_request") from None
    available = hints.get("user_available")
    require(available is None or isinstance(available, bool))
    return hints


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
    require(cursor is None or identity.ID.fullmatch(cursor), "invalid_cursor")
    # This implementation returns immediately, even for arbitrarily large waits.
    require("wait" not in params or re.fullmatch(r"[0-9]+", params["wait"]))
    cid = None
    op = "start"
    if path != BASE:
        match = THREAD.fullmatch(path)
        if not match:
            raise Problem("conversation_not_found", 404)
        cid, op = match.groups()
    require(method == ("GET" if op == "events" else "POST"), "invalid_request", 405)
    if op == "events" and cid:
        return read_poppy_page(store, scope, subject, cid, cursor), 200
    mid = body.get("id")
    if not isinstance(mid, str) or not identity.ID.fullmatch(mid):
        raise Problem("invalid_request")
    if op in {"close", "handoff", "handoff/cancel"}:
        require(set(body) == {"id"})
        turn = Turn("Poppy", subject, mid, cid, "", {}, op)
    else:
        require(set(body) == {"id", "message"})
        msg = body["message"]
        require(
            isinstance(msg, dict)
            and set(msg)
            <= {"id", "role", "author", "text", "data", "context", "as_of_cursor", "extensions"}
        )
        who = msg.get("author")
        require(isinstance(who, dict) and isinstance(who.get("type"), str) and who["type"])
        author = "human" if who["type"] == "human" else "agent"
        for key in ("context", "extensions"):
            require(key not in msg or isinstance(msg[key], dict))
        require(all(isinstance(value, dict) for value in msg.get("extensions", {}).values()))
        hints = _poppy_context(msg["context"]) if "context" in msg else None
        as_of = msg.get("as_of_cursor")
        require(
            as_of is None
            or author == "agent"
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
            action="message" if phrase or data else "context",
            author=author,
            as_of=as_of,
            body_hash=digest(body),
            poppy_context=hints,
        )
    if cursor:
        require(cid, "invalid_cursor")
        read_poppy_page(store, scope, subject, str(cid), cursor)
    packet = exchange(store, scope, turn)
    code = 201 if op == "start" else 202
    if "wait" not in params:
        return {"conversation_id": packet["context"]}, code
    if "poppy_page" in packet:
        return page(packet["context"], packet["poppy_page"], cursor), code
    return read_poppy_page(store, scope, subject, packet["context"], cursor), code
