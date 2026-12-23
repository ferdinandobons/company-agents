"""Public customer interface. Never mount the setup or admin applications here."""

from __future__ import annotations

import html
import ipaddress
import json
import os
import socket
import sqlite3
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, Response
from starlette.routing import Route

from . import language
from .exchange import Exposure
from .hosting import validate_clients
from .models import Business, Json, Problem, parse
from .protocols import (
    AGENT,
    BASE,
    CARD,
    MANIFEST,
    MIME,
    SEND,
    a2a,
    poppy,
    require,
    signed_actor,
)
from .store import Store

STATIC = Path(__file__).parent / "static"
PUBLIC_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
}


@dataclass(frozen=True)
class Endpoint:
    store: Store
    scope: Exposure
    business: Business
    origin: str
    proxy: bool = False
    signed: bool = False
    clients: frozenset[str] = frozenset()

    def catalog(self) -> list[Json]:
        snapshot = self.store.read()
        if snapshot.revision != self.scope.revision:
            raise Problem("Business settings changed. Restart the customer service after review.", 409)
        return self.scope.catalog(snapshot.config)

    @property
    def notice(self) -> str:
        if self.scope.questions == "deepseek":
            return (
                "Free-form questions may be sent to DeepSeek. Use structured tools to avoid model calls."
            )
        if self.scope.questions == "local":
            return "Free-form questions can use the business's local model."
        return "Send structured fields for exact results. No model is connected to this endpoint."

    def card(self, tools: list[Json]) -> Json:
        return {
            "name": self.business.name,
            "version": "1.0.0",
            "description": "Ask the business about its services. Read /agent/tools for the exact inputs. "
            + self.notice,
            "documentationUrl": self.origin + AGENT,
            "supportedInterfaces": [
                {"url": self.origin + AGENT, "protocolBinding": "HTTP+JSON", "protocolVersion": "1.0"}
            ],
            "capabilities": {"streaming": False, "pushNotifications": False},
            "defaultInputModes": ["text/plain", "application/json"],
            "defaultOutputModes": ["text/plain"],
            "skills": [
                {
                    "id": t["name"],
                    "name": t["title"],
                    "description": t["description"],
                    "tags": [
                        "lookup"
                        if t["readOnly"]
                        else ("action" if t.get("connected") == "action" else "request")
                    ],
                }
                for t in tools
            ],
        }

    def manifest(self) -> Json:
        methods = []
        if self.signed:
            methods.append(
                {
                    "type": "poppy",
                    "access": "session",
                    "endpoint": self.origin + BASE,
                    "description": "Use a signed Poppy session for the services listed in the Agent Card. "
                    + self.notice,
                }
            )
        methods.append(
            {
                "type": "a2a",
                "endpoint": self.origin + AGENT,
                "description": "A2A 1.0 over HTTPS. Read the Agent Card at "
                + self.origin
                + CARD
                + ". "
                + self.notice,
            }
        )
        return {
            "protocol_version": "1.0",
            "organization": {"name": self.business.name, "domain": self.business.domain},
            "agent": {"protocols": methods},
        }

    def guide(self, tools: list[Json]) -> str:
        lines = []
        for t in tools:
            labels = ", ".join(t["inputSchema"]["properties"])
            lines.append(
                "<li><strong>"
                + html.escape(t["title"])
                + "</strong> <code>"
                + html.escape(t["name"])
                + "</code><br>"
                + html.escape(t["description"])
                + (" Fields include " + html.escape(labels) + "." if labels else "")
                + "</li>"
            )
        write = (
            "Show the customer the exact fields and terms first. Only with approval, send a second message with a fresh messageId and the same contextId containing Confirm followed by the returned OK- code."
            if any(not t["readOnly"] for t in tools)
            else ""
        )
        if any(t["name"] == "request_status" for t in tools):
            write += " Staff requests are pending review. Use request_status with the private reference to read the reply."
        if any(t["name"] == "operation_status" for t in tools):
            write += " A connected action can change business records without staff review. Only confirmed means success. For verifying, check operation_status with the private reference. Do not resubmit."
        signed = '<a href="' + MANIFEST + '">Signed Poppy sessions</a>' if self.signed else ""
        name = html.escape(self.business.name)
        first = next((t for t in tools if t["readOnly"] and not t["inputSchema"]["required"]), tools[0])
        example = json.dumps(
            {
                "message": {
                    "messageId": "<fresh UUID>",
                    "role": "ROLE_USER",
                    "parts": [
                        {
                            "data": {
                                "tool": first["name"],
                                "inputs": dict.fromkeys(first["inputSchema"]["required"], "<value>"),
                            }
                        }
                    ],
                }
            },
            indent=2,
        )
        return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{name} · Customer services</title><link rel="stylesheet" href="/agent/guide.css"><script defer src="/agent/webmcp.js"></script></head>
<body><main><h1>{name}</h1><p>Customer services</p><ul>{"".join(lines)}</ul>
<h2>For customers’ AI agents</h2><p>Contact the business directly using A2A 1.0. Read the <a href="{CARD}">Agent Card</a> and <a href="/agent/tools">available fields</a>. {signed}</p>
<p>POST to <code>{html.escape(self.origin)}{SEND}</code> with <code>A2A-Version: 1.0</code> and <code>Content-Type: application/json</code>. Use a fresh UUID for each message and repeat it only for identical retries. Send one text or data part.</p>
<pre>{html.escape(example)}</pre><p>{write}</p><p>{html.escape(self.notice)} Keep personal details and credentials out of requests.</p>
<p>Browsers with WebMCP support can use the same services.</p></main></body></html>"""


def build(endpoint: Endpoint) -> Starlette:
    authority = urlsplit(endpoint.origin).netloc
    writes: deque[float] = deque()
    lock = threading.Lock()

    def allow_write() -> None:
        with lock:
            now = time.monotonic()
            while writes and writes[0] < now - 60:
                writes.popleft()
            require(len(writes) < 120, "Too many requests. Try again in a minute.", 429)
            writes.append(now)

    def validate(request: Request) -> None:
        h = request.headers
        require(
            request.client and ipaddress.ip_address(request.client.host).is_loopback,
            "Use the configured proxy.",
            403,
        )
        paths = (CARD, MANIFEST)
        hosts = {authority}
        if endpoint.proxy and request.url.path in paths:
            hosts.add(endpoint.business.domain)
        require(len(h.getlist("host")) == 1 and h["host"] in hosts, "Use the configured address.", 403)
        require(not h.get("authorization"), "This endpoint only accepts public business requests.", 403)
        if endpoint.proxy:
            require(
                h.getlist("x-forwarded-proto") == ["https"]
                and h.getlist("x-forwarded-host") in ([], [h["host"]])
                and not h.get("forwarded"),
                "The customer service requires its local HTTPS proxy.",
                403,
            )
        else:
            require(
                not any(k.startswith(("forwarded", "x-forwarded-")) for k in h),
                "Unexpected proxy headers.",
                403,
            )
        if request.method == "POST":
            require(
                h.getlist("origin") in ([], [endpoint.origin])
                and h.get("sec-fetch-site", "none") in ("same-origin", "none"),
                "Use the business website directly.",
                403,
            )
            require(
                len(h.getlist("content-type")) == 1
                and h["content-type"].split(";")[0].strip().lower() in (MIME, "application/json")
                and not h.get("content-encoding"),
                "Use JSON.",
                415,
            )
            require(
                len(h.getlist("content-length")) == 1
                and h["content-length"].isdigit()
                and int(h["content-length"]) <= 16384
                and "transfer-encoding" not in h,
                "Use a single JSON message of 16 KB or less.",
                413,
            )

    def route(request: Request, body: Json) -> Response:
        method, path, h = request.method, request.url.path, request.headers
        tools = endpoint.catalog()
        if method in ("GET", "HEAD"):
            if path == CARD:
                return JSONResponse(endpoint.card(tools))
            if path == MANIFEST:
                return JSONResponse(endpoint.manifest())
            if path == "/agent/tools":
                return JSONResponse({"tools": tools})
            if path in (AGENT, "/agent/"):
                return HTMLResponse(endpoint.guide(tools))
            if path in ("/agent/webmcp.js", "/agent/guide.css"):
                return FileResponse(STATIC / path.split("/")[-1])
        if path == SEND and method == "POST":
            versions = h.getlist("a2a-version") + request.query_params.getlist("A2A-Version")
            require(not versions or versions == ["1.0"], "Use A2A-Version 1.0.")
            require(not h.get("poppy-session") and not set(request.query_params) - {"A2A-Version"})
            via = "WebMCP" if h.get("x-company-webmcp") == "1" else "A2A"
            if via == "WebMCP":
                require(h.get("origin") == endpoint.origin, "Use WebMCP on the business site.", 403)
            return JSONResponse(a2a(endpoint.store, endpoint.scope, body, via), media_type=MIME)
        if endpoint.signed and (path == BASE or path.startswith(BASE + "/")):
            require(h.getlist("poppy-version") == ["1.0"], "version_unsupported")
            require(len(h.getlist("poppy-session")) == 1, "invalid_session")
            require(len(request.query_params.multi_items()) == len(request.query_params))
            subject = signed_actor(
                endpoint.store,
                endpoint.scope,
                h["poppy-session"],
                method,
                path,
                endpoint.origin,
                endpoint.clients,
            )
            result, status = poppy(
                endpoint.store, endpoint.scope, subject, method, path, dict(request.query_params), body
            )
            return JSONResponse(result, status_code=status, headers={"Poppy-Version": "1.0"})
        raise Problem("No customer service at this path.", 404)

    async def dispatch(request: Request) -> Response:
        try:
            validate(request)
            data: Json = {}
            if request.method == "POST" or request.url.path.startswith(BASE):
                allow_write()
            if request.method == "POST":
                data = parse(await request.body())
            reply = await run_in_threadpool(route, request, data)
        except Problem as exc:
            if request.url.path == SEND:
                code = {
                    400: "INVALID_ARGUMENT",
                    403: "PERMISSION_DENIED",
                    404: "NOT_FOUND",
                    409: "FAILED_PRECONDITION",
                    429: "RESOURCE_EXHAUSTED",
                    503: "UNAVAILABLE",
                }.get(exc.status, "INVALID_ARGUMENT")
                reply = JSONResponse(
                    {"code": exc.status, "status": code, "message": str(exc)}, status_code=exc.status
                )
            else:
                reply = JSONResponse({"error": str(exc)}, status_code=exc.status)
        except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
            reply = JSONResponse({"error": "Check the message and fields."}, status_code=400)
        except (sqlite3.Error, OSError):
            reply = JSONResponse(
                {"error": "Service unavailable. Retry the identical message."}, status_code=503
            )
        reply.headers.update(PUBLIC_HEADERS)
        return reply

    return Starlette(routes=[Route("/{path:path}", dispatch, methods=["GET", "POST"])])


def serve(
    store: Store,
    *,
    port: int,
    proxy: bool,
    revision: int | None,
    names: list[str],
    accept: bool,
    actions: bool = False,
    questions: str,
    signed: bool,
    clients: list[str],
) -> None:
    current = store.read()
    if proxy and (not names or revision != current.revision):
        raise Problem(
            "Review status. Behind a proxy, specify --revision N and repeat --expose ID for each public capability."
        )
    if revision is not None and revision != current.revision:
        raise Problem("Check the latest settings before starting the customer service.")
    if not 0 <= port <= 65535:
        raise Problem("Choose a valid local port.")
    validate_clients(signed, clients)
    # A supervisor may start the two processes concurrently. Direct tools must
    # survive a delayed model. The provider is checked again for every question.
    if questions != "off" and (
        os.environ.get("COMPANY_AGENT_SERVICE_MODE") != "1" or language.connected(store)
    ):
        model = language.query(store)
        if bool(model["remote"]) != (questions == "deepseek"):
            raise Problem("Start a matching model session first.")
    scope = Exposure.select(current, names, accept, questions, actions)
    org = current.config.business
    with socket.create_server(("127.0.0.1", port)) as listener:
        actual = listener.getsockname()[1]
        local = f"http://127.0.0.1:{actual}"
        origin = "https://" + org.runtime_host if proxy else local
        endpoint = Endpoint(store, scope, org, origin, proxy, signed, frozenset(clients))
        print(
            json.dumps(
                {
                    "workspace": store.key,
                    "revision": current.revision,
                    "listener": local,
                    "agent_card": origin + CARD,
                    "guide": origin + AGENT,
                    "exposed": sorted(scope.allowed),
                    "external_access": "unverified",
                    "questions": questions,
                    "signed_poppy": signed,
                    "allow_actions": actions,
                }
            ),
            flush=True,
        )
        uvicorn.Server(
            uvicorn.Config(
                build(endpoint),
                proxy_headers=False,
                ws="none",
                server_header=False,
                access_log=False,
                log_level="warning",
                limit_concurrency=40,
                timeout_graceful_shutdown=6,
            )
        ).run(sockets=[listener])
