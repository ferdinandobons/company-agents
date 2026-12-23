"""Verify the exact files the coding agent receives, without any external service."""

from __future__ import annotations

import json
import os
import selectors
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from company_runtime import connectors, onboarding
from company_runtime.adapter_starter import SamplePress
from company_runtime.storage import STATE, private_dir
from company_runtime.store import Store


class Starter(unittest.TestCase):
    def setUp(self):
        private_dir(STATE)
        data = self.enterContext(tempfile.TemporaryDirectory(dir=STATE))
        external = self.enterContext(tempfile.TemporaryDirectory(prefix="Business project "))
        self.store = Store("labels", Path(data) / "workspaces")
        onboarding.setup(self.store, onboarding.Setup(domain="labels.example"))
        self.project = Path(external).resolve() / "press"
        result = connectors.initialize(self.store, "press", self.project)
        self.path = Path(result["socket"])
        self.env = {"PATH": os.defpath}

    def test_self_check_is_repeatable_offline_and_cannot_start_a_service(self):
        def run(*args):
            return subprocess.run(
                [sys.executable, "-IBS", "starter.py", *args],
                cwd=self.project,
                env=self.env,
                text=True,
                capture_output=True,
                timeout=5,
            )

        before = {p.name: p.read_bytes() for p in self.project.iterdir()}
        for _ in range(2):
            result = run()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("one fictional order", result.stdout)
        self.assertNotEqual(run("--socket", str(self.path)).returncode, 0)
        self.assertFalse(self.path.exists())
        self.assertFalse((self.project / "adapter.py").exists())
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.project.iterdir()})
        self.assertFalse(self.store.read().config.capabilities)

    def test_fixture_with_generated_sdk_on_private_socket(self):
        # Only the test harness can attach the example to a disposable local workspace.
        (self.project / "test_only.py").write_text(
            "from company_adapter import serve\n"
            "from starter import OPERATIONS, SamplePress\n"
            "serve(OPERATIONS, SamplePress().handle)\n"
        )
        self.addCleanup(self.path.unlink, missing_ok=True)
        with subprocess.Popen(
            [sys.executable, "-BS", "test_only.py", "--socket", str(self.path)],
            cwd=self.project,
            env=self.env,
            stdout=subprocess.PIPE,
            text=True,
        ) as server:
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(server.stdout, selectors.EVENT_READ)
                    self.assertTrue(selector.select(6), "Test adapter did not start.")
                self.assertTrue(json.loads(server.stdout.readline())["ready"])
                ops = connectors.catalog(self.store, "press")
                self.assertEqual(set(ops), {"label_stock", "print_labels"})
                stock, order = ops["label_stock"], ops["print_labels"]
                self.assertEqual(order.memory.carry_from, {"label_stock": {"color": "color"}})
                self.assertEqual(order.memory.request_hours, 24)
                self.assertEqual(order.access, "guest")
                self.assertFalse(stock.enabled or order.enabled)
                fields = {"copies": "2", "color": "Blue"}

                def available():
                    return connectors.preview(self.store, stock, {"color": "Blue"})["values"][
                        "available"
                    ]

                quote = connectors.preview(self.store, order, fields)
                self.assertEqual(available(), 3)
                self.assertEqual(quote["values"]["total_cents"], 200)
                ids = {"operation_id": "sample-command", "offer_id": quote["offer_id"]}
                pending = connectors.call(self.store, order, "status", **ids)
                self.assertEqual(pending, {"status": "verifying"})

                def submit():
                    return connectors.call(self.store, order, "commit", inputs=fields, **ids)

                with ThreadPoolExecutor(max_workers=2) as pool:
                    replies = [pool.submit(submit) for _ in range(2)]
                self.assertEqual([x.result()["status"] for x in replies], ["submitted"] * 2)
                receipt = connectors.call(self.store, order, "status", **ids)
                self.assertEqual(receipt["status"], "confirmed")
                self.assertEqual(receipt["values"], quote["values"])
                self.assertEqual(available(), 1)
                self.assertEqual(connectors.preview(self.store, order, fields)["status"], "unavailable")
            finally:
                server.terminate()
                server.wait(timeout=5)

    def test_independent_quotes_each_expire_and_recheck_stock(self):
        press = SamplePress()
        item = {"operation": "print_labels", "inputs": {"color": "Green", "copies": "1"}}
        pair = {**item, "inputs": {"color": "Green", "copies": "2"}}
        with patch("company_runtime.adapter_starter.time.time", return_value=100):
            first = press.handle({**item, "phase": "prepare"})
        with patch("company_runtime.adapter_starter.time.time", return_value=150):
            second = press.handle({**item, "phase": "prepare"})
            third = press.handle({**pair, "phase": "prepare"})
        self.assertNotEqual(first["offer_id"], second["offer_id"])
        self.assertEqual(second["expires_at"] - first["expires_at"], 50)
        self.assertEqual(press.stock["Green"], 3)
        self.assertFalse(press.results)

        def place(key, request, offer):
            ids = {"operation_id": key, "offer_id": offer["offer_id"]}
            press.handle({**request, **ids, "phase": "commit"})
            return press.handle({"operation": "print_labels", **ids, "phase": "status"})

        with patch("company_runtime.adapter_starter.time.time", return_value=200):
            with ThreadPoolExecutor(max_workers=2) as pool:
                one = pool.submit(place, "customer-a", item, first)
                two = pool.submit(place, "customer-b", item, second)
            self.assertEqual(one.result()["status"], "confirmed")
            self.assertEqual(two.result()["status"], "confirmed")
            self.assertNotEqual(one.result()["external_id"], two.result()["external_id"])
            self.assertEqual(place("customer-c", pair, third)["status"], "declined")
            self.assertEqual(press.stock["Green"], 1)

    def test_expired_replaced_or_changed_quote_never_counts_as_an_order(self):
        press = SamplePress()
        fields = {"color": "Green", "copies": "1"}
        quote = press.quote(fields)
        ids = {"operation": "print_labels", "offer_id": quote["offer_id"]}

        def send(key, inputs):
            packet = {**ids, "operation_id": key}
            press.handle({**packet, "phase": "commit", "inputs": inputs})
            return press.handle({**packet, "phase": "status"})["status"]

        self.assertEqual(send("changed", {**fields, "copies": "2"}), "declined")
        self.assertEqual(send("first", fields), "confirmed")
        self.assertEqual(send("stale", fields), "declined")
        with self.assertRaises(ValueError):
            send("first", {**fields, "copies": "3"})
        latest = press.quote(fields)
        ids["offer_id"] = latest["offer_id"]
        with patch("company_runtime.adapter_starter.time.time", return_value=latest["expires_at"]):
            self.assertEqual(send("expired", fields), "declined")
        self.assertEqual(press.stock["Green"], 2)
