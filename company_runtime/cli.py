"""Set up a private business workspace and manage its tools."""

from __future__ import annotations

import argparse
import errno
import json
import os
import sqlite3
import sys
from typing import Any, NoReturn

from pydantic import ValidationError

from . import cli_models, cli_services, cli_setup, cli_tools
from .cli_common import Commands
from .models import Problem, describe
from .store import Store, workspaces

WORKSPACE_ERROR = "Supply a single non-empty workspace ID with -w."


class Workspace(argparse.Action):
    """Prevent argparse from silently replacing a previously selected business."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: Any,
        option_string: str | None = None,
    ) -> None:
        if namespace.workspace is not None or not values.strip():
            parser.error(WORKSPACE_ERROR)
        namespace.workspace = values


class Parser(argparse.ArgumentParser):
    """Require full flags for decisions and avoid echoing private input on syntax errors."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(allow_abbrev=False, **kwargs)

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        hint = WORKSPACE_ERROR if message == WORKSPACE_ERROR else "Check the arguments."
        flag = "--help-all" if self.prog == "companyagents" else "--help"
        self.exit(2, f"{hint} Run ./{self.prog} {flag} for the available options.\n")


def parser() -> argparse.ArgumentParser:
    tool = Parser(
        description=__doc__,
        prog="companyagents",
        epilog="Start or resume with ./companyagents. Additional offline operations are prompt, plan, init and doctor.",
    )
    tool.add_argument(
        "-w",
        "--workspace",
        action=Workspace,
        help="Local workspace ID. Run ./companyagents list to see your workspaces.",
    )
    commands = Commands(tool)
    cli_setup.register(commands)
    cli_tools.register(commands)
    cli_models.register(commands)
    cli_services.register(commands)
    return tool


def cli(args: argparse.Namespace) -> Any:
    if args.command is None:
        from .guidance import start

        return start(args.workspace)
    if hasattr(args, "local"):
        return args.local(args)

    # Only an explicitly opted-in command may select a single existing workspace.
    if not args.workspace and args.auto:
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
    return args.handler(Store(args.workspace), args)


def main() -> int:
    os.umask(0o077)
    args = parser().parse_args()
    try:
        reply = cli(args)
        if reply is not None:
            print(json.dumps(reply, indent=2, ensure_ascii=False, allow_nan=False))
            if args.command == "evaluate" and not reply["ok"]:
                return 1
            if args.command == "readiness" and reply["status"] in {"needs_setup", "check_failed"}:
                return 1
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
