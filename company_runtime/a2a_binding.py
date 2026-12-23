"""A2A 1.0 wire formats. The two transports share one message and one retry key."""

from __future__ import annotations

import hashlib
import re

from starlette.datastructures import Headers
from starlette.responses import JSONResponse, Response

from .models import Json, Problem, json_value

MIME = "application/a2a+json"


def card_response(card: Json, headers: Headers) -> Response:
    """Revalidate the selected public card, even when its software version is unchanged."""
    reply = JSONResponse(card)
    tag = '"' + hashlib.sha256(reply.body).hexdigest() + '"'
    policy = {"ETag": tag, "Cache-Control": "private, max-age=0, must-revalidate"}

    def matches(name: str, *, weak: bool) -> bool:
        field = ",".join(headers.getlist(name)).strip()
        if field == "*":
            return True
        # The generated opaque tag contains no commas or quotes.
        for item in field.split(","):
            candidate = item.strip()
            if (candidate.removeprefix("W/") if weak else candidate) == tag:
                return True
        return False

    if "if-match" in headers and not matches("if-match", weak=False):
        return Response(status_code=412)
    if matches("if-none-match", weak=True):
        return Response(status_code=304, headers=policy)
    reply.headers.update(policy)
    return reply


# The HTTP status is separate from the JSON-RPC error code.
ERRORS = {
    "TASK_NOT_FOUND": (404, "NOT_FOUND", -32001),
    "PUSH_NOTIFICATION_NOT_SUPPORTED": (400, "FAILED_PRECONDITION", -32003),
    "UNSUPPORTED_OPERATION": (400, "FAILED_PRECONDITION", -32004),
    "CONTENT_TYPE_NOT_SUPPORTED": (400, "INVALID_ARGUMENT", -32005),
    "VERSION_NOT_SUPPORTED": (400, "FAILED_PRECONDITION", -32009),
    "INVALID_REQUEST": (400, "INVALID_ARGUMENT", -32600),
    "METHOD_NOT_FOUND": (404, "NOT_FOUND", -32601),
    "INVALID_PARAMS": (400, "INVALID_ARGUMENT", -32602),
    "PARSE_ERROR": (400, "INVALID_ARGUMENT", -32700),
}


class ProtocolError(Problem):
    def __init__(self, reason: str, message: str):
        super().__init__(message, ERRORS[reason][0])
        self.reason = reason


def tool_name(params: Json) -> str:
    """Only use an explicit structured tool for selecting a single business adapter."""
    message = params.get("message")
    if not isinstance(message, dict):
        return ""
    parts = message.get("parts")
    if not isinstance(parts, list) or len(parts) != 1 or not isinstance(parts[0], dict):
        return ""
    data = parts[0].get("data")
    tool = data.get("tool") if isinstance(data, dict) else None
    return tool if isinstance(tool, str) else ""


def request_id(body: Json) -> int | str | None:
    value = body.get("id")
    if type(value) is int and -(2**53) < value < 2**53:
        return int(value)
    if isinstance(value, str) and 0 < len(value) <= 256 and value.isprintable():
        return value
    return None


def parse_rpc(raw: bytes) -> Json:
    try:
        body = json_value(raw)
    except Problem:
        raise ProtocolError("PARSE_ERROR", "Send one valid JSON object.") from None
    if not isinstance(body, dict):
        raise ProtocolError("INVALID_REQUEST", "Send one JSON-RPC 2.0 request.")
    return body


def rpc_params(body: Json) -> Json:
    if (
        body.get("jsonrpc") != "2.0"
        or request_id(body) is None
        or set(body) - {"id", "jsonrpc", "method", "params"}
        or not isinstance(body.get("method"), str)
    ):
        raise ProtocolError("INVALID_REQUEST", "Send one JSON-RPC 2.0 request with an id.")
    method = body["method"]
    if method in ("GetTask", "CancelTask"):
        raise ProtocolError("TASK_NOT_FOUND", "No task was created. Continue with contextId.")
    if method in ("SendStreamingMessage", "SubscribeToTask", "GetExtendedAgentCard"):
        raise ProtocolError("UNSUPPORTED_OPERATION", "Use SendMessage for a direct reply.")
    if method in (
        "CreateTaskPushNotificationConfig",
        "GetTaskPushNotificationConfig",
        "ListTaskPushNotificationConfigs",
        "DeleteTaskPushNotificationConfig",
    ):
        raise ProtocolError(
            "PUSH_NOTIFICATION_NOT_SUPPORTED", "This agent does not send push notifications."
        )
    if method not in ("SendMessage", "ListTasks"):
        raise ProtocolError("METHOD_NOT_FOUND", "Use SendMessage.")
    params = body.get("params", {} if method == "ListTasks" else None)
    if not isinstance(params, dict):
        raise ProtocolError("INVALID_PARAMS", "Send a message object in params.")
    return params


def task_path(base: str, path: str) -> bool:
    return path in (
        base + "/tasks",
        base + "/message:stream",
        base + "/extendedAgentCard",
    ) or path.startswith(base + "/tasks/")


def empty_tasks(params: Json, *, query: bool = False) -> Json:
    """Direct messages never create A2A Tasks. Business receipts are private."""
    size = params.get("pageSize", 50)
    if query and isinstance(size, str) and re.fullmatch(r"[0-9]{1,3}", size):
        size = int(size)
    if type(size) is not int or not 1 <= size <= 100 or params.get("pageToken", "") != "":
        raise ProtocolError("INVALID_PARAMS", "Use a page size from 1 to 100 and no page token.")
    return {"tasks": [], "nextPageToken": "", "pageSize": size, "totalSize": 0}


def direct_http(base: str, path: str, method: str, query: Json) -> Json:
    """Handle the other HTTP bindings without dispatching tools or revealing orders."""
    suffix = path.removeprefix(base)
    if method == "GET" and suffix == "/tasks":
        return empty_tasks(query, query=True)
    if (method == "GET" and suffix == "/extendedAgentCard") or (
        method == "POST"
        and (suffix == "/message:stream" or re.fullmatch(r"/tasks/[^/]+:subscribe", suffix))
    ):
        raise ProtocolError("UNSUPPORTED_OPERATION", "Use SendMessage for a direct reply.")
    if re.fullmatch(r"/tasks/[^/]+/pushNotificationConfigs(?:/[^/]+)?", suffix):
        raise ProtocolError(
            "PUSH_NOTIFICATION_NOT_SUPPORTED", "This agent does not send push notifications."
        )
    if re.fullmatch(r"/tasks/[^/]+", suffix):
        raise ProtocolError("TASK_NOT_FOUND", "No task was created. Continue with contextId.")
    raise ProtocolError("METHOD_NOT_FOUND", "Use SendMessage.")


def error_response(error: Problem, rpc: bool, rpc_id: int | str | None = None) -> JSONResponse:
    code = error.status
    headers = {"WWW-Authenticate": "Bearer"} if code == 401 else {}
    if isinstance(error, ProtocolError):
        reason = error.reason
        _, status, number = ERRORS[reason]
    else:
        status = {
            400: "INVALID_ARGUMENT",
            401: "UNAUTHENTICATED",
            403: "PERMISSION_DENIED",
            404: "NOT_FOUND",
            409: "FAILED_PRECONDITION",
            413: "RESOURCE_EXHAUSTED",
            415: "INVALID_ARGUMENT",
            429: "RESOURCE_EXHAUSTED",
            503: "UNAVAILABLE",
        }.get(code, "INTERNAL")
        reason = "INVALID_PARAMS" if code == 400 else status
        number = -32602 if code == 400 else (-32603 if code >= 500 else -32000)
    if rpc:
        payload = {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": number, "message": str(error)}}
        return JSONResponse(
            payload, status_code=code if code in (401, 403, 413, 415, 429, 503) else 200, headers=headers
        )
    detail = {
        "@type": "type.googleapis.com/google.rpc.ErrorInfo",
        "domain": "a2a-protocol.org" if reason in ERRORS else "companyagents.org",
        "reason": reason,
    }
    return JSONResponse(
        {"error": {"code": code, "status": status, "message": str(error), "details": [detail]}},
        status_code=code,
        headers=headers,
        media_type=MIME,
    )
