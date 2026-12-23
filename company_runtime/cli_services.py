"""CLI for customer and admin services, hosting and the local MCP client."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from . import preparation
from .cli_common import Commands
from .models import Json, Problem
from .store import Store, workspaces


def register(commands: Commands) -> None:
    from .hosting import Selection

    host = commands.add(
        "hosting", hosting_command, help="Plan HTTPS routes and startup commands without publishing"
    )
    host.add_argument(
        "--reuse",
        type=Path,
        metavar="BUNDLE",
        help="Keep the exact public selection from a previous private hosting directory",
    )
    report = host.add_mutually_exclusive_group()
    report.add_argument(
        "--bundle",
        type=Path,
        help="Write reviewed systemd and Nginx files to a new directory on this host",
    )
    host.add_argument("--service-user", help="Unprivileged Linux account that owns this installation")
    host.add_argument(
        "--include-admin",
        action="store_true",
        help="Include the separate admin service after owner enrollment",
    )
    host.add_argument(
        "--key-source",
        choices=["credential", "saved"],
        help="Source for the paid model service, without the secret itself",
    )
    report.add_argument("--nginx", metavar="HOST", help="Show Nginx locations for one host in the plan")
    report.add_argument(
        "--check",
        action="store_true",
        help="Compare the public HTTPS discovery pages and tools with this plan using GET requests",
    )
    host.add_argument("--admin-port", type=int, help="Local admin port behind the proxy")
    service = commands.add(
        "gateway", gateway_command, help="Serve customer discovery, A2A and WebMCP on loopback"
    )
    service.add_argument(
        "--proxy",
        action="store_true",
        help="Expect the local HTTPS reverse proxy for the selected business",
    )
    service.add_argument(
        "--revision", type=int, help="Pin this workspace revision, required with --proxy"
    )
    for gateway in (service, host):
        gateway.add_argument("--model", help="Installed model ID for a local model service")
        gateway.add_argument("--model-port", type=int, help="Local inference port on 127.0.0.1")
        gateway.add_argument(
            "--limit", type=int, help="Require a managed model with this cumulative attempt allowance"
        )
        gateway.add_argument("--port", type=int, default=8124, help="Local port, or 0 for a free port")
        gateway.add_argument(
            "--agent-path",
            metavar="NAME",
            help="Serve a separate workspace at /agent/NAME instead of the main /agent",
        )
        gateway.add_argument(
            "--list-agent",
            action="append",
            default=[],
            metavar="NAME",
            help="Link a public department at /agent/NAME from the main guide. Repeat for each one",
        )
        gateway.add_argument(
            "--example-query",
            action="append",
            default=[],
            metavar="QUESTION",
            help="Publish 2–5 public examples per agent. Prefix department questions with NAME=",
        )
        gateway.add_argument(
            "--expose",
            action="append",
            default=[],
            metavar="ID",
            help="Select a capability. Repeat for each public capability",
        )
        gateway.add_argument(
            "--accept-requests",
            action="store_true",
            help="Allow confirmed requests to reach the staff inbox",
        )
        gateway.add_argument(
            "--allow-actions",
            action="store_true",
            help="Allow only explicitly named connected actions after a separate customer confirmation",
        )
        gateway.add_argument(
            "--questions",
            choices=("off", "local", "deepseek"),
            default="off",
            help="Allow free text to use the selected model session. DeepSeek is paid",
        )
        gateway.add_argument("--poppy", action="store_true", help="Also serve signed Poppy sessions")
        gateway.add_argument(
            "--poppy-client",
            action="append",
            default=[],
            metavar="URL",
            help="Limit signed requests to this client identity URL. Repeat for each client",
        )
    # Keep explicit choices (including --questions off) distinct from missing ones for --reuse.
    host.set_defaults(**dict.fromkeys(Selection.model_fields))

    for name, run, purpose in (
        ("client", client_settings, "Show local customer MCP settings without changing a client"),
        ("mcp", mcp, "Serve only enabled tools over standard input and output"),
    ):
        commands.add(name, run, help=purpose).add_argument(
            "--with-model",
            action="store_true",
            help="Include ask_business while a model session is active",
        )

    serve = commands.local("serve", dashboard, help="Open the private dashboard on this computer")
    serve.add_argument("--review", help="Show a specific setup request when the dashboard opens")
    serve.add_argument(
        "--port", type=int, default=0, help="Use a specific loopback port. Defaults to a free port."
    )
    serve.add_argument(
        "--no-browser",
        action="store_true",
        help="Print a private address instead of opening the browser.",
    )
    admin = commands.add("admin", admin_command, help="Set up browser sign-in for one business")
    options = admin.add_subparsers(dest="operation")
    admin.set_defaults(operation="plan", auto=True)
    options.add_parser(
        "plan", help="Show the proposed admin host without changing DNS or starting a server"
    )
    options.add_parser("check", help="Check the public HTTPS sign-in page without entering credentials")
    options.add_parser(
        "setup",
        help="Choose the first admin email and password privately, then return to your coding agent",
    )
    options.add_parser("create", help="Create the first admin in a private terminal").set_defaults(
        auto=False
    )
    options.add_parser(
        "reset", help="Replace the owner and revoke their passkeys and sessions"
    ).set_defaults(auto=False)
    preview = options.add_parser("open", help="Open local sign-in and create the first admin if needed")
    preview.add_argument("--port", default=0, type=int)
    preview.add_argument("--no-browser", action="store_true")
    protected = options.add_parser(
        "serve", help="Run the account-protected dashboard for the configured domain"
    )
    protected.set_defaults(auto=False)
    protected.add_argument(
        "--port", default=0, type=int, help="Defaults to 443 for TLS, 8123 on loopback behind a proxy"
    )
    protected.add_argument("--bind", default="127.0.0.1", help="IPv4 listener address for direct HTTPS")
    protected.add_argument("--cert", type=Path, help="TLS certificate chain for the admin hostname")
    protected.add_argument("--key", type=Path, help="Private TLS key file")
    protected.add_argument(
        "--proxy", action="store_true", help="Trust a local HTTPS proxy on the same host only"
    )


def dashboard(args: argparse.Namespace) -> None:
    from .api import serve

    selected = args.workspace or ""
    if args.review and not selected:
        raise Problem("Choose the workspace for this review with -w.")
    if selected:
        selected_store = Store(selected)
        selected_store.read()
        if args.review:
            preparation.details(selected_store, args.review)
    else:
        entries = workspaces()
        if len(entries) == 1:
            selected = entries[0]["workspace"]
    serve(selected, args.port, not args.no_browser, focus=args.review)


def hosting_command(store: Store, args: argparse.Namespace) -> Json | None:
    from . import hosting

    if args.check:
        from .website import customer

        return customer(store, args)
    plan = hosting.plan(store, args)
    if args.bundle:
        from .services import generate

        return generate(store, plan, args)
    if args.nginx:
        print(hosting.nginx(plan, args.nginx))
        return None
    return plan


def gateway_command(store: Store, args: argparse.Namespace) -> None:
    from .gateway import serve as serve_gateway

    serve_gateway(
        store,
        port=args.port,
        proxy=args.proxy,
        revision=args.revision,
        names=args.expose,
        accept=args.accept_requests,
        actions=args.allow_actions,
        questions=args.questions,
        model=args.model,
        model_port=args.model_port,
        limit=args.limit,
        signed=args.poppy,
        clients=args.poppy_client,
        agent_path=args.agent_path,
        listed=args.list_agent,
        queries=args.example_query,
    )


def client_settings(store: Store, args: argparse.Namespace) -> Json:
    from . import assistant

    store.read()
    return {"mcpServers": {store.key: assistant.entry(store.key, with_model=args.with_model)}}


def mcp(store: Store, args: argparse.Namespace) -> None:
    store.read()
    from .bridge import run

    asyncio.run(run(store, with_model=args.with_model))


def admin_command(store: Store, args: argparse.Namespace) -> Json | None:
    from . import owner

    if args.operation == "plan":
        return {**owner.plan(store), "local_url": owner.local_address(store)}
    if args.operation == "check":
        from .website import admin

        return admin(store)
    if args.operation in ("create", "reset"):
        return owner.setup(store, reset=args.operation == "reset")
    from .api import serve_admin

    if args.operation == "setup":
        already_set = owner.plan(store)["owner_set"]
        if not already_set:
            serve_admin(store, mode="preview", launch=True, allow_enrollment=True, setup_only=True)
        if not owner.plan(store)["owner_set"]:
            raise Problem("Admin setup was not completed. Run admin setup again.")
        return {
            "workspace": store.key,
            "owner_set": True,
            "created": not already_set,
            "open": f"./companyagents -w {store.key} admin open",
        }
    if args.operation == "open":
        serve_admin(
            store, mode="preview", port=args.port, launch=not args.no_browser, allow_enrollment=True
        )
    else:
        if not args.proxy and (not args.cert or not args.key):
            raise Problem(
                "Use --cert and --key for direct HTTPS, or --proxy behind an existing HTTPS server."
            )
        serve_admin(
            store,
            mode="proxy" if args.proxy else "tls",
            port=args.port,
            bind=args.bind,
            cert=args.cert,
            key=args.key,
        )
    return None
