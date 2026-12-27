"""CLI for the setup guide, proposals, review, handover and maintenance."""

from __future__ import annotations

import argparse
import asyncio
import re
from pathlib import Path

import company_agent as planner

from . import onboarding, preparation, updates
from .cli_common import Commands, input_file
from .models import Config, Json, Problem
from .store import Store, workspaces


def register(commands: Commands) -> None:
    from .handoff import FILES

    phases = commands.local(
        "guide", show_guide, help="Show the eight setup phases and optional workspace evidence"
    )
    phases.add_argument("--phase", type=int, choices=range(1, 9), help="Focus on a single setup phase")
    commands.local("install", installation, "Check the installation and dashboard assets")
    notices = commands.add(
        "updates",
        lambda store, args: updates.run(store, args.action),
        "Show saved release information. Checking contacts GitHub and never installs software.",
        auto=True,
    )
    notices.set_defaults(action="status")
    choice = notices.add_mutually_exclusive_group()
    for action, purpose in (
        ("check", "Check GitHub now. Reuse a result from the last minute"),
        ("enable", "Check GitHub up to once a day when you start the CLI or open the dashboard"),
        ("disable", "Stop automatic checks and clear the saved result"),
    ):
        choice.add_argument(
            "--" + action, dest="action", action="store_const", const=action, help=purpose
        )
    commands.local("try", trial, "Try a fictional business in temporary storage without credentials")
    commands.local("list", lambda _: workspaces(), "List local workspaces")
    commands.local(
        "templates", lambda _: onboarding.catalog(), "List common tasks and the business facts they need"
    )
    commands.local(
        "setup-schema",
        lambda _: onboarding.Setup.model_json_schema(),
        "Show the JSON contract for setup",
    )
    setup = commands.local("setup", prepare, help="Start or resume a business. Use - for JSON on stdin.")
    setup.add_argument("file", type=Path, nargs="?")
    setup.add_argument("--draft", type=Path)
    setup.add_argument("--source", type=Path, action="append", default=[])
    setup.add_argument("--preview", action="store_true", help="Run the checks without saving")
    commands.add(
        "status",
        lambda store, _: onboarding.status(store),
        "Show local capabilities, pending decisions and the next step",
        auto=True,
    )
    commands.add(
        "context",
        lambda store, _: onboarding.workspace(store),
        "Show setup information without opening any customer request",
        auto=True,
    )
    commands.add(
        "verify", verify_local, "Check MCP and A2A on a disposable copy of the enabled tools", auto=True
    )
    report = commands.add(
        "readiness",
        readiness,
        "Show setup, model, backend and HTTPS checks alongside unresolved actions. Offline by default",
    )
    report.add_argument(
        "--probe",
        action="append",
        default=[],
        metavar="TOOL",
        help="Ask this adapter for a read or a quote using its example. Repeat for each tool",
    )
    report.add_argument(
        "--check-site",
        type=Path,
        metavar="BUNDLE",
        help="Compare the public HTTPS site with this private hosting plan",
    )
    report.add_argument(
        "--check-model",
        choices=["local", "deepseek"],
        help="Send one test question to the selected model. DeepSeek is paid",
    )
    report.add_argument(
        "--confirm-paid", action="store_true", help="Allow the DeepSeek model check and its cost"
    )

    commands.add(
        "review",
        lambda store, args: onboarding.review(store, args.id),
        help="Read the exact proposed changes and local test results",
    ).add_argument("id")
    retest = commands.add(
        "retest",
        lambda store, args: preparation.retest(store, args.id, args.version),
        help="Repeat proposal tests and prepare a new review after changes",
    )
    retest.add_argument("id")
    retest.add_argument("--version", required=True, type=int)
    decide = commands.add(
        "decide",
        decide_request,
        help="Record an explicit operator decision for one version. For answer or revise, pipe a JSON object with text.",
    )
    decide.add_argument("id")
    decide.add_argument("action", choices=("answer", "approve", "revise", "dismiss"))
    decide.add_argument(
        "--version", required=True, type=int, help="Request version shown to the operator"
    )
    commands.add(
        "setup-mcp", setup_mcp, help="Offer proposal tools to a trusted coding agent over stdio"
    )
    commands.add(
        "briefs",
        lambda store, _: preparation.listing(store),
        help="Show setup requests for the operator",
    )
    commands.add(
        "brief",
        lambda store, args: preparation.context(store, args.id),
        help="Read a request with its workspace context",
    ).add_argument("id")
    request = commands.add("request", request_change, help="Describe a change for your coding agent")
    request.add_argument("text")
    request.add_argument(
        "--from-assistant", action="store_true", help="Label a request prepared by a coding agent"
    )
    ask = commands.add("ask", ask_owner, help="Pause a setup request for a business decision")
    ask.add_argument("id")
    ask.add_argument("question")
    ask.add_argument("--version", required=True, type=int, help="Current version of this setup request")
    ask.add_argument(
        "--choice", action="append", default=[], help="Optional suggested answer, up to four"
    )

    note = commands.add(
        "handoff", handover, help="Prepare instructions in the business project for future changes"
    )
    note.add_argument(
        "--client",
        choices=(*FILES, "other"),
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

    maintenance = commands.local(
        "maintenance", maintain, "Protect and check all local workspaces before an update"
    )
    operations = maintenance.add_subparsers(dest="operation", required=True)
    for name, purpose in (
        ("backup", "Save all workspaces to a new private backup"),
        ("check", "Check the backup without changing live data"),
        ("recover", "Recover all workspaces to a new destination"),
    ):
        step = operations.add_parser(name, help=purpose)
        step.add_argument("backup", type=Path, metavar="BACKUP")
        if name == "recover":
            step.add_argument("destination", type=Path, metavar="DESTINATION")
        if name != "check":
            step.add_argument("--stopped", action="store_true", help="Confirm all writers have stopped")


def show_guide(args: argparse.Namespace) -> Json:
    from .guidance import guide

    return guide(Store(args.workspace) if args.workspace else None, args.phase)


def trial(_: argparse.Namespace) -> Json:
    from .verification import verify

    return verify(None)


def installation(_: argparse.Namespace) -> Json:
    from .guidance import installation

    return installation()


def verify_local(store: Store, _: argparse.Namespace) -> Json:
    from .verification import verify

    return verify(store)


def readiness(store: Store, args: argparse.Namespace) -> Json:
    from .readiness import report

    return report(
        store,
        probes=args.probe,
        check_site=args.check_site,
        check_model=args.check_model,
        confirm_paid=args.confirm_paid,
    )


def maintain(args: argparse.Namespace) -> Json:
    if args.workspace is not None:
        raise Problem("Maintenance covers all workspaces. Omit -w and check COMPANY_AGENT_HOME.")
    from .maintenance import run

    return run(
        args.operation,
        args.backup,
        destination=getattr(args, "destination", None),
        stopped=getattr(args, "stopped", False),
    )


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


def handover(store: Store, args: argparse.Namespace) -> Json:
    from .handoff import handoff

    return handoff(
        store, args.client, location=args.location, project=args.project, approval=args.approve
    )


def request_change(store: Store, args: argparse.Namespace) -> Json:
    return preparation.request(
        store,
        preparation.Brief(text=args.text),
        origin="assistant" if args.from_assistant else "operator",
    )


def ask_owner(store: Store, args: argparse.Namespace) -> Json:
    return preparation.ask(
        store,
        preparation.Question(
            request=args.id, request_version=args.version, text=args.question, choices=args.choice
        ),
    )


def decide_request(store: Store, args: argparse.Namespace) -> Json:
    feedback = None
    if args.action in ("answer", "revise"):
        feedback = preparation.Brief.model_validate(input_file(Path("-"))).text
    decision = preparation.Review(action=args.action, version=args.version, feedback=feedback)
    result = preparation.review(store, args.id, decision)
    if result["status"] == "approved":
        result.update(next=f"./companyagents -w {store.key} verify", external_access="unverified")
    return result


def setup_mcp(store: Store, _: argparse.Namespace) -> None:
    from . import assistant

    asyncio.run(assistant.run(store))
