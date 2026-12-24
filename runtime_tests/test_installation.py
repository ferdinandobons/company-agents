"""First install, optional host services, updates and the business project handoff."""

from __future__ import annotations

import json
import secrets
import shutil
import stat
import subprocess
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

from company_runtime import (
    cli,
    guidance,
    hosting,
    language,
    model_access,
    onboarding,
    owner,
    preparation,
    services,
)
from company_runtime.handoff import handoff
from company_runtime.models import Problem
from company_runtime.storage import HOME, STATE, private_dir
from company_runtime.store import Store

BASE = {"domain": "studio.example", "name": "Example Studio", "runtime_host": "agent.studio.example"}


def bundle_contents(directory: Path) -> dict[Path, bytes]:
    return {f.relative_to(directory): f.read_bytes() for f in directory.rglob("*") if f.is_file()}


class Installation(unittest.TestCase):
    def test_owner_prompt_and_everyday_guide_match_the_installed_steps(self):
        setup = (HOME / "SETUP.md").read_text()
        instructions = (HOME / "AGENTS.md").read_text()
        for n, stage in enumerate(guidance.STAGES, 1):
            self.assertIn(f"## {n}. {stage['name']}", setup)
        for phrase in (
            "inspect TOOL",
            "setup -",
            "admin plan",
            "docs/maintenance.md",
            "handoff --client",
        ):
            self.assertIn(phrase, instructions)
        for name in ("AGENTS.md", "CLAUDE.md"):
            rules = (HOME / name).read_text()
            self.assertIn("`./companyagents`", rules)
            self.assertIn("SETUP.md", rules)
            self.assertNotIn("proposal-schema", rules)
        self.assertIn("AGENTS.md", (HOME / "CLAUDE.md").read_text())
        self.assertIn("future changes", (HOME / "PROMPT.txt").read_text())

    def setUp(self):
        private_dir(STATE)
        folder = tempfile.TemporaryDirectory(dir=STATE)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = Store("studio", self.root)
        request = onboarding.setup(
            self.store,
            onboarding.Setup.model_validate(
                {
                    **BASE,
                    "tasks": [
                        {"template": "opening_hours", "answer": "Weekdays, 8 am to 6 pm London time."},
                        {"template": "leave_message"},
                    ],
                }
            ),
        )
        preparation.review(
            self.store,
            request["request"],
            preparation.Review(action="approve", version=request["version"]),
        )
        project = tempfile.TemporaryDirectory(prefix="Client project ")
        self.addCleanup(project.cleanup)
        self.project = Path(project.name).resolve()

    def test_guide_shows_progress_without_exposing_owner_or_marking_public(self):
        outline = guidance.guide(None)
        self.assertEqual([s["phase"] for s in outline["stages"]], [f"{i}/8" for i in range(1, 9)])
        self.assertNotIn("observed", outline)
        with self.assertRaises(Problem):
            guidance.guide(None, 9)
        before = guidance.guide(self.store, 6)
        self.assertFalse(before["observed"]["admin_account"])
        self.assertTrue(before["observed"]["private_registration"].endswith("admin setup"))
        secret = secrets.token_urlsafe(24)
        owner.create(self.store, "owner@example.com", secret)
        after = guidance.guide(self.store)
        self.assertTrue(after["observed"]["admin_account"])
        self.assertEqual(after["public_access"], "unverified")
        self.assertNotIn(secret, str(after))
        self.assertNotIn("owner@example.com", str(after))
        self.assertNotIn("admin setup", str(after["stages"][5]["commands"]))
        self.assertTrue(after["stages"][-1]["commands"][-1].endswith("handoff"))
        self.assertEqual(after["observed"]["revision"], before["observed"]["revision"])
        self.assertIn("opening_hours", after["observed"]["customer_tools"])
        plan = after["observed"]["conversation_plan"]
        self.assertEqual(plan["verify"], "./companyagents -w studio verify")
        self.assertEqual(plan["revision"], after["observed"]["revision"])
        self.assertEqual(plan["guide"], "docs/conversations.md")
        self.assertNotIn("Weekdays", str(plan))
        self.assertNotIn("conversation_plan", before["observed"])
        for phase in (3, 4, 5, 8):
            self.assertEqual(guidance.guide(self.store, phase)["observed"]["conversation_plan"], plan)

    def test_plan_groups_similar_tools_and_skips_paused_or_disabled_ones(self):
        snapshot = self.store.read()
        message = snapshot.config.find("leave_message")
        for key in ("ask_delivery", "ask_sales", "ask_support"):
            clone = message.model_copy(deep=True, update={"id": key})
            snapshot.config.capabilities.append(clone)
        snapshot.config.find("ask_sales").paused = True
        snapshot.config.find("ask_support").enabled = False
        plan = preparation.conversation_plan(snapshot)
        self.assertEqual(plan["test_separately"], [["leave_message", "ask_delivery"]])
        self.assertEqual(plan["services"][-1]["effect"], "staff_review")
        self.assertNotIn("ask_sales", str(plan))
        self.assertNotIn("ask_support", str(plan))

    def test_installer_rejects_an_invalid_download_before_extraction(self):
        folder = self.project / "scripts"
        folder.mkdir()
        script = folder / "bootstrap-uv"
        shutil.copyfile(HOME / "scripts/bootstrap-uv", script)
        fake = folder / "curl"
        fake.write_text(
            '#!/bin/sh\nwhile [ "$1" != --output ]; do shift; done\nprintf \'invalid\' > "$2"\n'
        )
        fake.chmod(0o700)
        proc = subprocess.run(
            ["/bin/sh", script],
            cwd=self.project,
            env={"PATH": str(folder) + ":/usr/bin:/bin"},
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("SHA-256", proc.stderr)
        self.assertEqual(list((self.project / ".company-tools").iterdir()), [])

    def test_instructions_are_reviewed_scoped_and_repeatable(self):
        with chdir(self.store.folder):
            relative = handoff(
                self.store, "codex", project=self.project.relative_to(self.store.folder, walk_up=True)
            )
        self.assertEqual(
            relative["review_id"], handoff(self.store, "codex", project=self.project)["review_id"]
        )
        for client, filename in (("codex", "AGENTS.md"), ("claude", "CLAUDE.md")):
            path = self.project / filename
            existing = b"# Existing\r\n\r\nOther rules.\r\n" if client == "codex" else b""
            if existing:
                path.write_bytes(existing)
                path.chmod(0o640)
            args = {"project": self.project, "location": "production"}
            plan = handoff(self.store, client, **args)
            self.assertEqual(path.exists(), bool(existing))
            self.assertFalse(plan["saved"])
            self.assertNotIn("Other rules", json.dumps(plan))
            self.assertNotIn(str(self.root), json.dumps(plan))
            self.assertIn("studio.example", plan["instruction"])
            self.assertIn("./companyagents -w studio`", plan["instruction"])
            self.assertIn("docs/maintenance.md", plan["instruction"])
            with self.assertRaises(Problem):
                handoff(self.store, client, **args, approval="not reviewed")
            result = handoff(self.store, client, **args, approval=plan["review_id"])
            self.assertTrue(result["saved"])
            self.assertTrue(path.read_bytes().startswith(existing))
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640 if existing else 0o600)
            if existing:
                self.assertNotIn(b"\n", path.read_bytes().replace(b"\r\n", b""))
            again = handoff(self.store, client, **args)
            self.assertEqual(again["status"], "already_present")
            self.assertEqual(path.read_text().count("### Company Agents"), 1)
            with self.assertRaises(Problem):
                handoff(self.store, client, project=self.project, location="different")

    def test_refresh_previous_launcher_only_after_exact_review(self):
        path = self.project / "CLAUDE.md"
        args = {"project": self.project, "location": "production"}
        body = handoff(self.store, "claude", **args)["instruction"].replace("\n", "\r\n").encode()
        previous = body.replace(b"./companyagents -w ", b"./company -w ")
        left, right = b"# Other guidance\r\n\r\n", b"\r\n\r\nKeep this.\r\n"
        path.write_bytes(left + previous + right)
        path.chmod(0o640)
        plan = handoff(self.store, "claude", **args)
        self.assertEqual(plan["change"], "refresh_launcher")
        self.assertEqual(path.read_bytes(), left + previous + right)
        path.write_bytes(left + previous + right + b"Changed.\r\n")
        with self.assertRaises(Problem):
            handoff(self.store, "claude", **args, approval=plan["review_id"])
        for unsafe in (previous + right + previous, previous.replace(b"hours", b"custom")):
            path.write_bytes(left + unsafe + right)
            with self.assertRaises(Problem):
                handoff(self.store, "claude", **args)
        path.write_bytes(left + previous + right)
        handoff(self.store, "claude", **args, approval=plan["review_id"])
        self.assertEqual(path.read_bytes(), left + body + right)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)
        self.assertEqual(handoff(self.store, "claude", **args)["status"], "already_present")

    def test_existing_installations_survive_the_project_rename(self):
        path = self.project / "AGENTS.md"
        plan = handoff(self.store, "codex", project=self.project)
        old = (
            plan["instruction"]
            .replace("Company Agents", "Company Agent")
            .replace("/company-agents/", "/company-agent/")
        )
        path.write_text(old)
        self.assertEqual(handoff(self.store, "codex", project=self.project)["status"], "already_present")
        self.assertEqual(path.read_text(), old)
        self.bundle()
        unit = self.root / "plan/company-studio-customer.service"
        unit.write_text(unit.read_text().replace("Company Agents", "Company Agent"))
        self.assertEqual(self.reuse()["reused_revision"], 2)

    def test_changed_instructions_and_linked_files_are_preserved(self):
        path = self.project / "AGENTS.md"
        original = handoff(self.store, "codex", project=self.project)
        path.write_text("New rules")
        with self.assertRaises(Problem):
            handoff(self.store, "codex", project=self.project, approval=original["review_id"])
        self.assertEqual(path.read_text(), "New rules")
        (self.project / "CLAUDE.md").symlink_to(path)
        with self.assertRaises(Problem):
            handoff(self.store, "claude", project=self.project)
        with self.assertRaises(Problem):
            handoff(self.store, "other", project=self.project)
        self.assertEqual(handoff(self.store, "other")["status"], "suggested")
        with self.assertRaises(Problem):
            handoff(self.store, "codex", project=HOME)
        with self.assertRaises(Problem):
            handoff(self.store, "codex", location="production\nextra instructions")

    def bundle(self, *options, folder="plan", expose=True):
        target = self.root / folder
        selected = ["--expose", "opening_hours"] if expose else []
        args = cli.parser().parse_args(
            [
                "-w",
                "studio",
                "hosting",
                "--bundle",
                str(target),
                "--service-user",
                "company-agents",
                *selected,
                *options,
            ]
        )
        with patch.object(language, "endpoint", return_value=self.store.folder / "model.sock"):
            return services.generate(self.store, hosting.plan(self.store, args), args)

    def test_static_site_only_gets_public_discovery_documents(self):
        result = self.bundle("--poppy", "--poppy-client", "https://assistant.example/client")
        directory = self.root / "plan"
        documents = bundle_contents(directory / "website")
        self.assertCountEqual(
            result["static_files"],
            [
                f"website/.well-known/{name}.json"
                for name in ("agent-card", "poppy", "ai-catalog", "ard")
            ],
        )
        self.assertCountEqual(["website/" + str(path) for path in documents], result["static_files"])
        for path, body in documents.items():
            self.assertEqual(json.loads(body), result["discovery"]["primary_files"]["/" + str(path)])
            for private in (b"assistant.example/client", b"selection.json", b"leave_message"):
                self.assertNotIn(private, body)
        self.assertEqual(
            documents[Path(".well-known/ai-catalog.json")], documents[Path(".well-known/ard.json")]
        )
        self.assertEqual(
            json.loads(documents[Path(".well-known/poppy.json")])["organization"]["domain"],
            "studio.example",
        )
        # A previous export is never trusted as input to a new one.
        original = documents[Path(".well-known/agent-card.json")]
        (directory / "website/.well-known/agent-card.json").write_text("stale")
        self.reuse("plan", "--bundle", str(self.root / "next"))
        self.assertEqual((self.root / "next/website/.well-known/agent-card.json").read_bytes(), original)

    def test_website_export_uses_only_fixed_paths(self):
        with self.assertRaises(Problem):
            services._website_files({"discovery": {"primary_files": {"/../selection.json": {}}}})
        result = self.bundle("--agent-path", "sales")
        self.assertEqual(result["static_files"], [])
        self.assertFalse((self.root / "plan/website").exists())

    def test_default_bundle_has_one_public_reader_and_no_admin_or_credential(self):
        result = self.bundle()
        self.assertFalse(result["published"])
        self.assertEqual(result["public_tools"][0]["id"], "opening_hours")
        self.assertEqual(len(result["public_tools"]), 1)
        self.assertCountEqual(
            result["files"],
            [
                "studio.example.nginx",
                "agent.studio.example.nginx",
                "company-studio-customer.service",
                "selection.json",
            ],
        )
        body = (self.root / "plan/company-studio-customer.service").read_text()
        self.assertIn('"--revision" "2"', body)
        self.assertIn("COMPANY_AGENT_SERVICE_MODE=1", body)
        self.assertNotIn("credential", body.lower())
        self.assertNotIn("leave_message", body)
        self.assertNotIn("admin.", (self.root / "plan/studio.example.nginx").read_text())
        with self.assertRaises(Problem):
            self.bundle()
        for options in (
            ["--include-admin"],
            ["--service-user", "root"],
            ["--questions", "deepseek"],
            ["--model", "example"],
            ["--questions", "local", "--model", "example", "--limit", "1", "--model-port", "8124"],
        ):
            with self.assertRaises(Problem):
                self.bundle(*options, folder="other")
        with self.assertRaises(Problem):
            self.bundle(expose=False, folder="other")
        self.assertFalse((self.root / "other").exists())

    def reuse(self, source="plan", *options):
        flags = cli.parser().parse_args(
            ["-w", "studio", "hosting", "--reuse", str(self.root / source), *options]
        )
        plan = hosting.plan(self.store, flags)
        if not flags.bundle:
            return plan
        with patch.object(language, "endpoint", return_value=self.store.folder / "model.sock"):
            return services.generate(self.store, plan, flags)

    def test_reuse_keeps_new_service_files_outside_old_website(self):
        self.bundle()
        original = self.root / "plan"
        alias = self.root / "public"
        alias.symlink_to(original / "website", target_is_directory=True)
        before = bundle_contents(original)
        for parent in (original, original / "website", alias, alias / ".well-known"):
            with self.subTest(path=parent), self.assertRaisesRegex(Problem, "outside"):
                self.reuse("plan", "--bundle", str(parent / "next"))
        self.assertEqual(bundle_contents(original), before)

    def test_reuse_keeps_the_launch_command_after_an_answer_update(self):
        self.bundle()
        change = onboarding.setup(
            self.store,
            onboarding.Setup.model_validate(
                {
                    "domain": BASE["domain"],
                    "revision": 2,
                    "tasks": [{"template": "opening_hours", "answer": "Weekdays until 7 pm."}],
                }
            ),
        )
        self.assertEqual(change["service_effect"], "live")
        preparation.review(
            self.store,
            change["request"],
            preparation.Review(action="approve", version=change["version"]),
        )
        result = self.reuse("plan", "--bundle", str(self.root / "updated"))
        self.assertEqual((result["revision"], result["service_revision"]), (3, 2))
        self.assertEqual(result["changed_service_files"], [])
        self.assertEqual(self.reuse("updated")["reused_revision"], 2)
        self.assertEqual(
            (self.root / "plan/company-studio-customer.service").read_bytes(),
            (self.root / "updated/company-studio-customer.service").read_bytes(),
        )

    def test_reuse_keeps_public_scope_when_other_tools_are_added(self):
        self.bundle("--poppy", "--poppy-client", "https://assistant.example/client", "--port", "9224")
        previous = self.root / "plan"
        initial = self.reuse()
        self.assertEqual(initial["reused_revision"], 2)
        first_files = bundle_contents(previous)
        changes = onboarding.setup(
            self.store,
            onboarding.Setup.model_validate(
                {
                    "domain": BASE["domain"],
                    "revision": 2,
                    "tasks": [
                        {"template": "opening_hours", "answer": "Weekdays until 7 pm."},
                        {"template": "locations", "answer": "West entrance."},
                    ],
                }
            ),
        )
        self.assertEqual(self.reuse()["revision"], 2)
        preparation.review(
            self.store,
            changes["request"],
            preparation.Review(action="approve", version=changes["version"]),
        )
        new = self.root / "next"
        result = self.reuse("plan", "--bundle", str(new))
        self.assertEqual((result["reused_revision"], result["revision"]), (2, 3))
        self.assertEqual(result["changed_service_files"], ["company-studio-customer.service"])
        self.assertEqual([x["id"] for x in result["public_tools"]], ["opening_hours"])
        self.assertFalse(result["published"])
        settings = self.reuse("next")["selection_record"]
        self.assertEqual(settings["selection"], initial["selection_record"]["selection"])
        self.assertEqual(settings["selection"]["port"], 9224)
        self.assertEqual(settings["selection"]["poppy_client"], ["https://assistant.example/client"])
        self.assertEqual(first_files, bundle_contents(previous))
        self.assertNotIn("West entrance", (new / "selection.json").read_text())

    def test_reuse_never_merges_overrides_or_accepts_a_changed_business_or_file(self):
        self.bundle("--questions", "deepseek", "--limit", "3", "--key-source", "credential")
        for flag, value in (
            ("--expose", "leave_message"),
            ("--port", "8124"),
            ("--questions", "off"),
            ("--limit", "5"),
        ):
            with self.assertRaises(Problem):
                self.reuse("plan", flag, value)
        self.assertEqual(self.reuse()["selection_record"]["selection"]["limit"], 3)
        prior = self.store
        self.store = Store("studio", self.root / "other")
        new = onboarding.setup(
            self.store,
            onboarding.Setup.model_validate(
                {"domain": "other.example", "tasks": [{"template": "opening_hours", "answer": "Daily."}]}
            ),
        )
        preparation.review(
            self.store, new["request"], preparation.Review(action="approve", version=new["version"])
        )
        with self.assertRaisesRegex(Problem, "this business"):
            self.reuse()
        self.store = prior
        record = self.root / "plan" / "selection.json"
        record.write_text(record.read_text().replace('"limit": 3', '"limit": 6'))
        with self.assertRaisesRegex(Problem, "changed"):
            self.reuse()
        relocated = record.rename(self.root / "moved.json")
        record.symlink_to(relocated)
        with self.assertRaises(Problem):
            self.reuse()

    def test_admin_local_and_remote_services_are_explicit(self):
        secret = secrets.token_urlsafe(25)
        owner.create(self.store, "owner@example.com", secret)
        result = self.bundle(
            "--questions", "local", "--model", "local/one", "--limit", "3", "--include-admin"
        )
        self.assertIn("admin.studio.example.nginx", result["files"])
        self.assertIn("company-studio-admin.service", result["files"])
        self.assertNotIn(secret.encode(), b"".join(bundle_contents(self.root / "plan").values()))
        local = (self.root / "plan/company-studio-model.service").read_text()
        self.assertIn('"--model" "local/one"', local)
        customer = (self.root / "plan/company-studio-customer.service").read_text()
        self.assertIn('"--limit" "3" "--model" "local/one" "--model-port" "11434"', customer)
        self.assertNotIn("LoadCredential", local)
        same = self.reuse("plan", "--bundle", str(self.root / "comparison"))
        self.assertEqual(same["changed_service_files"], [])
        self.assertEqual(same["cumulative_limit"], 3)
        self.assertTrue(same["admin_included"])
        paid = ["--questions", "deepseek", "--limit", "1"]
        with self.assertRaises(Problem):
            self.bundle(*paid, "--key-source", "saved", folder="missing")
        result = self.bundle(*paid, "--key-source", "credential", folder="remote")
        remote = (self.root / "remote/company-studio-model.service").read_text()
        self.assertIn("LoadCredentialEncrypted=deepseek:" + result["encrypted_credential"], remote)
        self.assertNotIn("API_KEY", remote)
        self.assertFalse(result["admin_included"])
        model_access.used(self.store, remote=True, reserve=1)
        self.assertTrue(self.reuse("remote")["service_allowance"]["exhausted"])
        with self.assertRaises(Problem):
            self.bundle(*paid, "--key-source", "credential", folder="used")
        self.assertFalse((self.root / "used").exists())
