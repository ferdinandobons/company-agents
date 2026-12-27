"""Customer routes, transport contracts and staff receipts on fictional workspaces."""

from __future__ import annotations

import json
import os
import secrets
import socket
import tempfile
import threading
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from starlette.testclient import TestClient

from company_runtime import cli, gateway, hosting, identity, onboarding, preparation, services, website
from company_runtime.exchange import Exposure
from company_runtime.models import Answer, Decision, Problem
from company_runtime.protocols import AGENT, BASE, CARD, MANIFEST, MIME, SEND
from company_runtime.storage import STATE, private_dir
from company_runtime.store import Store

BASE_URL = "http://127.0.0.1:8124"
ORIGIN = "https://agent.studio.example"
ISSUER = "https://assistant.example/client.json"
JWKS = "https://assistant.example/keys.json"
HOURS = "Weekdays from 9 am to 5 pm London time."
RENTAL = {"item": "Screen", "quantity": "2", "start_date": "2027-01-03", "end_date": "2027-01-08"}


def a2a(part, context=None, mid=None):
    msg = {"role": "ROLE_USER", "messageId": mid or str(uuid.uuid4()), "parts": [part]}
    if context:
        msg["contextId"] = context
    return {"message": msg}


def action(tool, inputs, **kw):
    return a2a({"data": {"tool": tool, "inputs": inputs}}, **kw)


class Gateway(unittest.TestCase):
    def setUp(self):
        private_dir(STATE)
        folder = tempfile.TemporaryDirectory(dir=STATE)
        self.addCleanup(folder.cleanup)
        self.store = Store("studio", Path(folder.name))
        form = onboarding.Setup.model_validate(
            {
                "domain": "studio.example",
                "name": "Example Studio",
                "runtime_host": "agent.studio.example",
                "tasks": [
                    {"template": "opening_hours", "answer": HOURS},
                    {"template": "leave_message"},
                    {"template": "request_rental"},
                ],
            }
        )
        proposed = onboarding.setup(self.store, form)
        preparation.review(
            self.store,
            proposed["request"],
            preparation.Review(action="approve", version=proposed["version"]),
        )
        self.client = self.make_client()

    def make_client(
        self, names=None, accept=True, signed=False, proxy=False, provider="off", clients=()
    ):
        snapshot = self.store.read()
        scope = Exposure.select(snapshot, names or [], accept, provider)
        origin = ORIGIN if proxy else BASE_URL
        api = gateway.Endpoint(
            self.store, scope, snapshot.config.business, origin, proxy, signed, frozenset(clients)
        )
        web = TestClient(
            gateway.build(api),
            base_url=origin,
            headers={"X-Forwarded-Proto": "https"} if proxy else {},
            client=("127.0.0.1", 51311),
        )
        self.addCleanup(web.close)
        return web

    def send(self, body, code=200, client=None, headers=None):
        reply = (client or self.client).post(
            SEND, json=body, headers={"A2A-Version": "1.0", **(headers or {})}
        )
        self.assertEqual(reply.status_code, code, reply.text[:180])
        if code != 200:
            return reply.json()
        self.assertEqual(reply.headers["content-type"], MIME)
        self.assertEqual(reply.json()["message"]["role"], "ROLE_AGENT")
        return reply.json()["message"]

    def test_read_back_discovery_and_detect_an_outdated_public_service(self):
        web = self.make_client(["leave_message"], proxy=True, signed=True)
        requests = []

        def public_get(host, path, mime):
            requests.append((host, path))
            if path == "/.well-known/oauth-protected-resource":
                raise Problem("No OAuth metadata.", 404)
            if path == "/" and host == "studio.example":
                return b'<a href="https://agent.studio.example/agent">For AI assistants</a>'
            response = web.get(path, headers={"Host": host})
            self.assertEqual(response.status_code, 200)
            self.assertIn(response.headers["Content-Type"].split(";")[0], mime)
            return response.content

        def flags(name):
            return cli.parser().parse_args(
                ["hosting", "--expose", name, "--accept-requests", "--poppy", "--check"]
            )

        with patch.object(website, "get", side_effect=public_get):
            report = website.customer(self.store, flags("leave_message"))
            self.assertEqual(report["status"], "discovery_matches")
            self.assertEqual(
                report["homepage_markup"],
                {"guide": "found", "card": "missing", "ard": "missing", "ai-catalog": "missing"},
            )
            self.assertIn(("studio.example", CARD), requests)
            self.assertIn(("agent.studio.example", MANIFEST), requests)
            self.assertIn(("agent.studio.example", "/.well-known/oauth-protected-resource"), requests)
            self.assertNotIn(("studio.example", "/.well-known/oauth-protected-resource"), requests)
            self.assertIn(("agent.studio.example", "/agent/tools"), requests)
            directory = str(self.store.folder.parent / "approved")
            selection = cli.parser().parse_args(
                [
                    "hosting",
                    "--bundle",
                    directory,
                    "--service-user",
                    "company-agents",
                    "--expose",
                    "leave_message",
                    "--accept-requests",
                    "--poppy",
                ]
            )
            services.generate(self.store, hosting.plan(self.store, selection), selection)
            reuse = cli.parser().parse_args(["hosting", "--reuse", directory, "--check"])
            self.assertEqual(website.customer(self.store, reuse), report)
            self.assertNotIn(SEND, [path for host, path in requests])
            with self.assertRaisesRegex(Problem, "differs"):
                website.customer(self.store, flags("request_rental"))
        self.assertEqual(self.store.inbox(), [])

    def test_public_check_does_not_follow_redirects(self):
        with patch.object(website, "PublicConnection") as client:
            conn = client.return_value
            conn.getresponse.return_value.status = 302
            with self.assertRaisesRegex(Problem, "302"):
                website.get("agent.example.org", CARD, "application/json")
            self.assertEqual(conn.request.call_count, 1)
            self.assertEqual(conn.request.call_args.args, ("GET", CARD))
            conn.close.assert_called_once()

    def test_public_views_match_the_pinned_allowlist(self):
        web = self.make_client(accept=False)
        self.assertEqual([skill["id"] for skill in web.get(CARD).json()["skills"]], ["opening_hours"])
        self.assertEqual(web.get(MANIFEST).json()["agent"]["protocols"][0]["endpoint"], BASE_URL + AGENT)
        self.assertEqual(web.get("/agent/tools").json()["tools"][0]["name"], "opening_hours")
        guide = web.get(AGENT)
        self.assertNotIn("<form", guide.text)
        self.assertIn("webmcp.js", guide.text)
        self.assertNotIn("leave_message", guide.text)
        self.assertEqual(
            self.send(a2a({"text": "Opening hours?"}), client=web)["parts"][0]["text"], HOURS
        )
        self.send(action("leave_message", {"message": "Hello"}), 400, web)
        for path in ("/api", "/api/studio/inbox", "/auth/status", "/agent/app.js", BASE, "/docs"):
            self.assertEqual(web.get(path).status_code, 404)
        for path in ("/agent/guide.css", "/agent/webmcp.js"):
            self.assertEqual(web.get(path).status_code, 200)
        with self.assertRaises(Problem):
            self.make_client(["request_rental"], accept=False)

    def test_labelled_replies_belong_to_the_draft_but_new_questions_switch_tools(self):
        client = self.make_client(provider="local")
        questions = ["What are your opening hours?", "Opening hours"]
        with patch("company_runtime.language.query", side_effect=AssertionError("No inference")):
            for question in questions:
                context = self.send(action("leave_message", {}), client=client)["contextId"]
                edited = self.send(a2a({"text": f"Message: {question}"}, context), client=client)
                self.assertEqual(edited["metadata"]["inputs"], {"message": question})
                self.assertEqual(edited["metadata"]["status"], "awaiting_confirmation")
                changed = self.send(a2a({"text": question}, context), client=client)
                self.assertEqual(changed["metadata"]["tool"], "opening_hours")
                self.assertEqual(changed["parts"][0]["text"], HOURS)
                old = {"text": "Confirm " + edited["metadata"]["confirmation"]}
                self.send(a2a(old, context), 409, client)
        descriptions = {s["id"]: s["description"] for s in client.get(CARD).json()["skills"]}
        for key in ("leave_message", "request_rental"):
            self.assertIn(self.store.read().config.find(key).description, descriptions[key])
            self.assertIn("confirmation", descriptions[key])
        self.assertFalse(self.store.inbox())

    def test_same_service_title_requires_a_choice_independent_of_order(self):
        def desk(key):
            return {
                "capability": {
                    "id": key,
                    "kind": "answer",
                    "name": "Pickup hours",
                    "description": f"Hours at the {key} desk.",
                    "answer": f"Hours for {key}.",
                },
                "tests": [{"inputs": {}, "contains": key}],
            }

        proposal = onboarding.setup(
            self.store,
            onboarding.Setup.model_validate(
                {
                    "domain": "studio.example",
                    "revision": self.store.read().revision,
                    "tasks": [desk("east"), desk("west")],
                }
            ),
        )
        preparation.review(
            self.store,
            proposal["request"],
            preparation.Review(action="approve", version=proposal["version"]),
        )
        for _ in range(2):
            client = self.make_client(provider="local")
            with patch("company_runtime.language.query", side_effect=AssertionError("No inference")):
                choice = self.send(a2a({"text": "PICKUP hours"}), client=client)
                self.assertEqual(choice["metadata"]["status"], "needs_details")
                self.assertCountEqual(choice["metadata"]["tools"], ["east", "west"])
                self.assertNotIn("tool", choice["metadata"])
                for key in ("east", "west"):
                    self.assertIn(f"Hours at the {key} desk.", choice["parts"][0]["text"])
                self.assertEqual(
                    self.send(a2a({"text": "west"}, choice["contextId"]), client=client)["metadata"][
                        "tool"
                    ],
                    "west",
                )
                self.assertEqual(
                    self.send(action("east", {}), client=client)["metadata"]["tool"], "east"
                )
                only = self.make_client(["west"])
                self.assertEqual(
                    self.send(a2a({"text": "Pickup hours"}), client=only)["metadata"]["tool"], "west"
                )
            current = self.store.read()
            current.config.capabilities.reverse()
            self.store.save(current)
        plan = preparation.conversation_plan(self.store.read())
        self.assertIn(["east", "west"], plan["test_separately"])
        for report in proposal["reports"]:
            self.assertIn("same title", report["effect"])

    def test_duration_is_not_a_request_for_opening_hours(self):
        client = self.make_client(["request_rental", "opening_hours"], provider="local")
        route = {"tool": "request_rental", "inputs": {"item": "screens", "quantity": "2"}}
        with patch("company_runtime.language.query", side_effect=[{"remote": False}, route]) as model:
            for question in ("Hours?", "What are your hours?", "Office hours"):
                self.assertEqual(
                    self.send(a2a({"text": question}), client=client)["parts"][0]["text"], HOURS
                )
            model.assert_not_called()
            message = self.send(a2a({"text": "I need two screens for 3 hours"}), client=client)
            self.assertEqual(message["metadata"]["tool"], "request_rental")
            self.assertEqual(message["metadata"]["inputs"], route["inputs"])
            self.assertEqual(message["metadata"]["status"], "needs_details")

    def test_two_turn_request_retries_staff_reply_and_removal(self):
        request = action("request_rental", RENTAL)
        preview = self.send(request)
        self.assertEqual(preview, self.send(request))
        self.assertEqual(preview["metadata"]["status"], "awaiting_confirmation")
        self.assertEqual(preview["metadata"]["inputs"], RENTAL)
        summary = preview["metadata"]["customer_summary"]
        self.assertIn("Request a rental", summary)
        self.assertIn("Start date · " + RENTAL["start_date"], summary)
        self.assertIn("Quantity · 2", summary)
        self.assertNotIn(preview["metadata"]["confirmation"], summary)
        self.assertNotIn("{", summary)
        self.assertIn("staff", preview["parts"][0]["text"].lower())
        self.assertIn("Confirm " + preview["metadata"]["confirmation"], preview["parts"][0]["text"])
        self.assertFalse(self.store.inbox())
        context = preview["contextId"]
        confirm = {"text": "Confirm " + preview["metadata"]["confirmation"]}
        self.send(a2a(confirm), 409)
        self.send(
            a2a({"data": {"confirm": preview["metadata"]["confirmation"], "inputs": RENTAL}}, context),
            409,
        )
        # A proposed edit retires the previous code even when validation fails.
        self.send(a2a(confirm, context), 409)
        updated = self.send(action("request_rental", RENTAL, context=context))
        self.assertNotEqual(updated["metadata"]["confirmation"], preview["metadata"]["confirmation"])
        confirm = {"text": "Confirm " + updated["metadata"]["confirmation"]}
        self.assertFalse(self.store.inbox())
        accepted = a2a(confirm, context)
        receipt = self.send(accepted)
        self.assertEqual(receipt["metadata"]["status"], "pending")
        self.assertEqual(receipt, self.send(accepted))
        ref = receipt["metadata"]["reference"]
        self.assertEqual(self.send(a2a(confirm, context))["metadata"]["reference"], ref)
        self.assertEqual(len(self.store.inbox()), 1)
        self.assertEqual(self.store.inbox()[0]["channel"], "A2A")
        self.send(a2a({"text": "Opening hours"}, context, accepted["message"]["messageId"]), 409)
        self.store.decide(ref, Decision(outcome="answered", reply="We can offer delivery."))
        lookup = action("request_status", {"reference": ref})
        status = self.send(lookup)
        self.assertEqual(status["parts"][0]["text"], "We can offer delivery.")
        self.assertNotIn("Screen", str(status))
        self.send(action("request_status", {"reference": ref}), 404, self.make_client(["leave_message"]))
        self.store.erase(ref)
        self.send(accepted, 404)
        self.send(lookup, 404)
        self.assertFalse(self.store.inbox())

    def test_preview_expiry_replacement_and_conflicts(self):
        request = action("leave_message", {"message": "Question one"})
        offer = self.send(request)
        ctx = offer["contextId"]
        self.send(
            action("leave_message", {"message": "Question two"}, mid=request["message"]["messageId"]),
            409,
        )
        second = self.send(action("leave_message", {"message": "Question two"}, context=ctx))
        self.send(a2a({"text": "Confirm " + offer["metadata"]["confirmation"]}, ctx), 409)
        with patch("company_runtime.exchange.time.time", return_value=time.time() + 903):
            self.send(a2a({"text": "Confirm " + second["metadata"]["confirmation"]}, ctx), 409)
        self.assertFalse(self.store.inbox())

    def test_invalid_inputs_cannot_reach_staff(self):
        for fields in (
            {"quantity": "0"},
            {"quantity": "-2"},
            {"quantity": 2},
            {"start_date": "2027-02-01"},
            {"end_date": "2027-02-30"},
            {"item": ""},
            {"internal": "extra"},
        ):
            self.send(action("request_rental", {**RENTAL, **fields}), 400)
        reply = self.send(action("request_rental", {"item": "Screen"}))
        self.assertEqual(reply["metadata"]["status"], "needs_details")
        self.assertIn("quantity", reply["metadata"]["missing"])
        self.assertFalse(self.store.inbox())

    def test_concurrent_text_retries_share_one_model_attempt(self):
        client = self.make_client(["request_rental"], provider="local")
        query = a2a({"text": "Please rent 2 units of Screen."})
        started = threading.Event()
        finish = threading.Event()
        attempts = []

        def fake(store, form=None):
            if form is None:
                return {"remote": False}
            attempts.append(form)
            started.set()
            self.assertTrue(finish.wait(5))
            return {"tool": "request_rental", "inputs": {"quantity": "2", "item": "Screen"}}

        with (
            patch("company_runtime.language.query", side_effect=fake),
            ThreadPoolExecutor(max_workers=5) as pool,
        ):
            calls = [pool.submit(self.send, query, client=client) for _ in range(5)]
            self.assertTrue(started.wait(5))
            finish.set()
            responses = [c.result(timeout=10) for c in calls]
        self.assertEqual(len(attempts), 1)
        self.assertEqual([responses[0]] * 5, responses)
        self.assertEqual(responses[0]["metadata"]["status"], "needs_details")
        self.assertFalse(self.store.inbox())

    def test_staff_drafts_follow_one_context_and_never_approve_themselves(self):
        partial = self.send(action("request_rental", {"item": "Screen"}))
        ctx = partial["contextId"]
        second = self.send(action("request_rental", {"quantity": "6"}))
        corrected = self.send(a2a({"text": "Quantity: 2"}, ctx))
        self.assertEqual(corrected["metadata"]["inputs"], {"item": "Screen", "quantity": "2"})
        start = self.send(action("request_rental", {"start_date": RENTAL["start_date"]}, context=ctx))
        self.assertEqual(start["metadata"]["missing"], ["end_date"])
        preview = self.send(a2a({"text": RENTAL["end_date"]}, ctx))
        self.assertEqual(preview["metadata"]["inputs"], RENTAL)
        other = self.send(action("request_rental", {"item": "Speaker"}, context=second["contextId"]))
        self.assertEqual(other["metadata"]["inputs"], {"quantity": "6", "item": "Speaker"})
        self.assertFalse(self.store.inbox())
        self.send(a2a({"text": "Discard draft"}, ctx))
        self.send(a2a({"text": "Confirm " + preview["metadata"]["confirmation"]}, ctx), 409)
        empty = self.send(action("request_rental", {"item": "Camera"}, context=ctx))
        self.assertEqual(empty["metadata"]["inputs"], {"item": "Camera"})
        self.send(a2a({"text": "Opening hours"}, ctx))
        switched = self.send(action("request_rental", {"quantity": "2"}, context=ctx))
        self.assertIn("item", switched["metadata"]["missing"])
        self.assertFalse(self.store.inbox())

    def test_move_a_rental_one_date_at_a_time_in_either_direction(self):
        later = {**RENTAL, "start_date": "2027-01-15", "end_date": "2027-01-17"}
        for before, after in ((RENTAL, later), (later, RENTAL)):
            for first, last in (("start_date", "end_date"), ("end_date", "start_date")):
                for labelled in (True, False):
                    with self.subTest(target=after, first=first, labelled=labelled):
                        preview = self.send(action("request_rental", before))
                        context = preview["contextId"]
                        old = {"text": "Confirm " + preview["metadata"]["confirmation"]}
                        edits = [
                            a2a({"text": f"{key}: {after[key]}"}, context)
                            if labelled
                            else action("request_rental", {key: after[key]}, context=context)
                            for key in (first, last)
                        ]
                        partial = self.send(edits[0])
                        self.assertEqual(self.send(edits[0]), partial)
                        progress = partial["metadata"]
                        self.assertEqual(progress["inputs"][first], after[first])
                        if (first == "start_date" and after[first] > before[last]) or (
                            first == "end_date" and after[first] < before[last]
                        ):
                            self.assertEqual(progress["status"], "needs_details")
                            self.assertEqual(progress["missing"], [last])
                            self.assertNotIn(last, progress["inputs"])
                            self.assertNotIn("confirmation", progress)
                            self.assertIn(after[first], partial["parts"][0]["text"])
                        self.send(a2a(old, context), 409)
                        current = self.send(edits[1])["metadata"]
                        self.assertEqual(current["status"], "awaiting_confirmation")
                        self.assertEqual(current["inputs"], after)
                        self.assertNotEqual(current["confirmation"], preview["metadata"]["confirmation"])
        self.assertFalse(self.store.inbox())

    def test_an_invalid_short_quantity_only_reopens_the_quantity(self):
        client = self.make_client(provider="local")
        with patch("company_runtime.language.query", side_effect=AssertionError("No inference")):
            for text in ("0", "Just 0", "zero", "-2", "Quantity:", "Quantity: 0", "1000000000"):
                with self.subTest(text=text):
                    first = self.send(action("request_rental", RENTAL), client=client)
                    ctx = first["contextId"]
                    correction = self.send(a2a({"text": text}, ctx), client=client)
                    partial = correction["metadata"]
                    self.assertEqual(partial["status"], "needs_details")
                    self.assertEqual(partial["missing"], ["quantity"])
                    self.assertIn("positive whole number", correction["parts"][0]["text"])
                    self.assertEqual(
                        partial["inputs"], {k: v for k, v in RENTAL.items() if k != "quantity"}
                    )
                    old = {"text": "Confirm " + first["metadata"]["confirmation"]}
                    self.send(a2a(old, ctx), 409, client)
                    revised = self.send(a2a({"text": "Just one"}, ctx), client=client)["metadata"]
                    self.assertEqual(revised["inputs"], {**RENTAL, "quantity": "1"})
                    self.assertNotEqual(first["metadata"]["confirmation"], revised["confirmation"])
        self.assertFalse(self.store.inbox())

    def test_conflicting_pair_and_invalid_edits_never_restore_previous_inputs(self):
        preview = self.send(action("request_rental", RENTAL))
        ctx = preview["contextId"]
        invalid = {"start_date": "2027-01-23", "end_date": "2027-01-20", "quantity": "3"}
        revised = self.send(action("request_rental", invalid, context=ctx))["metadata"]
        self.assertEqual(revised["missing"], ["start_date", "end_date"])
        self.assertEqual(revised["inputs"], {"item": "Screen", "quantity": "3"})
        self.send(a2a({"text": "Confirm " + preview["metadata"]["confirmation"]}, ctx), 409)
        for key, value in (("quantity", "0"), ("quantity", 3), ("end_date", "2027-02-30")):
            with self.subTest(key=key, value=value):
                first = self.send(action("request_rental", RENTAL, context=ctx))["metadata"]
                revised = self.send(action("request_rental", {key: value}, context=ctx))["metadata"]
                self.assertEqual(revised["missing"], [key])
                self.assertNotIn("confirmation", revised)
                self.send(a2a({"text": "Confirm " + first["confirmation"]}, ctx), 409)
                other = self.send(action("request_rental", {"item": "Camera"}, context=ctx))["metadata"]
                self.assertEqual(other["missing"], [key])
                self.assertNotIn(key, other["inputs"])
                self.assertNotIn("confirmation", other)
        self.assertFalse(self.store.inbox())

    def test_ambiguous_date_requests_a_label_and_replaces_the_confirmation(self):
        client = self.make_client(["request_rental"], provider="local")
        quote = self.send(action("request_rental", RENTAL), client=client)
        ctx = quote["contextId"]
        with patch(
            "company_runtime.language.query", side_effect=AssertionError("Model cannot choose a date")
        ):
            for answer in ("2027-01-05", "Il 5 gennaio 2027, grazie", "2027-01-05 please"):
                reply = self.send(a2a({"text": answer}, ctx), client=client)
                self.assertIn("“Start date” or “End date”", reply["parts"][0]["text"])
                unclear = reply["metadata"]
                self.assertEqual(unclear["status"], "needs_details")
                self.assertEqual(unclear["missing"], ["start_date", "end_date"])
                self.assertEqual(unclear["inputs"], {"item": "Screen", "quantity": "2"})
            self.send(a2a({"text": "Confirm " + quote["metadata"]["confirmation"]}, ctx), 409, client)
            revised = self.send(a2a({"text": "end_date: 2027-01-05"}, ctx), client=client)["metadata"]
            self.assertEqual(revised["inputs"], {**RENTAL, "end_date": "2027-01-05"})
            self.assertNotEqual(revised["confirmation"], quote["metadata"]["confirmation"])
            self.send(a2a({"text": "2027-01-04"}, ctx), client=client)
            other = self.send(
                action("request_rental", {"item": "Projector"}, context=ctx), client=client
            )
            self.assertEqual(other["metadata"]["status"], "needs_details")
            self.assertEqual(other["metadata"]["missing"], ["start_date", "end_date"])
            self.assertNotIn("confirmation", other["metadata"])
            partial = self.send(a2a({"text": "end_date: 2027-01-04"}, ctx), client=client)["metadata"]
            self.assertEqual(partial["missing"], ["start_date"])
            self.assertNotIn("confirmation", partial)
        self.assertFalse(self.store.inbox())

    def test_a_model_cannot_pick_which_date_to_correct(self):
        client = self.make_client(["request_rental"], provider="local")
        quote = self.send(action("request_rental", RENTAL), client=client)
        ctx = quote["contextId"]
        for key in ("start_date", "end_date"):
            guess = {"tool": "request_rental", "inputs": {key: "2027-01-05"}}
            with patch(
                "company_runtime.language.query", side_effect=[{"remote": False}, guess]
            ) as model:
                body = a2a({"text": "Instead 2027-01-05 please"}, ctx)
                reply = self.send(body, client=client)["metadata"]
                self.assertEqual(model.call_count, 2)
                self.assertEqual(reply["missing"], ["start_date", "end_date"])
                self.assertNotIn("confirmation", reply)
        fixed = action("request_rental", {"end_date": "2027-01-05"}, context=ctx)
        result = self.send(fixed, client=client)["metadata"]
        self.assertEqual(result["inputs"], {**RENTAL, "end_date": "2027-01-05"})

    def test_a_date_question_must_not_undo_a_quantity_change(self):
        client = self.make_client(["request_rental"], provider="local")
        quote = self.send(action("request_rental", RENTAL), client=client)
        ctx = quote["contextId"]
        guess = {"tool": "request_rental", "inputs": {"quantity": "3", "end_date": "2027-01-05"}}
        with patch("company_runtime.language.query", side_effect=[{"remote": False}, guess]):
            body = a2a({"text": "Solo 3 il 5 gennaio 2027, grazie"}, ctx)
            reply = self.send(body, client=client)["metadata"]
        self.assertEqual(reply["inputs"], {"quantity": "3"})
        self.assertEqual(set(reply["missing"]), {"item", "start_date", "end_date"})
        next_reply = self.send(a2a({"text": "end_date: 2027-01-05"}, ctx), client=client)["metadata"]
        self.assertEqual(next_reply["inputs"], {"quantity": "3", "end_date": "2027-01-05"})
        self.assertNotIn("confirmation", next_reply)

    def test_a_new_settings_revision_does_not_inherit_the_old_draft(self):
        original = self.make_client(["request_rental"])
        old = self.send(action("request_rental", {"item": "Camera"}), client=original)
        current = self.store.read()
        current.config.find("opening_hours").enabled = False
        self.store.save(current)
        fresh = self.make_client(["request_rental"])
        self.send(action("request_rental", {"quantity": "1"}, context=old["contextId"]), 404, fresh)
        reply = self.send(action("request_rental", {"quantity": "1"}), client=fresh)
        self.assertEqual(reply["metadata"]["inputs"], {"quantity": "1"})
        self.assertIn("item", reply["metadata"]["missing"])

    def test_private_drafts_and_approved_answers_do_not_interrupt_active_conversations(self):
        approval = self.send(action("leave_message", {"message": "Call back tomorrow"}))
        stale = self.store.read()
        disabled = Answer(
            id="internal_notes",
            kind="answer",
            name="Draft",
            description="Draft only.",
            answer="Private example.",
        )
        for i in range(55):
            change = self.store.read()
            if i == 0:
                change.config.capabilities.append(disabled)
            change.config.find("internal_notes").answer = f"Private version {i}"
            self.assertEqual(self.store.save(change)["service_effect"], "private")
        # A stale editor must still refresh even when the previous change was private.
        with self.assertRaises(Problem):
            self.store.save(stale)
        self.assertNotIn("internal_notes", self.client.get(CARD).text)
        self.assertIn(HOURS, str(self.send(action("opening_hours", {}))))
        update = onboarding.setup(
            self.store,
            onboarding.Setup.model_validate(
                {
                    "domain": "studio.example",
                    "revision": self.store.read().revision,
                    "tasks": [{"template": "opening_hours", "answer": "Every day from noon."}],
                }
            ),
        )
        self.assertEqual(update["service_effect"], "live")
        self.assertIn(HOURS, str(self.send(action("opening_hours", {}))))
        decision = preparation.review(
            self.store,
            update["request"],
            preparation.Review(action="approve", version=update["version"]),
        )
        self.assertEqual(decision["service_effect"], "live")
        self.assertIn("Every day from noon.", str(self.send(action("opening_hours", {}))))
        self.assertEqual(self.store.read().service_revision, stale.revision)
        # A service manager can still start with its originally approved unit.
        with patch("company_runtime.gateway.uvicorn.Server.run") as serve:
            gateway.serve(
                self.store,
                port=0,
                proxy=True,
                revision=stale.revision,
                names=["opening_hours"],
                accept=False,
                questions="off",
                signed=False,
                clients=[],
            )
            serve.assert_called_once()
        fresh = self.make_client()
        packet = a2a({"text": "Confirm " + approval["metadata"]["confirmation"]}, approval["contextId"])
        self.send(packet, client=fresh)
        self.send(packet)
        self.assertEqual(len(self.store.inbox()), 1)

    def test_changing_the_precedence_of_enabled_services_requires_review(self):
        edit = self.store.read()
        edit.config.capabilities.reverse()
        self.assertEqual(self.store.save(edit)["service_effect"], "restart")
        self.assertEqual(self.client.get(CARD).status_code, 409)

    def test_restore_cannot_revive_old_permissions_or_confirmations(self):
        approval = self.send(action("leave_message", {"message": "Please call tomorrow."}))
        edit = self.store.read()
        initial = edit.revision
        edit.config.find("leave_message").enabled = False
        self.assertEqual(self.store.save(edit, dry_run=True)["service_effect"], "restart")
        self.assertEqual(self.client.get(CARD).status_code, 200)
        changed = self.store.save(edit)
        preview = self.store.restore(changed["revision"], initial, preview=True)
        self.assertTrue(preview["preview"])
        self.assertEqual(preview["service_effect"], "restart")
        self.assertEqual(self.store.read().revision, changed["revision"])
        restored = self.store.restore(changed["revision"], initial)
        self.assertEqual(self.store.read().service_revision, restored["revision"])
        self.assertEqual(self.client.get(CARD).status_code, 409)
        packet = a2a({"text": "Confirm " + approval["metadata"]["confirmation"]}, approval["contextId"])
        self.send(packet, 404, client=self.make_client())
        self.assertFalse(self.store.inbox())

    def test_migration_preserves_an_existing_customer_confirmation(self):
        import sqlite3
        from contextlib import closing

        approval = self.send(action("leave_message", {"message": "Can I collect a brochure?"}))
        with closing(sqlite3.connect(self.store.file)) as db:
            db.executescript(
                "DROP TABLE release_checks; "
                "ALTER TABLE versions DROP COLUMN service_revision; "
                "ALTER TABLE operations DROP COLUMN resolved_at; "
                "ALTER TABLE operations DROP COLUMN last_check; PRAGMA user_version=7;"
            )
        self.assertEqual(self.store.read().service_revision, 2)
        packet = a2a({"text": "Confirm " + approval["metadata"]["confirmation"]}, approval["contextId"])
        self.send(packet, client=self.make_client())
        self.assertEqual(len(self.store.inbox()), 1)

    def test_draft_is_bound_to_channel_and_expires_without_extending_lifetime(self):
        packet = action("request_rental", {"item": "Projector"})
        ctx = self.send(packet)["contextId"]
        edit = action("request_rental", {"quantity": "1"}, context=ctx)
        self.send(edit, 404, headers={"X-Company-WebMCP": "1", "Origin": BASE_URL})
        with patch("company_runtime.exchange.time.time", return_value=time.time() + 3700):
            self.send(edit, 404)
        self.assertFalse(self.store.inbox())

    def test_simultaneous_retries_create_one_receipt(self):
        offer = self.send(action("leave_message", {"message": "Question"}))
        request = a2a({"text": "Confirm " + offer["metadata"]["confirmation"]}, offer["contextId"])
        with ThreadPoolExecutor(max_workers=5) as pool:
            refs = list(pool.map(lambda _: self.send(request)["metadata"]["reference"], range(10)))
        self.assertEqual(len(set(refs)), 1)
        self.assertEqual(len(self.store.inbox()), 1)

    def test_webmcp_is_an_attribution_hint_and_context_is_scoped(self):
        request = action("leave_message", {"message": "Hello"})
        tag = {"X-Company-WebMCP": "1"}
        self.send(request, 403, headers=tag)
        same = {**tag, "Origin": BASE_URL}
        offer = self.send(request, headers=same)
        confirm = a2a({"text": "Confirm " + offer["metadata"]["confirmation"]}, offer["contextId"])
        self.send(confirm, 404)
        self.send(confirm, headers=same)
        self.assertEqual(self.store.inbox()[0]["channel"], "WebMCP")

    def test_paused_intake_retains_receipt_and_pinned_gateway_stops(self):
        ref = self.store.invoke("leave_message", {"message": "Hello", "request_id": uuid.uuid4().hex})[
            "reference"
        ]
        config = self.store.read()
        config.config.find("leave_message").paused = True
        self.store.save(config)
        self.assertEqual(self.client.get(CARD).status_code, 409)
        self.send(action("opening_hours", {}), 409)
        paused = self.make_client(["leave_message"])
        self.assertEqual(
            [t["name"] for t in paused.get("/agent/tools").json()["tools"]], ["request_status"]
        )
        self.send(action("leave_message", {"message": "Hello"}), 400, paused)
        self.assertEqual(
            self.send(action("request_status", {"reference": ref}), client=paused)["metadata"]["status"],
            "pending",
        )
        current = self.store.read()
        current.config.find("leave_message").enabled = False
        self.store.save(current)
        with self.assertRaises(Problem):
            self.store.decide(ref, Decision(outcome="answered", reply="Reply"))

    def test_separate_business_host_and_proxy(self):
        web = self.make_client(proxy=True)
        self.assertEqual(web.get(CARD, headers={"Host": "studio.example"}).status_code, 200)
        self.assertEqual(web.get(AGENT, headers={"Host": "studio.example"}).status_code, 403)
        self.assertEqual(web.get(CARD, headers={"X-Forwarded-Proto": "http"}).status_code, 403)
        self.assertEqual(web.get(CARD).json()["supportedInterfaces"][0]["url"], ORIGIN + AGENT)
        for hdr in [
            {"Origin": "https://other.example"},
            {"Host": "admin.studio.example"},
            {"Authorization": "Bearer example"},
            {"Sec-Fetch-Site": "cross-site"},
        ]:
            self.send(action("opening_hours", {}), 403, web, hdr)
        self.send(action("opening_hours", {}), 400, web, {"A2A-Version": "0.3"})
        self.assertEqual(
            web.post(SEND, content="{}", headers={"Content-Type": "text/plain"}).status_code, 415
        )
        self.assertEqual(web.post(SEND, json={"x": "a" * 17000}).status_code, 413)
        self.assertEqual(
            web.post(
                SEND, content='{"a":1,"a":2}', headers={"Content-Type": "application/json"}
            ).status_code,
            400,
        )

    def test_rejects_unreviewed_or_unavailable_public_modes(self):
        config = {
            "port": 0,
            "proxy": True,
            "revision": 2,
            "names": ["opening_hours"],
            "accept": False,
            "questions": "off",
            "signed": False,
            "clients": [],
        }
        for change in (
            {"revision": 1},
            {"names": []},
            {"names": ["leave_message"]},
            {"clients": [ISSUER]},
            {"questions": "local"},
        ):
            with self.assertRaises(Problem):
                gateway.serve(self.store, **{**config, **change})

    def test_supervised_gateway_can_restart_immediately_and_wait_for_its_model(self):
        config = {
            "port": 0,
            "proxy": True,
            "revision": 2,
            "names": ["opening_hours"],
            "accept": False,
            "questions": "local",
            "model": "selected",
            "limit": 4,
            "signed": False,
            "clients": [],
        }

        def finish(*, sockets):
            server = sockets[0]
            config["port"] = server.getsockname()[1]
            with socket.create_connection(server.getsockname(), timeout=1) as peer:
                connection, _ = server.accept()
                connection.close()
                self.assertEqual(peer.recv(1), b"")

        with (
            patch.dict(os.environ, COMPANY_AGENT_SERVICE_MODE="1"),
            patch("company_runtime.gateway.uvicorn.Server.run", side_effect=finish),
            patch.object(gateway, "build", wraps=gateway.build) as build,
        ):
            for _ in range(3):
                gateway.serve(self.store, **config)
                scope = build.call_args.args[0].scope
                self.assertEqual(scope.model_service.model, "selected")
                self.assertEqual(scope.model_service.limit, 4)
            # Old supervised launchers have no reviewed allowance. Keep direct tools online.
            with patch("sys.stderr"):
                gateway.serve(self.store, **{**config, "limit": None, "model": None})
            previous = build.call_args.args[0].scope
            self.assertEqual(previous.questions, "off")
            self.assertEqual(previous.allowed, {"opening_hours"})
        web = self.make_client(["opening_hours"], provider="local")
        self.assertIn(HOURS, str(self.send(action("opening_hours", {}), client=web)))
        self.send(a2a({"text": "Can you tell me when I could drop by?"}), 503, web)
        with patch("company_runtime.exchange.language.query", return_value={"remote": True}) as query:
            self.send(a2a({"text": "Can you tell me when I could drop by?"}), 409, web)
            query.assert_called_once_with(self.store)

    def signed_client(self):
        self.authority = ec.generate_private_key(ec.SECP256R1())
        self.session_key = ec.generate_private_key(ec.SECP256R1())
        jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(self.authority.public_key()))
        docs = {
            ISSUER: {"client_id": ISSUER, "jwks_uri": JWKS},
            JWKS: {"keys": [{**jwk, "kid": "issuer", "alg": "ES256"}]},
        }
        identity.issuer_key.cache_clear()
        self.addCleanup(identity.issuer_key.cache_clear)
        stub = patch("company_runtime.identity.document", side_effect=docs.__getitem__)
        self.addCleanup(stub.stop)
        self.fetch = stub.start()
        self.signed = self.make_client(signed=True, proxy=True, clients=[ISSUER])

    def sign(self, path=BASE, method="POST", **updates):
        now = int(time.time())
        key = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(self.session_key.public_key()))
        proof = jwt.encode(
            {"iss": ISSUER, "jti": uuid.uuid4().hex, "iat": now, "exp": now + 1200, "cnf": {"jwk": key}},
            self.authority,
            algorithm="ES256",
            headers={"typ": "poppy-delegation+jwt", "kid": "issuer"},
        )
        token = jwt.encode(
            {
                "iss": ISSUER,
                "iat": now,
                "htm": method,
                "htu": ORIGIN + path,
                "aud": ORIGIN,
                "sid": "session_1",
                "jti": secrets.token_urlsafe(16),
                "sub": "fictional_user",
                "agent_id": "assistant_1",
                **updates,
            },
            self.session_key,
            algorithm="ES256",
            headers={"typ": "poppy-session+jwt", "kid": identity.thumbprint(key), "poppy_dlg": proof},
        )
        return {"Poppy-Version": "1.0", "Poppy-Session": token}

    def test_signed_conversation_and_idempotent_receipt(self):
        self.signed_client()
        methods = self.signed.get(MANIFEST).json()["agent"]["protocols"]
        self.assertEqual(methods[0]["access"], "session")
        request = {
            "id": "ask_one",
            "message": {
                "author": {"type": "agent"},
                "data": {"tool": "request_rental", "inputs": RENTAL},
            },
        }
        signed = self.sign()
        response = self.signed.post(BASE + "?wait=1", json=request, headers=signed)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.headers["Poppy-Version"], "1.0")
        self.assertEqual(self.fetch.call_count, 2)
        self.assertEqual(self.signed.post(BASE, json=request, headers=signed).status_code, 400)
        first = response.json()
        cid = first["conversation_id"]
        self.assertEqual(
            self.signed.post(BASE, json=request, headers=self.sign()).json(), {"conversation_id": cid}
        )
        changed = {"id": "ask_one", "message": {**request["message"], "context": {"locale": "en"}}}
        self.assertEqual(self.signed.post(BASE, json=changed, headers=self.sign()).status_code, 409)
        self.assertEqual([e["message"]["role"] for e in first["events"]], ["user", "company"])
        self.assertFalse(self.store.inbox())
        code = first["events"][-1]["message"]["data"]["confirmation"]
        path = f"{BASE}/{cid}/messages"
        payload = {
            "id": "confirm_one",
            "message": {
                "author": {"type": "agent"},
                "as_of_cursor": first["cursor"],
                "text": "Confirm " + code,
            },
        }
        confirmed = self.signed.post(
            path + "?wait=1&cursor=" + first["cursor"], json=payload, headers=self.sign(path)
        )
        self.assertEqual(confirmed.status_code, 202, confirmed.text)
        receipt = confirmed.json()["events"][-1]["message"]["data"]["reference"]
        self.assertEqual(len(self.store.inbox()), 1)
        self.assertEqual(self.store.inbox()[0]["channel"], "Poppy")
        self.assertEqual(self.store.inbox()[0]["reference"], receipt)
        events = f"{BASE}/{cid}/events"
        web = self.signed
        page = web.get(events + "?cursor=" + first["cursor"], headers=self.sign(events, "GET"))
        self.assertEqual(page.json(), confirmed.json())
        self.assertEqual(
            web.get(events, headers=self.sign(events, "GET", sub="another_user")).status_code, 404
        )
        self.assertEqual(
            web.get(events, headers=self.sign(events, "GET", agent_id="another_agent")).status_code, 400
        )
        close = f"{BASE}/{cid}/close"
        end = web.post(close + "?wait=1", json={"id": "close_one"}, headers=self.sign(close))
        self.assertTrue(end.json()["closed"])
        self.assertEqual(
            web.post(path, json={**payload, "id": "new_one"}, headers=self.sign(path)).status_code, 409
        )

    def test_poppy_version_compatibility_and_error_format(self):
        self.signed_client()
        body = {"id": "hello", "message": {"author": {"type": "human"}, "text": "Opening hours?"}}
        for version in ("2.0", "1.0.0", "missing"):
            headers = {**self.sign(), "Poppy-Version": version}
            response = self.signed.post(BASE, headers=headers, json=body)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json(), {"error": "version_unsupported"})
        response = self.signed.post(BASE, headers={**self.sign(), "Poppy-Version": "1.1"}, json=body)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.headers["Poppy-Version"], "1.0")
        invalid = self.signed.post(BASE, headers=self.sign(), json={})
        self.assertEqual(invalid.json(), {"error": "invalid_request"})
        for _ in range(120):
            limited = self.signed.post(BASE, headers={"Poppy-Version": "1.0"}, json={})
            if limited.status_code == 429:
                break
        self.assertEqual(limited.status_code, 429)
        self.assertGreater(int(limited.headers["Retry-After"]), 0)

    def test_identity_required_no_unsigned_fallback(self):
        self.signed_client()
        body = {"id": "hello", "message": {"author": {"type": "human"}, "text": "Opening hours?"}}
        for headers in (
            {},
            {"Poppy-Version": "1.0"},
            self.sign(htm="GET"),
            self.sign(iss="https://other.example/identity"),
            self.sign(aud="https://other.example"),
            self.sign(iat=int(time.time()) - 90),
        ):
            self.assertEqual(self.signed.post(BASE, headers=headers, json=body).status_code, 400)
        self.fetch.assert_not_called()
        self.assertEqual(self.signed.post(BASE, headers=self.sign(), json=body).status_code, 201)
        self.assertFalse(self.store.inbox())
