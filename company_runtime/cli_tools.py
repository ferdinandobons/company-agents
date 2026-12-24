"""CLI for business connections, local capabilities, requests and settings."""

from __future__ import annotations

import argparse
import json
import shlex
from pathlib import Path

from . import operations, runtime
from .cli_common import Commands, input_file
from .models import Decision, FeedData, Intake, Json, Problem, Snapshot, TestRequest, parse
from .store import Store


def register(commands: Commands) -> None:
    receipts = commands.add(
        "operations", review_operations, "List unresolved business actions without showing customer data"
    )
    receipts.add_argument("--tool", metavar="ID", help="Limit the review to one business action")
    receipts.add_argument(
        "--reconcile",
        action="store_true",
        help="Check guest receipts against the approved adapter. Never resubmit",
    )
    receipts.add_argument(
        "--limit", type=int, help="Check 1 to 25 receipts with --reconcile (default 5)"
    )
    commands.add(
        "tools",
        lambda store, _: runtime.tools(store.read().config.capabilities),
        "List enabled business tools and their inputs",
        auto=True,
    )
    commands.local(
        "schema", lambda _: Snapshot.model_json_schema(), "Show the strict configuration schema"
    )
    commands.local(
        "feed-schema",
        lambda _: FeedData.model_json_schema(),
        "Show the strict format of a public data export",
    )
    adapter = commands.add(
        "connector", connector, help="Review named operations on a private business adapter"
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
    sync = commands.add(
        "sync",
        sync_feed,
        help="Preview a JSON, CSV or SQLite export of public answers. Use - for JSON or CSV on stdin.",
    )
    refresh = commands.add(
        "refresh", sync_feed, help="Update approved values from a previously reviewed file"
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
    inbox = commands.add("inbox", list_requests, help="Summarize staff requests")
    inbox.add_argument("--tool", help="Include only this service")
    inbox.add_argument("--pending", action="store_true", help="Include only requests awaiting a reply")
    inbox.add_argument(
        "--details", action="store_true", help="Include private inputs and receipts on this host"
    )
    commands.add(
        "reply",
        reply_to_request,
        help="Record a final operator reply. Pipe JSON with reference, outcome and reply.",
    )
    commands.add(
        "erase",
        erase_request,
        help="Remove one completed request. Pipe its reference and confirm true as JSON.",
    )
    mem = commands.add("memory", memory, "Count stored customer data without displaying any contents")
    mem.add_argument("--purge-expired", action="store_true", help="Remove only expired customer data")

    commands.add(
        "history", lambda store, _: store.details()["history"], "Show the last 50 configuration versions"
    )
    export = commands.add(
        "export",
        export_config,
        help="Write the current JSON settings. Never overwrite an existing file.",
    )
    export.add_argument("--out", type=Path)
    for name, purpose in (
        ("check", "Validate a proposed configuration and test each example"),
        ("apply", "Preview changes. Add --save to commit the local settings"),
    ):
        command = commands.add(name, check_or_apply, help=purpose)
        command.add_argument("file", type=Path)
        if name == "apply":
            command.add_argument("--save", action="store_true")
    for name in ("inspect", "test", "enable", "disable", "pause", "resume"):
        action = commands.add(name, capability, help=name.capitalize() + " one local capability")
        action.add_argument("capability")
        if name == "test":
            action.add_argument(
                "--inputs", help="One JSON object. If omitted, use the configured example."
            )
    restore = commands.add(
        "restore",
        lambda store, args: store.restore(args.revision, args.target, preview=args.preview),
        help="Restore a previous configuration as a new version",
    )
    restore.add_argument("target", type=int)
    restore.add_argument("--revision", type=int, required=True, help="Current version number")
    restore.add_argument(
        "--preview", action="store_true", help="Check the impact without changing settings"
    )


def review_operations(store: Store, args: argparse.Namespace) -> Json:
    if args.limit is not None and not args.reconcile:
        raise Problem("Use --limit with --reconcile.")
    batch = args.limit if args.limit is not None else 5
    return operations.review(store, tool=args.tool, limit=batch if args.reconcile else None)


def connector(store: Store, args: argparse.Namespace) -> Json:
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


def sync_feed(store: Store, args: argparse.Namespace) -> Json:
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


def list_requests(store: Store, args: argparse.Namespace) -> list[Json]:
    rows = store.inbox(tool=args.tool, pending=args.pending)
    if args.details:
        return rows
    return [{key: r[key] for key in ("name", "created", "status", "channel")} for r in rows]


def reply_to_request(store: Store, _: argparse.Namespace) -> Json:
    data = input_file(Path("-"))
    reference = runtime.read_reference({"reference": data.pop("reference", None)})
    return store.decide(reference, Decision.model_validate(data))


def erase_request(store: Store, _: argparse.Namespace) -> Json:
    data = input_file(Path("-"))
    if data.pop("confirm", False) is not True:
        raise Problem("Confirm removal with confirm set to true alongside the reference.")
    store.erase(runtime.read_reference(data))
    return {"removed": True}


def memory(store: Store, args: argparse.Namespace) -> Json:
    from .customer_memory import overview

    return overview(store, purge=args.purge_expired)


def check_or_apply(store: Store, args: argparse.Namespace) -> Json:
    document = Snapshot.model_validate(input_file(args.file, allow_stdin=False))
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


def export_config(store: Store, args: argparse.Namespace) -> Json:
    current = store.read()
    data = current.model_dump()
    if args.out:
        with args.out.open("x", encoding="utf-8") as file:
            file.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        return {"saved": True, "revision": current.revision}
    return data


def capability(store: Store, args: argparse.Namespace) -> Json:
    current = store.read()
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
    raise Problem("Choose a valid command.")
