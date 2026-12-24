"""Public customer interface. Never mount the setup or admin applications here."""

from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import sqlite3
import sys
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

from . import a2a_binding, customer_access, language, updates
from .discovery import INDEX, MEDIA, Routes, validate_clients
from .exchange import Exposure
from .models import Business, Connected, Json, Problem, parse
from .protocols import (
    BASE,
    CARD,
    MANIFEST,
    MIME,
    a2a,
    poppy,
    require,
    signed_actor,
)
from .public_guide import render
from .store import Store

STATIC = Path(__file__).parent / "static"
PUBLIC_HEADERS = {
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
    routes: Routes = Routes()

    @property
    def publisher(self) -> str:
        return "https://" + self.business.domain if self.proxy else self.origin

    def catalog(self) -> list[Json]:
        snapshot = self.store.read(service_revision=self.scope.revision)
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
        card: Json = {
            "name": self.business.name,
            "version": "1.0.0",
            "description": "Ask the business about its services. Read "
            + self.origin
            + self.routes.guide
            + "/tools for the exact inputs. "
            + self.notice,
            "documentationUrl": self.origin + self.routes.guide,
            "supportedInterfaces": [
                {
                    "url": self.origin + self.routes.guide,
                    "protocolBinding": "HTTP+JSON",
                    "protocolVersion": "1.0",
                },
                {
                    "url": self.origin + self.routes.rpc,
                    "protocolBinding": "JSONRPC",
                    "protocolVersion": "1.0",
                },
            ],
            "capabilities": {"streaming": False, "pushNotifications": False},
            "defaultInputModes": ["text/plain", "application/json"],
            "defaultOutputModes": ["text/plain", "application/json"],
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

        if self.routes.listed:
            card["description"] += (
                " For "
                + ", ".join(item["name"] for item in self.routes.links(self.origin))
                + ", see the separate Agent Cards at "
                + self.origin
                + self.routes.guide
                + "."
            )
        protected = [t for t in tools if t.get("access", "guest") != "guest"]
        if any(t.get("connected") == "action" for t in protected) and not any(
            t.get("connected") == "action" and t.get("access", "guest") == "guest" for t in tools
        ):
            protected.extend(t for t in tools if t["name"] == "operation_status")
        if protected:
            card["securitySchemes"] = {
                "customer": {
                    "httpAuthSecurityScheme": {
                        "scheme": "Bearer",
                        "description": "Use a business-issued credential and send X-Company-Tool with the protected tool name.",
                    }
                }
            }
            for skill, tool in zip(card["skills"], tools, strict=True):
                if tool in protected:
                    skill["securityRequirements"] = [{"schemes": {"customer": {"list": []}}}]
            if len(protected) == len(tools):
                card["securityRequirements"] = card["skills"][0]["securityRequirements"]
        return card

    def manifest(self, host: str | None = None) -> Json:
        # A Poppy document speaks for the host that serves it. Only the
        # runtime host accepts signed sessions for its own audience.
        host = host or self.business.runtime_host
        methods = []
        if self.signed and host == self.business.runtime_host:
            methods.append(
                {
                    "type": "poppy",
                    "access": "session",
                    "endpoint": self.origin + BASE,
                    "description": "Use a signed Poppy session for guest services listed in the Agent Card. "
                    + self.notice,
                }
            )
        methods.append(
            {
                "type": "a2a",
                "endpoint": self.origin + self.routes.guide,
                "description": "A2A 1.0 over HTTPS. Read the Agent Card at "
                + self.origin
                + CARD
                + ". "
                + self.notice,
            }
        )
        return {
            "protocol_version": "1.0",
            "organization": {"name": self.business.name, "domain": host},
            "agent": {"protocols": methods},
        }

    def guide(self, tools: list[Json]) -> str:
        return render(
            self.business.name, self.origin, self.routes, tools, self.notice, self.signed, self.publisher
        )


def build(endpoint: Endpoint) -> Starlette:
    routes = endpoint.routes
    routes.check_options(signed=endpoint.signed)
    if endpoint.proxy:
        customer_access.check_gateway(
            endpoint.scope.tools(endpoint.store.read().config), proxy=True, signed=endpoint.signed
        )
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
        if endpoint.proxy and not routes.agent_path and request.url.path in paths:
            hosts.add(endpoint.business.domain)
        if endpoint.proxy and not routes.agent_path and request.url.path in INDEX:
            hosts = {endpoint.business.domain}
        require(len(h.getlist("host")) == 1 and h["host"] in hosts, "Use the configured address.", 403)
        if "authorization" in h or "x-company-tool" in h:
            require(
                request.method == "POST"
                and request.url.path in (routes.send, routes.rpc)
                and len(h.getlist("authorization")) == 1
                and len(h.getlist("x-company-tool")) <= 1
                and "x-company-webmcp" not in h
                and "poppy-session" not in h
                and endpoint.proxy,
                customer_access.DENIED,
                403,
            )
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
            if path == routes.card:
                return a2a_binding.card_response(endpoint.card(tools), h)
            if path in INDEX and not routes.agent_path:
                return JSONResponse(
                    routes.catalog(
                        endpoint.business.domain,
                        endpoint.origin,
                        endpoint.publisher + CARD,
                        endpoint.business.name,
                        tools,
                    ),
                    media_type=MEDIA,
                    headers={"Access-Control-Allow-Origin": "*"},
                )
            if path == MANIFEST and not routes.agent_path:
                return JSONResponse(endpoint.manifest(h["host"] if endpoint.proxy else None))
            if path == routes.guide + "/tools":
                return JSONResponse({"tools": tools})
            if path in (routes.guide, routes.guide + "/"):
                return HTMLResponse(
                    endpoint.guide(tools),
                    headers={
                        "Link": routes.link_header(endpoint.publisher, endpoint.origin + routes.card)
                    },
                )
            if path in (routes.guide + "/webmcp.js", routes.guide + "/guide.css"):
                return FileResponse(STATIC / path.split("/")[-1])
        task_path = a2a_binding.task_path(routes.guide, path)
        if task_path or (path in (routes.send, routes.rpc) and method == "POST"):
            rpc = path == routes.rpc
            versions = h.getlist("a2a-version") + request.query_params.getlist("A2A-Version")
            if len(versions) != 1 or not re.fullmatch(r"1\.0(?:\.[0-9]+)?", versions[0]):
                raise a2a_binding.ProtocolError(
                    "VERSION_NOT_SUPPORTED", "Set the A2A-Version header to 1.0."
                )
            if task_path:
                listing = a2a_binding.direct_http(routes.guide, path, method, dict(request.query_params))
                return JSONResponse(listing, media_type=MIME)
            params = a2a_binding.rpc_params(body) if rpc else body
            require(not h.get("poppy-session") and not set(request.query_params) - {"A2A-Version"})
            require(h.getlist("x-company-webmcp") in ([], ["1"]))
            if rpc and body["method"] == "ListTasks":
                return JSONResponse(
                    {"jsonrpc": "2.0", "id": body["id"], "result": a2a_binding.empty_tasks(params)}
                )
            via = "WebMCP" if "x-company-webmcp" in h else "A2A"
            if via == "WebMCP":
                require(
                    not rpc and h.get("origin") == endpoint.origin,
                    "Use WebMCP on the business site.",
                    403,
                )
            current = endpoint.store.read(service_revision=endpoint.scope.revision)
            customer = None
            requested = a2a_binding.tool_name(params)
            if "authorization" in h:
                # A structured first request already identifies the protected tool.
                # Never try credentials against multiple adapters to find a match.
                name = h.get("x-company-tool", requested)
                require(name in endpoint.scope.allowed, customer_access.DENIED, 403)
                cap = current.config.find(name, enabled=True)
                if not isinstance(cap, Connected):
                    raise Problem(customer_access.DENIED, 403)
                if requested and requested not in (name, "operation_status"):
                    raise Problem(customer_access.DENIED, 403)
                customer = customer_access.authorize(endpoint.store, cap, h["authorization"])
                require(customer.credential not in json.dumps(body), customer_access.DENIED, 403)
            elif requested in endpoint.scope.allowed:
                target = current.config.find(requested, enabled=True)
                if isinstance(target, Connected) and target.access != "guest":
                    raise Problem(customer_access.DENIED, 401)
            else:
                exposed = endpoint.scope.tools(current.config)
                guests = [t for t in exposed if not isinstance(t, Connected) or t.access == "guest"]
                if not guests or (
                    requested == "operation_status"
                    and any(isinstance(t, Connected) and t.mode == "action" for t in exposed)
                    and not any(isinstance(t, Connected) and t.mode == "action" for t in guests)
                ):
                    raise Problem(customer_access.DENIED, 401)
            scope = endpoint.scope.for_customer(current.config, customer)
            answer = a2a(endpoint.store, scope, params, via, published=endpoint.scope.allowed)
            if rpc:
                return JSONResponse({"jsonrpc": "2.0", "id": body["id"], "result": answer})
            return JSONResponse(answer, media_type=MIME)
        if endpoint.signed and (path == BASE or path.startswith(BASE + "/")):
            versions = h.getlist("poppy-version")
            require(
                len(versions) == 1 and re.fullmatch(r"1\.[0-9]+", versions[0]), "version_unsupported"
            )
            require(len(h.getlist("poppy-session")) == 1, "invalid_session")
            require(len(request.query_params.multi_items()) == len(request.query_params))
            current = endpoint.store.read(service_revision=endpoint.scope.revision)
            scope = endpoint.scope.for_customer(current.config)
            subject = signed_actor(
                endpoint.store,
                scope,
                h["poppy-session"],
                method,
                path,
                endpoint.origin,
                endpoint.clients,
            )
            result, status = poppy(
                endpoint.store, scope, subject, method, path, dict(request.query_params), body
            )
            return JSONResponse(result, status_code=status, headers={"Poppy-Version": "1.0"})
        raise Problem("No customer service at this path.", 404)

    async def dispatch(request: Request) -> Response:
        data: Json = {}
        rpc = request.url.path == routes.rpc

        def failure(problem: Problem) -> JSONResponse:
            if request.url.path in (routes.send, routes.rpc) or a2a_binding.task_path(
                routes.guide, request.url.path
            ):
                # Never reflect a bearer credential submitted inside the RPC ID.
                identifier = a2a_binding.request_id(data)
                token = request.headers.get("authorization", "").partition(" ")[2]
                if identifier is not None and token and token in str(identifier):
                    identifier = None
                return a2a_binding.error_response(problem, rpc, identifier)
            if endpoint.signed and (request.url.path == BASE or request.url.path.startswith(BASE + "/")):
                reason = str(problem)
                status = problem.status
                if reason not in {
                    "version_unsupported",
                    "invalid_session",
                    "conversation_not_found",
                    "conversation_closed",
                    "request_id_conflict",
                    "invalid_cursor",
                    "invalid_request",
                    "rate_limited",
                    "session_ended",
                }:
                    # A missing receipt or stale offer does not close the conversation.
                    if status in (404, 409):
                        status = 400
                    reason = {429: "rate_limited", 503: "unavailable"}.get(status, "invalid_request")
                return JSONResponse(
                    {"error": reason}, status_code=status, headers={"Poppy-Version": "1.0"}
                )
            return JSONResponse({"error": str(problem)}, status_code=problem.status)

        try:
            validate(request)
            if request.method == "POST" or request.url.path.startswith(BASE):
                allow_write()
            if request.method == "POST":
                raw = await request.body()
                data = a2a_binding.parse_rpc(raw) if rpc else parse(raw)
            reply = await run_in_threadpool(route, request, data)
        except Problem as exc:
            reply = failure(exc)
        except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
            reply = failure(Problem("Check the message and fields."))
        except (sqlite3.Error, OSError):
            reply = failure(Problem("Service unavailable. Retry the identical message.", 503))
        if reply.status_code == 429:
            reply.headers["Retry-After"] = "60"
        reply.headers.update(PUBLIC_HEADERS)
        reply.headers.setdefault("Cache-Control", "no-store")
        return reply

    return Starlette(routes=[Route("/{path:path}", dispatch, methods=["GET", "POST", "DELETE"])])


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
    agent_path: str | None = None,
    listed: list[str] | None = None,
    queries: list[str] | None = None,
    model: str | None = None,
    model_port: int | None = None,
    limit: int | None = None,
) -> None:
    current = store.read()
    if proxy and (not names or revision is None):
        raise Problem(
            "Review status. Behind a proxy, specify --revision N and repeat --expose ID for each public capability."
        )
    # A supervisor can restart with the approved bundle after a draft or
    # content-only edit. The service revision marks the last incompatible edit.
    if revision is not None and not current.service_revision <= revision <= current.revision:
        raise Problem("Check the latest settings before starting the customer service.")
    if not 0 <= port <= 65535:
        raise Problem("Choose a valid local port.")
    validate_clients(signed, clients)
    routes = Routes(agent_path, tuple(listed or ()), tuple(queries or ()))
    routes.check_options(signed=signed)
    # A supervisor may start both services concurrently. Never make direct tools
    # depend on model availability, including when upgrading an old service file.
    policy = None
    if model_port is not None and not model:
        raise Problem("Choose the local model and service limit with its port.")
    if limit is not None or model is not None:
        policy = language.ServicePolicy.selected(
            questions, model, limit, 11434 if model_port is None else model_port
        )
    elif questions != "off" and os.environ.get("COMPANY_AGENT_SERVICE_MODE") == "1":
        print(
            "Model questions paused. Regenerate the customer service from the approved bundle.",
            file=sys.stderr,
        )
        questions = "off"
    elif questions != "off":
        session = language.query(store)
        if bool(session["remote"]) != (questions == "deepseek"):
            raise Problem("Start a matching model session first.")
        if session.get("service"):
            policy = language.ServicePolicy(
                model=session["model"], limit=session["limit"], model_port=session.get("model_port")
            )
    scope = Exposure.select(current, names, accept, questions, actions, model_service=policy)
    customer_access.check_gateway(scope.tools(current.config), proxy=proxy, signed=signed)
    org = current.config.business
    with socket.create_server(("127.0.0.1", port)) as listener:
        actual = listener.getsockname()[1]
        local = f"http://127.0.0.1:{actual}"
        origin = "https://" + org.runtime_host if proxy else local
        endpoint = Endpoint(store, scope, org, origin, proxy, signed, frozenset(clients), routes)
        print(
            json.dumps(
                {
                    "workspace": store.key,
                    "software_version": updates.VERSION,
                    "revision": current.revision,
                    "service_revision": current.service_revision,
                    "listener": local,
                    "agent_card": origin + routes.card,
                    "guide": origin + routes.guide,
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
