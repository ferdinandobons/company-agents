"""Version checks use a fixed public endpoint. Nothing here contacts a repository."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from company_runtime import guidance, onboarding, updates
from company_runtime.storage import STATE, private_dir
from company_runtime.store import Store


class UpdateTests(unittest.TestCase):
    def setUp(self):
        private_dir(STATE)
        root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=STATE)))
        self.store = Store("flowers", root)
        onboarding.setup(self.store, onboarding.Setup(domain="flowers.example"))
        self.clock = self.enterContext(patch("time.time", return_value=int(time.time())))
        self.enterContext(patch.object(updates, "VERSION", "0.9.9"))
        self.connect = self.enterContext(patch("http.client.HTTPSConnection"))
        self.client = self.connect.return_value
        self.response = self.client.getresponse.return_value.__enter__.return_value
        self.response.status = 200
        self.release("v0.10.0")

    def release(self, tag, **other):
        payload = {
            "draft": False,
            "prerelease": False,
            "tag_name": tag,
            "html_url": "https://different.example/",
            "body": "Untrusted notes",
            **other,
        }
        self.response.read.return_value = json.dumps(payload).encode()

    def test_one_public_request_only_after_approval(self):
        self.assertEqual(updates.run(self.store)["status"], "unchecked")
        self.assertFalse(updates.run(self.store, "due")["enabled"])
        self.assertFalse(onboarding.status(self.store)["updates"]["available"])
        with patch.object(guidance, "Store", return_value=self.store):
            self.assertFalse(guidance.start(self.store.key)["updates"]["available"])
        self.connect.assert_not_called()
        result = updates.run(self.store, "check")
        self.assertTrue(result["available"])
        self.assertEqual(result["status"], "available")
        self.assertFalse(result["enabled"])
        self.assertEqual(result["releases"], updates.RELEASES + "/tag/v0.10.0")
        self.assertNotIn("Untrusted", str(result))
        self.assertNotIn("different.example", str(result))
        self.connect.assert_called_once_with("api.github.com", timeout=4)
        self.client.request.assert_called_once_with(
            "GET",
            "/repos/ferdinandobons/company-agents/releases/latest",
            headers={"Accept": "application/vnd.github+json", "User-Agent": "Company-Agents"},
        )
        self.response.read.assert_called_once_with(updates.MAX_RESPONSE + 1)
        self.client.close.assert_called_once()
        self.assertEqual(self.store.read().revision, 1)
        self.clock.return_value += updates.DAY
        self.assertEqual(updates.run(self.store, "due"), result)
        self.connect.assert_called_once()

    def test_semver_order_and_offline_cache(self):
        for tag, status in (("v0.9.9", "current"), ("v0.9.8", "ahead"), ("v1.0.0", "available")):
            self.release(tag)
            self.clock.return_value += updates.DAY
            self.assertEqual(updates.run(self.store, "check")["status"], status)
        last = self.clock.return_value
        self.clock.return_value += updates.RETRY
        self.client.request.side_effect = TimeoutError("private network info")
        failed = updates.run(self.store, "check")
        self.assertEqual(failed["status"], "unavailable")
        self.assertTrue(failed["available"])
        self.assertEqual(failed["checked_at"], last)
        self.assertEqual(failed["latest"], "v1.0.0")
        self.assertNotIn("private network info", str(failed))
        self.assertEqual(self.client.close.call_count, 4)
        with patch.object(updates, "VERSION", "1.0.0"):
            self.assertFalse(updates.run(self.store)["available"])

    def test_opt_in_persists_but_only_the_entry_point_checks_when_due(self):
        result = updates.run(self.store, "enable")
        self.assertTrue(result["enabled"])
        again = Store(self.store.key, self.store.folder.parent)
        self.assertEqual(updates.run(again, "due"), result)
        self.assertEqual(updates.run(again, "check"), result)
        self.clock.return_value += updates.DAY
        self.assertTrue(onboarding.status(again)["updates"]["due"])
        self.connect.assert_called_once()
        with patch.object(guidance, "Store", return_value=again):
            self.assertEqual(guidance.start(again.key)["updates"]["checked_at"], self.clock.return_value)
        self.assertEqual(self.connect.call_count, 2)
        self.assertFalse(updates.run(again, "disable")["enabled"])
        self.clock.return_value += updates.DAY
        self.assertIsNone(updates.run(self.store, "due")["latest"])
        self.assertEqual(self.connect.call_count, 2)

    def test_busy_workspaces_and_offline_copies_can_start_without_an_update_check(self):
        updates.run(self.store, "enable")
        self.clock.return_value += updates.DAY
        with patch.object(guidance, "Store", return_value=self.store):
            with self.store.connect(write=True):
                result = guidance.start(self.store.key)
                self.assertEqual(result["mode"], "resume")
                self.assertTrue(result["updates"]["due"])
            with patch.dict(os.environ, COMPANY_AGENT_OFFLINE="1"):
                self.assertFalse(guidance.start(self.store.key)["updates"]["due"])
                with self.assertRaisesRegex(updates.Problem, "disabled"):
                    updates.run(self.store, "check")
        self.connect.assert_called_once()

    def test_invalid_release_cannot_produce_a_notice(self):
        for tag, flags in (
            ("v0.10.0", {"draft": True}),
            ("v0.10.0", {"prerelease": True}),
            ("v0.10.0", {"draft": 0}),
            ("v0.10.0-rc1", {}),
            ("v00.10.0", {}),
            ("v0.10.0\n", {}),
            ("v1.2.3/../oops", {}),
            ("1.2.3", {}),
            ("v1.2", {}),
            (True, {}),
            (None, {}),
        ):
            self.release(tag, **flags)
            self.clock.return_value += updates.RETRY
            result = updates.run(self.store, "check")
            self.assertEqual(result["status"], "unavailable")
            self.assertIsNone(result["latest"])
            self.assertFalse(result["available"])
        for blob in (b"<html>", b" " * (updates.MAX_RESPONSE + 1), b'{"a":1,"a":2}'):
            self.response.read.return_value = blob
            self.clock.return_value += updates.RETRY
            self.assertEqual(updates.run(self.store, "check")["status"], "unavailable")
        self.release("v9.0.0")
        for code in (302, 401, 403, 404, 429, 500):
            self.response.status = code
            self.clock.return_value += updates.RETRY
            self.assertEqual(updates.run(self.store, "check")["status"], "unavailable")
        self.assertEqual(self.client.request.call_count, self.connect.call_count)

    def test_two_windows_share_a_check_and_disabling_discards_a_late_result(self):
        started = threading.Event()
        resume = threading.Event()

        def delay(*args, **kwargs):
            started.set()
            self.assertTrue(resume.wait(4))

        self.client.request.side_effect = delay
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(updates.run, self.store, "enable")
            try:
                self.assertTrue(started.wait(4))
                self.assertEqual(updates.run(self.store, "check")["status"], "checking")
                self.assertFalse(updates.run(self.store, "disable")["enabled"])
            finally:
                resume.set()
            self.assertIsNone(result.result()["latest"])
        self.connect.assert_called_once()
        self.assertEqual(updates.run(self.store)["status"], "unchecked")
