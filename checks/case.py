"""An offline exercise with two SQLite databases and one case, P-27.

All identities, grants and responses from the business system are fixtures.
The only operation in this example extends the return date of a rental.
"""
import json
import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

messages = json.loads(Path(__file__).with_name("messages.json").read_text(encoding="utf-8"))
proposal = messages[1]["extensions"]["operations"]["operation"]
approval = messages[2]["extensions"]["operations"]["approval"]
original_terms = proposal["terms"]


@contextmanager
def transaction(path):
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        yield db


class Case:
    def __init__(self, base):
        self.ledger = base / "case.db"
        self.backend = base / "mock-business-system.db"
        if not self.ledger.exists():
            with transaction(self.ledger) as db:
                db.execute("CREATE TABLE cases(id TEXT PRIMARY KEY, company TEXT, customer TEXT,"
                           " client TEXT, state TEXT, ref TEXT, revision TEXT, terms TEXT)")
                db.execute("INSERT INTO cases VALUES(?, 'D1','C1','A','proposed', NULL, ?, ?)",
                           (proposal["operation_id"], proposal["revision"], json.dumps(original_terms)))
        if not self.backend.exists():
            with transaction(self.backend) as db:
                # The mock backend deliberately allows duplicate writes.
                db.execute("CREATE TABLE changes(id TEXT, ref TEXT, terms TEXT)")

    def count_changes(self):
        with transaction(self.backend) as db:
            return db.execute("SELECT COUNT(*) FROM changes").fetchone()[0]

    def read(self, company="D1", customer="C1", can_read=True, client="A"):
        # A and B have independent grants. Neither receives a conversation transcript.
        if not can_read or client not in ("A", "B"):
            return None
        with transaction(self.ledger) as db:
            return db.execute("SELECT state, ref FROM cases WHERE company=? AND customer=?",
                              (company, customer)).fetchone()

    def submit(self, ack=approval, customer="C1", company="D1", client="A", can_write=True,
               terms=original_terms, now="2026-12-22T15:21:00Z", behavior="normal"):
        with transaction(self.ledger) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT client, state, revision, terms FROM cases "
                             "WHERE id=? AND company=? AND customer=?",
                             (ack.get("operation_id"), company, customer)).fetchone()
            if not row or not can_write or client != row[0]:
                return "denied"
            if row[1] != "proposed":
                return row[1]
            if (ack.get("approver") != "user" or ack.get("revision") != row[2]
                    or not terms or terms != json.loads(row[3])
                    or datetime.fromisoformat(now.replace("Z", "+00:00")) >= datetime.fromisoformat(proposal["expires_at"].replace("Z", "+00:00"))):
                return "new_approval_required"
            db.execute("UPDATE cases SET state='verifying'")
        # The local intent is durable before the mock backend receives the change.
        if behavior == "stop_before_write":
            return "verifying"
        if behavior == "http200_unavailable":
            with transaction(self.ledger) as db:
                db.execute("UPDATE cases SET state='unavailable'")
            return "unavailable"
        with transaction(self.backend) as db:
            recorded_terms = dict(terms)
            if behavior == "wrong_amount":
                recorded_terms["extra_minor"] += 200
            db.execute("INSERT INTO changes VALUES(?,?,?)",
                       (ack["operation_id"], "G-108", json.dumps(recorded_terms)))
        if behavior == "lost_response":
            return "verifying"
        return self.reconcile()

    def reconcile(self):
        with transaction(self.ledger) as db:
            db.execute("BEGIN IMMEDIATE")
            operation, state, expected = db.execute("SELECT id, state, terms FROM cases").fetchone()
            if state != "verifying":
                return state
            with transaction(self.backend) as backend:
                changes = backend.execute("SELECT ref, terms FROM changes WHERE id=?",
                                          (operation,)).fetchall()
            if not changes:
                return "verifying"
            if len(changes) != 1 or json.loads(changes[0][1]) != json.loads(expected):
                db.execute("UPDATE cases SET state='human_review'")
                return "human_review"
            db.execute("UPDATE cases SET state='confirmed', ref=?", (changes[0][0],))
            return "confirmed"


def run():
    results = []

    def check(label, observed, expected):
        if observed != expected:
            raise AssertionError((label, observed, expected))
        results.append({"test": label, "observed": observed})

    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)

        def new_case(name):
            (base / name).mkdir()
            return Case(base / name)

        case = new_case("permissions")
        for label, request in [
                ("Different company", {"company": "D2"}),
                ("Different customer", {"customer": "C2"}),
                ("Revoked permission", {"can_write": False}),
                ("Another client reuses the approval", {"client": "B"})]:
            check(label, (case.submit(**request), case.count_changes()), ("denied", 0))
        for label, request in [
                ("Different revision", {"ack": dict(approval, revision="r_outdated")}),
                ("Expired proposal", {"now": "2026-12-22T15:31:00Z"}),
                ("Empty terms", {"terms": {}}),
                ("Price change", {"terms": dict(original_terms, extra_minor=2300)}),
                ("User approval required", {"ack": {"operation_id": proposal["operation_id"],
                                                     "revision": proposal["revision"],
                                                     "approver": "agent"}})]:
            check(label, (case.submit(**request), case.count_changes()), ("new_approval_required", 0))

        case = new_case("retries")
        with ThreadPoolExecutor(max_workers=8) as pool:
            replies = list(pool.map(lambda _: case.submit(), range(32)))
        check("32 concurrent submissions of the same operation", (case.count_changes(), case.read()),
              (1, ("confirmed", "G-108")))
        check("All concurrent responses have an allowed state",
              set(replies) <= {"confirmed", "verifying"}, True)

        case = new_case("lost")
        check("Backend write followed by a lost response",
              (case.submit(behavior="lost_response"), case.count_changes()), ("verifying", 1))
        case = Case(base / "lost")
        check("Reopen the ledger and retry without a second write",
              (case.submit(), case.count_changes()), ("verifying", 1))
        check("Check the recorded change in the backend", case.reconcile(), "confirmed")
        check("Second client with read access to the same account",
              case.read(client="B"), ("confirmed", "G-108"))
        check("Status request without read access", case.read(client="B", can_read=False), None)
        check("Status request for another customer", case.read(customer="C2"), None)

        case = new_case("before")
        case.submit(behavior="stop_before_write")
        check("Stop before the write with no proof of the outcome",
              (case.reconcile(), case.submit(), case.count_changes()), ("verifying", "verifying", 0))
        case = new_case("rejection")
        check("HTTP 200 with a business rejection",
              (case.submit(behavior="http200_unavailable"), case.count_changes()), ("unavailable", 0))
        case = new_case("mismatch")
        check("Backend records a different amount after approval",
              (case.submit(behavior="wrong_amount"), case.count_changes()), ("human_review", 1))

        # The stale ledger predates the write. This deliberately unsafe replay
        # demonstrates what happens when the backend cannot deduplicate requests.
        case = new_case("stale_backup")
        backup = base / "stale_backup" / "before.db"
        with transaction(case.ledger) as source, transaction(backup) as target:
            source.backup(target)
        case.submit(behavior="lost_response")
        with transaction(backup) as source, transaction(case.ledger) as target:
            source.backup(target)
        case.submit()
        check("Negative control — restore a stale backup and retry without backend deduplication",
              (case.count_changes(), case.read()[0]), (2, "human_review"))
    print(json.dumps({"observations": len(results), "cases": results}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    run()
