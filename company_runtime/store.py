"""Versioned configuration and a small operator inbox, one private file per workspace."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import stat
import tempfile
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import TypeAdapter

from . import runtime, updates
from .migrations import migrate
from .models import (
    Answer,
    Capability,
    Config,
    Connected,
    Decision,
    Feed,
    FeedData,
    Handle,
    Intake,
    Json,
    Lookup,
    MemoryPolicy,
    Problem,
    Slug,
    Snapshot,
    TestRequest,
)
from .sources import Export, utc
from .storage import STATE, private_dir

ROOT = STATE / "workspaces"
SCHEMA = """
CREATE TABLE versions (
    id INTEGER PRIMARY KEY, created TEXT NOT NULL, summary TEXT NOT NULL,
    channel TEXT NOT NULL, config TEXT NOT NULL, service_revision INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE passed (fingerprint TEXT PRIMARY KEY, tested INTEGER NOT NULL);
CREATE TABLE requests (
    reference TEXT PRIMARY KEY, request_id TEXT UNIQUE NOT NULL, created TEXT NOT NULL,
    tool TEXT NOT NULL, name TEXT NOT NULL, inputs TEXT NOT NULL, labels TEXT NOT NULL,
    status TEXT NOT NULL, reply TEXT, answered TEXT, channel TEXT NOT NULL
);
"""
Channel = Literal["Dashboard", "CLI", "Setup", "Restore", "Approved proposal"]


def domain_lock(db: sqlite3.Connection) -> Literal["admin", "exports"] | None:
    if db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name='admin_owner'").fetchone():
        return "admin"
    if db.execute("SELECT 1 FROM refresh_rules LIMIT 1").fetchone():
        return "exports"
    return None


def timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def fingerprint(db: sqlite3.Connection, cap: Capability) -> str:
    skip = {"enabled", "paused"}
    # A default v7 policy has the same behavior and review as the v6 manifest.
    if isinstance(cap, Connected):
        if cap.access == "guest":
            skip.add("access")
        if cap.memory == MemoryPolicy():
            skip.add("memory")
    raw = cap.model_dump_json(exclude=skip).encode()
    if isinstance(cap, Feed):
        row = db.execute("SELECT version FROM feeds WHERE id=?", (cap.feed,)).fetchone()
        raw += b"\0" + str(row[0] if row else None).encode()
    return hashlib.sha256(raw).hexdigest()


def summary(before: Config, after: Config) -> str:
    changes = []
    if before.business != after.business:
        changes.append("Updated business details")
    if before.local_model != after.local_model:
        changes.append("Changed the preferred local model")
    if before.sources != after.sources:
        changes.append("Updated source inventory")
    old = {c.id: c for c in before.capabilities}
    for cap in after.capabilities:
        previous = old.pop(cap.id, None)
        if previous is None:
            changes.append(f"Added {cap.name}")
        elif previous.enabled != cap.enabled:
            changes.append(("Enabled " if cap.enabled else "Disabled ") + cap.name)
        elif previous != cap:
            changes.append(f"Edited {cap.name}")
    changes.extend(f"Removed {c.name}" for c in old.values())
    if not changes:
        return "Reordered capabilities"
    return changes[0] if len(changes) == 1 else f"{changes[0]} and {len(changes) - 1} other changes"


def _contract(cap: Capability) -> Json:
    """Keep every field by default, including permissions, pause state and the adapter build."""
    data = cap.model_dump()
    if isinstance(cap, Answer):
        del data["answer"]
    if isinstance(cap, Lookup):
        data["records"] = sorted(row.key for row in cap.records)
    return data


def check_connector_builds(before: Config, after: Config) -> None:
    """One running adapter serves one build. Never activate extra tools to match it."""
    previous = {c.id: c for c in before.capabilities if c.enabled and isinstance(c, Connected)}
    active = [c for c in after.capabilities if c.enabled and isinstance(c, Connected)]
    for changed in active:
        if previous.get(changed.id) == changed:
            continue  # Keep older workspaces readable and allow individual revocations.
        conflicts = [
            other.id
            for other in active
            if other.connector == changed.connector and other.build != changed.build
        ]
        if conflicts:
            raise Problem(
                f"All active tools on {changed.connector} must use one build. "
                f"Also review {', '.join(conflicts)}. Check pending actions before switching. "
                "Propose the affected tools together or get approval to disable them first.",
                409,
            )


def service_effect(before: Config, after: Config) -> Literal["private", "live", "restart"]:
    """Only verified answer content can change live. All changes still need owner approval."""
    if before.business != after.business:
        return "restart"
    old = {cap.id: cap for cap in before.capabilities if cap.enabled}
    new = {cap.id: cap for cap in after.capabilities if cap.enabled}
    # Tool order can change which matching name is selected first.
    if list(old) != list(new):
        return "restart"
    if old == new:
        return "private"
    if any(_contract(old[k]) != _contract(new[k]) for k in old):
        return "restart"
    return "live"


def latest(
    db: sqlite3.Connection, key: str, expected: int | None = None, *, service_revision: int | None = None
) -> Snapshot:
    row = db.execute(
        "SELECT id,config,service_revision FROM versions ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if not row:
        raise Problem("The workspace has no settings. Check the local database.", 500)
    if expected is not None and row["id"] != expected:
        raise Problem("Another edit was saved. Reload the workspace before making changes.", 409)
    if not 1 <= row["service_revision"] <= row["id"]:
        raise Problem("Invalid service revision. Check the workspace backup.", 500)
    if service_revision is not None and row["service_revision"] != service_revision:
        raise Problem("Business settings changed. Restart the customer service after review.", 409)
    config = Config.model_validate_json(row["config"])
    snapshot = Snapshot(workspace=key, revision=row["id"], config=config)
    snapshot._service_revision = row["service_revision"]
    return snapshot


def private_path(root: Path, key: str) -> Path:
    private_dir(STATE)
    private_dir(root)
    return root / Slug.validate_python(key, strict=True)


def check_storage(folder: Path) -> None:
    if folder.is_symlink() or not folder.is_dir():
        raise Problem("Choose an existing workspace.", 404)
    private_dir(folder)
    for name in ("data.sqlite", "data.sqlite-journal", "data.sqlite-shm", "data.sqlite-wal"):
        path = folder / name
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_mode & 0o077:
            raise Problem("Keep the workspace database and its journals private and free of links.", 403)


def feeds(db: sqlite3.Connection) -> list[Json]:
    rows = db.execute(
        "SELECT feeds.*, r.max_age, r.valid_until FROM feeds "
        "LEFT JOIN refresh_rules AS r ON feeds.id=r.feed ORDER BY name,id"
    )
    now = timestamp()
    return [
        {**dict(row), "expired": bool(row["valid_until"] and row["valid_until"] <= now)} for row in rows
    ]


def mark(db: sqlite3.Connection, capability: Capability) -> None:
    db.execute(
        "INSERT OR REPLACE INTO passed VALUES (?,?)", (fingerprint(db, capability), int(time.time()))
    )
    db.execute(
        "DELETE FROM passed WHERE rowid IN (SELECT rowid FROM passed ORDER BY rowid DESC LIMIT -1 OFFSET 500)"
    )


def checked(db: sqlite3.Connection) -> set[str]:
    return {r[0] for r in db.execute("SELECT fingerprint FROM passed")}


def unresolved(db: sqlite3.Connection, *, connector: str | None = None) -> int:
    return int(
        db.execute(
            "SELECT COUNT(*) FROM operations WHERE outcome IS NULL AND (? IS NULL OR connector=?)",
            (connector, connector),
        ).fetchone()[0]
    )


class Store:
    def __init__(self, key: str, root: Path = ROOT):
        self.key = key
        self.folder = private_path(root, key)
        self.file = self.folder / "data.sqlite"

    @contextmanager
    def connect(self, *, write: bool = False, timeout: float = 4) -> Iterator[sqlite3.Connection]:
        check_storage(self.folder)
        if not self.file.is_file():
            raise Problem("The local workspace is incomplete.", 404)
        with closing(sqlite3.connect(self.file.as_uri() + "?mode=rw", uri=True, timeout=timeout)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA trusted_schema = OFF")
            db.execute("PRAGMA secure_delete = ON")
            db.execute("PRAGMA temp_store = MEMORY")
            with db:
                migrate(db, write=write)
                yield db

    def create(self, config: Config) -> Snapshot:
        if any(cap.enabled for cap in config.capabilities):
            raise Problem("Start with disabled capabilities and test them first.")
        if self.folder.exists() or self.folder.is_symlink():
            raise Problem("That workspace already exists. Choose another identifier.", 409)
        with tempfile.TemporaryDirectory(dir=self.folder.parent, prefix=".setup-") as directory:
            staged = Store(self.key, Path(directory))
            result = staged._initialize(config)
            try:
                staged.folder.rename(self.folder)
            except OSError:
                if self.folder.exists() or self.folder.is_symlink():
                    raise Problem(
                        "This workspace was just created. Read context before retrying.", 409
                    ) from None
                raise
            return result

    def _initialize(self, config: Config) -> Snapshot:
        self.folder.mkdir(mode=0o700)
        os.close(os.open(self.file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        with self.connect(write=True) as db:
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    db.execute(statement)
            db.execute(
                "INSERT INTO versions(id,created,summary,channel,config) VALUES (1,?,?,?,?)",
                (timestamp(), "Created workspace", "Setup", config.model_dump_json()),
            )
            return latest(db, self.key)

    def read(self, *, service_revision: int | None = None) -> Snapshot:
        with self.connect() as db:
            return latest(db, self.key, service_revision=service_revision)

    def status(self) -> Json:
        with self.connect() as db:
            row = db.execute(
                "SELECT MAX(id), (SELECT COUNT(*) FROM requests WHERE status='pending') FROM versions"
            ).fetchone()
            return {
                "revision": row[0],
                "domain_lock": domain_lock(db),
                "expired_feeds": [
                    record[0]
                    for record in db.execute(
                        "SELECT feed FROM refresh_rules WHERE valid_until <= ? ORDER BY feed",
                        (timestamp(),),
                    )
                ],
                "source_version": source_version(db),
                "pending": row[1],
                "updates": updates.cached(db),
                "unresolved_actions": unresolved(db),
                "review": db.execute(
                    "SELECT COUNT(*) FROM briefs WHERE status IN ('review','question')"
                ).fetchone()[0],
            }

    def details(self) -> Json:
        with self.connect() as db:
            snapshot = latest(db, self.key)
            config = snapshot.config
            verified = checked(db)
            history = [
                dict(row)
                for row in db.execute(
                    "SELECT id,created,summary,channel FROM versions ORDER BY id DESC LIMIT 50"
                )
            ]
            pending = db.execute("SELECT COUNT(*) FROM requests WHERE status='pending'").fetchone()[0]
            return {
                **snapshot.model_dump(),
                "updates": updates.cached(db),
                "service_revision": snapshot.service_revision,
                "unresolved_actions": unresolved(db),
                "source_version": source_version(db),
                "history": history,
                "pending": pending,
                "review": db.execute(
                    "SELECT COUNT(*) FROM briefs WHERE status IN ('review','question')"
                ).fetchone()[0],
                "feeds": feeds(db),
                "tested": [c.id for c in config.capabilities if fingerprint(db, c) in verified],
                "tools": runtime.tools(config.capabilities),
                "domain_lock": domain_lock(db),
            }

    def save(self, snapshot: Snapshot, channel: Channel = "CLI", *, dry_run: bool = False) -> Json:
        if snapshot.workspace != self.key:
            raise Problem("This file belongs to another workspace.")
        with self.connect(write=True) as db:
            return self.write_version(db, snapshot, channel, dry_run=dry_run)

    def write_version(
        self, db: sqlite3.Connection, snapshot: Snapshot, channel: Channel, *, dry_run: bool = False
    ) -> Json:
        data = snapshot.config
        current = latest(db, self.key, snapshot.revision)
        changed_domain = data.business.domain != current.config.business.domain
        lock = domain_lock(db)
        if changed_domain and lock == "exports":
            raise Problem("Use a new workspace for a different business with recurring exports.", 409)
        if lock == "admin" and (
            changed_domain or data.business.runtime_host == "admin." + data.business.domain
        ):
            raise Problem(
                "This admin account belongs to the current domain. Use a new workspace for a different domain and keep the admin host separate.",
                409,
            )
        if data == current.config:
            return {"changed": False, "revision": current.revision, "summary": "No changes"}
        check_connector_builds(current.config, data)
        if channel != "Approved proposal":
            # Proposals already bind the exact set of affected receipts to their
            # approval. Recheck direct changes inside this same write transaction.
            from .operations import check_replacement

            check_replacement(db, current.config, data, restore=channel == "Restore")
        verified = checked(db)
        existing = {c.id: c for c in current.config.capabilities}
        for cap in data.capabilities:
            if (
                isinstance(cap, Feed)
                and not db.execute("SELECT 1 FROM feeds WHERE id=?", (cap.feed,)).fetchone()
            ):
                raise Problem("Connect the named data source before saving this lookup.")
            if cap.id in existing and cap.kind != existing[cap.id].kind:
                raise Problem("Use a new identifier when changing the type of a capability.")
            if cap.enabled and cap != existing.get(cap.id) and fingerprint(db, cap) not in verified:
                raise Problem(f"Test {cap.name} before enabling this version.", 409)
        message = summary(current.config, data)
        effect = service_effect(current.config, data)
        # Advance on every incompatible edit, even a restore to identical settings.
        # Holding just the current generation survives rotation of the last 50 edits.
        generation = current.revision + 1 if effect == "restart" else current.service_revision
        if not dry_run:
            db.execute(
                "INSERT INTO versions(created,summary,channel,config,service_revision) VALUES (?,?,?,?,?)",
                (timestamp(), message, channel, data.model_dump_json(), generation),
            )
            db.execute("DELETE FROM versions WHERE id <= ?", (current.revision - 49,))
        return {
            "changed": True,
            "summary": message,
            "service_effect": effect,
            "revision": current.revision + (0 if dry_run else 1),
        }

    def restore(self, revision: int, target: int, *, preview: bool = False) -> Json:
        with self.connect(write=not preview) as db:
            latest(db, self.key, revision)
            row = db.execute("SELECT config FROM versions WHERE id=?", (target,)).fetchone()
            if not row:
                raise Problem("This version is no longer available.", 404)
            config = Config.model_validate_json(row[0])
            snapshot = Snapshot(workspace=self.key, revision=revision, config=config)
            result = self.write_version(db, snapshot, "Restore", dry_run=preview)
            return {**result, "preview": preview, "unresolved_actions": unresolved(db)}

    def test(self, request: TestRequest) -> Json:
        cap = request.capability
        fields = runtime.normalized(cap, request.inputs)
        with self.connect(write=True) as db:
            latest(db, self.key, request.revision)
            result = runtime.answer(cap, fields, db)
            ok = result["status"] in {"answered", "preview"}
            if ok:
                mark(db, cap)
            return {**result, "passed": ok}

    def invoke(
        self,
        tool: str,
        inputs: Json,
        *,
        revision: int | None = None,
        service_revision: int | None = None,
        channel: str = "MCP",
    ) -> Json:
        """Check the current allowlist and insert a request in one transaction."""
        with self.connect(write=True) as db:
            config = latest(db, self.key, revision, service_revision=service_revision).config
            return self.invoke_in(db, config, tool, inputs, channel=channel)

    @staticmethod
    def invoke_in(
        db: sqlite3.Connection,
        config: Config,
        tool: str,
        inputs: Json,
        *,
        channel: str,
        allowed: frozenset[str] | None = None,
    ) -> Json:
        if tool == "request_status":
            reference = runtime.read_reference(inputs)
            row = db.execute("SELECT * FROM requests WHERE reference=?", (reference,)).fetchone()
            if (
                not row
                or (allowed is not None and row["tool"] not in allowed)
                or not isinstance(config.find(row["tool"], enabled=True), Intake)
            ):
                raise Problem("This request is unavailable.", 404)
            return runtime.booking_result(row)
        if allowed is not None and tool not in allowed:
            raise Problem("Choose a published tool.", 404)
        cap = config.find(tool, enabled=True)
        data = runtime.normalized(cap, inputs, sending=True)
        if not isinstance(cap, Intake):
            return runtime.answer(cap, data, db)
        identity = data.pop("request_id")
        db.execute("DELETE FROM retired WHERE until<=?", (int(time.time()),))
        if db.execute(
            "SELECT 1 FROM retired WHERE fingerprint=?",
            (hashlib.sha256(identity.encode()).hexdigest(),),
        ).fetchone():
            raise Problem("That request was removed. Use a new ID only for a new request.", 409)
        previous = db.execute("SELECT * FROM requests WHERE request_id=?", (identity,)).fetchone()
        if previous:
            if previous["tool"] != cap.id or json.loads(previous["inputs"]) != data:
                raise Problem("That request ID was already used with different details.", 409)
            return runtime.booking_result(previous)
        if cap.paused:
            raise Problem("New requests are paused. You can still check an existing receipt.", 409)
        if db.execute("SELECT COUNT(*) FROM requests").fetchone()[0] >= 1000:
            raise Problem("The local inbox is full. Ask the operator to clear completed requests.", 409)
        reference = "req_" + secrets.token_hex(20)
        labels = {q.key: q.label for q in cap.fields}
        db.execute(
            "INSERT INTO requests VALUES (?,?,?,?,?,?,?,'pending',NULL,NULL,?)",
            (
                reference,
                identity,
                timestamp(),
                cap.id,
                cap.name,
                json.dumps(data),
                json.dumps(labels),
                channel,
            ),
        )
        return runtime.booking_result({"reference": reference, "status": "pending", "reply": None})

    def inbox(self, *, tool: str | None = None, pending: bool = False) -> list[Json]:
        if tool is not None:
            TypeAdapter(Handle).validate_python(tool, strict=True)
        with self.connect() as db:
            rows = db.execute(
                "SELECT reference,tool,name,created,inputs,labels,status,reply,answered,channel "
                "FROM requests WHERE (? IS NULL OR tool=?) AND (?=0 OR status='pending') "
                "ORDER BY (status='pending') DESC, rowid DESC",
                (tool, tool, pending),
            )
            return [
                {**dict(row), "inputs": json.loads(row["inputs"]), "labels": json.loads(row["labels"])}
                for row in rows
            ]

    def decide(self, reference: str, decision: Decision) -> Json:
        with self.connect(write=True) as db:
            row = db.execute("SELECT tool FROM requests WHERE reference=?", (reference,)).fetchone()
            if row and not any(
                isinstance(c, Intake) and c.enabled and c.id == row["tool"]
                for c in latest(db, self.key).config.capabilities
            ):
                raise Problem(
                    "Restore receipt access before replying. Pause new requests to keep old receipts available.",
                    409,
                )
            changed = db.execute(
                "UPDATE requests SET status=?,reply=?,answered=? WHERE reference=? AND status='pending'",
                (decision.outcome, decision.reply, timestamp(), reference),
            )
            if changed.rowcount != 1:
                raise Problem("This request is no longer waiting for a reply. Refresh the inbox.", 409)
            return {"status": decision.outcome, "text": decision.reply, "reference": reference}

    def erase(self, reference: str) -> None:
        with self.connect(write=True) as db:
            row = db.execute(
                "SELECT status,request_id FROM requests WHERE reference=?", (reference,)
            ).fetchone()
            if not row or row[0] == "pending":
                raise Problem("Only completed requests can be removed.", 409)
            db.execute(
                "INSERT OR REPLACE INTO retired VALUES(?,?)",
                (hashlib.sha256(row["request_id"].encode()).hexdigest(), int(time.time()) + 30 * 86400),
            )
            db.execute("DELETE FROM requests WHERE reference=?", (reference,))
            # Forget the conversation, including its confirmation and cached replies.
            db.execute(
                "DELETE FROM exchanges WHERE id IN (SELECT context FROM turns WHERE instr(response,?)>0) OR instr(body,?)>0",
                (reference, reference),
            )
            db.execute("DELETE FROM turns WHERE context NOT IN (SELECT id FROM exchanges)")

    def sync(
        self,
        feed: str,
        data: FeedData,
        *,
        approval: str | None = None,
        export: Export | None = None,
        max_age: int | None = None,
        refresh: bool = False,
    ) -> Json:
        """Show the effect of replacing an approved export without returning any row values."""
        TypeAdapter(Handle).validate_python(feed, strict=True)
        if (export is None) != (max_age is None and not refresh) or (
            refresh and (approval is not None or max_age is not None)
        ):
            raise Problem("Choose a one-time sync, a reviewed refresh policy or a refresh.")
        preview = approval is None and not refresh
        with self.connect(write=not preview) as db:
            prior = db.execute("SELECT version,name FROM feeds WHERE id=?", (feed,)).fetchone()
            rule = db.execute("SELECT * FROM refresh_rules WHERE feed=?", (feed,)).fetchone()
            version = 0 if prior is None else prior["version"]
            if prior is None and db.execute("SELECT COUNT(*) FROM feeds").fetchone()[0] >= 30:
                raise Problem("This workspace already has 30 connected snapshots.")
            snapshot = latest(db, self.key)
            affected = [
                c
                for c in snapshot.config.capabilities
                if isinstance(c, Feed) and c.feed == feed and c.enabled
            ]
            active = [c.id for c in affected]
            old = {
                item["key"]: item["value"]
                for item in db.execute("SELECT key,value FROM record WHERE feed=?", (feed,))
            }
            new = {item.key.casefold(): item.value for item in data.records}
            same_values = bool(prior and prior["name"] == data.name and old == new)
            if refresh:
                if not rule or not export or export.identity != rule["identity"]:
                    raise Problem(
                        "Use the approved file and format. Preview sync with --max-age to set up a source.",
                        409,
                    )
                if not prior or data.name != prior["name"] or old.keys() != new.keys():
                    raise Problem(
                        "The list name or keys changed. Review the new export with sync before updating.",
                        409,
                    )
                if export.modified_ns < rule["modified_ns"] or (
                    not same_values and export.modified_ns == rule["modified_ns"]
                ):
                    raise Problem(
                        "The export is older than the last update or has a conflicting timestamp.", 409
                    )
                max_age = rule["max_age"]
            deadline = export.valid_until(max_age) if export and max_age is not None else None
            same_policy = (
                bool(rule and export.identity == rule["identity"] and max_age == rule["max_age"])
                if export
                else rule is None
            )
            unchanged = same_values and same_policy
            # Bind approval to the proposed contents, business, settings and previous list version.
            digest = hashlib.sha256(
                json.dumps(
                    [
                        self.key,
                        feed,
                        snapshot.config.business.domain,
                        snapshot.revision,
                        version,
                        data.model_dump(),
                        [export.identity, max_age] if export else None,
                    ],
                    sort_keys=True,
                ).encode()
            ).hexdigest()
            if not unchanged and approval is not None and digest != approval:
                raise Problem("The list or business settings changed. Preview the export again.", 409)
            report = {
                "feed": feed,
                "records": len(new),
                "previous_version": version,
                "version": version if preview or unchanged else version + 1,
                "saved": not preview and not unchanged,
                "unchanged": unchanged,
                "review_id": digest,
                "added": len(new.keys() - old.keys()),
                "removed": len(old.keys() - new.keys()),
                "updated": sum(new[k] != old[k] for k in old.keys() & new.keys()),
                "affected_tools": active,
                "max_age_minutes": max_age,
                "valid_until": rule["valid_until"] if unchanged and rule and not refresh else deadline,
                "policy_changed": not same_policy,
                "future_updates": "Values for these keys only, from this file."
                if export
                else "Review every change.",
                "missing_examples": [c.id for c in affected if c.example_key.casefold() not in new],
                "changes_live_answers": bool(active and not unchanged),
            }
            if preview:
                return report
            if export and (refresh or not unchanged):
                db.execute(
                    "INSERT OR REPLACE INTO refresh_rules VALUES (?,?,?,?,?)",
                    (feed, export.identity, max_age, export.modified_ns, deadline),
                )
                if unchanged:
                    db.execute(
                        "UPDATE feeds SET updated=? WHERE id=?", (utc(export.modified_ns / 1e9), feed)
                    )
            elif not unchanged:
                db.execute("DELETE FROM refresh_rules WHERE feed=?", (feed,))
            if unchanged:
                return report
            if report["missing_examples"]:
                raise Problem(
                    "This list would remove a live test record. Change its example key or disable the affected tool first.",
                    409,
                )
            db.execute(
                "INSERT OR REPLACE INTO feeds VALUES (?,?,?,?,?,?)",
                (
                    feed,
                    data.name,
                    utc(export.modified_ns / 1e9) if export else timestamp(),
                    version + 1,
                    data.records[0].key,
                    len(new),
                ),
            )
            db.execute("DELETE FROM record WHERE feed=?", (feed,))
            db.executemany("INSERT INTO record VALUES (?,?,?)", [(feed, k, v) for k, v in new.items()])
            for cap in affected:
                if runtime.answer(cap, runtime.example(cap), db)["status"] != "answered":
                    raise Problem(
                        "The updated list failed a live example. The previous list is unchanged.", 409
                    )
                mark(db, cap)
            return report


def source_version(db: sqlite3.Connection) -> int:
    return int(db.execute("SELECT COALESCE(SUM(version),0) FROM feeds").fetchone()[0])


def workspaces(root: Path = ROOT) -> list[Json]:
    private_dir(STATE)
    private_dir(root)
    result = []
    for path in sorted(root.iterdir()):
        if path.name.startswith(".setup-"):
            continue
        if path.is_symlink():
            raise Problem("Use a private workspace directory without symbolic links.")
        if not path.is_dir():
            continue
        if not (path / "data.sqlite").is_file():
            raise Problem(
                "A workspace is incomplete. Check the service account, data directory and backup before setting up another business.",
                409,
            )
        snapshot = Store(path.name, root).read()
        result.append({"workspace": snapshot.workspace, **snapshot.config.business.model_dump()})
    return result
