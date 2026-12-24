"""Opt-in notices for stable releases. This module never downloads or executes software."""

from __future__ import annotations

import http.client
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from .models import Json, Model, Problem, parse

if TYPE_CHECKING:
    from .store import Store

VERSION = Path(__file__).with_name("version.txt").read_text(encoding="ascii").strip()
REPOSITORY = "ferdinandobons/company-agents"
RELEASES = f"https://github.com/{REPOSITORY}/releases"
NUMBER = r"(?:0|[1-9][0-9]{0,8})"
STABLE = re.compile(rf"v({NUMBER})\.({NUMBER})\.({NUMBER})")
MAX_RESPONSE = 128 * 1024
DAY = 86400
RETRY = 60
Action = Literal["enable", "disable", "check", "due", "status"]


class Request(Model):
    action: Action


def _latest() -> str:
    """One bounded public GET, with no redirects, authorization or workspace information."""
    connection = http.client.HTTPSConnection("api.github.com", timeout=4)
    try:
        connection.request(
            "GET",
            f"/repos/{REPOSITORY}/releases/latest",
            headers={"Accept": "application/vnd.github+json", "User-Agent": "Company-Agents"},
        )
        with connection.getresponse() as response:
            if response.status != 200:
                raise ValueError("No verified release")
            data = response.read(MAX_RESPONSE + 1)
    finally:
        connection.close()
    if len(data) > MAX_RESPONSE:
        raise ValueError("Invalid response size")
    result = parse(data)
    tag = result.get("tag_name")
    if (
        result.get("draft") is not False
        or result.get("prerelease") is not False
        or not isinstance(tag, str)
        or not STABLE.fullmatch(tag)
    ):
        raise ValueError("Expected a stable release")
    return tag


def _state(db: sqlite3.Connection) -> sqlite3.Row:
    row = db.execute("SELECT * FROM release_checks WHERE id=1").fetchone()
    if not row:
        raise Problem("Check the installed workspace version.", 500)
    return row


def _describe(row: sqlite3.Row, now: int) -> Json:
    latest = row["latest"]
    if not isinstance(latest, str) or not STABLE.fullmatch(latest):
        latest = None
    status = row["state"]
    elapsed = now - row["attempted_at"] if row["attempted_at"] is not None else DAY
    if status == "checking" and not 0 <= elapsed < RETRY:
        status = "unavailable"
    current = tuple(map(int, VERSION.split(".")))
    offline = os.environ.get("COMPANY_AGENT_OFFLINE") == "1"
    available = False
    if latest:
        remote = tuple(map(int, latest[1:].split(".")))
        available = remote > current
        if status == "checked":
            status = "available" if available else "current" if remote == current else "ahead"
    return {
        "installed": VERSION,
        "enabled": bool(row["enabled"]),
        "offline": offline,
        "due": bool(row["enabled"]) and not offline and (elapsed < 0 or elapsed >= DAY),
        "status": status,
        "latest": latest,
        "checked_at": row["checked_at"],
        "available": available,
        "releases": f"{RELEASES}/tag/{latest}" if latest else RELEASES,
        **(
            {"next": "Review the release and follow docs/maintenance.md with the owner's approval."}
            if available
            else {}
        ),
    }


def cached(db: sqlite3.Connection) -> Json:
    """Safe for local reports, offline checks and authenticated dashboard reads."""
    return _describe(_state(db), int(time.time()))


def run(store: Store, action: Action = "status", *, prior: Json | None = None) -> Json:
    if action in ("status", "due"):
        if prior is None:
            with store.connect() as db:
                prior = cached(db)
        if action == "status" or not prior["due"]:
            return prior
    if action != "disable" and os.environ.get("COMPANY_AGENT_OFFLINE") == "1":
        raise Problem("Release checks are disabled on this server.", 409)
    if action != "due":
        return _change(store, action)
    # Optional notices yield to business activity, even if a writer arrived during the GET.
    assert prior is not None
    try:
        return _change(store, action)
    except sqlite3.OperationalError as error:
        if getattr(error, "sqlite_errorcode", None) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            return prior
        raise


def _change(store: Store, action: Action) -> Json:
    timeout = 0 if action == "due" else 4
    with store.connect(write=True, timeout=timeout) as db:
        if action == "disable":
            # Discard late replies from checks started before opt-out.
            db.execute(
                "UPDATE release_checks SET enabled=0, latest=NULL, checked_at=NULL, attempted_at=NULL, "
                "state='unchecked', serial=serial+1 WHERE id=1"
            )
            return cached(db)
        if action == "enable":
            db.execute("UPDATE release_checks SET enabled=1 WHERE id=1")
        now = int(time.time())
        row = _state(db)
        current = _describe(row, now)
        if action in ("due", "enable") and not current["due"]:
            return current
        if row["attempted_at"] is not None and 0 <= now - row["attempted_at"] < RETRY:
            return current
        serial = row["serial"] + 1
        db.execute(
            "UPDATE release_checks SET attempted_at=?, state='checking', serial=? WHERE id=1",
            (now, serial),
        )

    # The customer gateway never runs this function. Do not hold a database lock during I/O.
    try:
        tag = _latest()
    except (OSError, http.client.HTTPException, ValueError, RecursionError):
        tag = None
    with store.connect(write=True, timeout=timeout) as db:
        if tag is not None:
            db.execute(
                "UPDATE release_checks SET latest=?, checked_at=?, state='checked' WHERE id=1 AND serial=?",
                (tag, int(time.time()), serial),
            )
        else:
            db.execute(
                "UPDATE release_checks SET state='unavailable' WHERE id=1 AND serial=?", (serial,)
            )
        return cached(db)
