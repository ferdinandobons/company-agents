"""Give the business project a short, reusable instruction for later changes."""

from __future__ import annotations

import hashlib
import os
import re
import stat
import tempfile
from pathlib import Path

from .models import PRIVATE, Json, Problem
from .storage import HOME
from .store import Store

GUIDE = "https://github.com/ferdinandobons/company-agents/blob/main/docs/maintenance.md"
FILES = {"codex": "AGENTS.md", "claude": "CLAUDE.md"}
MAX_FILE = 512 * 1024


def note(store: Store, location: str | None) -> str:
    if location is not None and (
        not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_./ -]{0,62}", location) or PRIVATE.search(location)
    ):
        raise Problem("Use a short, non-secret installation label such as production or company-agents.")
    domain = store.read().config.business.domain
    place = f" in `{location}`" if location else ""
    return (
        f"<!-- company-agent:{store.key} -->\n"
        f"### Company Agents for {domain}\n\n"
        f"For hours, contacts or services, check the existing installation{place} with `./company -w {store.key}`. "
        "Confirm the domain, prepare a tested change with `setup -`, get approval and verify locally and online. "
        "Use `admin plan` for sign-in. Keep secrets private. "
        f"For connections or upgrades follow `docs/maintenance.md` or the [repository guide]({GUIDE}).\n"
        f"<!-- /company-agent:{store.key} -->"
    )


def current(path: Path) -> tuple[bytes, int | None]:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return b"", None
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_uid != os.getuid()
        or info.st_mode & 0o022
        or info.st_size > MAX_FILE
    ):
        raise Problem(
            "Use a private project with a small, owner-controlled instructions file and no links."
        )
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise Problem("The project changed. Preview the instructions again.", 409)
        data = stream.read(MAX_FILE + 1)
    if len(data) > MAX_FILE or b"\0" in data:
        raise Problem("Review the project instructions manually.")
    try:
        data.decode("utf-8")
    except UnicodeError:
        raise Problem("Only UTF-8 project instructions can be updated automatically.") from None
    return data, info.st_mode & 0o777


def handoff(
    store: Store,
    client: str,
    *,
    location: str | None = None,
    project: Path | None = None,
    approval: str | None = None,
) -> Json:
    """Append once, only when the exact note, operator-selected file and existing bytes were reviewed."""
    body = note(store, location)
    name = FILES.get(client)
    result: Json = {
        "client": client,
        "file": name,
        "instruction": body,
        "saved": False,
        "status": "suggested",
        "warning": "The project may be shared. Review the domain, workspace ID and optional location before saving. Keep credentials and private paths out.",
    }
    if project is None:
        if approval is not None:
            raise Problem("Specify the approved business project with --project.")
        return result
    if name is None:
        raise Problem(
            "For a different coding agent, use the suggested text in its existing project instructions."
        )
    folder = Path(os.path.abspath(project))
    if (
        folder != project.resolve()
        or folder != folder.resolve()
        or not folder.is_dir()
        or folder.parent == folder
        or folder in {HOME, Path.home().resolve()}
        or folder.is_relative_to(store.folder)
        or folder.stat().st_uid != os.getuid()
        or folder.stat().st_mode & 0o022
    ):
        raise Problem(
            "Choose the owner-controlled business project folder, separate from the software and data."
        )
    path = folder / name
    before, mode = current(path)
    line = "\r\n" if b"\r\n" in before else "\n"
    block = body.replace("\n", line).encode()
    existing = before.decode()
    # Keep approved notes from the previous repository name intact.
    legacy = block.replace(b"### Company Agents for ", b"### Company Agent for ", 1).replace(
        GUIDE.encode(), GUIDE.replace("/company-agents/", "/company-agent/").encode()
    )
    if block in before or legacy in before:
        return {**result, "status": "already_present"}
    if body.splitlines()[0] in existing or body.splitlines()[-1] in existing:
        raise Problem(
            "This workspace already has different instructions. Review the existing section with the owner.",
            409,
        )
    separator = b"" if not before else line.encode() * (1 if before.endswith(b"\n") else 2)
    after = before + separator + block + line.encode()
    if len(after) > MAX_FILE:
        raise Problem("Review the project instructions manually.")
    review = hashlib.sha256(
        b"\0".join([os.fsencode(path), str(mode).encode(), before, after])
    ).hexdigest()
    result.update(status="preview", review_id=review, change="create" if mode is None else "append")
    if approval is None:
        return result
    if approval != review:
        raise Problem("The project file or proposed instructions changed. Preview them again.", 409)
    fd, temporary = tempfile.mkstemp(prefix=".company-note-", dir=folder)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(fd, mode if mode is not None else 0o600)
            stream.write(after)
            stream.flush()
            os.fsync(stream.fileno())
        if current(path) != (before, mode):
            raise Problem("The project instructions changed. Preview them again.", 409)
        if mode is None:
            os.link(temporary, path)
        else:
            os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return {**result, "status": "saved", "saved": True}
