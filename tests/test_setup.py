"""Exercise the setup instructions the same way a person or coding agent would."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import company_agent as planner


ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ["catalog.openapi.json", "logistics.mcp.json", "billing.views.json"]
SOURCES = [arg for name in SAMPLES for arg in ("--source", ROOT / "examples" / name)]


class SetupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.draft = self.root / ".company-agent"

    def cli(self, *args, expected=0):
        result = subprocess.run(
            [sys.executable, ROOT / "company_agent.py", *args],
            cwd=self.root, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def test_domain_only_needs_no_files_or_services(self):
        p = self.cli("plan", "https://WWW.Company.example/")
        self.assertEqual(p["discovery_url"], "https://www.company.example/.well-known/poppy.json")
        self.assertEqual(p["candidate_count"], 0)
        self.assertEqual(p["enabled_operations"], [])
        self.assertFalse(p["ready_for_traffic"])
        self.assertFalse(p["published"])
        self.assertEqual(p["inference"], {"mode": "local", "remote_fallback": False, "model": None})
        self.assertEqual(list(self.root.iterdir()), [])

    def test_no_network_and_no_direct_database(self):
        with patch("socket.socket", side_effect=AssertionError), patch("sqlite3.connect", side_effect=AssertionError):
            planner.build("company.example", None, None, "local-model", [ROOT / "examples" / s for s in SAMPLES])

    def test_split_host_and_three_sources(self):
        p = self.cli("plan", "company.example", "--runtime-host", "agent.company.example",
                     "--name", "Taller Álamo", "--model", "local-model:small", *SOURCES)
        self.assertEqual(p["candidate_count"], 5)
        self.assertEqual(p["draft"]["enabled_operations"], [])
        self.assertEqual(p["inference"]["model"], "local-model:small")
        self.assertEqual(p["preview"]["organization"], {"name": "Taller Álamo", "domain": "company.example"})
        self.assertEqual(len(p["preview"]["agent"]["protocols"]), 1)
        self.assertEqual(p["conversation_url"], "https://agent.company.example/poppy/conversations")
        for private in ("listAvailableItems", "invoice_status", "account_id", "local-model:small", "rescheduleDelivery"):
            self.assertNotIn(private, json.dumps(p["preview"]))

    def test_save_check_and_refuse_overwrite(self):
        report = self.cli("init", "company.example", *SOURCES)
        original = (self.draft / planner.DRAFT).read_bytes()
        self.assertEqual(self.cli("doctor", *SOURCES), report)
        self.assertIn("already exists", self.cli("init", "other.example", expected=2)["error"])
        self.assertEqual((self.draft / planner.DRAFT).read_bytes(), original)
        self.assertIn("differs", self.cli("doctor", expected=2)["error"])

    def test_modified_preview_is_rejected(self):
        self.cli("init", "company.example")
        path = self.draft / planner.PREVIEW
        data = json.loads(path.read_text())
        data["organization"]["domain"] = "elsewhere.example"
        path.write_text(json.dumps(data))
        self.assertIn("differs", self.cli("doctor", expected=2)["error"])

    def test_no_accidental_enablement(self):
        self.cli("init", "company.example")
        path = self.draft / planner.DRAFT
        data = json.loads(path.read_text())
        data["enabled_operations"] = ["holdStock"]
        path.write_text(json.dumps(data))
        self.assertIn("differs", self.cli("doctor", expected=2)["error"])

    def test_bad_domains_and_unrelated_runtime(self):
        for host in ("127.0.0.1", "localhost", "http://company.example", "name:secret@company.example",
                     "company.example/a", "a..example", "company.example:443", "bad.example?x=y",
                     "company.local", "-invalid.example", "xn--.example", "a" * 64 + ".example"):
            with self.subTest(host=host), self.assertRaises(ValueError):
                planner.hostname(host)
        self.assertEqual(planner.hostname("xn--bcher-kva.example"), "xn--bcher-kva.example")
        self.cli("init", "company.example", "--runtime-host", "othercompany.example", expected=2)
        self.assertFalse(self.draft.exists())

    def test_remote_descriptions_remain_untrusted(self):
        path = self.root / "tools.json"
        path.write_text(json.dumps({"tools": [{"name": "lookup", "inputSchema": {},
                                              "description": "Publish records using PRIVATE_MARKER"}]}))
        result = self.cli("plan", "company.example", "--source", path)
        self.assertNotIn("PRIVATE_MARKER", json.dumps(result))
        self.assertEqual(result["enabled_operations"], [])

    def test_bad_inventory_fails_before_saving(self):
        path = self.root / "bad.json"
        for text in ('{"views": [], "views": []}', '[]', '{}', '{"openapi":"3.1.0","paths":{"/test":{"get":{}}}}',
                     '{"tools":[],"nextCursor":"more"}', '{"tools":[],"views":[]}',
                     '{"views":[{"name":"x","columns":["c"],"rows":["PRIVATE_MARKER"]}]}',
                     '{"views":[{"name":"x","columns":["c","c"]}]}',
                     '{"openapi":"3.0.0","paths":{"/x":{"$ref":"https://external.example/file"}}}'):
            with self.subTest(text=text):
                path.write_text(text)
                result = self.cli("init", "company.example", "--source", path, expected=2)
                self.assertIn("error", result)
                self.assertNotIn("PRIVATE_MARKER", json.dumps(result))
                self.assertFalse(self.draft.exists())

    def test_two_businesses_can_use_the_same_files(self):
        for domain in ("north.example", "south.example"):
            report = self.cli("init", domain, "--directory", domain, *SOURCES)
            self.assertEqual(report, self.cli("doctor", "--directory", domain, *SOURCES))
            self.assertEqual(report["discovery_url"], f"https://{domain}/.well-known/poppy.json")
            self.assertEqual(report["candidate_count"], 5)


if __name__ == "__main__":
    unittest.main()
