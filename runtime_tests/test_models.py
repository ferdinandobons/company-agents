"""Model boundaries. No hosted services, API keys or personal information are needed."""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import tempfile
import threading
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from company_runtime import language, model_access, onboarding, preparation, providers
from company_runtime.exchange import Exposure
from company_runtime.models import Problem
from company_runtime.protocols import a2a
from company_runtime.storage import HOME, STATE, private_dir
from company_runtime.store import Store

MODEL = "local-example"
QUESTION = "Please ask the team whether delivery is possible"
SELECTION = {"tool": "leave_message", "inputs": {"message": "whether delivery is possible"}}


def completion(model, selection):
    return {
        "model": model,
        "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(selection)}}],
        "usage": {"prompt_tokens": 42, "completion_tokens": 12},
    }


class ModelFlow(unittest.TestCase):
    def setUp(self):
        private_dir(STATE)
        folder = tempfile.TemporaryDirectory(dir=STATE)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = Store("example-studio", self.root / "workspaces")
        job = onboarding.setup(
            self.store,
            onboarding.Setup.model_validate(
                {
                    "name": "Example Studio",
                    "domain": "studio.example",
                    "tasks": [
                        {"template": "leave_message"},
                        {"template": "opening_hours", "answer": "Weekdays only."},
                    ],
                }
            ),
        )
        preparation.review(
            self.store, job["request"], preparation.Review(action="approve", version=job["version"])
        )

    def test_private_references_in_questions_never_reach_the_model(self):
        agent = language.Agent(
            self.store, providers.DeepSeek(secrets.token_hex(18)), service=True, limit=1
        )
        with patch.object(providers.DeepSeek, "_request") as send:
            for value in ("op_" + "a" * 40, "cnv_" + "b" * 48, "OK-" + "C" * 16):
                with self.subTest(value=value), self.assertRaisesRegex(Problem, "private references"):
                    agent.ask(language.Question(question="Look up " + value, confirm_paid=True))
            send.assert_not_called()
        self.assertEqual(agent.status()["remaining"], 1)

    def test_live_question_accepts_private_edits_during_inference_and_honors_revocation(self):
        agent = language.Agent(self.store, providers.DeepSeek("fictional-test-credential"), limit=3)
        initial = self.store.read()
        form = language.Question(
            question=QUESTION,
            confirm_paid=True,
            service_revision=initial.service_revision,
            allowed_tools=["leave_message"],
        )

        def finish(_payload):
            change = self.store.read()
            if change.config.local_model:
                change.config.find("leave_message").enabled = False
            else:
                change.config.local_model = "local-example"
            self.store.save(change)
            return completion(providers.MODEL, SELECTION)

        with patch.object(providers.DeepSeek, "_request", side_effect=finish) as calls:
            self.assertEqual(agent.ask(form)["status"], "preview")
            with self.assertRaises(Problem):
                agent.ask(form.model_copy(update={"revision": initial.revision}))
            self.assertEqual(calls.call_count, 1)
            for _ in range(2):
                with self.assertRaises(Problem) as failure:
                    agent.ask(form)
                self.assertEqual(failure.exception.status, 409)
            self.assertEqual(calls.call_count, 2)

    def test_mcp_question_follows_content_edits_but_keeps_explicit_pins_and_revocation(self):
        agent = language.Agent(self.store, providers.DeepSeek("fictional-test-credential"), limit=3)
        question = language.Question(question=QUESTION, confirm_paid=True)
        original = self.store.read()

        def finish(_payload):
            change = self.store.read()
            if change.config.local_model:
                change.config.find("leave_message").enabled = False
            else:
                change.config.local_model = "local-example"
            self.store.save(change)
            return completion(providers.MODEL, SELECTION)

        with (
            patch.object(language, "query", side_effect=lambda _, form: agent.ask(form)),
            patch.object(providers.DeepSeek, "_request", side_effect=finish) as calls,
        ):
            self.assertEqual(language.guest_preview(self.store, question)["status"], "preview")
            with self.assertRaises(Problem):
                language.guest_preview(
                    self.store, question.model_copy(update={"revision": original.revision})
                )
            self.assertEqual(calls.call_count, 1)
            with self.assertRaises(Problem) as failure:
                language.guest_preview(self.store, question)
            self.assertEqual(failure.exception.status, 409)
            with self.assertRaises(Problem):
                language.guest_preview(
                    self.store,
                    question.model_copy(update={"service_revision": original.service_revision}),
                )
            self.assertEqual(calls.call_count, 2)

    def test_session_change_before_inference_costs_no_attempt(self):
        agent = language.Agent(self.store, providers.Local("other", 11434), limit=1, service=True)
        form = language.RouteOnly(
            question=QUESTION, expected_provider="local", expected_model="reviewed"
        )
        with patch.object(providers.Local, "_request") as send, self.assertRaises(Problem) as failure:
            agent.ask(form)
        send.assert_not_called()
        self.assertEqual(failure.exception.status, 409)
        self.assertEqual(agent.status()["remaining"], 1)

    def test_reviewed_local_service_rejects_a_different_inference_port(self):
        policy = language.ServicePolicy.selected("local", MODEL, 4, 11500)
        form = language.RouteOnly(question=QUESTION, expected_provider="local", expected_service=policy)
        replacement = language.Agent(self.store, providers.Local(MODEL, 11434), limit=4, service=True)
        with patch.object(providers.Local, "_request") as send, self.assertRaises(Problem) as failure:
            replacement.ask(form)
        self.assertEqual(failure.exception.status, 409)
        send.assert_not_called()
        self.assertEqual(replacement.status()["remaining"], 4)

    def test_gateway_requires_the_approved_service_even_if_the_broker_changes(self):
        policy = language.ServicePolicy.selected("deepseek", None, 1)
        scope = Exposure.select(
            self.store.read(), ["leave_message"], True, "deepseek", model_service=policy
        )
        approved = language.Agent(
            self.store, providers.DeepSeek(secrets.token_hex(18)), service=True, limit=1
        )

        def message():
            return {
                "message": {
                    "messageId": str(uuid.uuid4()),
                    "role": "ROLE_USER",
                    "parts": [{"text": QUESTION}],
                }
            }

        def session(first, actual):
            def invoke(store, form=None):
                return first.status() if form is None else actual.ask(form)

            return patch.object(language, "query", side_effect=invoke)

        response = completion(providers.MODEL, SELECTION)
        with patch.object(providers.DeepSeek, "_request", return_value=response) as send:
            # A matching status can be stale by the time the request arrives at the broker.
            for service, limit in [(False, 1), (True, 2)]:
                replacement = language.Agent(
                    self.store, providers.DeepSeek(secrets.token_hex(18)), service=service, limit=limit
                )
                for swap_after_status in [False, True]:
                    with (
                        self.subTest(service=service, swap=swap_after_status),
                        session(approved if swap_after_status else replacement, replacement),
                        self.assertRaises(Problem) as failure,
                    ):
                        a2a(self.store, scope, message(), "A2A")
                    self.assertEqual(failure.exception.status, 409)
                    send.assert_not_called()
                    self.assertEqual(approved.status()["remaining"], 1)

            with session(approved, approved):
                a2a(self.store, scope, message(), "A2A")
                with self.assertRaises(Problem) as exhausted:
                    a2a(self.store, scope, message(), "A2A")
                self.assertEqual(exhausted.exception.status, 429)
            self.assertEqual(approved.status()["remaining"], 0)
            send.assert_called_once()

    def test_service_allowance_survives_restarts_and_counts_failed_requests(self):
        q = language.Question(question=QUESTION, confirm_paid=True, expected_provider="deepseek")

        def start(limit):
            return language.Agent(
                self.store, providers.DeepSeek(secrets.token_hex(18)), service=True, limit=limit
            )

        with patch.object(
            providers.DeepSeek, "_request", side_effect=providers.Unavailable("test failure")
        ):
            with self.assertRaises(providers.Unavailable):
                start(1).ask(q)
        with patch.object(
            providers.DeepSeek, "_request", return_value=completion(providers.MODEL, SELECTION)
        ) as send:
            self.assertEqual(start(1).status()["remaining"], 0)
            with self.assertRaises(Problem):
                start(1).ask(q)
            send.assert_not_called()
            self.assertEqual(start(2).ask(q)["remaining"], 0)
            self.assertEqual(model_access.used(self.store, remote=True), 2)
            self.assertEqual(model_access.used(self.store, remote=False), 0)
        with self.assertRaises(Problem):
            language.serve(self.store, provider="deepseek", service=True, limit=1)
        with self.assertRaises(Problem):
            language.serve(self.store, provider="deepseek", service=True, key_source="saved")

    def test_saved_key_is_private_scoped_and_excluded_from_all_status_responses(self):
        one, two = secrets.token_hex(21), secrets.token_hex(21)
        with patch("sys.stdin.isatty", return_value=False):
            with self.assertRaises(Problem):
                model_access.manage(self.store, "save")
        model_access.write_key(self.store, one, replace=False)
        path = self.store.folder / model_access.FILENAME
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(model_access.read_key(self.store), one)
        for data in [
            model_access.manage(self.store, "status"),
            self.store.details(),
            onboarding.workspace(self.store),
            self.store.read().model_dump(),
        ]:
            self.assertNotIn(one, json.dumps(data))
        with self.assertRaises(Problem):
            model_access.write_key(self.store, two, replace=False)
        self.assertEqual(model_access.read_key(self.store), one)
        model_access.write_key(self.store, two, replace=True)
        self.assertEqual(model_access.read_key(self.store), two)
        path.chmod(0o644)
        with self.assertRaises(Problem):
            model_access.read_key(self.store)
        path.chmod(0o600)
        with (
            patch("sys.stdin.isatty", return_value=True),
            patch("builtins.input", return_value="REMOVE"),
        ):
            self.assertFalse(model_access.manage(self.store, "remove")["saved"])
        other = self.root / "other"
        other.write_text(one)
        path.symlink_to(other)
        with self.assertRaises(Problem):
            model_access.write_key(self.store, two, replace=True)
        self.assertEqual(other.read_text(), one)
        with patch.dict(os.environ, {"CREDENTIALS_DIRECTORY": str(self.root)}):
            (self.root / "deepseek").write_text(one + "\n")
            self.assertEqual(model_access.system_credential(), one)

    def test_service_handles_parallel_questions_with_one_allowance(self):
        count = language.SERVICE_WORKERS
        entered = threading.Barrier(count + 1, timeout=10)
        resume = threading.Event()
        transcripts = []

        def fake(payload=None):
            if not payload:
                return {"data": [{"id": MODEL}]}
            supplied = json.loads(payload["messages"][1]["content"])
            transcripts.append(supplied)
            entered.wait()
            self.assertTrue(resume.wait(10))
            phrase = supplied["question"]
            answer = completion(MODEL, {"tool": "leave_message", "inputs": {"message": phrase}})
            answer["usage"]["prompt_tokens"] = int(phrase.split()[-1])
            return answer

        def send(i):
            return language.query(
                self.store,
                language.Question(
                    question=f"Question {i}",
                    active_tool="leave_message",
                    missing=["message"],
                    allowed_tools=["leave_message"],
                    expected_provider="local",
                ),
            )

        with (
            patch.object(providers.Local, "_request", side_effect=fake),
            ThreadPoolExecutor(max_workers=count + 1) as pool,
        ):
            server = pool.submit(
                language.serve, self.store, limit=count, provider="local", model=MODEL, service=True
            )
            try:
                until = time.monotonic() + 10
                while not language.connected(self.store):
                    if server.done():
                        server.result()
                    self.assertLess(time.monotonic(), until)
                    time.sleep(0.02)
                self.assertEqual(language.query(self.store)["remaining"], count)
                jobs = [pool.submit(send, i + 1) for i in range(count)]
                entered.wait()
                with self.assertRaises(Problem) as busy:
                    send(count + 1)
                self.assertEqual(busy.exception.status, 429)
                resume.set()
                results = [job.result(timeout=10) for job in jobs]
                for i, item in enumerate(results, 1):
                    self.assertEqual(item["inputs"], {"message": f"Question {i}"})
                    self.assertEqual(item["usage"]["input"], i)
                with self.assertRaises(Problem) as empty:
                    send(count + 1)
                self.assertEqual(empty.exception.status, 429)
                self.assertEqual(len(transcripts), count)
                for info in transcripts:
                    self.assertEqual(info["draft"], {"tool": "leave_message", "missing": ["message"]})
                    self.assertEqual(set(info), {"tools", "question", "draft"})
                    self.assertNotIn("opening_hours", str(info))
                self.assertEqual(model_access.used(self.store, remote=False), count)
            finally:
                resume.set()
                entered.abort()
                until = time.monotonic() + 10
                while not server.done():
                    try:
                        language.stop(self.store)
                        break
                    except Problem as exc:
                        if exc.status not in (429, 503) or time.monotonic() > until:
                            raise
                        time.sleep(0.03)
                server.result(timeout=10)

    def test_draft_metadata_must_match_the_active_public_tool(self):
        with patch.object(providers.DeepSeek, "_request") as network:
            agent = language.Agent(self.store, providers.DeepSeek("fictional-test-credential"), limit=2)
            for name, missing in [("opening_hours", []), ("leave_message", ["private_record"])]:
                with self.assertRaises(Problem):
                    agent.ask(
                        language.Question(
                            question=QUESTION,
                            active_tool=name,
                            missing=missing,
                            confirm_paid=True,
                            allowed_tools=["leave_message"],
                        )
                    )
            network.assert_not_called()

    def test_paid_consent_and_no_model_writes(self):
        with patch.object(
            providers.DeepSeek, "_request", return_value=completion(providers.MODEL, SELECTION)
        ) as send:
            agent = language.Agent(self.store, providers.DeepSeek("fictional-test-credential"), limit=1)
            for form in (
                {"question": QUESTION},
                {"question": QUESTION, "confirm_paid": True, "expected_provider": "local"},
                {"question": "Email me at hello@studio.example", "confirm_paid": True},
                {"question": QUESTION, "confirm_paid": True, "revision": 88},
            ):
                with self.assertRaises(Problem):
                    agent.ask(language.Question.model_validate(form))
            send.assert_not_called()
            query = language.Question(
                question=QUESTION,
                confirm_paid=True,
                expected_provider="deepseek",
                allowed_tools=["leave_message"],
            )
            result = agent.ask(query)
            self.assertEqual(result["status"], "preview")
            self.assertEqual(result["inputs"], SELECTION["inputs"])
            self.assertEqual(result["remaining"], 0)
            sent = json.dumps(send.call_args.args[0])
            self.assertIn("leave_message", sent)
            for value in (
                "Weekdays only",
                "opening_hours",
                "fictional-test-credential",
                "studio.example",
                "customer records",
            ):
                self.assertNotIn(value, sent)
            self.assertFalse(self.store.inbox())
            with self.assertRaises(Problem):
                agent.ask(query)
            self.assertEqual(send.call_count, 1)

    def test_model_cannot_add_fields_approve_or_select_an_unpublished_tool(self):
        for proposal in (
            {"tool": "opening_hours", "inputs": {}},
            {"tool": "leave_message", "inputs": {"message": "invented"}},
            {**SELECTION, "approved": True},
            {**SELECTION, "continue_draft": True},
            {"confirm": "OK-EXAMPLE"},
            {"tool": "leave_message", "inputs": {"message": QUESTION, "request_id": "other"}},
        ):
            result = language._preview(self.store, 2, QUESTION, json.dumps(proposal), ["leave_message"])
            self.assertEqual(result["status"], "needs_details")
            self.assertNotIn("Weekdays", str(result))
        self.assertEqual(self.store.inbox(), [])

    def test_local_provider_never_accepts_a_remote_address(self):
        for name, port in (("https://example.test", 8000), ("bad\nname", 8000), (MODEL, 65536)):
            with self.assertRaises(providers.Unavailable):
                providers.Local(name, port)
        with patch.object(providers.Local, "_request", return_value={"data": []}):
            with self.assertRaises(providers.Unavailable):
                providers.Local(MODEL, 8080).check_model()

    def test_local_session_routes_a_real_request_then_confirmation_works_offline(self):
        exchanges = []

        class ModelServer(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def answer(self, obj):
                payload = json.dumps(obj).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def do_GET(self):
                exchanges.append((self.path, self.headers.get("Authorization")))
                self.answer({"data": [{"id": MODEL}]})

            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                exchanges.append((self.path, self.headers.get("Authorization"), data))
                self.answer(completion(MODEL, SELECTION))

        service = ThreadingHTTPServer(("127.0.0.1", 0), ModelServer)
        self.addCleanup(service.server_close)
        threading.Thread(target=service.serve_forever, daemon=True).start()
        self.addCleanup(service.shutdown)
        command = [
            str(HOME / "companyagents"),
            "-w",
            self.store.key,
            "model-session",
            "--provider",
            "local",
            "--model",
            MODEL,
            "--port",
            str(service.server_port),
            "--limit",
            "1",
        ]
        process = subprocess.Popen(
            command,
            env={
                "HOME": str(self.root),
                "PATH": os.environ["PATH"],
                "COMPANY_AGENT_HOME": str(self.root),
            },
            cwd=self.root,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )

        def finish():
            if process.poll() is None:
                process.terminate()
            process.communicate(timeout=6)

        self.addCleanup(finish)
        until = time.monotonic() + 10
        while not language.connected(self.store):
            if process.poll() is not None:
                self.fail("Local model session failed. " + process.stderr.read()[:200])
            if time.monotonic() > until:
                self.fail("The model failed to start.")
            time.sleep(0.03)
        self.assertFalse(language.query(self.store)["remote"])
        scope = Exposure.select(self.store.read(), ["leave_message"], True, "local")

        def text(value, context=None):
            data = {"messageId": uuid.uuid4().hex, "role": "ROLE_USER", "parts": [{"text": value}]}
            if context:
                data["contextId"] = context
            return {"message": data}

        request = text(QUESTION)
        offer = a2a(self.store, scope, request, "A2A")["message"]
        self.assertEqual(offer["metadata"]["status"], "awaiting_confirmation")
        self.assertEqual(a2a(self.store, scope, request, "A2A")["message"], offer)
        self.assertEqual(language.query(self.store)["remaining"], 0)
        self.assertEqual(exchanges[0], ("/v1/models", None))
        self.assertEqual(exchanges[1][:2], ("/v1/chat/completions", None))
        self.assertNotIn("opening_hours", str(exchanges))
        self.assertEqual(len(exchanges), 2)
        language.stop(self.store)
        process.wait(timeout=5)
        self.assertEqual(process.returncode, 0)
        self.assertFalse(language.connected(self.store))
        confirm = text("Confirm " + offer["metadata"]["confirmation"], offer["contextId"])
        receipt = a2a(self.store, scope, confirm, "A2A")["message"]["metadata"]
        self.assertEqual(receipt["status"], "pending")
        self.assertEqual(len(self.store.inbox()), 1)
        self.assertEqual(len(exchanges), 2)
