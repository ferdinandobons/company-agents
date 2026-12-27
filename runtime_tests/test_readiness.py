"""Exercise the setup handover without needing an account, provider or public host."""

import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from company_runtime import (
    cli,
    connectors,
    guidance,
    hosting,
    language,
    onboarding,
    preparation,
    providers,
    readiness,
    services,
    verification,
    website,
)
from company_runtime.models import Config, Intake, Problem, Question
from company_runtime.storage import HOME, STATE, private_dir
from company_runtime.store import Store, workspaces


def operation(name, mode, access="guest"):
    return {
        "capability": {
            "id": name,
            "kind": "connected",
            "name": name.title(),
            "description": "Check the fictional catalog.",
            "connector": "supply",
            "build": "a" * 64,
            "access": access,
            "mode": mode,
            "fields": [
                {"key": "item", "label": "Item", "example": "Paper"},
                {"key": "count", "label": "Quantity", "format": "quantity", "example": "2"},
            ],
            "outputs": ["count"],
        },
        "tests": [{"inputs": {"item": "Paper", "count": "2"}}],
    }


class Readiness(unittest.TestCase):
    def setUp(self):
        private_dir(STATE)
        directory = tempfile.TemporaryDirectory(dir=STATE)
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.store = Store("supply", self.root / "workspaces")
        self.job = onboarding.setup(
            self.store,
            onboarding.Setup.model_validate(
                {
                    "domain": "supply.example",
                    "tasks": [
                        {"template": "opening_hours", "answer": "Weekdays only."},
                        operation("stock", "read"),
                        operation("reserve", "action"),
                        operation("account", "read", "signed_in"),
                    ],
                }
            ),
        )

    def approve(self):
        preparation.review(
            self.store,
            self.job["request"],
            preparation.Review(action="approve", version=self.job["version"]),
        )

    def cli(self, *args, exit_code=0):
        result = subprocess.run(
            [str(HOME / "companyagents"), "-w", self.store.key, *args],
            env={
                "PATH": os.environ.get("PATH", os.defpath),
                "COMPANY_AGENT_HOME": str(self.root),
                "COMPANY_AGENT_SERVICE_MODE": "1",
                "UV_OFFLINE": "1",
            },
            capture_output=True,
            text=True,
            timeout=50,
        )
        self.assertEqual(result.returncode, exit_code, result.stderr)
        return json.loads(result.stdout)

    def local_pass(self):
        self.approve()
        return patch.object(
            verification,
            "verify",
            return_value={
                "status": "passed",
                "connected_schema_only": ["stock", "reserve", "account"],
                "requires_customer_access": ["account"],
            },
        )

    def test_resume_then_verify_without_adapter_or_model_process(self):
        pending = self.cli()
        self.assertEqual(pending["mode"], "resume")
        self.assertIn(self.job["request"], pending["next"])
        waiting = self.cli("readiness", exit_code=1)
        self.assertEqual(waiting["status"], "needs_setup")
        self.assertEqual(waiting["next"], pending["next"])
        self.approve()
        self.assertEqual(self.cli()["verification"]["command"], "./companyagents -w supply readiness")
        result = self.cli("readiness")
        self.assertEqual(result["status"], "local_only")
        self.assertEqual(result["unresolved_actions"], 0)
        self.assertNotIn("action_review", result)
        self.assertEqual(result["services"]["local_check"], "passed")
        self.assertEqual(result["services"]["requires_customer_access"], ["account"])
        self.assertEqual(result["backend"]["account"]["status"], "requires_customer")
        for area in (result["model"], result["https"], result["backend"]["reserve"]):
            self.assertEqual(area["status"], "not_requested")
        self.assertFalse(self.store.inbox())

    def test_probes_check_only_the_approved_read_and_quote(self):
        with self.local_pass(), patch.object(connectors, "_request") as call:
            specs = [
                cap.model_dump(exclude={"connector", "kind", "enabled", "build"})
                for cap in self.store.read().config.capabilities
                if cap.kind == "connected"
            ]
            catalog = {"protocol": connectors.PROTOCOL, "build": "a" * 64, "operations": specs}
            response = {"status": "answered", "text": "In stock.", "values": {"count": 2}}
            offer = dict(
                response, status="offered", offer_id="private-offer", expires_at=int(time.time()) + 60
            )
            call.side_effect = [
                catalog,
                {"build": "a" * 64, "result": response},
                catalog,
                {"build": "a" * 64, "result": offer},
            ]
            result = readiness.report(self.store, probes=["stock", "reserve"])
            self.assertEqual(
                [x.args[2]["phase"] for x in call.call_args_list],
                ["describe", "read", "describe", "prepare"],
            )
            self.assertEqual(result["backend"]["reserve"]["status"], "offered")
            for value in ("private-offer", "Paper", "In stock."):
                self.assertNotIn(value, str(result))

    def test_open_actions_are_reported_separately_even_after_a_successful_probe(self):
        now = int(time.time())
        with self.local_pass(), patch("time.time", return_value=now):

            def preview(*args):
                # The receipt arrived while the check was running.
                with self.store.connect(write=True) as db:
                    db.executemany(
                        "INSERT INTO operations(reference,operation_id,tool,connector,build,offer,terms,created) "
                        "VALUES (?,?,'reserve','supply',?,'private-offer','{}',?)",
                        [
                            ("receipt-one", "op-one", "a" * 64, now - 60),
                            ("receipt-two", "op-two", "a" * 64, now - 240),
                            ("receipt-three", "op-three", "b" * 64, now - 180),
                        ],
                    )
                return {"status": "offered"}

            with (
                patch.object(connectors, "preview", side_effect=preview),
                patch.object(connectors, "_request") as call,
            ):
                report = readiness.report(self.store, probes=["reserve"])
                self.assertEqual(report["status"], "checks_passed")
                self.assertEqual(report["unresolved_actions"], 3)
                self.assertEqual(report["next"], "./companyagents -w supply operations")
                review = report["action_review"]
                self.assertEqual(review["oldest_seconds"], 240)
                self.assertEqual(review["guest"], 2)
                self.assertEqual(review["configuration_changed"], 1)
                self.assertIn("original business system", " ".join(review["next"]))
                self.assertIn("approval", " ".join(review["next"]))
                self.assertNotIn("receipt-one", json.dumps(report))
                self.assertNotIn("private-offer", json.dumps(report))
                with patch.object(verification, "verify", side_effect=Problem("Check failed")):
                    failed = readiness.report(self.store)
                self.assertEqual(failed["status"], "check_failed")
                self.assertEqual(failed["next"], "./companyagents -w supply verify")
                self.assertEqual(failed["action_review"], review)
                call.assert_not_called()

    def test_all_flags_are_validated_before_external_work(self):
        self.approve()
        with patch.object(connectors, "preview") as preview, patch.object(language, "query") as model:
            for flags in [
                {"probes": ["stock", "stock"]},
                {"probes": ["stock", "account"]},
                {"probes": ["stock", "unknown"]},
                {"probes": ["stock"], "check_model": "deepseek"},
                {"check_model": "local", "confirm_paid": True},
                {"check_site": self.root / "unknown", "probes": ["stock"]},
            ]:
                with self.subTest(flags=flags), self.assertRaises(Problem):
                    readiness.report(self.store, **flags)
            preview.assert_not_called()
            model.assert_not_called()

    def test_inference_has_a_separate_provider_check_and_no_dispatch(self):
        with (
            self.local_pass(),
            patch.object(language, "query") as send,
            patch.object(connectors, "preview") as preview,
        ):
            send.return_value = {"remote": True}
            blocked = readiness.report(self.store, check_model="local")
            self.assertEqual(blocked["status"], "check_failed")
            send.assert_called_once_with(self.store)
            send.side_effect = [
                {"remote": True, "model": "deepseek-flash"},
                {"tool": "opening_hours", "text": "Private content"},
            ]
            report = readiness.report(self.store, check_model="deepseek", confirm_paid=True)
            self.assertEqual(report["status"], "checks_passed")
            form = send.call_args.args[1]
            self.assertIsInstance(form, language.RouteOnly)
            self.assertEqual(form.allowed_tools, ["opening_hours"])
            self.assertTrue(form.confirm_paid)
            self.assertEqual(form.expected_provider, "deepseek")
            self.assertEqual(form.expected_model, "deepseek-flash")
            self.assertNotIn("Private content", str(report))
            send.side_effect = [
                {"remote": False},
                {"status": "needs_details", "tool": "opening_hours", "uncertain": True},
            ]
            miss = readiness.report(self.store, check_model="local")
            self.assertEqual(miss["status"], "check_failed")
            self.assertFalse(miss["model"]["matched_example"])
            self.assertEqual(miss["model"]["reason"], "unexpected_inputs")
            for reply, reason in [
                ({"status": "no_match"}, "no_match"),
                ({"tool": "opening_hours", "inputs": {"key": "invented"}}, "unexpected_inputs"),
            ]:
                send.side_effect = [{"remote": False}, reply]
                mismatch = readiness.report(self.store, check_model="local")
                self.assertEqual(mismatch["status"], "check_failed")
                self.assertEqual(mismatch["model"]["reason"], reason)
                self.assertNotIn("invented", str(mismatch))
            preview.assert_not_called()

    def bundle(self, *extra):
        bundle = self.root / "plan"
        flags = cli.parser().parse_args(
            [
                "-w",
                self.store.key,
                "hosting",
                "--bundle",
                str(bundle),
                "--service-user",
                "company-agents",
                "--expose",
                "opening_hours",
                *extra,
            ]
        )
        with (
            patch.object(connectors, "endpoint", return_value=self.store.folder / "test.sock"),
            patch.object(language, "endpoint", return_value=self.store.folder / "model.sock"),
        ):
            services.generate(self.store, hosting.plan(self.store, flags), flags)
        return bundle

    def test_public_check_reuses_the_reviewed_selection(self):
        with self.local_pass():
            bundle = self.bundle()
            with patch.object(website, "compare") as compare:
                report = readiness.report(self.store, check_site=bundle)
                self.assertEqual(report["https"]["status"], "discovery_matches")
                self.assertIn("/agent/tools", {x.args[1] for x in compare.call_args_list})
                compare.side_effect = Problem("No route")
                failed = readiness.report(self.store, check_site=bundle)
                self.assertEqual(failed["status"], "check_failed")
                self.assertEqual(failed["https"]["status"], "failed")

    def test_outdated_public_selection_blocks_all_external_work(self):
        self.approve()
        bundle = self.bundle(
            "--expose",
            "account",
            "--questions",
            "deepseek",
            "--key-source",
            "credential",
            "--limit",
            "3",
        )
        snapshot = self.store.read()
        snapshot.config.find("account").enabled = False
        self.store.save(snapshot)
        with (
            patch.object(connectors, "preview") as probe,
            patch.object(website, "customer") as site,
            patch.object(language, "query") as model,
            self.assertRaises(Problem),
        ):
            readiness.report(
                self.store,
                probes=["stock"],
                check_site=bundle,
                check_model="deepseek",
                confirm_paid=True,
            )
        probe.assert_not_called()
        site.assert_not_called()
        model.assert_not_called()

    def test_checking_a_deployment_rejects_a_different_local_model(self):
        with self.local_pass(), patch.object(website, "compare"):
            bundle = self.bundle("--questions", "local", "--model", "selected", "--limit", "3")
            with patch.object(
                language, "query", return_value={"remote": False, "model": "other"}
            ) as send:
                report = readiness.report(self.store, check_site=bundle, check_model="local")
                self.assertEqual(report["status"], "check_failed")
                self.assertEqual(report["model"]["status"], "failed")
                send.assert_called_once_with(self.store)

    def test_site_model_check_requires_the_approved_service_and_limit(self):
        with self.local_pass(), patch.object(website, "compare"):
            bundle = self.bundle("--questions", "deepseek", "--key-source", "credential", "--limit", "3")
            session = {"remote": True, "model": providers.MODEL, "limit": 3, "service": True}
            for change in ({"service": False}, {"limit": 4}, {"model": "other"}):
                with (
                    self.subTest(change=change),
                    patch.object(language, "query", return_value={**session, **change}) as send,
                ):
                    report = readiness.report(
                        self.store, check_site=bundle, check_model="deepseek", confirm_paid=True
                    )
                    self.assertEqual(report["model"]["status"], "failed")
                    send.assert_called_once_with(self.store)
            with patch.object(
                language, "query", side_effect=[session, {"tool": "opening_hours"}]
            ) as send:
                report = readiness.report(
                    self.store, check_site=bundle, check_model="deepseek", confirm_paid=True
                )
                self.assertTrue(report["model"]["matched_example"])
                self.assertEqual(send.call_args.args[1].expected_service.limit, 3)

    def test_revision_change_aborts_before_later_probes(self):
        with self.local_pass(), patch.object(connectors, "preview") as probe:
            status = self.store.status()
            probe.return_value = {"status": "answered"}
            with patch.object(self.store, "status", side_effect=[status, {**status, "revision": 99}]):
                with self.assertRaisesRegex(Problem, "changed"):
                    readiness.report(self.store, probes=["stock", "reserve"])
            probe.assert_called_once()

    def test_absent_optional_dashboard_does_not_break_customer_setup(self):
        site = self.root / "static"
        site.mkdir()
        with patch.object(guidance, "__file__", str(self.root / "guidance.py")):
            with self.assertRaisesRegex(Problem, "customer guide"):
                guidance.installation()
            for name in ("guide.css", "webmcp.js"):
                (site / name).touch()
            self.assertEqual(guidance.installation()["dashboard"], "assets_missing")

    def test_missing_database_does_not_look_like_a_new_installation(self):
        tree = self.root / "empty"
        private_dir(tree)
        (tree / ".setup-transient").mkdir()
        self.assertEqual(workspaces(tree), [])
        (tree / "existing").mkdir()
        with patch.object(guidance, "workspaces", side_effect=lambda: workspaces(tree)):
            with self.assertRaisesRegex(Problem, "incomplete"):
                guidance.start(None)

    def test_a_full_catalog_does_not_exhaust_the_gateway_rate_limit(self):
        capabilities = [
            Intake(
                id=f"request_{n}",
                name=f"Service {n}",
                kind="intake",
                enabled=True,
                description="Ask the team.",
                fields=[Question(key="item", label="Item", example="Paper")],
            )
            for n in range(60)
        ]
        store = Store("large", self.root / "workspaces")
        current = store._initialize(
            Config(business=self.store.read().config.business, capabilities=capabilities)
        )
        checked, confirmed = verification.check_http(store, current)
        self.assertEqual(len(checked), 60)
        self.assertEqual(checked, confirmed)
