"""Explicit, workspace-scoped model credentials and a restart-safe service allowance."""

from __future__ import annotations

import getpass
import os
import stat
import sys
import tempfile
import warnings
from pathlib import Path

from .models import Json, Problem
from .providers import Unavailable, validate_key
from .store import Store

FILENAME = "deepseek.key"
SERVICE_MAX = 1_000_000_000
WARNING = (
    "This file stores a usable API key without encryption. Anyone with access to the service account, "
    "the host or a backup may read it. Prefer your host's secret manager. Use a dedicated, capped key."
)


def stored(store: Store) -> bool:
    store.read()
    path = store.folder / FILENAME
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if not private_file(info):
        raise Problem("Use an owner-only regular DeepSeek key file with no links.")
    return True


def private_file(info: os.stat_result) -> bool:
    return (
        stat.S_ISREG(info.st_mode)
        and info.st_nlink == 1
        and info.st_uid == os.getuid()
        and info.st_mode & 0o077 == 0
    )


def system_credential() -> str:
    directory = Path(os.environ.get("CREDENTIALS_DIRECTORY", ""))
    if not directory.is_absolute():
        raise Problem("Configure the service's deepseek credential first.")
    try:
        with (directory / "deepseek").open("rb") as stream:
            return validate_key(stream.read(259).decode("ascii").rstrip("\r\n"))
    except (OSError, UnicodeError, Unavailable):
        raise Problem("Check the service's deepseek credential.") from None


def read_key(store: Store) -> str:
    if not stored(store):
        raise Problem("Set the key privately with model-key save or choose a secret manager.")
    fd = os.open(store.folder / FILENAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source:
        if not private_file(os.fstat(fd)):
            raise Problem("The saved key is not private.")
        data = source.read(257)
        try:
            return validate_key(data.decode("ascii"))
        except (UnicodeError, Unavailable):
            raise Problem(
                "The stored DeepSeek key is invalid. Replace it in a private terminal."
            ) from None


def write_key(store: Store, value: str, *, replace: bool) -> None:
    try:
        secret = validate_key(value)
    except Unavailable:
        raise Problem("Check the API key format.") from None
    if stored(store) and not replace:
        raise Problem("A key is already set. Review model-key status before replacing it.")
    fd, temporary = tempfile.mkstemp(dir=store.folder, prefix=".secret-")
    target = store.folder / FILENAME
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(fd, 0o600)
            stream.write(secret.encode("ascii"))
            stream.flush()
            os.fsync(fd)
        if replace:
            os.replace(temporary, target)
        else:
            os.link(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def manage(store: Store, mode: str) -> Json:
    present = stored(store)
    if mode == "status":
        return {
            "workspace": store.key,
            "saved": present,
            "storage": "owner-only file" if present else None,
            "warning": WARNING,
        }
    if not sys.stdin.isatty():
        raise Problem(
            "Enter secrets only in your own private terminal on the server. Never paste them into chat."
        )
    if mode == "remove" and not present:
        raise Problem("There is no saved API key for this workspace.")
    try:
        remove = mode == "remove"
        action = "REMOVE" if remove else ("REPLACE" if present else "SAVE")
        print(
            f"Workspace {store.key}. "
            + ("Removing this local copy does not revoke the provider key." if remove else WARNING),
            file=sys.stderr,
        )
        if input(f"Type {action} to continue: ").strip() != action:
            raise Problem("No changes were made.")
        if remove:
            (store.folder / FILENAME).unlink()
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                key = getpass.getpass("DeepSeek API key (hidden): ")
            write_key(store, key, replace=present)
    except (getpass.GetPassWarning, EOFError, OSError, KeyboardInterrupt):
        raise Problem("Check the private terminal and key file permissions.") from None
    return {
        "workspace": store.key,
        "saved": not remove,
        "provider_checked": False,
        "note": "Restart the model process to pick up changes. Revoke any old key with the provider.",
    }


def used(store: Store, *, remote: bool, reserve: int | None = None) -> int:
    """Reserve before sending. Even a failed or interrupted paid request consumes an attempt."""
    key = "deepseek" if remote else "local"
    with store.connect(write=reserve is not None) as db:
        if reserve is None:
            if not db.execute(
                "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='model_usage'"
            ).fetchone():
                return 0
        else:
            db.execute(
                "CREATE TABLE IF NOT EXISTS model_usage (provider TEXT PRIMARY KEY, attempts INTEGER NOT NULL)"
            )
        row = db.execute("SELECT attempts FROM model_usage WHERE provider=?", (key,)).fetchone()
        total = int(row[0]) if row else 0
        if reserve is not None:
            if total >= reserve:
                raise Problem("The service has used its approved allowance. Use a direct tool.", 429)
            total += 1
            db.execute("INSERT OR REPLACE INTO model_usage VALUES(?, ?)", (key, total))
        return total
