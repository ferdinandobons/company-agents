"""Read a deliberately small export of public answers. Never run imported code or SQL."""

from __future__ import annotations

import csv
import hashlib
import io
import os
import sqlite3
import stat
import sys
import time
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .models import MAX_BYTES, FeedData, Problem, parse


@dataclass(frozen=True)
class Export:
    """Keep the operator's path out of workspace data and customer-facing responses."""

    identity: str
    modified_ns: int

    def valid_until(self, minutes: int) -> str:
        if not 1 <= minutes <= 10080:
            raise Problem("Choose the maximum age in minutes, from 1 to 10080 (seven days).")
        modified = self.modified_ns / 1e9
        deadline = modified + minutes * 60
        now = time.time()
        if modified > now + 5 or deadline <= now:
            raise Problem(
                "The export is old or dated in the future. Check the producer and server clock."
            )
        return utc(deadline)


def utc(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, UTC).isoformat(timespec="seconds")


def read_export(path: Path, feed: str, kind: str | None, name: str | None) -> tuple[FeedData, Export]:
    """Only an operator can supply the approved path. An export must be replaced atomically."""
    if str(path) == "-" or path.absolute() != path.resolve():
        raise Problem("Use a stable file path without symbolic links for repeat updates.")
    try:
        before = path.stat()
        parent = path.parent.stat()
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or before.st_uid != os.getuid()
            or parent.st_uid != os.getuid()
            or (before.st_mode | parent.st_mode) & 0o022
        ):
            raise Problem(
                "Use a dedicated local export and folder owned by this account. Only the owner may write to them."
            )
        data = load(path, feed, kind, name)
        after = path.stat()
        if (before.st_dev, before.st_ino, before.st_mtime_ns, before.st_ctime_ns) != (
            after.st_dev,
            after.st_ino,
            after.st_mtime_ns,
            after.st_ctime_ns,
        ):
            raise Problem("The export changed while reading it. Retry after the export finishes.", 409)
    except OSError:
        raise Problem("Check the approved export file and the service account's read access.") from None
    identity = hashlib.sha256(
        os.fsencode(path.resolve()) + b"\0" + (kind or "auto").encode()
    ).hexdigest()
    return data, Export(identity, after.st_mtime_ns)


def local_file(path: Path) -> None:
    if path.is_symlink() or not path.is_file():
        raise Problem("Choose a regular local export without symbolic links.")


def records(path: Path) -> list[dict[str, str]]:
    """Read an offline SQLite snapshot. The table and columns cannot come from an agent message."""
    local_file(path)
    if path.stat().st_size > 64 * 1024 * 1024 or any(
        Path(str(path) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")
    ):
        raise Problem("Provide a closed, standalone SQLite export smaller than 64 MB.")
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA temp_store=MEMORY")
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_BYTES)
            tables = db.execute("PRAGMA main.table_list").fetchall()
            if not any(r[1:4] == ("company_agent_public", "table", 2) for r in tables):
                raise Problem("Include a company_agent_public table with only key and value columns.")
            rows = []
            total = 0
            for key, answer in db.execute(
                "SELECT key,value FROM main.company_agent_public ORDER BY key LIMIT 1001"
            ):
                if not isinstance(key, str) or not isinstance(answer, str):
                    raise Problem("Use text for both key and value.")
                total += len(key.encode()) + len(answer.encode())
                if total > MAX_BYTES:
                    raise Problem("Use a smaller public list.")
                rows.append({"key": key, "value": answer})
            return rows
    except sqlite3.Error:
        raise Problem("Check the SQLite export and its company_agent_public table.") from None


def load(path: Path, feed: str, kind: str | None = None, name: str | None = None) -> FeedData:
    kind = kind or {".csv": "csv", ".sqlite": "sqlite", ".sqlite3": "sqlite", ".db": "sqlite"}.get(
        path.suffix.lower(), "json"
    )
    if kind == "sqlite":
        return FeedData.model_validate({"name": name or feed, "records": records(path)})
    if str(path) == "-":
        data = sys.stdin.buffer.read(MAX_BYTES + 1)
    else:
        local_file(path)
        with path.open("rb") as stream:
            data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise Problem("Provide a public export under 2 MB.")
    if kind == "json":
        source = parse(data)
        if name:
            source["name"] = name
        return FeedData.model_validate(source)
    try:
        reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        if next(reader, None) != ["key", "value"]:
            raise Problem("Use a CSV file with exactly the header key,value.")
        items = []
        for number, line in enumerate(reader, 2):
            if len(line) != 2:
                raise Problem(f"CSV record {number} needs exactly two fields.")
            if number > 1001:
                raise Problem("Use up to 1,000 public records.")
            items.append({"key": line[0], "value": line[1]})
        return FeedData.model_validate({"name": name or feed, "records": items})
    except (csv.Error, UnicodeError):
        raise Problem("Choose a UTF-8 CSV export with key and value columns.") from None
