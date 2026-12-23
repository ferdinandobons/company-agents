"""Offline recovery for the full installation. Never replace a live data directory."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import sqlite3
import stat
import subprocess
import tempfile
from contextlib import ExitStack, closing
from pathlib import Path

from pydantic import ValidationError

from . import migrations, runtime
from .model_access import FILENAME
from .models import MAX_BYTES, Json, Problem, Slug, parse
from .storage import HOME, STATE, inside
from .store import SCHEMA, latest

DATABASE = "data.sqlite"
MANIFEST = "manifest.json"
PRIVATE = "Use private, owner-only directories and files without links."
BUSY = "Stop all writers and check for open services, SQLite journals or unexpected files."
CHANGED = "The source changed. Check all writers are stopped and use a fresh backup."


def _private(path: Path, *, directory: bool = True) -> os.stat_result:
    info = path.lstat()
    correct = (
        stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    )
    if not correct or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise Problem(PRIVATE)
    return info


def _external(path: Path, *, new: bool) -> None:
    if (
        not path.is_absolute()
        or path != path.resolve()
        or inside(path, HOME)
        or inside(path, STATE.resolve())
        or inside(STATE.resolve(), path)
        or any(os.path.lexists(p / ".git") for p in (path, *path.parents))
    ):
        raise Problem("Use an absolute private path outside Git, Company Agents and the live data.")
    _private(path.parent)
    if new:
        if os.path.lexists(path):
            raise Problem("Choose a new directory. Existing data cannot be replaced.")
    else:
        _private(path)


def _inventory(root: Path, *, live: bool) -> dict[Path, os.stat_result]:
    """Accept only known persistent state. A stopped local dashboard leaves an empty port file."""
    _private(root)
    if {entry.name for entry in root.iterdir()} != {"workspaces"}:
        raise Problem(BUSY)
    tree = root / "workspaces"
    _private(tree)
    files: dict[Path, os.stat_result] = {}
    for folder in sorted(tree.iterdir()):
        _private(folder)
        Slug.validate_python(folder.name, strict=True)
        for path in sorted(folder.iterdir()):
            if path.name == "admin-local.port" and live:
                _private(path, directory=False)
                with path.open("rb") as port:
                    fcntl.flock(port.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
                continue
            if path.is_socket() and live:
                raise Problem(
                    "A service socket remains. Stop its socket unit and service. "
                    "Follow the socket instructions in docs/maintenance.md."
                )
            if path.name not in (DATABASE, FILENAME):
                raise Problem(BUSY)
            files[path.relative_to(root)] = _private(path, directory=False)
        if (folder / DATABASE).relative_to(root) not in files:
            raise Problem("A workspace has no database. Check the original installation.")
    if not files:
        raise Problem("No workspaces found. Confirm the service account and COMPANY_AGENT_HOME.")
    return files


def _stamp(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _copy(root: Path, stage: Path, *, live: bool, include_keys: bool) -> Json:
    files = _inventory(root, live=live)
    digests: dict[str, str] = {}
    stage.mkdir(0o700)
    (stage / "workspaces").mkdir(0o700)
    with ExitStack() as locks:
        if live:
            # Lock every closed database before copying any file. Keep all descriptors open
            # until the last check, as closing a second descriptor can release SQLite locks.
            for rel in files:
                if rel.name == DATABASE:
                    uri = (root / rel).as_uri() + "?mode=rw"
                    db = locks.enter_context(closing(sqlite3.connect(uri, uri=True, timeout=0)))
                    db.execute("PRAGMA trusted_schema=OFF")
                    db.execute("BEGIN IMMEDIATE")
        for rel, info in files.items():
            dest = stage / rel
            dest.parent.mkdir(0o700, exist_ok=True)
            fd = os.open(root / rel, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            source = locks.enter_context(os.fdopen(fd, "rb"))
            if _stamp(os.fstat(fd)) != _stamp(info):
                raise Problem(CHANGED)
            if rel.name == FILENAME and not include_keys:
                digests[str(rel)] = hashlib.file_digest(source, "sha256").hexdigest()
                continue
            checksum = hashlib.sha256()
            with os.fdopen(os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as out:
                while block := source.read(1024 * 1024):
                    checksum.update(block)
                    out.write(block)
                out.flush()
                os.fsync(out.fileno())
            with dest.open("rb") as written:
                digests[str(rel)] = hashlib.file_digest(written, "sha256").hexdigest()
            if digests[str(rel)] != checksum.hexdigest():
                raise Problem("The copy failed its checksum. Check storage before trying again.")
        after = _inventory(root, live=live)
        if files.keys() != after.keys() or any(_stamp(after[f]) != _stamp(files[f]) for f in files):
            raise Problem(CHANGED)
    return {"format": 1, "files": digests}


def _local_check(stage: Path, *args: str) -> None:
    """Run only this checkout's installed launcher. Never run files from a backup."""
    result = subprocess.run(
        [HOME / "companyagents", *args],
        cwd=HOME,
        env={
            "PATH": os.defpath,
            "HOME": str(stage),
            "COMPANY_AGENT_HOME": str(stage),
            "COMPANY_AGENT_SERVICE_MODE": "1",
            "UV_OFFLINE": "1",
        },
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=120,
    )
    if result.returncode:
        raise Problem(
            "The installed software could not open or verify the isolated copy. "
            "Check the installation and database version before switching."
        )


def _columns(db: sqlite3.Connection) -> dict[str, list[tuple[str, str, int, int]]]:
    # Some inserts are positional. Column order and count both matter.
    tables: dict[str, list[tuple[str, str, int, int]]] = {}
    for table, name, kind, pk, required in db.execute(
        "SELECT t.name, c.name, c.type, c.pk, c.[notnull] "
        "FROM sqlite_schema AS t, pragma_table_info(t.name) AS c "
        "WHERE t.type='table' ORDER BY t.name, c.cid"
    ):
        tables.setdefault(table, []).append((name, kind, pk, required))
    return tables


def _check_schema(db: sqlite3.Connection, version: int) -> None:
    """Check the migrated database itself, including tables not exercised by tool examples."""
    with closing(sqlite3.connect(":memory:")) as clean:
        migrations.migrate(clean, write=True)
        clean.executescript(SCHEMA)
        required = _columns(clean)
    actual = _columns(db)
    if version != migrations.VERSION or any(actual.get(t) != shape for t, shape in required.items()):
        raise Problem("The migrated workspace has missing or incompatible columns. Keep the old copy.")
    # These tables are created only after the owner enables the corresponding feature.
    optional: dict[str, list[str]] = {}
    if actual.keys() & {"admin_owner", "admin_passkeys"}:
        optional["admin_owner"] = ["id", "handle", "email", "password_hash", "domain", "generation"]
        optional["admin_passkeys"] = ["id", "site", "credential", "label", "public_key", "counter"]
    if "model_usage" in actual:
        optional["model_usage"] = ["provider", "attempts"]
    if any([col[0] for col in actual.get(t, [])] != names for t, names in optional.items()):
        raise Problem("Check the original admin account and model usage tables. Keep the old copy.")


def _inspect(stage: Path, *, rehearse: bool) -> list[Json]:
    if rehearse:
        # The production migration path runs in a separate process pinned to the disposable copy.
        _local_check(stage, "list")
    entries: list[Json] = []
    for folder in sorted((stage / "workspaces").iterdir()):
        uri = (folder / DATABASE).as_uri() + "?mode=ro&immutable=1"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA trusted_schema=OFF")
            if db.execute("PRAGMA integrity_check(1)").fetchone()[0] != "ok":
                raise Problem("A workspace failed the database integrity check.")
            entry: Json = {
                "workspace": folder.name,
                "revision": int(db.execute("SELECT MAX(id) FROM versions").fetchone()[0]),
                "database_version": db.execute("PRAGMA user_version").fetchone()[0],
            }
            if rehearse:
                _check_schema(db, entry["database_version"])
                enabled = runtime.tools(latest(db, folder.name).config.capabilities)
                if enabled:
                    _local_check(stage, "-w", folder.name, "verify")
                entry["local_tools"] = "passed" if enabled else "none_enabled"
            entries.append(entry)
    return entries


def _read_manifest(backup: Path) -> Json:
    if {p.name for p in backup.iterdir()} != {"data", MANIFEST}:
        raise Problem("Choose a complete Company Agents backup directory.")
    path = backup / MANIFEST
    _private(path, directory=False)
    with path.open("rb") as src:
        manifest = parse(src.read(MAX_BYTES + 1))
        if type(manifest.get("format")) is not int or manifest["format"] != 1:
            raise Problem("Choose a supported backup format.")
        return manifest


def _publish(package: Path, target: Path) -> None:
    """Reserve a new name, then publish the complete package in a single rename."""
    target.mkdir(0o700)
    reserved = target.lstat()
    try:
        package.rename(target)
    except OSError:
        if os.path.samestat(target.lstat(), reserved):
            target.rmdir()
        raise


def run(operation: str, backup: Path, *, destination: Path | None = None, stopped: bool = False) -> Json:
    """Backup and recovery publish only into new directories. Checking discards its copy."""
    if operation not in {"backup", "check", "recover"} or (operation == "recover") != (
        destination is not None
    ):
        raise Problem("Use maintenance backup, check or recover with the required paths.")
    if operation != "check" and not stopped:
        raise Problem("Stop all writers and confirm with --stopped before copying business data.")
    live = operation == "backup"
    try:
        _external(backup, new=live)
        if live and (not STATE.is_absolute() or STATE != STATE.resolve()):
            raise Problem(PRIVATE)
        if destination is not None:
            _external(destination, new=True)
            if inside(destination, backup):
                raise Problem("Recover outside the backup directory.")
        expected = None if live else _read_manifest(backup)
        parent = (destination or backup).parent
        with tempfile.TemporaryDirectory(dir=parent, prefix=".company-maintenance-") as directory:
            scratch = Path(directory)
            package = scratch / "package"
            package.mkdir(0o700)
            stage = package / "data"
            manifest = _copy(
                STATE if live else backup / "data",
                stage,
                live=live,
                include_keys=operation != "check",
            )
            if expected is not None and expected != manifest:
                raise Problem("The backup contents do not match its manifest. Choose a trusted copy.")
            entries = _inspect(stage, rehearse=operation == "check")
            if live:
                data = json.dumps(manifest, sort_keys=True).encode()
                if len(data) > MAX_BYTES:
                    raise Problem("Use the host backup service for this many workspaces.")
                with (package / MANIFEST).open("xb") as file:
                    os.fchmod(file.fileno(), 0o600)
                    file.write(data)
                    file.flush()
                    os.fsync(file.fileno())
                _publish(package, backup)
            elif destination is not None:
                _publish(stage, destination)
        return {
            "status": {"backup": "backed_up", "check": "checked", "recover": "recovered"}[operation],
            "workspaces": entries,
            "contains_key_files": any(Path(f).name == FILENAME for f in manifest["files"]),
            "encrypted_by_application": False,
            "external_access": "unverified",
            "next": {
                "backup": "Run maintenance check BACKUP from the reviewed installation.",
                "check": "Review the results and agree on a switch and recovery plan with the owner.",
                "recover": "Review the recovered copy and reconcile later activity before switching.",
            }[operation],
        }
    except BlockingIOError:
        raise Problem(BUSY) from None
    except sqlite3.OperationalError as error:
        if getattr(error, "sqlite_errorcode", 0) in (sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_BUSY):
            raise Problem(BUSY) from None
        raise Problem("Check database compatibility, permissions and available space.") from None
    except (OSError, sqlite3.Error, ValidationError, subprocess.TimeoutExpired, TypeError):
        raise Problem("Check the private paths, database integrity and backup permissions.") from None
