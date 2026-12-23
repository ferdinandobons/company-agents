"""Exercise command boundaries without contacting a customer, model or business system."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from company_runtime import cli
from company_runtime.cli_common import input_file
from company_runtime.models import Business, Config, Problem
from company_runtime.storage import HOME, STATE, inside, private_dir
from company_runtime.store import Store


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.parser = cli.parser()

    def test_explicit_decisions_and_private_syntax_errors(self):
        marker = "private-test-value"
        for argv in (
            ["-w", "one", "-w", "two", "memory", "--purge-expired"],
            ["--workspace=", "setup", "-"],
            ["-w", " ", "admin", "setup"],
            ["evaluate", "--provider", "deepseek", "--confirm"],
            ["apply", "changes.json", "--sav"],
            ["maintenance", "backup", "save", "--stop"],
            ["readiness", "--check-model", marker],
            ["admin", "serve", "--port", marker],
            ["connector", marker],
            [marker],
        ):
            error = io.StringIO()
            with self.subTest(argv=argv), redirect_stderr(error), self.assertRaises(SystemExit) as exc:
                self.parser.parse_args(argv)
            self.assertEqual(exc.exception.code, 2)
            self.assertNotIn(marker, error.getvalue())
            self.assertIn("--help", error.getvalue())
        self.assertIn("./companyagents --help-all", error.getvalue())

    def test_only_selected_commands_can_infer_the_only_business(self):
        with patch.object(cli, "workspaces", return_value=[{"workspace": "orchard"}]) as find:
            for command in (
                "admin reset",
                "admin serve",
                "admin create",
                "gateway",
                "memory --purge-expired",
                "connector inspect stock",
                "readiness",
                "evaluate",
                "model-session",
                "enable stock",
            ):
                with (
                    self.subTest(command=command),
                    self.assertRaisesRegex(Problem, "Choose a workspace"),
                ):
                    cli.cli(self.parser.parse_args(command.split()))
            find.assert_not_called()
            with patch.object(cli, "Store") as store:
                store.return_value.details.return_value = {"history": []}
                self.assertEqual(cli.cli(self.parser.parse_args(["-w", "orchard", "history"])), [])
                store.assert_called_once_with("orchard")
            with self.assertRaisesRegex(Problem, "all workspaces"):
                cli.cli(self.parser.parse_args(["-w", "orchard", "maintenance", "check", "backup"]))
            find.return_value.append({"workspace": "studio"})
            for command in ("status", "verify", "context", "tools", "admin", "admin open"):
                with (
                    self.subTest(command=command),
                    self.assertRaisesRegex(Problem, "Choose a workspace"),
                ):
                    cli.cli(self.parser.parse_args(command.split()))
            self.assertEqual(find.call_count, 6)

    def test_negative_checks_keep_their_machine_readable_report(self):
        for command, report, code in (
            ("evaluate", {"ok": False}, 1),
            ("evaluate", {"ok": True}, 0),
            ("readiness", {"status": "needs_setup"}, 1),
            ("readiness", {"status": "check_failed"}, 1),
            ("readiness", {"status": "local_only"}, 0),
            ("readiness", {"status": "checks_passed"}, 0),
        ):
            output = io.StringIO()
            with (
                self.subTest(report=report),
                patch.object(sys, "argv", ["companyagents", "-w", "studio", command]),
                patch.object(os, "umask"),
                patch.object(cli, "cli", return_value=report),
                redirect_stdout(output),
            ):
                self.assertEqual(cli.main(), code)
            self.assertEqual(json.loads(output.getvalue()), report)

    def test_json_file_inputs_reject_links_and_a_changed_file(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = root / "example.json"
            data.write_text('{"value":1}')
            self.assertEqual(input_file(data), {"value": 1})
            link = root / "link"
            link.symlink_to(data)
            for path in (root, link, root / "missing"):
                with self.subTest(path=path), self.assertRaises(Problem):
                    input_file(path)
            with patch.object(os, "fstat", return_value=root.stat()), self.assertRaises(Problem):
                input_file(data)

    def test_gemini_handoff_requires_a_separate_reviewed_business_project(self):
        private_dir(STATE)
        with tempfile.TemporaryDirectory(dir=STATE) as folder, tempfile.TemporaryDirectory() as root:
            store = Store("studio", Path(folder))
            store.create(
                Config(
                    business=Business(
                        name="Example Studio",
                        domain="studio.example",
                        runtime_host="agent.studio.example",
                    )
                )
            )
            project = Path(root).resolve()
            (project / ".git" / "objects").mkdir(parents=True)
            another = Path(folder) / "another"
            another.mkdir(mode=0o700)

            def invoke(target, *options):
                args = self.parser.parse_args(
                    ["-w", "studio", "handoff", "--client", "gemini", "--project", str(target), *options]
                )
                with patch.object(cli, "Store", return_value=store):
                    return cli.cli(args)

            for forbidden in (HOME / "docs", another, store.folder, project / ".git" / "objects"):
                with self.subTest(target=forbidden), self.assertRaises(Problem):
                    invoke(forbidden)
            instructions = project / "GEMINI.md"
            # A service account may have no home directory.
            with patch.object(Path, "home", return_value=project / "nonexistent"):
                plan = invoke(project)
            self.assertFalse(instructions.exists())
            self.assertEqual(plan["file"], "GEMINI.md")
            self.assertTrue(invoke(project, "--approve", plan["review_id"])["saved"])
            self.assertEqual(invoke(project)["status"], "already_present")
            self.assertIn("./companyagents -w studio", instructions.read_text())
            self.assertEqual([path.name for path in project.glob("*.md")], ["GEMINI.md"])

    def test_aliases_to_private_data_do_not_bypass_the_boundary(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            private = root / "Private"
            private.mkdir()
            alias = root / "link"
            alias.symlink_to(private, target_is_directory=True)
            self.assertTrue(inside(private, private))
            self.assertTrue(inside(alias / "not-created", private))
            if (root / "PRIVATE").exists():
                self.assertTrue(inside(root / "PRIVATE" / "subfolder", private))
            self.assertFalse(inside(root / "Private project", private))
