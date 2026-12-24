"""Produce a reviewable website handoff. This module does not open ports or change DNS."""

from __future__ import annotations

import hashlib
import os
import shlex
import stat
from argparse import Namespace
from pathlib import Path
from typing import Literal

from pydantic import Field

from . import customer_access, language, model_access, owner
from .discovery import ARD, CATALOG, INDEX, Routes, validate_clients
from .exchange import Exposure
from .gateway import Endpoint
from .models import MAX_BYTES, Handle, Json, LocalModel, Model, Problem, Snapshot, parse
from .protocols import BASE, CARD, MANIFEST
from .store import Store


class Selection(Model):
    """Only these choices travel to the next revision. Never load a command from a bundle."""

    expose: list[Handle] = Field(default_factory=list)
    agent_path: str | None = None
    list_agent: list[str] = Field(default_factory=list)
    example_query: list[str] = Field(default_factory=list, max_length=85)
    accept_requests: bool = False
    allow_actions: bool = False
    questions: Literal["off", "local", "deepseek"] = "off"
    poppy: bool = False
    poppy_client: list[str] = Field(default_factory=list)
    port: int = 8124
    admin_port: int = 8123
    include_admin: bool = False
    service_user: str | None = None
    model: LocalModel | None = None
    model_port: int = 11434
    limit: int | None = None
    key_source: Literal["saved", "credential"] | None = None


class SavedSelection(Model):
    workspace: str
    domain: str
    runtime_host: str
    revision: int = Field(ge=1)
    selection: Selection

    @classmethod
    def for_business(cls, snapshot: Snapshot, selection: Selection) -> SavedSelection:
        business = snapshot.config.business
        return cls(
            workspace=snapshot.workspace,
            domain=business.domain,
            runtime_host=business.runtime_host,
            # Match the revision pinned by the service command and its selection marker.
            revision=snapshot.service_revision,
            selection=selection,
        )


def bundle_file(directory: Path, name: str) -> bytes:
    path = directory / name
    if (
        directory.is_symlink()
        or not directory.is_dir()
        or directory.stat().st_mode & 0o077
        or directory.stat().st_uid != os.getuid()
    ):
        raise Problem("Use the original hosting directory, private to the service account.")
    if path.is_symlink() or not path.is_file():
        raise Problem("Missing hosting file. Review the installed services and prepare a fresh bundle.")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_size > MAX_BYTES
            or info.st_nlink != 1
            or info.st_uid != os.getuid()
        ):
            raise Problem("Use the original, unlinked hosting files.")
        return stream.read(MAX_BYTES + 1)


def selection_marker(data: bytes) -> str:
    # Detect accidental edits or files mixed between bundles. The owner still reviews the files.
    return "# Company Agents selection " + hashlib.sha256(data).hexdigest() + "\n"


def select(snapshot: Snapshot, args: Namespace) -> tuple[Selection, int | None]:
    explicit = {k: v for k in Selection.model_fields if (v := getattr(args, k, None)) is not None}
    if args.reuse is None:
        return Selection.model_validate(explicit), None
    if explicit:
        raise Problem("Use --reuse by itself or specify a complete new selection for review.")
    data = bundle_file(args.reuse, "selection.json")
    unit = bundle_file(args.reuse, f"company-{snapshot.workspace}-customer.service")
    marker = selection_marker(data).encode()
    if not unit.startswith((marker, marker.replace(b"Company Agents", b"Company Agent"))):
        raise Problem("The hosting selection changed. Review the original files before reusing them.")
    saved = SavedSelection.model_validate(parse(data))
    expected = SavedSelection.for_business(snapshot, saved.selection)
    if saved.revision > expected.revision or saved != expected.model_copy(
        update={"revision": saved.revision}
    ):
        raise Problem(
            "Use a bundle for this business, website and agent host at or before this revision."
        )
    if not saved.selection.expose or not saved.selection.service_user:
        raise Problem("Reuse requires an explicit list of public tools and a service account.")
    return saved.selection, saved.revision


def plan(store: Store, flags: Namespace) -> Json:
    snapshot = store.read()
    args, reused = select(snapshot, flags)
    business = snapshot.config.business
    domain, agent = business.domain, business.runtime_host
    admin = owner.hostname(business)
    if args.port == args.admin_port or not all(1 <= n <= 65535 for n in (args.port, args.admin_port)):
        raise Problem("Choose separate ports from 1 to 65535 for the customer and admin services.")
    validate_clients(args.poppy, args.poppy_client)
    paths = Routes(args.agent_path, tuple(args.list_agent), tuple(args.example_query))
    paths.check_options(signed=args.poppy, admin=args.include_admin)
    scope = Exposure.select(
        snapshot, args.expose, args.accept_requests, args.questions, args.allow_actions
    )
    customer_access.check_gateway(scope.tools(snapshot.config), proxy=True, signed=args.poppy)
    tools = scope.catalog(snapshot.config)
    prefix = ["./companyagents", "-w", store.key]
    # Keep launch commands identical across compatible content edits.
    cmd = [
        *prefix,
        "gateway",
        "--proxy",
        "--port",
        str(args.port),
        "--revision",
        str(snapshot.service_revision),
    ]
    for name in sorted(scope.allowed):
        cmd.extend(["--expose", name])
    if args.agent_path:
        cmd.extend(["--agent-path", args.agent_path])
    for role in args.list_agent:
        cmd.extend(["--list-agent", role])
    for query in args.example_query:
        cmd.append("--example-query=" + query)
    if args.allow_actions:
        cmd.append("--allow-actions")
    if args.accept_requests:
        cmd.append("--accept-requests")
    allowance = None
    if args.model is not None and (args.questions != "local" or args.limit is None):
        raise Problem("Use --model with --questions local and an approved --limit.")
    if args.model_port != 11434 and not args.model:
        raise Problem("Choose the local model and service limit with its port.")
    if args.questions != "off":
        cmd.extend(["--questions", args.questions])
        if args.limit is not None:
            policy = language.ServicePolicy.selected(
                args.questions, args.model, args.limit, args.model_port
            )
            used = model_access.used(store, remote=args.questions == "deepseek")
            allowance = {
                "model": policy.model,
                "limit": policy.limit,
                "used": used,
                "remaining": max(0, policy.limit - used),
                "exhausted": used >= policy.limit,
            }
            cmd.extend(["--limit", str(args.limit)])
            if args.model:
                cmd.extend(["--model", args.model, "--model-port", str(args.model_port)])
    if args.poppy:
        cmd.append("--poppy")
    for issuer in args.poppy_client:
        cmd.extend(["--poppy-client", issuer])
    origin = "https://" + agent
    routes = {agent: paths.public()}
    primary_files: Json = {}
    publisher = "https://" + domain
    catalog: Json = {}
    addresses = paths.addresses(domain, agent)
    commands = {"customer": shlex.join(cmd)}
    if not args.agent_path:
        routes[admin] = ["/*"]
        addresses["optional_admin"] = "https://" + admin
        catalog = paths.catalog(domain, origin, addresses["agent_card"], business.name, tools)
        commands["optional_admin"] = shlex.join(
            [*prefix, "admin", "serve", "--proxy", "--port", str(args.admin_port)]
        )
        if domain != agent:
            # A static website can publish these discovery documents without a proxy.
            routes[domain] = [CARD, MANIFEST]
            endpoint = Endpoint(store, scope, business, origin, True, args.poppy, routes=paths)
            primary_files = {
                CARD: endpoint.card(tools),
                MANIFEST: endpoint.manifest(domain),
                ARD: catalog,
                CATALOG: catalog,
            }
        routes[domain].extend(INDEX)
    if args.poppy:
        routes[agent].extend([BASE, BASE + "/*"])
        addresses["signed_poppy_manifest"] = origin + MANIFEST
    return {
        "workspace": store.key,
        "revision": snapshot.revision,
        "service_revision": snapshot.service_revision,
        "selection_record": SavedSelection.for_business(snapshot, args).model_dump(),
        "reused_revision": reused,
        "status": "proposal",
        "external_access": "unverified",
        "customer_tools": [
            {
                "id": t["name"],
                "fields": t["inputSchema"]["required"],
                "access": "original_action"
                if t["name"] == "operation_status"
                else t.get("access", "guest"),
                "effect": "read"
                if t["readOnly"]
                else (
                    "customer confirmation then business action"
                    if t.get("connected") == "action"
                    else "preview then staff review"
                ),
            }
            for t in tools
        ],
        "questions": args.questions,
        "paid_questions": args.questions == "deepseek",
        "service_allowance": allowance,
        "signed_poppy": args.poppy,
        "addresses": addresses,
        "website_link": paths.footer(agent),
        "discovery": {
            "placement": "With approval, add html_head inside the shared site head and website_link to the footer. Keep existing links."
            if not args.agent_path
            else "Link this department from the main agent with --list-agent "
            + args.agent_path
            + ". Use these links only on matching department pages.",
            "html_head": paths.head(publisher, addresses["agent_card"]),
            "http_link": paths.link_header(publisher, addresses["agent_card"]),
            "catalog": catalog,
            "hosting": "same_domain" if agent == domain else "subdomain",
            "tools": addresses["guide"] + "/tools",
            "primary_files": primary_files,
            "listed_agents": paths.links(origin),
            "agent_path": args.agent_path,
        },
        "https_routes": {
            host: {
                "paths": group,
                "upstream": "http://127.0.0.1:" + str(args.admin_port if host == admin else args.port),
                "optional": host == admin,
            }
            for host, group in routes.items()
        },
        "after_approval": commands,
        "admin_owner_set": owner.plan(store)["owner_set"],
        "note": "Keep existing website routes and discovery entries. Use a distinct port per workspace. Include each Nginx snippet separately on a shared host. Review all public examples, tools and model costs before publishing.",
    }


def nginx(plan: Json, host: str) -> str:
    if host not in plan["https_routes"]:
        raise Problem("Choose a host from https_routes in the hosting plan.")
    route = plan["https_routes"][host]
    limit = "2m" if route["optional"] else "16k"
    lines = [f"# Add inside the HTTPS server block for {host} only."]
    for path in route["paths"]:
        location = "^~ " + path[:-1] if path.endswith("*") else "= " + path
        lines.extend(
            [
                f"location {location} {{",
                f"    client_max_body_size {limit};",
                "    proxy_http_version 1.1;",
                "    proxy_set_header Host $host;",
                "    proxy_set_header X-Forwarded-Host $host;",
                "    proxy_set_header X-Forwarded-Proto $scheme;",
                '    proxy_set_header Forwarded "";',
                "    proxy_read_timeout 45s;",
                "    proxy_next_upstream off;",
                "    proxy_pass " + route["upstream"] + ";",
                "}",
            ]
        )
    return "\n".join(lines)
