"""Give the business project a short, reusable instruction for later changes."""

from __future__ import annotations

import hashlib
import os
import re
import stat
import tempfile
from pathlib import Path

from .models import PRIVATE, Json, Problem
from .storage import HOME, STATE, inside
from .store import Store

GUIDE = "https://github.com/ferdinandobons/company-agents/blob/main/docs/maintenance.md"
FILES = {"codex": "AGENTS.md", "claude": "CLAUDE.md", "gemini": "GEMINI.md"}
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
        f"For hours, contacts or services, check the existing installation{place} with `./companyagents -w {store.key}`. "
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
    """Create or refresh one generated note only after review of the exact change."""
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
    home = Path.home()
    if (
        folder != project.resolve()
        or folder != folder.resolve()
        or not folder.is_dir()
        or folder.parent == folder
        or (home.exists() and folder.samefile(home))
        or inside(folder, HOME)
        or inside(folder, STATE)
        or inside(folder, store.folder)
        or any(part.casefold() == ".git" for part in folder.parts)
        or folder.stat().st_uid != os.getuid()
        or folder.stat().st_mode & 0o022
    ):
        raise Problem(
            "Choose the owner-controlled business project folder outside Company Agents, its data and Git metadata."
        )
    path = folder / name
    before, mode = current(path)
    line = "\r\n" if b"\r\n" in before else "\n"
    block = body.replace("\n", line).encode()
    # Match only an untouched generated note for this location, domain and workspace.
    legacy = block.replace(b"### Company Agents for ", b"### Company Agent for ", 1).replace(
        GUIDE.encode(), GUIDE.replace("/company-agents/", "/company-agent/").encode()
    )
    markers = tuple(before.count(m.encode()) for m in (body.splitlines()[0], body.splitlines()[-1]))
    if markers == (0, 0):
        separator = b"" if not before else line.encode() * (1 if before.endswith(b"\n") else 2)
        after = before + separator + block + line.encode()
        change = "create" if mode is None else "append"
    else:
        if markers == (1, 1) and (block in before or legacy in before):
            return {**result, "status": "already_present"}
        previous = [
            section.replace(b"./companyagents -w ", b"./company -w ", 1) for section in (block, legacy)
        ]
        match = next((part for part in previous if part in before), None)
        if markers != (1, 1) or not match:
            raise Problem(
                "This workspace already has different instructions. Review the existing section with the owner.",
                409,
            )
        after = before.replace(match, block, 1)
        change = "refresh_launcher"
    if len(after) > MAX_FILE:
        raise Problem("Review the project instructions manually.")
    review = hashlib.sha256(
        b"\0".join([os.fsencode(path), str(mode).encode(), before, after])
    ).hexdigest()
    result.update(status="preview", review_id=review, change=change)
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
