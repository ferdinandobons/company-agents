"""Rehearse a software upgrade and recovery without changing live data."""

import json
import os
import secrets
import socket
import sqlite3
import stat
import subprocess
import tempfile
import unittest
from contextlib import chdir, closing
from pathlib import Path
from unittest.mock import patch

from company_runtime import maintenance, model_access, onboarding, owner, preparation, storage, store
from company_runtime.migrations import VERSION
from company_runtime.models import Problem
from company_runtime.storage import HOME


class Maintenance(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.live = self.base / "running"
        self.copy = self.base / "before the update"
        self.dest = self.base / "recovered"
        for module in (storage, store, maintenance):
            self.enterContext(patch.object(module, "STATE", self.live))
        self.business = store.Store("shop", self.live / "workspaces")
        proposal = onboarding.setup(
            self.business,
            onboarding.Setup.model_validate(
                {
                    "domain": "shop.example",
                    "name": "Example Studio",
                    "tasks": [{"template": "opening_hours", "answer": "Weekdays only."}],
                }
            ),
        )
        preparation.review(
            self.business,
            proposal["request"],
            preparation.Review(action="approve", version=proposal["version"]),
        )

    def save(self):
        return maintenance.run("backup", self.copy, stopped=True)

    def cli(self, *args, error=False):
        result = subprocess.run(
            [HOME / "companyagents", *args],
            env={
                "PATH": os.defpath,
                "COMPANY_AGENT_HOME": str(self.live),
                "COMPANY_AGENT_SERVICE_MODE": "1",
            },
            capture_output=True,
            text=True,
            timeout=90,
        )
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        output = result.stderr if error else result.stdout
        self.assertNotIn(str(self.live), output)
        self.assertNotIn("fictional-key", output)
        self.assertNotIn("owner@example.com", output)
        self.assertNotIn("Weekdays only", output)
        return json.loads(output)

    def test_backup_check_and_recover_all_workspaces_through_cli(self):
        onboarding.setup(
            store.Store("unused", self.live / "workspaces"),
            onboarding.Setup.model_validate({"name": "Second Shop", "domain": "second.example"}),
        )
        owner.create(self.business, "owner@example.com", secrets.token_urlsafe(24))
        model_access.used(self.business, remote=False, reserve=3)
        with owner.advertise(self.business, 12345):
            with self.assertRaises(Problem):
                self.save()
        key = self.business.folder / "deepseek.key"
        key.touch(mode=0o600)
        key.write_bytes(b"fictional-key")
        source = self.business.file.read_bytes()
        self.cli("-w", "shop", "maintenance", "backup", self.copy, "--stopped", error=True)
        self.cli("maintenance", "backup", self.copy, error=True)
        self.assertFalse(self.copy.exists())
        result = self.cli("maintenance", "backup", self.copy, "--stopped")
        self.assertTrue(result["contains_key_files"])
        self.assertEqual(result["status"], "backed_up")
        self.assertFalse(result["encrypted_by_application"])
        checked = self.cli("maintenance", "check", self.copy)
        self.assertEqual(checked["status"], "checked")
        self.assertEqual(
            [row["local_tools"] for row in checked["workspaces"]], ["passed", "none_enabled"]
        )
        self.cli("maintenance", "recover", self.copy, self.dest, error=True)
        self.assertFalse(self.dest.exists())
        recovered = self.cli("maintenance", "recover", self.copy, self.dest, "--stopped")
        self.assertEqual(recovered["workspaces"], result["workspaces"])
        self.assertEqual(recovered["status"], "recovered")
        for root in (self.copy, self.dest):
            for file in (root, *root.rglob("*")):
                self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o700 if file.is_dir() else 0o600)
        for directory in (self.copy / "data", self.dest):
            folder = directory / "workspaces" / "shop"
            self.assertEqual((folder / "data.sqlite").read_bytes(), source)
            self.assertEqual((folder / key.name).read_bytes(), key.read_bytes())
            self.assertFalse((folder / "admin-local.port").exists())
        self.assertEqual(source, self.business.file.read_bytes())
        self.assertFalse(list(self.base.glob(".company-maintenance-*")))

    def test_candidate_code_migrates_only_a_disposable_copy_of_version_six(self):
        with closing(sqlite3.connect(self.business.file)) as db:
            db.executescript(
                "DROP TABLE release_checks; "
                "ALTER TABLE versions DROP COLUMN service_revision; "
                "ALTER TABLE operations DROP COLUMN resolved_at; "
                "ALTER TABLE operations DROP COLUMN last_check; "
                "DROP TABLE saved_requests; DROP TABLE preferences; "
                "ALTER TABLE operations DROP COLUMN customer; PRAGMA user_version=6;"
            )
        original = self.business.file.read_bytes()
        self.assertEqual(self.save()["workspaces"][0]["database_version"], 6)
        check = maintenance.run("check", self.copy)
        self.assertEqual(check["workspaces"][0]["database_version"], VERSION)
        self.assertEqual(self.business.file.read_bytes(), original)
        self.assertEqual((self.copy / "data/workspaces/shop/data.sqlite").read_bytes(), original)

    def test_future_database_cannot_pass_rehearsal(self):
        with closing(sqlite3.connect(self.business.file)) as db:
            db.execute("PRAGMA user_version=9999")
        self.save()
        with self.assertRaisesRegex(Problem, "isolated copy"):
            maintenance.run("check", self.copy)
        self.assertFalse(list(self.base.glob(".company-maintenance-*")))

    def test_never_replace_existing_directories_or_write_under_git_or_state(self):
        self.dest.mkdir(0o700)
        target = self.dest / "original"
        target.write_text("unchanged")
        linked = self.base / "linked"
        linked.symlink_to(self.dest)
        repo = self.base / "project"
        repo.mkdir(0o700)
        (repo / ".git").touch()
        shared = self.base / "public"
        shared.mkdir()
        shared.chmod(0o755)
        for bad in (
            self.dest,
            self.live / "new",
            repo / "new",
            linked / "new",
            shared / "new",
            Path("relative"),
        ):
            with self.subTest(path=bad), self.assertRaises(Problem):
                maintenance.run("backup", bad, stopped=True)
        self.save()
        with self.assertRaises(Problem):
            self.save()
        for bad in (self.dest, self.copy / "subdir", self.live, repo / "new", self.live / "nested"):
            with self.subTest(path=bad), self.assertRaises(Problem):
                maintenance.run("recover", self.copy, destination=bad, stopped=True)
        self.assertEqual(target.read_text(), "unchanged")
        alias = self.live.with_name(self.live.name.upper())
        if alias.exists() and alias.samefile(self.live):
            with self.assertRaises(Problem):
                maintenance.run("recover", self.copy, destination=alias / "new", stopped=True)
            self.assertFalse((self.live / "new").exists())

    def test_require_stopped_database_and_clean_workspace(self):
        with self.business.connect(write=True), self.assertRaises(Problem):
            self.save()
        for name in ("data.sqlite-wal", "adapter-test.sock", "unknown"):
            extra = self.business.folder / name
            extra.touch(mode=0o600)
            with self.subTest(name=name), self.assertRaises(Problem):
                self.save()
            extra.unlink()
        self.assertFalse(self.copy.exists())
        self.assertFalse(list(self.base.glob(".company-maintenance-*")))

    def test_reject_unsafe_files_and_corrupt_database(self):
        alias = self.business.folder / "deepseek.key"
        for create_link in (alias.symlink_to, alias.hardlink_to):
            create_link(self.business.file)
            with self.assertRaises(Problem):
                self.save()
            alias.unlink()
        self.business.file.chmod(0o644)
        with self.assertRaises(Problem):
            self.save()
        self.business.file.chmod(0o600)
        self.business.file.write_bytes(b"invalid")
        with self.assertRaises(Problem):
            self.save()
        self.assertFalse(self.copy.exists())

    def test_backup_is_verified_before_running_the_candidate_or_recovering(self):
        self.save()
        file = self.copy / "data/workspaces/shop/data.sqlite"
        with file.open("ab") as stream:
            stream.write(b"changed")
        with patch.object(maintenance, "_local_check") as check:
            with self.assertRaisesRegex(Problem, "manifest"):
                maintenance.run("check", self.copy)
            with self.assertRaisesRegex(Problem, "manifest"):
                maintenance.run("recover", self.copy, destination=self.dest, stopped=True)
            check.assert_not_called()
        self.assertFalse(self.dest.exists())
        self.assertFalse(list(self.base.glob(".company-maintenance-*")))

    def test_validate_the_migrated_data_not_only_a_fresh_verification_database(self):
        original = self.business.file.read_bytes()
        for index, statement in enumerate(
            (
                "DROP TABLE saved_requests",
                "ALTER TABLE operations DROP COLUMN customer",
                "DROP TABLE refresh_rules",
                "ALTER TABLE operations ADD COLUMN future TEXT",
            )
        ):
            with self.subTest(statement=statement):
                copy = self.base / f"malformed-{index}"
                with closing(sqlite3.connect(self.business.file)) as db:
                    db.execute(statement)
                maintenance.run("backup", copy, stopped=True)
                with self.assertRaisesRegex(Problem, "missing or incompatible"):
                    maintenance.run("check", copy)
                self.business.file.write_bytes(original)

    def test_failed_publication_never_leaves_a_partial_copy(self):
        key = self.business.folder / "deepseek.key"
        key.touch(0o600)
        key.write_bytes(b"fictional-key")
        with (
            patch.object(Path, "rename", side_effect=OSError("interrupted")),
            self.assertRaises(Problem),
        ):
            self.save()
        self.assertFalse(self.copy.exists())
        self.save()
        with (
            patch.object(Path, "rename", side_effect=OSError("interrupted")),
            self.assertRaises(Problem),
        ):
            maintenance.run("recover", self.copy, destination=self.dest, stopped=True)
        self.assertFalse(self.dest.exists())
        self.assertFalse(list(self.base.glob(".company-maintenance-*")))

    def test_stale_socket_requires_operator_review_and_is_never_removed(self):
        with chdir(self.business.folder):
            with socket.socket(socket.AF_UNIX) as listener:
                listener.bind("model.sock")
            with self.assertRaisesRegex(Problem, "socket unit"):
                self.save()
            self.assertTrue(Path("model.sock").is_socket())

    def test_partial_admin_tables_cannot_pass_rehearsal(self):
        owner.create(self.business, "owner@example.com", secrets.token_urlsafe(24))
        with closing(sqlite3.connect(self.business.file)) as db:
            db.execute("DROP TABLE admin_passkeys")
        self.save()
        with self.assertRaisesRegex(Problem, "admin account"):
            maintenance.run("check", self.copy)
