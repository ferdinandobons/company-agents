"""Owner recovery for interrupted business actions. Never replay a customer command."""

from __future__ import annotations

import re
import sqlite3
import time

from . import actions
from .models import SLUG, Config, Connected, Json, Problem
from .store import Store, latest


def _actions(config: Config) -> dict[str, Connected]:
    return {
        cap.id: cap
        for cap in config.capabilities
        if isinstance(cap, Connected) and cap.enabled and cap.mode == "action"
    }


def _route(enabled: dict[str, Connected], row: sqlite3.Row) -> str:
    cap = enabled.get(row["tool"])
    if (
        cap is None
        or cap.connector != row["connector"]
        or cap.build != row["build"]
        or (cap.access == "guest") != bool(row["guest"])
    ):
        return "configuration_changed"
    return "guest" if row["guest"] else "customer_required"


def check_replacement(db: sqlite3.Connection, before: Config, after: Config, *, restore: bool) -> None:
    """A restore or direct replacement must not orphan a currently checkable result."""
    previous, incoming = _actions(before), _actions(after)
    if not previous or previous == incoming:
        return
    active = {cap.id for cap in after.capabilities if cap.enabled}
    for row in db.execute(
        "SELECT DISTINCT tool, connector, build, customer IS NULL AS guest "
        "FROM operations WHERE outcome IS NULL"
    ):
        tool = row["tool"]
        if _route(previous, row) == "configuration_changed":
            continue
        # Preserve the owner's ability to revoke an unsafe service directly.
        if not restore and tool not in active:
            continue
        if (
            _route(incoming, row) == "configuration_changed"
            or previous[tool].access != incoming[tool].access
        ):
            raise Problem(
                f"This change would prevent a pending status check for {tool}. "
                "Run operations and check the original system before switching. "
                "You can still disable an unsafe service directly.",
                409,
            )


def summary(db: sqlite3.Connection, config: Config, *, tool: str | None = None) -> Json:
    """Aggregate only public service identifiers, age and counts, even for private actions."""
    enabled = _actions(config)
    result: Json = {"total": 0, "guest": 0, "customer_required": 0, "configuration_changed": 0}
    groups = []
    now = int(time.time())
    for row in db.execute(
        "SELECT tool, connector, build, customer IS NULL AS guest, COUNT(*) AS n, MIN(created) AS oldest "
        "FROM operations WHERE outcome IS NULL AND (? IS NULL OR tool=?) "
        "GROUP BY tool, connector, build, guest ORDER BY oldest, tool",
        (tool, tool),
    ):
        route = _route(enabled, row)
        result["total"] += row["n"]
        result[route] += row["n"]
        groups.append(
            {
                "tool": row["tool"],
                "connector": row["connector"],
                "build": row["build"],
                "count": row["n"],
                "oldest_seconds": max(0, now - row["oldest"]),
                "check": route,
            }
        )
    return {**result, "groups": groups}


def _batch(store: Store, tool: str | None, limit: int) -> tuple[int, list[tuple[str, int | None]]]:
    # Check never-attempted receipts first. A permanent unknown must not hold up the queue.
    with store.connect() as db:
        snapshot = latest(db, store.key)
        enabled = _actions(snapshot.config)
        refs = []
        for row in db.execute(
            "SELECT reference, tool, connector, build, last_check, 1 AS guest FROM operations "
            "WHERE customer IS NULL AND outcome IS NULL AND (? IS NULL OR tool=?) "
            "ORDER BY last_check, rowid",
            (tool, tool),
        ):
            if _route(enabled, row) == "guest":
                refs.append((row["reference"], row["last_check"]))
                if len(refs) == limit:
                    break
        return snapshot.service_revision, refs


def _check(store: Store, generation: int, ref: str, previous: int | None) -> str:
    with store.connect(write=True) as db:
        current = latest(db, store.key)
        if current.service_revision != generation:
            return "changed"
        row = db.execute(
            "SELECT *, 1 AS guest FROM operations "
            "WHERE reference=? AND customer IS NULL AND outcome IS NULL AND last_check IS ?",
            (ref, previous),
        ).fetchone()
        if row is None:
            return "skipped"
        caps = _actions(current.config)
        if _route(caps, row) != "guest":
            return "changed"
        job = actions.Job.receipt(caps[row["tool"]], row)
        db.execute("UPDATE operations SET last_check=? WHERE reference=?", (time.time_ns(), ref))

    # Never keep a write lock while the private adapter or the business system is busy.
    try:
        result = job.status(store)
    except Problem as error:
        return "adapter_changed" if error.status == 409 else "unavailable"
    except (ValueError, OSError):
        return "unavailable"
    with store.connect(write=True) as db:
        if latest(db, store.key).service_revision != generation:
            return "changed"
        active = db.execute(
            "SELECT 1 FROM operations WHERE reference=? AND operation_id=? AND offer=? "
            "AND tool=? AND connector=? AND build=? AND customer IS NULL AND outcome IS NULL",
            (ref, job.operation_id, job.offer_id, job.cap.id, job.cap.connector, job.cap.build),
        ).fetchone()
        if not active:
            return "skipped"
        return str(actions.save(db, job, result)["status"])


def review(store: Store, *, tool: str | None = None, limit: int | None = None) -> Json:
    report: Json = {"workspace": store.key}
    command = f"./companyagents -w {store.key} operations"
    if tool is not None:
        with store.connect() as db:
            known = any(
                isinstance(cap, Connected) and cap.mode == "action" and cap.id == tool
                for cap in latest(db, store.key).config.capabilities
            )
            if not re.fullmatch(SLUG, tool) or not (
                known or db.execute("SELECT 1 FROM operations WHERE tool=? LIMIT 1", (tool,)).fetchone()
            ):
                raise Problem("Use a business action ID from the operations report or tools.")
        command += " --tool " + tool
        report["tool"] = tool
    counts = dict.fromkeys(
        ("confirmed", "declined", "verifying", "skipped", "changed", "adapter_changed", "unavailable"), 0
    )
    if limit is not None:
        if not 1 <= limit <= 25:
            raise Problem("Choose a batch of 1 to 25 receipts.")
        generation, refs = _batch(store, tool, limit)
        command += f" --limit {limit}"
        for ref, previous in refs:
            state = _check(store, generation, ref, previous)
            counts[state] += 1
            if state == "changed":
                break
        report["batch"] = counts
    with store.connect() as db:
        pending = summary(db, latest(db, store.key).config, tool=tool)
    steps = []
    if counts["changed"] or counts["adapter_changed"] or pending["configuration_changed"]:
        steps.append("Check the original business system and approved adapter build before any change.")
    if counts["unavailable"]:
        steps.append(
            "Check the private adapter and its connection. No outcome was inferred from the failure."
        )
    if pending["guest"] and not any(counts[k] for k in ("changed", "adapter_changed", "unavailable")):
        steps.append(
            f"With approval, run {command} --reconcile to read guest outcomes. Never repeat the action."
        )
    if pending["customer_required"]:
        steps.append("Ask the same customer to use operation_status with fresh business authorization.")
    return {**report, "unresolved": pending, "next": steps}
