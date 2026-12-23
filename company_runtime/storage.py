"""Private workspaces live outside the web server's static directory."""

import os
from pathlib import Path

from .models import Problem

HOME = Path(__file__).resolve().parents[1]
STATE = Path(os.environ.get("COMPANY_AGENT_HOME") or HOME / ".company-data")


def inside(folder: Path, root: Path) -> bool:
    """Include the root itself, path aliases and future children on case-insensitive volumes."""
    if folder.is_relative_to(root):
        return True
    try:
        boundary = root.stat()
    except FileNotFoundError:
        return False
    resolved = folder.resolve()
    for candidate in (resolved, *resolved.parents):
        try:
            if os.path.samestat(candidate.stat(), boundary):
                return True
        except FileNotFoundError:
            continue
    return False


def private_dir(folder: Path) -> None:
    if not STATE.is_absolute() or (folder != STATE and not folder.is_relative_to(STATE)):
        raise Problem("Choose an absolute, private COMPANY_AGENT_HOME.")
    if folder.resolve() != folder:
        raise Problem("Choose a private directory without symbolic links.")
    folder.mkdir(mode=0o700, exist_ok=True)
    if os.name == "posix":
        info = folder.stat()
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise Problem("Keep the data directory private to the account running Company Agents.")
