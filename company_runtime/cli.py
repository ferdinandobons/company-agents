"""Set up a private business workspace and manage its tools."""

from __future__ import annotations

import argparse
import asyncio
import errno
import json
import os
import re
import shlex
import sqlite3
import sys
from pathlib import Path
from typing import Any

from pydantic import ValidationError

import company_agent as planner

from . import onboarding, preparation, runtime
from .models import (
    MAX_BYTES,
    Config,
    Decision,
    FeedData,
    Intake,
    Json,
    Problem,
    Snapshot,
    TestRequest,
    describe,
    parse,
)
from .store import Store, workspaces


def input_file(path: Path) -> Json:
    if str(path) == "-":
        return parse(sys.stdin.buffer.read(MAX_BYTES + 1))
    if path.is_symlink() or not path.is_file():
        raise Problem("Choose a regular file or pipe a JSON object to -.")
    with path.open("rb") as stream:
        return parse(stream.read(MAX_BYTES + 1))


def read_config(path: Path) -> Snapshot:
    if path.is_symlink() or not path.is_file():
        raise Problem("Choose a local JSON file without symbolic links.")
    with path.open("rb") as stream:
        return Snapshot.model_validate(parse(stream.read(MAX_BYTES + 1)))


def init_from_draft(folder: Path, sources: list[Path]) -> Config:
    """Check the operator's original sources in order. Never enable imported operations."""
    if folder.is_symlink():
        raise Problem("Choose a private draft folder without symbolic links.")
    try:
        verification = planner.run(
            argparse.Namespace(command="doctor", directory=folder, source=sources)
        )
        saved = planner.read_object(folder / planner.DRAFT)
    except (ValueError, KeyError, TypeError, RecursionError, AttributeError):
        raise Problem(
            "Run the setup planner’s doctor command with the original metadata in order."
        ) from None
    if verification["verification"] == "inventory_only" and sources:
        raise Problem(
            "Recreate this older plan in a new directory to verify the complete source exports."
        )
    return Config.model_validate(
        {
            "business": {**saved["business"], "runtime_host": saved["runtime_host"]},
            "local_model": saved["inference"]["model"],
            "sources": [
                {"name": f"Source {i + 1}", **item}
                for i, item in enumerate(saved["inventory"])
                if item["items"]
            ],
        }
    )


def choose_workspace(key: str | None, domain: str) -> Store:
    if key:
        return Store(key)
    entries = workspaces()
    matches = [w["workspace"] for w in entries if w["domain"] == domain]
    if len(matches) > 1:
        raise Problem(
            "Several workspaces use this domain. Run ./companyagents list and select one with -w."
        )
    if matches:
        return Store(matches[0])
    proposed = re.sub("[^a-z0-9-]", "-", domain)[:40].rstrip("-")
    if any(w["workspace"] == proposed for w in entries):
        raise Problem("The suggested workspace ID is taken. Specify a new ID with -w.")
    return Store(proposed)


def prepare(args: argparse.Namespace) -> Json:
    if args.draft:
        if args.file:
            raise Problem("Import the checked draft first. Use setup - for its tasks afterward.")
        initial = init_from_draft(args.draft, args.source)
        store = choose_workspace(args.workspace, initial.business.domain)
        if store.folder.exists():
            saved = store.read().config
            if (saved.business, saved.sources, saved.local_model) != (
                initial.business,
                initial.sources,
                initial.local_model,
            ):
                raise Problem(
                    "This workspace has different settings. Review context or choose a new ID with -w."
                )
            return onboarding.status(store)
        if args.preview:
            return {
                "workspace": store.key,
                "status": "preview",
                "business": initial.business.model_dump(),
                "sources": len(initial.sources),
                "published": False,
            }
        store.create(initial)
        return onboarding.status(store)
    if args.source or not args.file:
        raise Problem(
            "Use setup - for a JSON proposal or setup --draft DIR with the original --source files."
        )
    form = onboarding.Setup.model_validate(input_file(args.file))
    if args.preview:
        form.preview = True
    return onboarding.setup(choose_workspace(args.workspace, form.domain), form)


def cli(args: argparse.Namespace) -> Any:
    if args.command is None:
        from .guidance import start

        return start(args.workspace)
    if args.command == "guide":
        from .guidance import guide

        return guide(Store(args.workspace) if args.workspace else None, args.phase)
    if args.command == "try":
        from .verification import verify

        return verify(None)
    if args.command == "install":
        from .guidance import installation

        return installation()
    if args.command == "serve":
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
        return None
    if args.command == "list":
        return workspaces()
    if args.command == "schema":
        return Snapshot.model_json_schema()
    if args.command == "templates":
        return onboarding.catalog()
    if args.command == "setup-schema":
        return onboarding.Setup.model_json_schema()
    if args.command == "setup":
        return prepare(args)
    if args.command == "feed-schema":
        return FeedData.model_json_schema()
    if not args.workspace and (
        args.command in {"status", "verify", "context", "tools"}
        or args.command == "admin"
        and args.operation in {"plan", "open", "check", "setup"}
    ):
        entries = workspaces()
        if len(entries) == 1:
            args.workspace = entries[0]["workspace"]
        if not entries:
            raise Problem(
                "Set up a business first. Run ./companyagents templates and use ./companyagents setup -."
            )
    if not args.workspace:
        raise Problem(
            "Choose a workspace. Use ./companyagents list, then ./companyagents -w ID "
            + args.command
            + "."
        )
    store = Store(args.workspace)
    if args.command == "handoff":
        from .handoff import handoff

        return handoff(
            store, args.client, location=args.location, project=args.project, approval=args.approve
        )
    if args.command == "verify":
        from .verification import verify

        return verify(store)
    if args.command == "hosting":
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
    if args.command == "gateway":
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
            signed=args.poppy,
            clients=args.poppy_client,
        )
        return None
    if args.command == "status":
        return onboarding.status(store)
    if args.command == "inbox":
        rows = store.inbox(tool=args.tool, pending=args.pending)
        if args.details:
            return rows
        return [{key: r[key] for key in ("name", "created", "status", "channel")} for r in rows]
    if args.command == "reply":
        data = input_file(Path("-"))
        reference = runtime.read_reference({"reference": data.pop("reference", None)})
        return store.decide(reference, Decision.model_validate(data))
    if args.command == "erase":
        data = input_file(Path("-"))
        if data.pop("confirm", False) is not True:
            raise Problem("Confirm removal with confirm set to true alongside the reference.")
        store.erase(runtime.read_reference(data))
        return {"removed": True}
    if args.command == "review":
        return onboarding.review(store, args.id)
    if args.command == "retest":
        return preparation.retest(store, args.id, args.version)
    if args.command == "decide":
        feedback = None
        if args.action in ("answer", "revise"):
            feedback = preparation.Brief.model_validate(input_file(Path("-"))).text
        decision = preparation.Review(action=args.action, version=args.version, feedback=feedback)
        result = preparation.review(store, args.id, decision)
        if result["status"] == "approved":
            result.update(next=f"./companyagents -w {store.key} verify", external_access="unverified")
        return result
    if args.command == "model-key":
        from . import language, model_access

        if args.operation != "status" and language.connected(store):
            raise Problem("Stop this workspace's model process before changing its key.")
        return model_access.manage(store, args.operation)
    if args.command in {"query", "model-session", "model-status", "model-stop"}:
        from . import language

        if args.command == "model-session":
            if args.service and not args.provider:
                raise Problem("Choose --provider local or --provider deepseek for the service.")
            language.serve(
                store,
                limit=args.limit,
                provider=args.provider or "deepseek",
                model=args.model,
                port=args.port,
                service=args.service,
                key_source=args.key_source,
            )
            return None
        if args.command == "model-stop":
            return language.stop(store)
        if args.command == "model-status":
            store.read()
            if not language.connected(store):
                return {"active": False}
            return {"active": True, **language.query(store)}
        return language.query(store, language.Question.model_validate(input_file(args.file)))
    if args.command == "client":
        from . import assistant

        store.read()
        return {"mcpServers": {store.key: assistant.entry(store.key, with_model=args.with_model)}}
    if args.command == "context":
        return onboarding.workspace(store)
    if args.command == "admin":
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
    if args.command == "connector":
        from . import connectors

        name = args.connector
        if args.op == "init":
            return connectors.initialize(store, name, args.directory)
        if args.op == "address":
            return {"socket": str(connectors.address(store, name, create=True))}
        if args.op == "inspect":
            return connectors.setup(store, connectors.Inspect(connector=name))
        if args.op == "probe":
            return connectors.setup(
                store,
                connectors.Probe(
                    connector=name,
                    operation=args.operation,
                    inputs=input_file(args.inputs) if args.inputs else None,
                ),
            )
        return connectors.setup(
            store,
            connectors.Propose(
                connector=name,
                operations=args.operations,
                build=args.build,
                revision=args.revision,
                preview=args.preview,
            ),
        )
    if args.command == "setup-mcp":
        from . import assistant

        asyncio.run(assistant.run(store))
        return None
    if args.command in {"sync", "refresh"}:
        from .sources import load, read_export

        update = args.command == "refresh"
        origin = None
        if update or args.max_age is not None:
            export, origin = read_export(args.file, args.feed, args.format, args.name)
        else:
            export = load(args.file, args.feed, args.format, args.name)
        result = store.sync(
            args.feed, export, approval=args.approve, export=origin, max_age=args.max_age, refresh=update
        )
        command = ["./companyagents", "-w", store.key, "sync", args.feed, str(args.file)]
        if args.format:
            command.extend(["--format", args.format])
        if args.name:
            command.extend(["--name", args.name])
        if origin and not update and not result["missing_examples"]:
            result["refresh_command"] = shlex.join([*command[:3], "refresh", *command[4:]])
            command.extend(["--max-age", str(args.max_age)])
        if not (result["saved"] or result["unchanged"] or result["missing_examples"]):
            result["after_approval"] = shlex.join([*command, "--approve", result["review_id"]])
        return result
    if args.command == "request":
        return preparation.request(
            store,
            preparation.Brief(text=args.text),
            origin="assistant" if args.from_assistant else "operator",
        )
    if args.command == "ask":
        return preparation.ask(
            store,
            preparation.Question(
                request=args.id, request_version=args.version, text=args.question, choices=args.choice
            ),
        )
    if args.command == "briefs":
        return preparation.listing(store)
    if args.command == "brief":
        return preparation.context(store, args.id)
    if args.command == "mcp":
        store.read()
        from .bridge import run

        asyncio.run(run(store, with_model=args.with_model))
        return None
    if args.command in {"check", "apply"}:
        document = read_config(args.file)
        if document.workspace != args.workspace or document.revision != store.read().revision:
            raise Problem("Export the latest configuration for this workspace first.", 409)
        if args.command == "check":
            results = []
            for item in document.config.capabilities:
                tested = store.test(
                    TestRequest(
                        revision=document.revision,
                        capability=item.model_copy(update={"enabled": False}),
                        inputs=runtime.example(item),
                    )
                )
                results.append({"id": item.id, "passed": tested["passed"], "result": tested["text"]})
            return {"tests": results, "applied": False, "preview": store.save(document, dry_run=True)}
        return {"applied": args.save, **store.save(document, dry_run=not args.save)}
    current = store.read()
    if args.command == "export":
        data = current.model_dump()
        if args.out:
            with args.out.open("x", encoding="utf-8") as file:
                file.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            return {"saved": True, "revision": current.revision}
        return data
    if args.command == "tools":
        return runtime.tools(current.config.capabilities)
    if args.command == "inspect":
        return {
            "workspace": store.key,
            "domain": current.config.business.domain,
            "revision": current.revision,
            "capability": current.config.find(args.capability).model_dump(),
        }
    if args.command == "test":
        cap = current.config.find(args.capability)
        fields = runtime.example(cap) if args.inputs is None else parse(args.inputs.encode())
        return store.test(
            TestRequest(
                revision=current.revision,
                capability=cap.model_copy(update={"enabled": False}),
                inputs=fields,
            )
        )
    if args.command in ("enable", "disable"):
        current.config.find(args.capability).enabled = args.command == "enable"
        return store.save(current)
    if args.command in ("pause", "resume"):
        intake = current.config.find(args.capability, enabled=True)
        if not isinstance(intake, Intake):
            raise Problem("Pause applies to enabled request forms only.")
        intake.paused = args.command == "pause"
        return store.save(current)
    if args.command == "history":
        return store.details()["history"]
    if args.command == "restore":
        return store.restore(args.revision, args.target)
    raise Problem("Choose a valid command.")


def parser() -> argparse.ArgumentParser:
    from .hosting import Selection

    tool = argparse.ArgumentParser(
        description=__doc__,
        prog="companyagents",
        epilog="Start or resume with ./companyagents. Additional offline operations are prompt, plan, init and doctor.",
    )
    tool.add_argument(
        "-w", "--workspace", help="Local workspace ID. Run ./companyagents list to see your workspaces."
    )
    commands = tool.add_subparsers(dest="command", metavar="COMMAND")
    phases = commands.add_parser(
        "guide", help="Show the eight setup phases and optional workspace evidence"
    )
    phases.add_argument("--phase", type=int, choices=range(1, 9), help="Focus on a single setup phase")
    note = commands.add_parser(
        "handoff", help="Prepare instructions in the business project for future changes"
    )
    note.add_argument(
        "--client",
        choices=("codex", "claude", "other"),
        default="other",
        help="Choose the coding agent the owner uses",
    )
    note.add_argument("--location", help="Optional non-secret installation label such as production")
    note.add_argument(
        "--project", type=Path, help="Preview the change in this business project directory"
    )
    note.add_argument(
        "--approve", metavar="REVIEW_ID", help="Save this exact review to the selected instructions file"
    )
    for name, purpose in {
        "install": "Check the installation and dashboard assets",
        "try": "Try a fictional business in temporary storage without credentials",
        "verify": "Check MCP and A2A on a disposable copy of the enabled tools",
        "status": "Show local capabilities, pending decisions and the next step",
        "templates": "List common tasks and the business facts they need",
        "setup-schema": "Show the JSON contract for setup",
        "client": "Show local customer MCP settings without changing a client",
        "list": "List local workspaces",
        "schema": "Show the strict configuration schema",
        "history": "Show the last 50 configuration versions",
        "tools": "List enabled MCP tools",
        "mcp": "Serve only enabled tools over standard input and output",
    }.items():
        sub = commands.add_parser(name, help=purpose)
        if name in ("client", "mcp"):
            sub.add_argument(
                "--with-model",
                action="store_true",
                help="Include ask_business while a model session is active",
            )
    host = commands.add_parser(
        "hosting", help="Plan HTTPS routes and startup commands without publishing"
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
    host.add_argument("--model", help="Installed model ID for a local model service")
    host.add_argument("--model-port", type=int, help="Local inference port on 127.0.0.1")
    host.add_argument(
        "--limit", type=int, help="Cumulative service attempt allowance for the selected provider"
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
    service = commands.add_parser("gateway", help="Serve customer discovery, A2A and WebMCP on loopback")
    service.add_argument(
        "--proxy",
        action="store_true",
        help="Expect the local HTTPS reverse proxy for the selected business",
    )
    service.add_argument(
        "--revision", type=int, help="Pin this workspace revision, required with --proxy"
    )
    for gateway in (service, host):
        gateway.add_argument("--port", type=int, default=8124, help="Local port, or 0 for a free port")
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
    session = commands.add_parser(
        "model-session", help="Connect a local model or a paid DeepSeek session"
    )
    session.add_argument(
        "--provider",
        choices=["local", "deepseek"],
        help="Choose local or DeepSeek. A temporary session defaults to DeepSeek.",
    )
    session.add_argument(
        "--service",
        action="store_true",
        help="Run continuously. Requires a provider and a cumulative attempt limit across restarts.",
    )
    session.add_argument(
        "--key-source",
        choices=["saved", "environment", "credential"],
        help="Choose how to read the DeepSeek key. Service mode never prompts for keys.",
    )
    keys = commands.add_parser(
        "model-key", help="Inspect or privately manage the saved DeepSeek key on this machine"
    )
    keys.add_argument("operation", choices=["save", "status", "remove"], nargs="?", default="status")
    session.add_argument("--model", help="Name of the installed local model")
    session.add_argument("--port", default=11434, type=int, help="Local inference port on 127.0.0.1")
    session.add_argument(
        "--limit",
        type=int,
        help="Temporary session attempts (default 6 paid or 1000 local). Service mode uses an explicit cumulative total.",
    )
    commands.add_parser("model-stop", help="End the model session for this workspace")
    commands.add_parser(
        "model-status", help="Check this workspace’s local model session without making a paid call"
    )
    commands.add_parser(
        "query", help="Preview a short question. Paid calls require confirm_paid. Use - for stdin."
    ).add_argument("file", type=Path)
    setup = commands.add_parser("setup", help="Start or resume a business. Use - for JSON on stdin.")
    setup.add_argument("file", type=Path, nargs="?")
    setup.add_argument("--draft", type=Path)
    setup.add_argument("--source", type=Path, action="append", default=[])
    setup.add_argument("--preview", action="store_true", help="Run the checks without saving")
    commands.add_parser(
        "review", help="Read the exact proposed changes and local test results"
    ).add_argument("id")
    retest = commands.add_parser(
        "retest", help="Repeat proposal tests and prepare a new review after changes"
    )
    retest.add_argument("id")
    retest.add_argument("--version", required=True, type=int)
    decide = commands.add_parser(
        "decide",
        help="Record an explicit operator decision for one version. For answer or revise, pipe a JSON object with text.",
    )
    decide.add_argument("id")
    decide.add_argument("action", choices=("answer", "approve", "revise", "dismiss"))
    decide.add_argument(
        "--version", required=True, type=int, help="Request version shown to the operator"
    )
    commands.add_parser("context", help="Show setup information without opening any customer request")
    inbox = commands.add_parser("inbox", help="Summarize staff requests")
    inbox.add_argument("--tool", help="Include only this service")
    inbox.add_argument("--pending", action="store_true", help="Include only requests awaiting a reply")
    inbox.add_argument(
        "--details", action="store_true", help="Include private inputs and receipts on this host"
    )
    commands.add_parser(
        "reply", help="Record a final operator reply. Pipe JSON with reference, outcome and reply."
    )
    commands.add_parser(
        "erase", help="Remove one completed request. Pipe its reference and confirm true as JSON."
    )
    commands.add_parser("feed-schema", help="Show the strict format of a public data export")
    adapter = commands.add_parser(
        "connector", help="Review named operations on a private business adapter"
    )
    steps = adapter.add_subparsers(dest="op", required=True)
    for op, description in (
        ("init", "Create a separate adapter project with a small SDK and instructions"),
        ("address", "Print the private socket path for this workspace and adapter"),
        ("inspect", "List the adapter's public operation definitions and build"),
        ("probe", "Try a read or a quote with sample inputs. Never commit"),
        ("propose", "Prepare a review of selected operations. Never activate"),
    ):
        step = steps.add_parser(op, help=description)
        step.add_argument("connector", metavar="NAME")
        if op == "init":
            step.add_argument("directory", type=Path)
        if op == "probe":
            step.add_argument("operation")
            step.add_argument(
                "--inputs",
                type=Path,
                help="Fictional JSON inputs from a file or - for stdin. Defaults to the adapter example",
            )
        if op == "propose":
            step.add_argument("operations", nargs="+")
            step.add_argument("--build", required=True, help="Exact build shown by connector inspect")
            step.add_argument("--revision", type=int, required=True)
            step.add_argument("--preview", action="store_true")
    commands.add_parser("setup-mcp", help="Offer proposal tools to a trusted coding agent over stdio")
    commands.add_parser("briefs", help="Show setup requests for the operator")
    commands.add_parser("brief", help="Read a request with its workspace context").add_argument("id")
    request = commands.add_parser("request", help="Describe a change for your coding agent")
    request.add_argument("text")
    request.add_argument(
        "--from-assistant", action="store_true", help="Label a request prepared by a coding agent"
    )
    ask = commands.add_parser("ask", help="Pause a setup request for a business decision")
    ask.add_argument("id")
    ask.add_argument("question")
    ask.add_argument("--version", required=True, type=int, help="Current version of this setup request")
    ask.add_argument(
        "--choice", action="append", default=[], help="Optional suggested answer, up to four"
    )
    sync = commands.add_parser(
        "sync",
        help="Preview a JSON, CSV or SQLite export of public answers. Use - for JSON or CSV on stdin.",
    )
    refresh = commands.add_parser(
        "refresh", help="Update approved values from a previously reviewed file"
    )
    refresh.set_defaults(approve=None, max_age=None)
    for action in (sync, refresh):
        action.add_argument("feed")
        action.add_argument("file", type=Path)
        action.add_argument(
            "--format",
            choices=["json", "csv", "sqlite"],
            help="Defaults to the file extension or JSON for stdin",
        )
        action.add_argument("--name", help="Display name for this list")
    sync.add_argument(
        "--max-age",
        type=int,
        metavar="MINUTES",
        help="Allow future refreshes of these values and stop serving old data",
    )
    sync.add_argument("--approve", metavar="REVIEW_ID", help="Apply this exact preview after approval")
    admin = commands.add_parser("admin", help="Set up browser sign-in for one business")
    options = admin.add_subparsers(dest="operation")
    admin.set_defaults(operation="plan")
    options.add_parser(
        "plan", help="Show the proposed admin host without changing DNS or starting a server"
    )
    options.add_parser("check", help="Check the public HTTPS sign-in page without entering credentials")
    options.add_parser(
        "setup",
        help="Choose the first admin email and password privately, then return to your coding agent",
    )
    options.add_parser("create", help="Create the first admin in a private terminal")
    options.add_parser("reset", help="Replace the owner and revoke their passkeys and sessions")
    preview = options.add_parser("open", help="Open local sign-in and create the first admin if needed")
    preview.add_argument("--port", default=0, type=int)
    preview.add_argument("--no-browser", action="store_true")
    protected = options.add_parser(
        "serve", help="Run the account-protected dashboard for the configured domain"
    )
    protected.add_argument(
        "--port", default=0, type=int, help="Defaults to 443 for TLS, 8123 on loopback behind a proxy"
    )
    protected.add_argument("--bind", default="127.0.0.1", help="IPv4 listener address for direct HTTPS")
    protected.add_argument("--cert", type=Path, help="TLS certificate chain for the admin hostname")
    protected.add_argument("--key", type=Path, help="Private TLS key file")
    protected.add_argument(
        "--proxy", action="store_true", help="Trust a local HTTPS proxy on the same host only"
    )
    serve = commands.add_parser("serve", help="Open the private dashboard on this computer")
    serve.add_argument("--review", help="Show a specific setup request when the dashboard opens")
    serve.add_argument(
        "--port", type=int, default=0, help="Use a specific loopback port. Defaults to a free port."
    )
    serve.add_argument(
        "--no-browser",
        action="store_true",
        help="Print a private address instead of opening the browser.",
    )
    export = commands.add_parser(
        "export", help="Write the current JSON settings. Never overwrite an existing file."
    )
    export.add_argument("--out", type=Path)
    for name, purpose in (
        ("check", "Validate a proposed configuration and test each example"),
        ("apply", "Preview changes. Add --save to commit the local settings"),
    ):
        command = commands.add_parser(name, help=purpose)
        command.add_argument("file", type=Path)
        if name == "apply":
            command.add_argument("--save", action="store_true")
    for name in ("inspect", "test", "enable", "disable", "pause", "resume"):
        action = commands.add_parser(name, help=name.capitalize() + " one local capability")
        action.add_argument("capability")
        if name == "test":
            action.add_argument(
                "--inputs", help="One JSON object. If omitted, use the configured example."
            )
    restore = commands.add_parser("restore", help="Restore a previous configuration as a new version")
    restore.add_argument("target", type=int)
    restore.add_argument("--revision", type=int, required=True, help="Current version number")
    return tool


def main() -> int:
    os.umask(0o077)
    args = parser().parse_args()
    try:
        reply = cli(args)
        if reply is not None:
            print(json.dumps(reply, indent=2, ensure_ascii=False, allow_nan=False))
        return 0
    except Problem as error:
        message = str(error)
    except ValidationError as error:
        message = describe(error)
    except FileExistsError:
        message = "That file already exists. Choose a new filename."
    except OSError as error:
        message = (
            "This port is already in use. Check the running service or choose another port."
            if error.errno == errno.EADDRINUSE
            else "Check file paths, permissions and the selected port."
        )
    except (sqlite3.Error, ValueError, RecursionError):
        message = "Check file paths, permissions, the local database and the selected port."
    print(json.dumps({"error": message}), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
