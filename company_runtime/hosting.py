"""Produce a reviewable website handoff. This module does not open ports or change DNS."""

from __future__ import annotations

import shlex
from argparse import Namespace

from . import owner
from .exchange import Exposure
from .identity import BadSession, https_url
from .models import Json, Problem
from .protocols import AGENT, BASE, CARD, MANIFEST, SEND
from .store import Store


def validate_clients(signed: bool, clients: list[str]) -> None:
    if clients and not signed:
        raise Problem("Use --poppy to enable signed clients.")
    for issuer in clients:
        try:
            https_url(issuer)
        except (BadSession, ValueError):
            raise Problem("Choose an HTTPS client identity document.") from None


def plan(store: Store, args: Namespace) -> Json:
    snapshot = store.read()
    business = snapshot.config.business
    domain, agent = business.domain, business.runtime_host
    admin = owner.hostname(business)
    if args.port == args.admin_port or not all(1 <= n <= 65535 for n in (args.port, args.admin_port)):
        raise Problem("Choose separate ports from 1 to 65535 for the customer and admin services.")
    validate_clients(args.poppy, args.poppy_client)
    scope = Exposure.select(snapshot, args.expose, args.accept_requests, args.questions)
    tools = scope.catalog(snapshot.config)
    prefix = ["./company", "-w", store.key]
    cmd = [*prefix, "gateway", "--proxy", "--port", str(args.port), "--revision", str(snapshot.revision)]
    for name in sorted(scope.allowed):
        cmd.extend(["--expose", name])
    if args.accept_requests:
        cmd.append("--accept-requests")
    if args.questions != "off":
        cmd.extend(["--questions", args.questions])
    if args.poppy:
        cmd.append("--poppy")
    for issuer in args.poppy_client:
        cmd.extend(["--poppy-client", issuer])
    paths = [CARD, MANIFEST]
    routes = {domain: list(paths)}
    routes.setdefault(agent, list(paths)).extend(
        [AGENT, AGENT + "/", SEND, AGENT + "/tools", AGENT + "/webmcp.js", AGENT + "/guide.css"]
    )
    if args.poppy:
        routes[agent].extend([BASE, BASE + "/*"])
    routes[admin] = ["/*"]
    guide = "https://" + agent + AGENT
    return {
        "workspace": store.key,
        "revision": snapshot.revision,
        "status": "proposal",
        "external_access": "unverified",
        "customer_tools": [
            {
                "id": t["name"],
                "fields": t["inputSchema"]["required"],
                "effect": "read" if t["readOnly"] else "preview then staff review",
            }
            for t in tools
        ],
        "questions": args.questions,
        "paid_questions": args.questions == "deepseek",
        "signed_poppy": args.poppy,
        "addresses": {
            "agent_card": "https://" + domain + CARD,
            "manifest": "https://" + domain + MANIFEST,
            "guide": guide,
            "customer_messages": "https://" + agent + SEND,
            "optional_admin": "https://" + admin,
        },
        "website_link": f'<a href="{guide}">For personal assistants</a>',
        "https_routes": {
            host: {
                "paths": group,
                "upstream": "http://127.0.0.1:" + str(args.admin_port if host == admin else args.port),
                "optional": host == admin,
            }
            for host, group in routes.items()
        },
        "after_approval": {
            "customer": shlex.join(cmd),
            "optional_admin": shlex.join(
                [*prefix, "admin", "serve", "--proxy", "--port", str(args.admin_port)]
            ),
        },
        "admin_owner_set": owner.plan(store)["owner_set"],
        "note": "Keep existing website routes. Use a separate HTTPS host for admin access. Review the customer fields and model costs before publishing. Restart with the reviewed revision after settings change.",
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
