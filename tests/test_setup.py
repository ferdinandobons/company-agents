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

    def test_setup_prompt_works_before_installation_and_matches_the_readme(self):
        run = subprocess.run([ROOT / 'companyagents', 'prompt'], cwd=self.root, timeout=10,
                             text=True, capture_output=True, check=True)
        prompt = run.stdout.strip()
        self.assertIn("```text\n" + prompt + "\n```", (ROOT / 'README.md').read_text())
        self.assertLessEqual(max(map(len, prompt.splitlines())), 62)
        self.assertGreaterEqual(prompt.count("\n\n"), 2)
        self.assertTrue(prompt.startswith("Install and configure Company Agents"))
        self.assertLess(prompt.index("https://github.com/ferdinandobons/company-agents"), prompt.index("AGENTS.md"))
        self.assertEqual(prompt.count("./companyagents"), 1)
        self.assertIn("run ./companyagents.", prompt)
        self.assertIn("privately", prompt)
        self.assertIn("business memories", prompt)
        self.assertIn("services and connections", prompt)
        self.assertIn("approval", prompt)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_domain_only_needs_no_files_or_services(self):
        p = self.cli("plan", "https://WWW.Company.example/")
        self.assertEqual(p["discovery_url"], "https://www.company.example/.well-known/ard.json")
        self.assertEqual(p["poppy_manifest_url"], "https://www.company.example/.well-known/poppy.json")
        self.assertEqual(p["candidate_count"], 0)
        self.assertEqual(p["enabled_operations"], [])
        self.assertFalse(p["ready_for_traffic"])
        self.assertFalse(p["published"])
        self.assertEqual(p["inference"], {"mode": "local", "remote_fallback": False, "model": None})
        self.assertEqual(list(self.root.iterdir()), [])

    def test_metadata_must_be_finite_and_valid_unicode(self):
        path = self.root / "source.json"
        for value in ("NaN", "1e450", '"\\ud800"'):
            with self.subTest(value=value):
                path.write_text('{"views":[],"example":' + value + "}")
                report = self.cli("init", "company.example", "--source", path, expected=2)
                self.assertIn("source 1", report["error"])
                self.assertIn("finite numbers", report["error"])
                self.assertFalse(self.draft.exists())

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
        self.assertEqual(p["conversation_url"], "https://agent.company.example/agent/message:send")
        self.assertEqual(p["agent_card_url"], "https://company.example/.well-known/agent-card.json")
        self.assertEqual(p["preview"]["agent"]["protocols"][0]["type"], "a2a")
        for private in ("listAvailableItems", "invoice_status", "account_id", "local-model:small", "rescheduleDelivery"):
            self.assertNotIn(private, json.dumps(p["preview"]))

    def test_save_check_and_refuse_overwrite(self):
        report = self.cli("init", "company.example", *SOURCES)
        original = (self.draft / planner.DRAFT).read_bytes()
        checked = self.cli("doctor", *SOURCES)
        self.assertEqual(report["action"],"saved")
        self.assertEqual(checked["action"],"checked")
        self.assertTrue(report["next_command"].startswith("./companyagents doctor --directory "))
        self.assertTrue(checked["next_command"].startswith("./companyagents setup --draft "))
        self.assertEqual(checked["verification"],"draft_preview_and_exports")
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

    def test_changed_route_with_same_operation_name_is_detected(self):
        source = self.root / "source.json"
        data = json.loads((ROOT / "examples" / SAMPLES[0]).read_text())
        source.write_text(json.dumps(data))
        self.cli("init", "company.example", "--source", source)
        source.write_text(json.dumps(data, indent=4, sort_keys=True))
        self.assertEqual(self.cli("doctor", "--source", source)["action"], "checked")
        data["paths"]["/replacement"] = data["paths"].pop("/items")
        source.write_text(json.dumps(data))
        self.assertIn("Source 1 differs", self.cli("doctor", "--source", source, expected=2)["error"])

    def test_old_draft_marks_the_limits_of_the_check(self):
        self.check_old_draft(SOURCES)

    def test_old_plan_without_exports_can_still_continue(self):
        self.check_old_draft([])

    def check_old_draft(self, sources):
        self.cli("init","company.example",*sources)
        path=self.draft/planner.DRAFT
        data=json.loads(path.read_text())
        data.pop("source_fingerprints")
        path.write_text(json.dumps(data))
        path=self.draft/planner.PREVIEW
        data=json.loads(path.read_text())
        data["agent"]["protocols"]=[{
            "type":"poppy","access":"session",
            "endpoint":"https://company.example/poppy/conversations",
            "description":"Ask the business about its available services.",
        }]
        path.write_text(json.dumps(data))
        original = path.read_bytes()
        report = self.cli("doctor", *sources)
        self.assertEqual(report["verification"], "inventory_only")
        if sources:
            self.assertNotIn("next_command", report)
            self.assertIn("./companyagents init", report["next_steps"][0])
            self.assertIn("new directory", report["next_steps"][0])
        else:
            self.assertTrue(report["next_command"].startswith("./companyagents setup --draft "))
        self.assertEqual(path.read_bytes(), original)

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
            checked = self.cli("doctor", "--directory", domain, *SOURCES)
            self.assertEqual(checked["candidate_count"], report["candidate_count"])
            self.assertEqual(checked["directory"],domain)
            self.assertEqual(report["discovery_url"], f"https://{domain}/.well-known/ard.json")
            self.assertEqual(report["poppy_manifest_url"], f"https://{domain}/.well-known/poppy.json")
            self.assertEqual(report["candidate_count"], 5)


if __name__ == "__main__":
    unittest.main()
