"""CLI for model sessions and conversation tests."""

from __future__ import annotations

import argparse
from pathlib import Path

from .cli_common import Commands, input_file
from .models import Json, Problem
from .store import Store


def register(commands: Commands) -> None:
    session = commands.add(
        "model-session", session_command, help="Connect a local model or a paid DeepSeek session"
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
    keys = commands.add(
        "model-key",
        manage_key,
        help="Inspect or privately manage the saved DeepSeek key on this machine",
    )
    keys.add_argument("operation", choices=["save", "status", "remove"], nargs="?", default="status")
    session.add_argument("--model", help="Name of the installed local model")
    session.add_argument("--port", default=11434, type=int, help="Local inference port on 127.0.0.1")
    session.add_argument(
        "--limit",
        type=int,
        help="Temporary session attempts (default 6 paid or 1000 local). Service mode uses an explicit cumulative total.",
    )
    commands.add("model-stop", session_command, help="End the model session for this workspace")
    commands.add(
        "model-status",
        session_command,
        help="Check this workspace’s local model session without making a paid call",
    )
    commands.add(
        "query",
        session_command,
        help="Preview a short question. Paid calls require confirm_paid. Use - for stdin.",
    ).add_argument("file", type=Path)
    trial = commands.add(
        "evaluate",
        evaluate_conversations,
        "Check routing and follow-ups without running business tools. DeepSeek shares test text and incurs usage charges.",
    )
    trial.add_argument(
        "file",
        type=Path,
        nargs="?",
        help="Fictional JSON test cases from a file or - for stdin. Omit for local examples",
    )
    trial.add_argument(
        "--provider",
        choices=("off", "local", "deepseek"),
        default="off",
        help="Use a model for this test only when selected",
    )
    trial.add_argument("--limit", type=int, help="Maximum model attempts. Required with a model")
    trial.add_argument(
        "--confirm-paid", action="store_true", help="Allow the DeepSeek calls and their cost"
    )


def evaluate_conversations(store: Store, args: argparse.Namespace) -> Json:
    from .evaluation import evaluate

    return evaluate(
        store,
        input_file(args.file) if args.file is not None else None,
        provider=args.provider,
        limit=args.limit,
        confirm_paid=args.confirm_paid,
    )


def manage_key(store: Store, args: argparse.Namespace) -> Json:
    from . import language, model_access

    if args.operation != "status" and language.connected(store):
        raise Problem("Stop this workspace's model process before changing its key.")
    return model_access.manage(store, args.operation)


def session_command(store: Store, args: argparse.Namespace) -> Json | None:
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
