"""Upgrade private workspaces under one transaction, including fresh installations."""

import sqlite3

from .models import Problem

VERSION = 8
EXTENSIONS = """
CREATE TABLE IF NOT EXISTS feeds (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, updated TEXT NOT NULL,
    version INTEGER NOT NULL, example_key TEXT NOT NULL, size INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS record (
    feed TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY (feed,key)
);
CREATE TABLE IF NOT EXISTS briefs (
    id TEXT PRIMARY KEY, text TEXT NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL,
    status TEXT NOT NULL, feedback TEXT, proposal TEXT, version INTEGER NOT NULL,
    applied_revision INTEGER
);
CREATE TABLE IF NOT EXISTS retired (
    fingerprint TEXT PRIMARY KEY, until INTEGER NOT NULL
);
"""


def migrate(db: sqlite3.Connection, *, write: bool) -> None:
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version > VERSION:
        raise Problem("Use a compatible newer console to open this workspace.")
    db.execute("BEGIN IMMEDIATE" if write or version < VERSION else "BEGIN")
    # Another process may have upgraded the database before we obtained the write lock.
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version > VERSION:
        raise Problem("Use a compatible newer console to open this workspace.")
    if version < 2:
        for command in EXTENSIONS.split(";"):
            if command.strip():
                db.execute(command)
        db.execute("PRAGMA user_version=2")
    if version < 3:
        db.execute("ALTER TABLE briefs ADD COLUMN origin TEXT NOT NULL DEFAULT 'operator'")
        db.execute("ALTER TABLE briefs ADD COLUMN dialogue TEXT NOT NULL DEFAULT '[]'")
        db.execute("PRAGMA user_version=3")
    if version < 4:
        if version == 0:
            pass  # The base tables are created by _initialize below.
        else:
            db.execute("ALTER TABLE requests ADD COLUMN channel TEXT NOT NULL DEFAULT 'Local'")
        db.execute(
            "CREATE TABLE exchanges (id TEXT PRIMARY KEY, actor TEXT NOT NULL, expires INTEGER NOT NULL, body TEXT NOT NULL)"
        )
        db.execute(
            "CREATE TABLE turns (id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, context TEXT NOT NULL, expires INTEGER NOT NULL, response TEXT NOT NULL)"
        )
        db.execute(
            "CREATE TABLE sessions (id TEXT PRIMARY KEY, actor TEXT NOT NULL, expires INTEGER NOT NULL)"
        )
        db.execute("PRAGMA user_version=4")
    if version < 5:
        db.execute(
            "CREATE TABLE refresh_rules (feed TEXT PRIMARY KEY, identity TEXT NOT NULL, "
            "max_age INTEGER NOT NULL, modified_ns INTEGER NOT NULL, valid_until TEXT NOT NULL)"
        )
        db.execute("PRAGMA user_version=5")
    if version < 6:
        db.execute(
            "CREATE TABLE operations (reference TEXT PRIMARY KEY, operation_id TEXT UNIQUE NOT NULL, "
            "tool TEXT NOT NULL, connector TEXT NOT NULL, build TEXT NOT NULL, "
            "offer TEXT NOT NULL, terms TEXT NOT NULL, created INTEGER NOT NULL, outcome TEXT)"
        )
        db.execute("PRAGMA user_version=6")
    if version < 7:
        db.execute("ALTER TABLE operations ADD COLUMN customer TEXT")
        db.execute(
            "CREATE TABLE saved_requests (id TEXT PRIMARY KEY, actor TEXT NOT NULL, "
            "revision INTEGER NOT NULL, tool TEXT NOT NULL, fields TEXT NOT NULL, expires INTEGER NOT NULL)"
        )
        db.execute(
            "CREATE TABLE preferences (customer TEXT NOT NULL, tool TEXT NOT NULL, "
            "revision INTEGER NOT NULL, fields TEXT NOT NULL, expires INTEGER NOT NULL, PRIMARY KEY(customer, tool))"
        )
        db.execute("PRAGMA user_version=7")
    if version < 8:
        # A v7 conversation was bound to its exact settings ID. Keep that ID
        # on upgrade. New databases create the base tables after migrate().
        if version:
            db.execute("ALTER TABLE versions ADD COLUMN service_revision INTEGER NOT NULL DEFAULT 1")
            db.execute("UPDATE versions SET service_revision=id")
        db.execute("ALTER TABLE operations ADD COLUMN resolved_at INTEGER")
        db.execute("ALTER TABLE operations ADD COLUMN last_check INTEGER")
        # Older records have no resolution timestamp. Keep their original expiry.
        db.execute("UPDATE operations SET resolved_at=created WHERE outcome IS NOT NULL")
        db.execute(
            "CREATE TABLE release_checks (id INTEGER PRIMARY KEY CHECK(id=1), "
            "enabled INTEGER NOT NULL DEFAULT 0, latest TEXT, checked_at INTEGER, "
            "attempted_at INTEGER, state TEXT NOT NULL DEFAULT 'unchecked', serial INTEGER NOT NULL DEFAULT 0)"
        )
        db.execute("INSERT INTO release_checks(id) VALUES(1)")
        db.execute("PRAGMA user_version=8")
