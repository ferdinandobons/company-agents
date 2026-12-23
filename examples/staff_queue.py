"""Example one-way adapter. Feed only pending leave_message records on stdin."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import stat
import sys
from contextlib import closing
from pathlib import Path


def select(items: object) -> list[tuple[str, str]]:
    if not isinstance(items, list) or len(items) > 1000:
        raise ValueError
    jobs = []
    for row in items:
        if (
            not isinstance(row, dict)
            or row.get("status") != "pending"
            or row.get("tool") != "leave_message"
        ):
            raise ValueError
        reference, fields = row.get("reference"), row.get("inputs")
        if not isinstance(reference, str) or not re.fullmatch(r"req_[0-9a-f]{40}", reference):
            raise ValueError
        if not isinstance(fields, dict) or set(fields) != {"message"}:
            raise ValueError
        message = fields["message"]
        if not isinstance(message, str) or not 1 <= len(message) <= 240:
            raise ValueError
        # Staff only need the message and a stable ID for retries. Receipt holders can read replies.
        jobs.append((hashlib.sha256(reference.encode()).hexdigest(), message))
    return jobs


def deliver(folder: Path, jobs: list[tuple[str, str]]) -> int:
    path = folder / "staff-inbox.sqlite"
    info = folder.stat()
    if folder.absolute() != folder.resolve() or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError
    try:
        info = path.lstat()
        if (
            info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or info.st_nlink != 1
            or not stat.S_ISREG(info.st_mode)
        ):
            raise ValueError
    except FileNotFoundError:
        pass
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA trusted_schema = OFF")
        db.execute("CREATE TABLE IF NOT EXISTS staff (id TEXT PRIMARY KEY, message TEXT NOT NULL)")
        db.executemany("INSERT INTO staff VALUES (?,?) ON CONFLICT(id) DO NOTHING", jobs)
        return db.total_changes


def main() -> int:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--save", type=Path, help="Save to staff-inbox.sqlite in this dedicated private directory"
    )
    args = parser.parse_args()
    try:
        jobs = select(json.loads(sys.stdin.buffer.read(8 * 1024 * 1024 + 1)))
        saved = deliver(args.save, jobs) if args.save and jobs else 0
    except (ValueError, sqlite3.Error, OSError, RecursionError):
        print(
            "Check the private directory and pipe only pending single-field messages.", file=sys.stderr
        )
        return 2
    print(json.dumps({"preview": args.save is None, "pending": len(jobs), "new_staff_items": saved}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
