"""Local setup console and an independently authenticated single-business admin dashboard."""

from __future__ import annotations

import asyncio
import ipaddress
import secrets
import socket
import sqlite3
import sys
import threading
import time
import webbrowser
from contextlib import nullcontext
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from . import assistant, language, owner, preparation, runtime, updates
from .admin_auth import MAX_AUTH_BODY, Access, Credentials, Site
from .discovery import Routes
from .models import (
    MAX_BYTES,
    Config,
    Decision,
    Inventory,
    Json,
    NewWorkspace,
    Problem,
    Revert,
    SendRequest,
    Snapshot,
    TestRequest,
    describe,
    parse,
)
from .store import ROOT, Store, workspaces

STATIC = Path(__file__).parent / "static"
ASSETS = {
    "app.js",
    "styles.css",
    "inter.woff2",
    "mark.svg",
    "favicon.svg",
    "customer.svg",
    "app.js.LEGAL.txt",
    "inter-license.txt",
}
HEADERS = {
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
    "cross-origin-resource-policy": "same-origin",
    "cross-origin-opener-policy": "same-origin",
    "permissions-policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "content-security-policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
        "img-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; "
        "base-uri 'none'; form-action 'none'"
    ),
}


def request_limit(path: str) -> int:
    return MAX_AUTH_BODY if path.startswith("/auth/") or path.endswith("/admin") else MAX_BYTES


class Boundary:
    def __init__(self, app: ASGIApp, host: str, token: str, access: Access | None):
        self.app = app
        self.host = host.encode()
        self.token = ("Bearer " + token).encode()
        self.access = access
        self.expires = time.monotonic() + 43_200

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def secured(event: Message) -> None:
            nonlocal started
            if event["type"] == "http.response.start":
                started = True
                event["headers"].extend((k.encode(), v.encode()) for k, v in HEADERS.items())
                if self.access and self.access.site.mode != "preview":
                    event["headers"].append((b"strict-transport-security", b"max-age=31536000"))
            await send(event)

        try:
            self.guard(scope)
            if self.access and scope["path"].startswith("/api/"):
                await run_in_threadpool(self.access.authenticated, scope)
            await self.app(scope, receive, secured)
            return
        except Problem as exc:
            status, error = exc.status, str(exc)
        except ValidationError as exc:
            status, error = 422, describe(exc)
        except (ValueError, RecursionError, OverflowError):
            status, error = 400, "Check the request format."
        except (OSError, sqlite3.Error):
            status, error = 503, "Check local storage and file permissions."
        if not started:
            await JSONResponse({"error": error}, status_code=status)(scope, receive, secured)

    def guard(self, scope: Scope) -> None:
        def values(name: bytes) -> list[bytes]:
            return [v for k, v in scope["headers"] if k.lower() == name]

        site = self.access.site if self.access else None
        if not site or site.mode != "tls":
            if not scope["client"] or scope["client"][0] != "127.0.0.1":
                raise Problem("Use the configured dashboard address.", 403)
        if values(b"host") != [self.host]:
            raise Problem("Use the configured dashboard address.", 403)
        if site and site.mode == "proxy":
            if (
                values(b"x-forwarded-proto") != [b"https"]
                or values(b"x-forwarded-host") not in ([], [self.host])
                or values(b"forwarded")
            ):
                raise Problem("Use the configured HTTPS proxy.", 403)
        elif any(k.lower().startswith((b"x-forwarded-", b"forwarded")) for k, _ in scope["headers"]):
            raise Problem("Unexpected proxy headers.", 403)
        if site and site.mode == "tls" and scope["scheme"] != "https":
            raise Problem("Use HTTPS.", 403)
        origin = site.origin.encode() if site else b"http://" + self.host
        write = scope["method"] != "GET"
        origins = values(b"origin")
        if (origins or write) and origins != [origin]:
            raise Problem("Open the dashboard at the original address.", 403)
        if scope["path"].startswith(("/api/", "/auth/")):
            if values(b"sec-fetch-site") not in ([], [b"same-origin"], [b"none"]):
                raise Problem("Use the dashboard directly.", 403)
            headers = values(b"authorization")
            if self.access:
                if headers:
                    raise Problem("Sign in with your admin account.", 401)
            elif (
                time.monotonic() >= self.expires
                or len(headers) != 1
                or not secrets.compare_digest(headers[0], self.token)
            ):
                raise Problem("Start a new session on the host computer.", 401)
            if write:
                if values(b"content-type") != [b"application/json"] or values(b"content-encoding"):
                    raise Problem("Use an uncompressed JSON request.", 415)
                lengths = values(b"content-length")
                limit = request_limit(scope["path"])
                if len(lengths) != 1 or not lengths[0].isdigit() or int(lengths[0]) > limit:
                    raise Problem("Use a smaller request.", 413)
                if values(b"transfer-encoding"):
                    raise Problem("Use a bounded JSON request.", 400)


async def payload(request: Request) -> Json:
    limit = request_limit(request.scope["path"])
    body = bytearray()
    async for piece in request.stream():
        if len(body) + len(piece) > limit:
            raise Problem("Use a smaller JSON request.", 413)
        body.extend(piece)
    return parse(bytes(body))


def build(
    host: str,
    token: str,
    selected: str,
    root: Path = ROOT,
    *,
    site: Site | None = None,
    enrollment: str | None = None,
    setup_done: threading.Event | None = None,
) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
    access = (
        Access(Store(selected, root), site, enrollment=enrollment, setup_done=setup_done)
        if site
        else None
    )
    if not site and not token:
        raise Problem("A private launcher token is required.")
    app.add_middleware(Boundary, host=site.host if site else host, token=token, access=access)
    if access:
        protected = access

        @app.get("/auth/status")
        def authenticated(request: Request) -> Json:
            return protected.status(request)

        @app.post("/auth/{operation}")
        async def sign_in(operation: str, request: Request) -> JSONResponse:
            fields = await payload(request)
            return await run_in_threadpool(protected.action, request, operation, fields)
    else:

        def admin_info(key: str) -> Json:
            workspace = Store(key, root)
            report = owner.plan(workspace)
            return {
                **report,
                "preview": "http://localhost:" + host.split(":")[-1] if key == selected else None,
            }

        @app.get("/api/{key}/admin")
        def admin_plan(key: str) -> Json:
            return admin_info(key)

        @app.post("/api/{key}/admin")
        async def create_owner(key: str, request: Request) -> Json:
            new = Credentials.model_validate(await payload(request))
            await run_in_threadpool(owner.create, Store(key, root), new.email, new.password)
            return await run_in_threadpool(admin_info, key)

    def store(key: str) -> Store:
        if access and key != selected:
            raise Problem("Access is limited to the selected workspace.", 403)
        return Store(key, root)

    @app.get("/")
    def page() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.get("/assets/{name}")
    def asset(name: str) -> FileResponse:
        if name not in ASSETS:
            raise Problem("Unknown asset.", 404)
        return FileResponse(STATIC / name)

    @app.get("/api/workspaces")
    def index() -> Json:
        businesses = (
            [{"workspace": selected, **store(selected).read().config.business.model_dump()}]
            if access
            else workspaces(root)
        )
        sessions = [b["workspace"] for b in businesses if language.connected(store(b["workspace"]))]
        return {
            "selected": selected,
            "admin": access is not None,
            "workspaces": businesses,
            "modelWorkspaces": sessions,
            **({} if access else {"launcher": assistant.launch_settings()}),
        }

    @app.post("/api/workspaces")
    async def create(request: Request) -> Json:
        if access:
            raise Problem("Create new workspaces on the host computer.", 403)
        fields = NewWorkspace.model_validate(await payload(request))
        data = await run_in_threadpool(store(fields.workspace).create, Config(business=fields.business))
        return data.model_dump()

    @app.post("/api/inspect")
    async def inspect_source(request: Request) -> Json:
        form = Inventory.model_validate(await payload(request))
        source = await run_in_threadpool(
            runtime.inspect_metadata, form.name, parse(form.metadata.encode())
        )
        return source.model_dump(exclude_none=True)

    @app.get("/api/{key}/briefs")
    def briefs(key: str) -> list[Json]:
        return preparation.listing(store(key))

    @app.post("/api/{key}/briefs")
    async def create_brief(key: str, request: Request) -> Json:
        form = preparation.Brief.model_validate(await payload(request))
        return await run_in_threadpool(preparation.request, store(key), form)

    @app.get("/api/{key}/briefs/{identity}")
    def brief(key: str, identity: str) -> Json:
        item = preparation.details(store(key), identity)
        return {**item, "prompt": assistant.prompt(key, identity)}

    @app.post("/api/{key}/briefs/{identity}")
    async def review(key: str, identity: str, request: Request) -> Json:
        form = preparation.Review.model_validate(await payload(request))
        return await run_in_threadpool(preparation.review, store(key), identity, form)

    @app.get("/api/{key}/details")
    def details(key: str) -> Json:
        data = store(key).details()
        business = data["config"]["business"]
        domain, agent = business["domain"], business["runtime_host"]
        # A hosting bundle is optional and may live on a different host. Never infer
        # publication, department names or tool exposure from a local workspace.
        routes = Routes()
        addresses = routes.addresses(domain, agent)
        data["website_example"] = {
            **addresses,
            "html_head": routes.head("https://" + domain, addresses["agent_card"]),
            "website_link": routes.footer(agent),
        }
        return data

    @app.post("/api/{key}/updates")
    async def release_status(key: str, request: Request) -> Json:
        form = updates.Request.model_validate(await payload(request))
        return await run_in_threadpool(updates.run, store(key), form.action)

    @app.get("/api/{key}/status")
    def status(key: str) -> Json:
        workspace = store(key)
        active = language.connected(workspace)
        return {
            **workspace.status(),
            "modelActive": active,
        }

    @app.put("/api/{key}/config")
    async def save(key: str, request: Request) -> Json:
        fields = Snapshot.model_validate(await payload(request))
        return await run_in_threadpool(store(key).save, fields, "Dashboard")

    @app.post("/api/{key}/test")
    async def test(key: str, request: Request) -> Json:
        form = TestRequest.model_validate(await payload(request))
        return await run_in_threadpool(store(key).test, form)

    @app.post("/api/{key}/invoke")
    async def invoke(key: str, request: Request) -> Json:
        form = SendRequest.model_validate(await payload(request))
        return await run_in_threadpool(
            store(key).invoke,
            form.capability_id,
            form.inputs,
            revision=form.revision,
            channel="Dashboard",
        )

    @app.get("/api/{key}/model")
    async def model(key: str) -> Json:
        workspace = store(key)
        if not language.connected(workspace):
            return {"active": False}
        return {"active": True, **await run_in_threadpool(language.query, workspace)}

    @app.post("/api/{key}/query")
    async def query(key: str, request: Request) -> Json:
        fields = language.Question.model_validate(await payload(request))
        if not fields.expected_provider or not fields.expected_model or fields.revision is None:
            raise Problem("Check the current model and workspace before asking a question.", 409)
        if fields.allowed_tools is not None or fields.active_tool or fields.missing:
            raise Problem("Start a new guest preview from the dashboard.")
        return await run_in_threadpool(language.guest_preview, store(key), fields, actions=True)

    @app.get("/api/{key}/inbox")
    def inbox(key: str) -> list[Json]:
        return store(key).inbox()

    @app.post("/api/{key}/inbox/reply")
    async def decide(key: str, request: Request) -> Json:
        data = await payload(request)
        reference = runtime.read_reference({"reference": data.pop("reference", None)})
        fields = Decision.model_validate(data)
        return await run_in_threadpool(store(key).decide, reference, fields)

    @app.post("/api/{key}/inbox/remove")
    async def erase(key: str, request: Request) -> Json:
        reference = runtime.read_reference(await payload(request))
        await run_in_threadpool(store(key).erase, reference)
        return {"erased": True}

    @app.post("/api/{key}/restore")
    async def restore(key: str, request: Request) -> Json:
        form = Revert.model_validate(await payload(request))
        return await run_in_threadpool(
            store(key).restore, form.revision, form.target, preview=form.preview
        )

    return app


class LocalConsole:
    """The host launcher uses 127.0.0.1. The sign-in preview has its own localhost origin."""

    def __init__(self, port: int, workspace: str, token: str, root: Path):
        self.address = f"localhost:{port}".encode()
        self.setup = build(f"127.0.0.1:{port}", token, workspace, root)
        self.preview = (
            build("", "", workspace, root, site=Site("preview", "localhost", port))
            if workspace
            else None
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        preview = scope["type"] == "http" and (b"host", self.address) in scope["headers"]
        await (self.preview if preview and self.preview is not None else self.setup)(
            scope, receive, send
        )


async def _start(
    app: ASGIApp,
    listener: socket.socket,
    *,
    url: str,
    launch: bool,
    private: bool = False,
    setup_done: threading.Event | None = None,
    cert: Path | None = None,
    key: Path | None = None,
) -> None:
    config = uvicorn.Config(
        app,
        access_log=False,
        proxy_headers=False,
        ws="none",
        server_header=False,
        log_level="warning",
        limit_concurrency=40,
        timeout_graceful_shutdown=8,
        ssl_certfile=str(cert) if cert else None,
        ssl_keyfile=str(key) if key else None,
    )
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve(sockets=[listener]))
    failed_enrollment = False
    while not server.started and not task.done():
        await asyncio.sleep(0.03)
    if server.started:
        if setup_done is None:
            print(
                f"Company Agents is listening at {url.partition('#')[0]}. Press Ctrl+C to stop.",
                flush=True,
            )
        else:
            print(
                "Choose the admin email and password in the private browser window. This command finishes after setup.",
                file=sys.stderr,
                flush=True,
            )
        if (not launch or not await asyncio.to_thread(webbrowser.open, url)) and private:
            if "#enroll=" in url and not sys.stdout.isatty():
                failed_enrollment = True
                server.should_exit = True
            else:
                print("Private setup link. Keep it on this computer.", flush=True)
                print(url, flush=True)
        if setup_done is not None:
            deadline = time.monotonic() + 600
            while (
                not (server.should_exit or task.done() or setup_done.is_set())
                and time.monotonic() < deadline
            ):
                await asyncio.sleep(0.1)
            server.should_exit = True
    await task
    if failed_enrollment:
        raise Problem(
            "The browser did not open. Run admin create yourself in a private terminal on the host. Never send the password in chat."
        )
    if setup_done is not None and not setup_done.is_set():
        raise Problem("Admin setup timed out or stopped. Run admin setup again.")


def serve(
    workspace: str, port: int, launch: bool, root: Path = ROOT, *, focus: str | None = None
) -> None:
    if not 0 <= port <= 65535:
        raise Problem("Use a port between 1 and 65535 or 0 for automatic selection.")
    if not (STATIC / "app.js").is_file():
        raise Problem("Build the console with npm run build from web first.")
    with socket.create_server(("127.0.0.1", port)) as listener:
        actual = listener.getsockname()[1]
        token = secrets.token_urlsafe(32)
        app = LocalConsole(actual, workspace, token, root)
        url = f"http://127.0.0.1:{actual}/#session={token}"
        if focus:
            url += f"&review={focus}"
        try:
            asyncio.run(_start(app, listener, url=url, launch=launch, private=True))
        except KeyboardInterrupt:
            pass


def serve_admin(
    store: Store,
    *,
    mode: str,
    port: int = 0,
    bind: str = "127.0.0.1",
    cert: Path | None = None,
    key: Path | None = None,
    launch: bool = False,
    allow_enrollment: bool = False,
    setup_only: bool = False,
) -> None:
    plan = owner.plan(store)
    invitation = None
    if setup_only and (mode != "preview" or not allow_enrollment):
        raise Problem("Private setup must run on this computer.")
    if setup_only and plan["owner_set"]:
        return
    if mode == "preview" and (current := owner.local_address(store)):
        print(f"Sign in at {current}", flush=True)
        if launch:
            webbrowser.open(current)
        return
    if allow_enrollment and mode == "preview" and not plan["owner_set"]:
        invitation = secrets.token_urlsafe(32)
    if not plan["owner_set"] and not invitation:
        raise Problem("Create the workspace admin on the host first.")
    if not (STATIC / "app.js").is_file():
        raise Problem("Build the dashboard before starting it.")
    if mode not in ("tls", "proxy", "preview") or not 0 <= port <= 65535:
        raise Problem("Choose a supported admin endpoint and port.")
    try:
        ipaddress.IPv4Address(bind)
    except ValueError:
        raise Problem("Use a specific IPv4 listener address.") from None
    if mode == "tls":
        if not cert or not key or not cert.is_file() or not key.is_file() or key.stat().st_mode & 0o077:
            raise Problem(
                "Provide a certificate chain and a private key readable only by the server account."
            )
        if (
            store.read().config.business.domain.split(".")[-1] in {"example", "invalid", "test"}
            and bind != "127.0.0.1"
        ):
            raise Problem("Use a real business domain for a network listener.")
        port = port or 443
    elif bind != "127.0.0.1" or cert or key:
        raise Problem("Only direct HTTPS supports a network bind address and certificate files.")
    if mode == "proxy":
        port = port or 8123
    with socket.create_server((bind, port)) as listener:
        actual = listener.getsockname()[1]
        name = owner.hostname(store.read().config.business)
        if mode == "preview":
            site = Site("preview", "localhost", actual)
        elif mode == "proxy":
            site = Site("proxy", name, 443)
        else:
            site = Site("tls", name, actual)
        done = threading.Event() if setup_only else None
        app = build(
            "", "", store.key, store.folder.parent, site=site, enrollment=invitation, setup_done=done
        )
        if mode == "proxy":
            print(f"Forward only {site.host} from the HTTPS server to 127.0.0.1:{actual}.", flush=True)
        try:
            with owner.advertise(store, actual) if mode == "preview" else nullcontext():
                asyncio.run(
                    _start(
                        app,
                        listener,
                        url=site.origin + "/" + ("#enroll=" + invitation if invitation else ""),
                        private=bool(invitation),
                        setup_done=done,
                        launch=launch and mode == "preview",
                        cert=cert,
                        key=key,
                    )
                )
        except KeyboardInterrupt:
            pass
