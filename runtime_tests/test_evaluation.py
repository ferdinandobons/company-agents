"""Fictional questions only. No provider, network or adapter is needed for these tests."""

import json
import os
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from company_runtime import connectors, language, onboarding, preparation, providers, runtime
from company_runtime.evaluation import evaluate
from company_runtime.models import Config, Connected, ConnectedField, MemoryPolicy, Problem
from company_runtime.storage import HOME, STATE, private_dir
from company_runtime.store import Store

EXAMPLE = HOME / "examples/evaluation.json"


def suite(*steps):
    return {"tools": ["opening_hours", "request_rental"], "cases": [{"turns": list(steps)}]}


class Evaluation(unittest.TestCase):
    def setUp(self):
        private_dir(STATE)
        folder = tempfile.TemporaryDirectory(dir=STATE)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = Store("example", self.root / "workspaces")
        job = onboarding.setup(
            self.store,
            onboarding.Setup.model_validate(
                {
                    "name": "Example Studio",
                    "domain": "studio.example",
                    "tasks": [
                        {"template": "request_rental"},
                        {"template": "opening_hours", "answer": "Weekdays only."},
                    ],
                }
            ),
        )
        preparation.review(
            self.store, job["request"], preparation.Review(action="approve", version=job["version"])
        )

    def test_examples_are_offline_and_do_not_save_conversations(self):
        original = self.store.file.read_bytes()
        with patch.object(language, "query") as provider:
            smoke = evaluate(self.store)
            result = evaluate(self.store, json.loads(EXAMPLE.read_text()))
        provider.assert_not_called()
        self.assertTrue(smoke["ok"], smoke)
        self.assertTrue(result["ok"], result)
        self.assertEqual(len(result["turns"]), 7)
        self.assertEqual(result["business_calls"], 0)
        self.assertEqual(result["model_attempts"], 0)
        self.assertEqual(result["untested_tools"], [])
        self.assertFalse(result["model_tested"])
        self.assertEqual(self.store.file.read_bytes(), original)
        self.assertNotIn("2027-05-04", json.dumps(result))

    def test_enabled_action_never_calls_an_adapter_even_with_complete_inputs(self):
        cap = Connected.model_validate(
            {
                "kind": "connected",
                "id": "print_labels",
                "name": "Print labels",
                "enabled": True,
                "description": "Print a label.",
                "build": "a" * 64,
                "connector": "press",
                "mode": "action",
                "fields": [{"key": "copies", "label": "Copies", "format": "quantity", "example": "3"}],
                "outputs": ["count"],
            }
        )
        store = Store("printing", self.root / "workspaces")
        store._initialize(Config(business=self.store.read().config.business, capabilities=[cap]))
        with patch.object(connectors, "preview") as preview, patch.object(language, "query") as model:
            result = evaluate(store)
        self.assertTrue(result["ok"], result)
        self.assertEqual(len(result["turns"]), 3)
        preview.assert_not_called()
        model.assert_not_called()

    def test_location_answers_complete_the_right_service_with_a_locations_faq_enabled(self):
        workshop = Connected(
            kind="connected",
            id="reserve_workshop",
            name="Reserve seats",
            enabled=True,
            description="Reserve seats in a workshop.",
            build="a" * 64,
            connector="lab",
            mode="action",
            fields=[
                ConnectedField(
                    key="location", label="Location", example="East", choices=["East", "West"]
                )
            ],
            outputs=["location"],
        )
        job = onboarding.setup(
            self.store,
            onboarding.Setup.model_validate(
                {
                    "domain": "studio.example",
                    "revision": self.store.read().revision,
                    "tasks": [
                        {"template": "locations", "answer": "Head office in East."},
                        {
                            "template": "request_appointment",
                            "fields": ["service", "time", "date", "location"],
                        },
                        {
                            "template": "request_rental",
                            "fields": ["item", "quantity", "start_date", "end_date", "pickup_location"],
                        },
                        {
                            "capability": workshop.model_copy(update={"enabled": False}),
                            "tests": [{"inputs": {"location": "East"}}],
                        },
                    ],
                }
            ),
        )
        preparation.review(
            self.store, job["request"], preparation.Review(action="approve", version=job["version"])
        )
        cases = []
        selections = {
            "request_appointment": ("location", "Location: West"),
            "request_rental": ("pickup_location", "Pickup location: West"),
            workshop.id: ("location", "location = West"),
        }
        for tool, (field, reply) in selections.items():
            cases.append(
                {
                    "turns": [
                        {"text": tool, "tool": tool},
                        {"text": reply, "tool": tool, "inputs": {field: "West"}},
                        {"text": "Where are your locations?", "tool": "locations"},
                    ]
                }
            )
        cases.append(
            {
                "turns": [
                    {"text": workshop.id, "tool": workshop.id},
                    {
                        "text": "Location: North",
                        "tool": workshop.id,
                        "missing": ["location"],
                        "clarify": True,
                    },
                    {"text": "West", "tool": workshop.id, "inputs": {"location": "West"}},
                ]
            }
        )
        with patch.object(connectors, "preview") as preview, patch.object(language, "query") as model:
            report = evaluate(self.store, {"tools": [*selections, "locations"], "cases": cases})
        self.assertTrue(report["ok"], report)
        preview.assert_not_called()
        model.assert_not_called()

    def test_model_cannot_mix_access_levels_or_adapter_builds(self):
        names = ["inventory", "account", "order", "receipt"]
        caps = [
            Connected(
                id=name,
                name=name,
                description="Read sample data.",
                kind="connected",
                connector="press",
                build=build * 64,
                mode="read",
                fields=[],
                outputs=["count"],
                access=level,
                enabled=True,
            )
            for name, level, build in zip(
                names,
                ["guest", "verified_contact", "signed_in", "signed_in"],
                ["a", "a", "a", "b"],
                strict=True,
            )
        ]
        store = Store("protected", self.root / "workspaces")
        store._initialize(Config(business=self.store.read().config.business, capabilities=caps))
        self.assertTrue(evaluate(store)["ok"])
        data = suite({"text": "Tell me the total", "tool": "order"})
        with patch.object(language, "query") as provider:
            for other in ("inventory", "account", "receipt"):
                data["tools"] = ["order", other]
                with self.subTest(other=other), self.assertRaisesRegex(Problem, "access level"):
                    evaluate(store, data, provider="local", limit=1)
            provider.assert_not_called()

    def test_mismatch_skips_dependent_steps_and_keeps_other_cases_independent(self):
        data = suite(
            {"text": "request_rental", "tool": "request_rental"},
            {"text": "two", "tool": "request_rental", "inputs": {"quantity": "1"}},
            {"text": "Please rent one", "tool": "request_rental"},
        )
        data["cases"].append({"turns": [{"text": "two", "tool": None}]})
        result = evaluate(self.store, data)
        self.assertFalse(result["ok"])
        self.assertEqual(result["skipped_turns"], 1)
        self.assertEqual(result["failed_cases"], 1)
        self.assertEqual(result["turns"][1]["mismatch"], ["inputs"])
        self.assertIsNone(result["turns"][2]["selected"])
        self.assertEqual(result["untested_tools"], ["opening_hours"])

    def test_ambiguous_dates_require_a_label_even_after_an_unrelated_change(self):
        first = {"start_date": "2027-01-03"}
        revised = {"quantity": "3"}
        data = suite(
            {"text": "request_rental", "tool": "request_rental"},
            {"text": "start_date: 2027-01-03", "tool": "request_rental", "inputs": first},
            {
                "text": "end_date: 2027-01-08",
                "tool": "request_rental",
                "inputs": {**first, "end_date": "2027-01-08"},
            },
            {
                "text": "2027-01-05",
                "tool": "request_rental",
                "clarify": True,
                "missing": ["start_date", "end_date"],
            },
            {"text": "just 3", "tool": "request_rental", "inputs": revised},
            {
                "text": "end_date: 2027-01-05",
                "tool": "request_rental",
                "inputs": {**revised, "end_date": "2027-01-05"},
                "missing": ["start_date", "item"],
            },
        )
        result = evaluate(self.store, data)
        self.assertTrue(result["ok"], result)

    def test_invalid_quantity_edit_removes_the_previous_value_on_later_turns(self):
        data = suite(
            {"text": "request_rental", "tool": "request_rental"},
            {"text": "two", "tool": "request_rental", "inputs": {"quantity": "2"}},
            {"text": "quantity: 0", "tool": "request_rental", "clarify": True, "missing": ["quantity"]},
            {
                "text": "item: Projector",
                "tool": "request_rental",
                "inputs": {"item": "Projector"},
                "missing": ["quantity", "start_date", "end_date"],
            },
        )
        result = evaluate(self.store, data)
        self.assertTrue(result["ok"], result)
        self.assertEqual(len(result["turns"]), 4)

    def test_requires_explicit_provider_budget_and_paid_approval_before_any_call(self):
        data = suite({"text": "Until when?", "tool": "opening_hours"})
        with patch.object(language, "query") as provider:
            for options in (
                {"provider": "deepseek", "limit": 2},
                {"provider": "deepseek", "confirm_paid": True},
                {"provider": "local", "limit": 1, "confirm_paid": True},
                {"provider": "local", "limit": 0},
                {"provider": "local", "limit": 101},
                {"provider": "local", "limit": True},
                {"provider": "off", "confirm_paid": True},
            ):
                with self.subTest(options=options), self.assertRaises(Problem):
                    evaluate(self.store, data, **options)
            with self.assertRaises(Problem):
                evaluate(self.store, provider="local", limit=1)
            provider.assert_not_called()

    def test_checks_every_case_before_any_model_call(self):
        question = {"text": "Until when?", "tool": "opening_hours"}
        with patch.object(language, "query") as provider:
            for bad in (
                {"text": "private@example.test", "tool": None},
                {"text": "Expect a match", "tool": "missing"},
                {"text": "Just one", "tool": "request_rental", "inputs": {"quantity": "0"}},
                {"text": "Rent", "tool": "request_rental", "missing": []},
                {"text": "Until when?", "tool": "opening_hours", "inputs": {"foo": "bar"}},
                {"text": "Example", "tool": None, "clarify": True},
                {"text": "Example", "tool": "opening_hours", "confirm": True},
            ):
                with self.subTest(bad=bad), self.assertRaises(Problem):
                    evaluate(self.store, suite(question, bad), provider="local", limit=2)
            provider.assert_not_called()

    def test_counts_model_attempts_separately_and_never_sends_expected_values(self):
        calls = []

        def fake(store, form=None):
            if form is None:
                return {"remote": True}
            calls.append(form)
            return {"tool": "request_rental", "inputs": {"item": "Sample"}}

        data = suite(
            {"text": "Opening hours", "tool": "opening_hours"},
            {"text": "Can you arrange Sample?", "tool": "request_rental", "inputs": {"item": "Other"}},
        )
        with patch.object(language, "query", side_effect=fake):
            result = evaluate(self.store, data, provider="deepseek", limit=1, confirm_paid=True)
        self.assertFalse(result["ok"])
        self.assertEqual(result["model_attempts"], 1)
        self.assertEqual([t["source"] for t in result["turns"]], ["rules", "model"])
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].confirm_paid)
        self.assertEqual(calls[0].expected_provider, "deepseek")
        self.assertEqual(calls[0].allowed_tools, ["opening_hours", "request_rental"])
        self.assertNotIn("Other", calls[0].model_dump_json())
        self.assertNotIn("Other", json.dumps(result))
        self.assertNotIn("Sample", json.dumps(result))

    def test_real_model_router_keeps_examples_and_prior_values_out_of_the_prompt(self):
        provider = providers.Local("fictional", 11434)
        agent = language.Agent(self.store, provider, limit=1)
        fields = {"item": "Example speaker"}
        data = suite(
            {"text": "request_rental", "tool": "request_rental"},
            {"text": "item: Example speaker", "tool": "request_rental", "inputs": fields},
            {"text": "What time can I visit?", "tool": "opening_hours"},
        )
        reply = {
            "model": "fictional",
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"content": json.dumps({"tool": "opening_hours", "inputs": {}})},
                }
            ],
            "usage": {"prompt_tokens": 12, "completion_tokens": 9},
        }

        def query(store, form=None):
            return agent.ask(form) if form else agent.status()

        with (
            patch.object(language, "query", side_effect=query),
            patch.object(provider, "_request", return_value=reply) as send,
        ):
            result = evaluate(self.store, data, provider="local", limit=1)
        self.assertTrue(result["ok"], result)
        self.assertEqual(send.call_count, 1)
        payload = send.call_args.args[0]
        self.assertNotIn("Example speaker", json.dumps(payload))
        self.assertNotIn("Weekdays only.", json.dumps(payload))
        question = json.loads(payload["messages"][-1]["content"])
        self.assertEqual(question["draft"]["tool"], "request_rental")
        self.assertEqual(set(question["draft"]["missing"]), {"quantity", "start_date", "end_date"})

    def test_model_carries_only_mapped_fields_to_a_quote_after_a_clear_reference(self):
        store = Store("rental", self.root / "workspaces")
        common = {
            "enabled": True,
            "kind": "connected",
            "connector": "rentals",
            "build": "b" * 64,
            "outputs": ["total"],
            "description": "Fictional rental service.",
        }
        item = ConnectedField(key="item", label="Item", example="Sample")
        stock = Connected(
            id="stock",
            name="Available stock",
            mode="read",
            **common,
            fields=[item, ConnectedField(key="units", label="Units", format="quantity", example="2")],
        )
        quote = Connected(
            id="quote",
            name="Get a price",
            mode="action",
            **common,
            fields=[item, ConnectedField(key="count", label="Count", format="quantity", example="2")],
            memory=MemoryPolicy(carry_from={"stock": {"count": "units"}}),
        )
        store._initialize(
            Config(business=self.store.read().config.business, capabilities=[stock, quote])
        )
        agent = language.Agent(store, providers.Local("fictional", 11434), limit=2)

        def query(store, form=None):
            return agent.ask(form) if form else agent.status()

        for resume in (True, False):
            selection = {"tool": "quote", "inputs": {}, "continue_draft": resume}
            response = {
                "model": "fictional",
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(selection)}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 9},
            }
            data = suite(
                {"text": "stock", "tool": "stock"},
                {"text": "item: Projector", "tool": "stock", "inputs": {"item": "Projector"}},
                {"text": "two", "tool": "stock", "inputs": {"item": "Projector", "units": "2"}},
                {
                    "text": "How much for those?" if resume else "Give me a new quote.",
                    "tool": "quote",
                    "inputs": {"count": "2"} if resume else {},
                    "missing": ["item"] if resume else ["item", "count"],
                },
            )
            data["tools"] = ["stock", "quote"]
            with (
                self.subTest(resume=resume),
                patch.object(language, "query", side_effect=query),
                patch.object(agent.provider, "_request", return_value=response) as send,
                patch.object(connectors, "preview") as preview,
            ):
                report = evaluate(store, data, provider="local", limit=1)
            preview.assert_not_called()
            self.assertTrue(report["ok"], report)
            self.assertEqual(report["model_attempts"], 1)
            messages = send.call_args.args[0]["messages"]
            self.assertIn("continue_draft", messages[0]["content"])
            self.assertNotIn("Projector", json.dumps(messages))

    def test_private_socket_roundtrip_routes_without_reading_answers(self):
        client, server = socket.socketpair()
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        client.settimeout(3)
        agent = language.Agent(self.store, providers.Local("fictional", 11434), limit=1)
        reply = {
            "model": "fictional",
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"content": json.dumps({"tool": "opening_hours", "inputs": {}})},
                }
            ],
            "usage": {"prompt_tokens": 12, "completion_tokens": 9},
        }

        def exchange(store, packet):
            language._write(client, packet)
            self.assertTrue(language._handle(agent, server))
            return language._read(client)

        self.assertNotIn("route_only", language.Question.model_json_schema()["properties"])
        with (
            patch.object(language, "_request", side_effect=exchange),
            patch.object(agent.provider, "_request", return_value=reply),
            patch.object(runtime, "answer") as read,
        ):
            result = evaluate(
                self.store,
                suite({"text": "Until when?", "tool": "opening_hours"}),
                provider="local",
                limit=1,
            )
        read.assert_not_called()
        self.assertTrue(result["ok"], result)

    def test_no_match_is_distinct_from_rejected_replies_and_rule_fallback(self):
        def run(raw):
            def query(store, form=None):
                if form is None:
                    return {"remote": False}
                self.assertIsInstance(form, language.RouteOnly)
                return language._preview(
                    store, form.revision, form.question, raw, form.allowed_tools, route_only=True
                )

            with patch.object(language, "query", side_effect=query):
                return evaluate(self.store, json.loads(EXAMPLE.read_text()), provider="local", limit=3)

        for raw in (
            "invalid!",
            '{"tool":null,"inputs":{"item":"unexpected"}}',
        ):
            result = run(raw)
            self.assertFalse(result["ok"], result)
            self.assertFalse(result["model_tested"])
            self.assertEqual(result["failed_cases"], 2)
            self.assertEqual(result["turns"][1]["source"], "fallback")
            self.assertIn("invalid_model_reply", result["turns"][1]["mismatch"])
        invented = run('{"tool":"request_rental","inputs":{"quantity":"1"}}')
        self.assertFalse(invented["ok"])
        self.assertEqual(invented["turns"][1]["source"], "rejected")
        self.assertIn("discarded_fields", invented["turns"][1]["mismatch"])
        declined = run('{"tool":null,"inputs":{}}')
        self.assertFalse(declined["ok"])
        self.assertFalse(declined["model_tested"])
        self.assertEqual(declined["failed_cases"], 1)
        self.assertEqual(declined["turns"][1]["mismatch"], ["model_missed_tool"])
        self.assertEqual(declined["turns"][-1]["mismatch"], [])

    def test_report_distinguishes_omitted_tools(self):
        data = suite({"text": "opening_hours", "tool": "opening_hours"})
        data["tools"] = ["opening_hours"]
        report = evaluate(self.store, data)
        self.assertEqual(report["excluded_tools"], ["request_rental"])
        self.assertEqual(report["untested_tools"], [])

    def test_rejects_stale_results(self):
        old = self.store.read()
        changed = old.model_copy(update={"revision": old.revision + 1})
        with (
            patch.object(self.store, "read", side_effect=[old, changed]),
            self.assertRaisesRegex(Problem, "Settings changed"),
        ):
            evaluate(self.store)

    def test_provider_change_or_limit_stops_before_another_inference(self):
        step = {"text": "What time can I visit?", "tool": "opening_hours"}
        calls = []

        def fake(store, form=None):
            if form is None:
                return {"remote": False}
            calls.append(form)
            return {"tool": "opening_hours", "inputs": {}}

        with patch.object(language, "query", side_effect=fake):
            with self.assertRaisesRegex(Problem, "attempts so far: 0"):
                evaluate(self.store, suite(step), provider="deepseek", limit=1, confirm_paid=True)
            with self.assertRaisesRegex(Problem, "attempts so far: 1"):
                evaluate(self.store, suite(step, step), provider="local", limit=1)
        self.assertEqual(len(calls), 1)
        self.assertFalse(calls[0].confirm_paid)

    def test_model_mode_cannot_pass_on_exact_names_alone(self):
        data = suite({"text": "opening_hours", "tool": "opening_hours"})
        with patch.object(language, "query") as provider:
            result = evaluate(self.store, data, provider="local", limit=1)
        self.assertFalse(result["ok"])
        self.assertEqual(result["model_attempts"], 0)
        provider.assert_not_called()

    def test_cli_exit_codes_for_success_mismatch_and_invalid_input(self):
        command = [str(HOME / "companyagents"), "-w", "example", "evaluate", "-"]
        for code, data in (
            (0, json.loads(EXAMPLE.read_text())),
            (1, suite({"text": "opening_hours", "tool": "request_rental"})),
            (2, {}),
        ):
            with self.subTest(code=code):
                result = subprocess.run(
                    command,
                    input=json.dumps(data),
                    text=True,
                    capture_output=True,
                    env={
                        "PATH": os.environ.get("PATH", os.defpath),
                        "COMPANY_AGENT_HOME": str(self.root),
                        "COMPANY_AGENT_SERVICE_MODE": "1",
                        "UV_OFFLINE": "1",
                    },
                    timeout=20,
                )
                self.assertEqual(result.returncode, code, result.stderr)
                if code < 2:
                    self.assertEqual(json.loads(result.stdout)["ok"], code == 0)
