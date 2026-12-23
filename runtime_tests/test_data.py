from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pydantic import ValidationError

from company_runtime import onboarding, preparation, runtime, sources
from company_runtime.models import FeedData, Problem
from company_runtime.storage import HOME, STATE, private_dir
from company_runtime.store import Store

BASE = {"domain": "shop.example", "name": "Example Shop"}
LOOKUP = {"template": "product_availability", "feed": "public_stock", "example_key": "ITEM-1"}
HOURS = {"template": "opening_hours", "answer": "Weekdays from noon to 5 pm London time."}


def stock(answer="Available", key="ITEM-1"):
    return FeedData.model_validate({"name": "Public stock", "records": [{"key": key, "value": answer}]})


class DataFlow(unittest.TestCase):
    def setUp(self):
        private_dir(STATE)
        folder = tempfile.TemporaryDirectory(dir=STATE)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = Store("shop", self.root)

    def prepare(self, *tasks, **options):
        return onboarding.setup(
            self.store, onboarding.Setup.model_validate({**BASE, "tasks": list(tasks), **options})
        )

    def approve(self, job):
        return preparation.review(
            self.store, job["request"], preparation.Review(action="approve", version=job["version"])
        )

    def sync(self, data):
        review = self.store.sync("public_stock", data)
        return self.store.sync("public_stock", data, approval=review["review_id"])

    def test_preview_and_setup_use_identical_preconditions(self):
        for preview in (True, False):
            with self.assertRaises(Problem):
                self.prepare(LOOKUP, preview=preview)
            self.assertFalse(self.store.folder.exists())
        self.prepare()
        self.sync(stock())
        for preview in (False, True):
            with self.assertRaises(Problem):
                self.prepare({**LOOKUP, "example_key": "unknown"}, preview=preview)
        self.assertEqual(preparation.listing(self.store), [])
        example = self.prepare(LOOKUP, preview=True)
        self.assertEqual(example["reports"], self.prepare(LOOKUP)["reports"])

    def test_retest_and_exact_approval_after_source_update(self):
        self.prepare()
        self.sync(stock())
        job = self.prepare(LOOKUP)
        self.sync(stock("Ask staff"))
        self.assertTrue(onboarding.review(self.store, job["request"])["outdated"])
        with self.assertRaises(Problem):
            self.approve(job)
        refreshed = preparation.retest(self.store, job["request"], job["version"])
        with self.assertRaises(Problem):
            self.approve(job)
        self.assertFalse(self.store.read().config.capabilities)
        reviewed = onboarding.review(self.store, job["request"])
        self.assertFalse(reviewed["outdated"])
        self.assertIn("Ask staff", json.dumps(reviewed["proposal"]["reports"]))
        self.approve(refreshed)
        self.assertEqual(
            self.store.invoke("product_availability", {"key": "item-1"})["text"], "Ask staff"
        )

    def test_live_list_approval_binds_version_business_and_data(self):
        self.prepare()
        self.sync(stock())
        self.approve(self.prepare(LOOKUP))
        first = self.store.status()
        changed = stock("Check with staff")
        preview = self.store.sync("public_stock", changed)
        self.assertEqual(preview["updated"], 1)
        self.assertEqual(preview["affected_tools"], ["product_availability"])
        self.assertNotIn("Check with staff", str(preview))
        with self.assertRaises(Problem):
            self.store.sync("public_stock", stock("Different"), approval=preview["review_id"])
        self.approve(self.prepare(HOURS))
        with self.assertRaises(Problem):
            self.store.sync("public_stock", changed, approval=preview["review_id"])
        self.sync(changed)
        self.assertTrue(self.sync(changed)["unchanged"])
        self.assertEqual(self.store.status()["source_version"], first["source_version"] + 1)
        self.assertIn("product_availability", self.store.details()["tested"])
        with self.assertRaises(Problem):
            self.sync(stock(key="other"))
        self.assertEqual(
            self.store.invoke("product_availability", {"key": "ITEM-1"})["text"], "Check with staff"
        )

    def test_concurrent_review_and_restoration(self):
        original = self.prepare(HOURS)

        def approve():
            try:
                return self.approve(original)["status"]
            except Problem:
                return "blocked"

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: approve(), range(2)))
        self.assertCountEqual(outcomes, ["approved", "blocked"])
        self.assertEqual(self.store.read().revision, 2)
        with self.assertRaises(Problem):
            self.prepare({**HOURS, "answer": "Closed."})
        self.approve(self.prepare({**HOURS, "answer": "Closed."}, revision=2))
        with self.assertRaises(Problem):
            self.store.restore(2, 1)
        self.store.restore(3, 2)
        self.assertEqual(self.store.read().revision, 4)
        self.assertEqual(self.store.invoke("opening_hours", {})["text"], HOURS["answer"])

    def test_public_csv_json_and_offline_sqlite_inputs(self):
        file = self.root / "list.csv"
        file.write_text("key,value\nITEM-1,Available\n")
        self.assertEqual(sources.load(file, "stock", name="Public stock"), stock())
        for content in (
            "key,value,private\nA,Yes,S\n",
            "key,value\nA,Yes\na,No\n",
            "key,value\nA,\n",
            "key,value\nA,Yes,No\n",
        ):
            file.write_text(content)
            with self.assertRaises((Problem, ValidationError)):
                sources.load(file, "stock")
        js = self.root / "list.json"
        js.write_text(stock().model_dump_json())
        self.assertEqual(sources.load(js, "stock"), stock())
        sql = self.root / "list.sqlite"
        db = sqlite3.connect(sql)
        db.execute("CREATE TABLE company_agent_public(key TEXT PRIMARY KEY,value TEXT)")
        db.execute("INSERT INTO company_agent_public VALUES('ITEM-1','Available')")
        db.commit()
        db.close()
        before = sql.read_bytes()
        self.assertEqual(sources.load(sql, "stock", name="Public stock"), stock())
        self.assertEqual(sql.read_bytes(), before)
        alias = self.root / "linked.sqlite"
        alias.symlink_to(sql)
        with self.assertRaises(Problem):
            sources.load(alias, "stock")
        db = sqlite3.connect(sql)
        db.execute("ALTER TABLE company_agent_public ADD COLUMN other TEXT")
        db.close()
        with self.assertRaises(Problem):
            sources.load(sql, "stock")

    def test_every_template_has_an_executable_example(self):
        tasks = []
        for group in onboarding.catalog().values():
            for item in group:
                task = {"template": item["id"]}
                if item["kind"] == "answer":
                    task["answer"] = "A public answer."
                if item["kind"] == "lookup":
                    task["records"] = [{"key": "SKU", "value": "Available"}]
                tasks.append(task)
        self.assertEqual(len(tasks), 10)
        for start in range(0, len(tasks), 8):
            self.approve(self.prepare(*tasks[start : start + 8]))
        self.assertEqual(len(runtime.tools(self.store.read().config.capabilities)), 11)
        self.assertFalse(self.store.inbox())

    def export(self, filename="approved file.csv", key="ITEM-1", value="Available", seconds_ago=20):
        path = self.root / filename
        path.write_text(f"key,value\n{key},{value}\n")
        stamp = time.time() - seconds_ago
        os.utime(path, (stamp, stamp))
        return sources.read_export(path, "public_stock", None, "Public stock")

    def link(self):
        self.prepare()
        data, export = self.export()
        review = self.store.sync("public_stock", data, export=export, max_age=5)
        self.assertTrue(review["policy_changed"])
        self.assertNotIn(str(self.root), json.dumps(review))
        with self.assertRaises(Problem):
            self.store.sync(
                "public_stock", data, export=export, max_age=30, approval=review["review_id"]
            )
        self.store.sync("public_stock", data, export=export, max_age=5, approval=review["review_id"])
        self.approve(self.prepare(LOOKUP))

    def test_approved_export_refresh_only_allows_these_keys_from_this_source(self):
        self.link()
        for options in (
            {"filename": "other.csv"},
            {"key": "NEW"},
            {"seconds_ago": 21},
            {"seconds_ago": -60},
        ):
            data, origin = self.export(**options)
            with self.assertRaises(Problem):
                self.store.sync("public_stock", data, export=origin, refresh=True)
        self.assertEqual(
            self.store.invoke("product_availability", {"key": "ITEM-1"})["text"], "Available"
        )
        data, origin = self.export(value="Three left", seconds_ago=10)
        before = self.store.read().revision
        report = self.store.sync("public_stock", data, export=origin, refresh=True)
        self.assertTrue(report["saved"])
        self.assertEqual(self.store.read().revision, before)
        self.assertEqual(
            self.store.invoke("product_availability", {"key": "ITEM-1"})["text"], "Three left"
        )
        again = self.store.sync("public_stock", data, export=origin, refresh=True)
        self.assertTrue(again["unchanged"])
        self.assertEqual(report["version"], again["version"])
        self.assertEqual(self.store.details()["tested"], ["product_availability"])
        self.assertNotIn(origin.identity, str(self.store.details()))
        self.assertNotIn(str(self.root), str(preparation.context(self.store)))
        static = self.store.sync("public_stock", data)
        self.assertTrue(static["policy_changed"])
        self.assertFalse(static["unchanged"])
        self.store.sync("public_stock", data, approval=static["review_id"])
        with self.assertRaises(Problem):
            self.store.sync("public_stock", data, export=origin, refresh=True)

    def test_expired_data_is_unavailable_until_a_fresh_file_arrives(self):
        from company_runtime.verification import copy_settings

        self.link()
        with self.store.connect(write=True) as db:
            db.execute("UPDATE refresh_rules SET valid_until='2000-01-01T00:00:00+00:00'")
        status = onboarding.status(self.store)
        self.assertEqual(status["status"], "needs_refresh")
        self.assertEqual(status["expired_sources"], ["public_stock"])
        private_dir(self.root / "clone")
        clone, _ = copy_settings(self.store, self.root / "clone")
        for store in [self.store, clone]:
            with self.assertRaisesRegex(Problem, "out of date"):
                store.invoke("product_availability", {"key": "ITEM-1"})
        data, origin = self.export(seconds_ago=3000)
        with self.assertRaisesRegex(Problem, "old"):
            self.store.sync("public_stock", data, export=origin, refresh=True)
        data, origin = self.export(seconds_ago=0)
        result = self.store.sync("public_stock", data, export=origin, refresh=True)
        self.assertTrue(result["unchanged"])
        self.assertEqual(onboarding.status(self.store)["status"], "enabled_locally")
        self.assertEqual(
            self.store.invoke("product_availability", {"key": "ITEM-1"})["text"], "Available"
        )

    def test_only_stable_owner_controlled_exports_can_be_refreshed(self):
        _, export = self.export()
        path = self.root / "approved file.csv"
        alias = self.root / "linked.csv"
        alias.symlink_to(path)
        path.chmod(0o666)
        for candidate in (path, alias, Path("-")):
            with self.assertRaises(Problem):
                sources.read_export(candidate, "public_stock", None, None)
        for minutes in (-1, 0, 10081):
            with self.assertRaises(Problem):
                export.valid_until(minutes)

    def test_staff_adapter_is_scoped_private_and_idempotent(self):
        self.approve(self.prepare({"template": "leave_message"}, {"template": "request_rental"}))
        for tool in ("leave_message", "request_rental"):
            cap = self.store.read().config.find(tool)
            self.store.invoke(tool, {**runtime.example(cap), "request_id": "request_for_" + tool})
        rows = self.store.inbox(tool="leave_message", pending=True)
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(self.store.inbox()), 2)

        def run(*args, expected=0, items=rows):
            proc = subprocess.run(
                [sys.executable, "-B", HOME / "examples/staff_queue.py", *args],
                input=json.dumps(items),
                text=True,
                capture_output=True,
                timeout=10,
            )
            self.assertEqual(proc.returncode, expected, proc.stderr)
            self.assertNotIn(rows[0]["reference"], proc.stdout + proc.stderr)
            self.assertNotIn(rows[0]["inputs"]["message"], proc.stdout + proc.stderr)
            return json.loads(proc.stdout) if not expected else None

        self.assertTrue(run()["preview"])
        dest = self.root / "staff-inbox.sqlite"
        self.assertFalse(dest.exists())
        run("--save", self.root, expected=2, items=self.store.inbox())
        self.assertFalse(dest.exists())
        self.assertEqual(run("--save", self.root)["new_staff_items"], 1)
        self.assertEqual(run("--save", self.root)["new_staff_items"], 0)
        self.assertEqual(dest.stat().st_mode & 0o077, 0)
        self.assertNotIn(rows[0]["reference"].encode(), dest.read_bytes())
        self.assertEqual(len(self.store.inbox(pending=True)), 2)
