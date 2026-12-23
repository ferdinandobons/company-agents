"""CLI registration and bounded JSON input shared by command groups."""

from __future__ import annotations

import argparse
import os
import stat
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .models import MAX_BYTES, Json, Problem, parse
from .store import Store


class Commands:
    """Bind each command to its handler and workspace policy at the point of registration."""

    def __init__(self, tool: argparse.ArgumentParser) -> None:
        self.group = tool.add_subparsers(dest="command", metavar="COMMAND")

    def local(
        self, name: str, handler: Callable[[argparse.Namespace], Any], help: str
    ) -> argparse.ArgumentParser:
        command = self.group.add_parser(name, help=help, description=help)
        command.set_defaults(local=handler)
        return command

    def add(
        self,
        name: str,
        handler: Callable[[Store, argparse.Namespace], Any],
        help: str,
        *,
        auto: bool = False,
    ) -> argparse.ArgumentParser:
        command = self.group.add_parser(
            name,
            help=help,
            description=help,
            epilog=f"Select the business with ./companyagents -w ID {name}. Run ./companyagents list to find its ID.",
        )
        command.set_defaults(handler=handler, auto=auto)
        return command


def input_file(path: Path, *, allow_stdin: bool = True) -> Json:
    if allow_stdin and str(path) == "-":
        return parse(sys.stdin.buffer.read(MAX_BYTES + 1))
    message = (
        "Choose a regular file or pipe a JSON object to -."
        if allow_stdin
        else "Choose a local JSON file without symbolic links."
    )
    try:
        info = path.lstat()
    except FileNotFoundError:
        raise Problem(message) from None
    if not stat.S_ISREG(info.st_mode):
        raise Problem(message)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise Problem("The file changed. Review it and try again.")
        return parse(stream.read(MAX_BYTES + 1))
