"""Record consent before dispatch. Only a separate, matching business record proves success."""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
import time
from dataclasses import dataclass

from . import connectors
from .connector_sdk import encode
from .customer_access import Customer, credentials
from .models import Config, Connected, Json, Problem
from .store import Store

REFERENCE = re.compile(r"op_[a-f0-9]{40}")
RETENTION = 7 * 86400
STATUS: Json = {
    "name": "operation_status",
    "title": "Check a confirmed action",
    "description": "Check the outcome with a private reference. Never submit the action again.",
    "readOnly": True,
    "inputSchema": {
        "type": "object",
        "properties": {"reference": {"type": "string", "pattern": "^" + REFERENCE.pattern + "$"}},
        "required": ["reference"],
        "additionalProperties": False,
    },
}


@dataclass(frozen=True)
class Job:
    cap: Connected
    reference: str
    operation_id: str
    offer_id: str
    terms: Json
    # Only the transaction that creates the receipt gets inputs and can submit.
    inputs: Json | None = None

    @classmethod
    def receipt(cls, cap: Connected, row: sqlite3.Row) -> Job:
        """Recover the original identifiers, never the inputs needed for a write."""
        return cls(cap, row["reference"], row["operation_id"], row["offer"], json.loads(row["terms"]))

    def pending(self) -> Json:
        return {
            "status": "verifying",
            "reference": self.reference,
            "tool": self.cap.id,
            "text": f"The outcome is not known yet. Do not send the action again. Check operation_status with {self.reference}.",
        }

    def execute(self, store: Store, customer: Customer | None = None) -> Json:
        if self.inputs is not None:
            try:
                # The adapter was checked before claiming the receipt. The SDK
                # checks this request's build and permissions again at dispatch.
                connectors.call(
                    store,
                    self.cap,
                    "commit",
                    inputs=self.inputs,
                    customer=customer,
                    operation_id=self.operation_id,
                    offer_id=self.offer_id,
                )
            except (ValueError, OSError):
                # Submission may have succeeded. The only safe next step is to read.
                pass
        try:
            return self.status(store, customer)
        except (ValueError, OSError):
            return self.pending()

    def status(self, store: Store, customer: Customer | None = None) -> Json:
        """Check evidence on the original adapter. An absent record proves neither outcome."""
        ids = {"operation_id": self.operation_id, "offer_id": self.offer_id}
        connectors.checked(store, self.cap)
        reply = connectors.call(store, self.cap, "status", customer=customer, **ids)
        if any(reply.get(k) != v for k, v in ids.items()):
            return self.pending()
        if reply["status"] == "confirmed" and encode(self.terms) != encode(reply["values"]):
            return self.pending()
        public = {key: value for key, value in reply.items() if key not in ids}
        return {**public, "reference": self.reference, "tool": self.cap.id}


def declined_terms(db: sqlite3.Connection, previous: Json | None, offer: Json) -> Json | None:
    """Compare only an immediate re-quote after a definitive refusal in this conversation."""
    if (
        not previous
        or not previous.get("reference")
        or previous["tool"] != offer["tool"]
        or previous["inputs"] != offer["inputs"]
    ):
        return None
    row = db.execute(
        "SELECT outcome FROM operations WHERE reference=? AND operation_id=? AND outcome IS NOT NULL",
        (previous["reference"], previous["id"]),
    ).fetchone()
    if row and json.loads(row["outcome"])["status"] == "declined":
        return dict(previous["values"])
    return None


def lookup(
    db: sqlite3.Connection,
    config: Config,
    allowed: frozenset[str],
    inputs: Json,
    jobs: list[Job],
    customer: Customer | None = None,
) -> Json:
    ref = inputs.get("reference")
    if set(inputs) != {"reference"} or not isinstance(ref, str) or not REFERENCE.fullmatch(ref):
        raise Problem("Use the private reference returned after confirmation.")
    row = db.execute("SELECT * FROM operations WHERE reference=?", (ref,)).fetchone()
    if (
        not row
        or row["tool"] not in allowed
        or row["customer"] != (customer.key if customer else None)
        or (row["outcome"] and row["resolved_at"] <= int(time.time()) - RETENTION)
    ):
        raise Problem("This operation is unavailable.", 404)
    cap = config.find(row["tool"], enabled=True)
    if (
        not isinstance(cap, Connected)
        or cap.mode != "action"
        or row["connector"] != cap.connector
        or row["build"] != cap.build
    ):
        raise Problem("This operation is unavailable. Check with the business.", 404)
    credentials(cap, customer)
    if row["outcome"] and not customer:
        return dict(json.loads(row["outcome"]))
    job = Job.receipt(cap, row)
    jobs.append(job)
    return job.pending()


def claim(
    db: sqlite3.Connection,
    cap: Connected,
    check: Json,
    jobs: list[Job],
    customer: Customer | None = None,
) -> Json:
    credentials(cap, customer)
    now = int(time.time())
    if db.execute("SELECT COUNT(*) FROM operations").fetchone()[0] >= 10000:
        raise Problem("The action queue is full. Contact the business.", 503)
    ref = "op_" + secrets.token_hex(20)
    job = Job(cap, ref, check["id"], check["offer_id"], check["values"], check["inputs"])
    db.execute(
        "INSERT INTO operations(reference,operation_id,tool,connector,build,offer,terms,created,customer)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        (
            ref,
            job.operation_id,
            cap.id,
            cap.connector,
            cap.build,
            job.offer_id,
            json.dumps(job.terms),
            now,
            customer.key if customer else None,
        ),
    )
    check["reference"] = ref
    jobs.append(job)
    return job.pending()


def save(db: sqlite3.Connection, job: Job, outcome: Json) -> Json:
    if job.cap.access != "guest" and outcome["status"] == "verifying":
        return job.pending()
    if outcome["status"] in {"confirmed", "declined"}:
        db.execute(
            "UPDATE operations SET outcome=?, resolved_at=? WHERE reference=? AND outcome IS NULL",
            (json.dumps(outcome), int(time.time()), job.reference),
        )
    if job.cap.access != "guest":
        return outcome
    row = db.execute("SELECT outcome FROM operations WHERE reference=?", (job.reference,)).fetchone()
    if row and row["outcome"]:
        return dict(json.loads(row["outcome"]))
    return job.pending()
