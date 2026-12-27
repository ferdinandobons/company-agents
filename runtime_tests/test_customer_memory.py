"""Memory is an explicit choice, scoped to approved tools and customer permissions."""

from __future__ import annotations

import json
import secrets
import tempfile
import threading
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock, patch

from starlette.testclient import TestClient

from company_runtime import (
    connectors,
    customer_memory,
    gateway,
    language,
    onboarding,
    preparation,
    runtime,
)
from company_runtime.exchange import Exposure
from company_runtime.models import Connected, ConnectedField, Problem
from company_runtime.protocols import BASE, SEND, poppy
from company_runtime.storage import STATE, private_dir
from company_runtime.store import Store

BUILD = "c" * 64
BRANCH = {"key": "branch", "label": "Branch", "example": "East", "choices": ["East", "West"]}
QUANTITY = {"key": "quantity", "label": "Quantity", "format": "quantity", "example": "2"}
FIELDS = {"quantity": "2", "branch": "East"}
SAVE = {"memory": "save_request"}
PREFER = {"memory": "set_preferences", "tool": "member", "inputs": {"branch": "West"}}
SHOW = {"memory": "show_preferences", "tool": "member"}
FORGET = {"memory": "forget_preferences", "tool": "member"}


def tool(name, *, access="guest", **memory):
    return {
        "id": name,
        "name": name,
        "description": "Reserve equipment.",
        "fields": [QUANTITY, BRANCH],
        "mode": "action",
        "outputs": ["total"],
        "access": access,
        "memory": memory,
    }


OPERATIONS = [
    {
        **tool("stock", request_hours=2, request_fields=["units"]),
        "mode": "read",
        "fields": [{**QUANTITY, "key": "units"}, BRANCH],
    },
    tool(
        "reserve",
        carry_from={"stock": {"quantity": "units"}},
        request_hours=2,
        request_fields=["quantity", "branch"],
    ),
    tool(
        "member",
        access="signed_in",
        preferences=["branch"],
        request_hours=2,
        request_fields=["quantity", "branch"],
    ),
    tool("other", access="signed_in", preferences=["branch"]),
    tool("contact", access="verified_contact"),
    tool("ordinary"),
]


def request(name="reserve", **fields):
    return {"tool": name, "inputs": fields}


def resume(saved):
    return {"memory": "resume_request", "reference": saved["reference"]}


class CustomerMemory(unittest.TestCase):
    def setUp(self):
        private_dir(STATE)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=STATE))) / "workspaces"
        self.store = Store("rental", self.root)
        onboarding.setup(self.store, onboarding.Setup(domain="rental.example"))
        self.clock = self.enterContext(patch("time.time", return_value=int(time.time())))
        self.grants = {name: secrets.token_urlsafe(24) for name in ("alice", "bob", "phone")}
        self.cost, self.orders, self.previews = 45, [], []
        self.before_quote = None
        self.enterContext(patch.object(connectors, "_request", self.business))
        self.names = [op["id"] for op in OPERATIONS]
        proposal = connectors.setup(
            self.store,
            connectors.Propose(connector="desk", operations=self.names, build=BUILD, revision=1),
        )
        preparation.review(
            self.store,
            proposal["request"],
            preparation.Review(action="approve", version=proposal["version"]),
        )
        self.start()

    def start(self):
        snapshot = self.store.read()
        scope = Exposure.select(snapshot, self.names, False, questions="local", actions=True)
        origin = "https://agent.rental.example"
        endpoint = gateway.Endpoint(self.store, scope, snapshot.config.business, origin, proxy=True)
        self.client = self.enterContext(
            TestClient(
                gateway.build(endpoint),
                base_url=origin,
                client=("127.0.0.1", 50000),
                headers={"X-Forwarded-Proto": "https", "A2A-Version": "1.0"},
            )
        )

    def business(self, store, name, message):
        """Substitute only the private transport. Run the normal catalogue and response checks."""
        self.assertEqual(name, "desk")
        phase = message["phase"]
        if phase == "describe":
            return {"protocol": connectors.PROTOCOL, "build": BUILD, "operations": OPERATIONS}
        if phase == "authorize":
            who = next(k for k, token in self.grants.items() if token == message["credential"])
            return {
                "build": BUILD,
                "customer": {
                    "subject": who,
                    "permission_version": "v1",
                    "expires_at": int(time.time()) + 600,
                    "access": "verified_contact" if who == "phone" else "signed_in",
                    "operations": ["contact"] if who == "phone" else ["member", "other"],
                },
            }
        if phase == "read":
            result = {"status": "answered", "text": "In stock.", "values": {}}
        elif phase == "prepare":
            self.previews.append(message["inputs"])
            if self.before_quote:
                self.before_quote()
            result = {
                "status": "offered",
                "text": "Available.",
                "offer_id": uuid.uuid4().hex,
                "values": {"total": self.cost},
                "expires_at": int(time.time()) + 1200,
            }
        elif phase == "commit":
            self.orders.append(message["operation_id"])
            result = {"status": "submitted"}
        else:
            self.assertEqual(phase, "status")
            self.assertIn(message["operation_id"], self.orders)
            result = {
                "status": "confirmed",
                "text": "Saved.",
                "external_id": "R-1",
                "offer_id": message["offer_id"],
                "operation_id": message["operation_id"],
                "values": {"total": self.cost},
            }
        return {"build": BUILD, "result": result}

    def send(self, data, context=None, *, who=None, mid=None, expected=200):
        part = {"text": data} if isinstance(data, str) else {"data": data}
        msg = {"messageId": mid or uuid.uuid4().hex, "parts": [part], "role": "ROLE_USER"}
        if context:
            msg["contextId"] = context
        headers = {}
        if who:
            headers = {
                "Authorization": "Bearer " + self.grants[who],
                "X-Company-Tool": "contact"
                if who == "phone"
                else ("other" if part.get("data", {}).get("tool") == "other" else "member"),
            }
        response = self.client.post(SEND, json={"message": msg}, headers=headers)
        if expected is not None:
            self.assertEqual(response.status_code, expected, response.text[:150])
        if response.status_code != 200:
            return {"error": response.status_code, "reply": response.text}
        message = response.json()["message"]
        return {
            **message["metadata"],
            "context": message["contextId"],
            "reply": message["parts"][0]["text"],
        }

    def test_only_reviewed_fields_carry_over_and_explicit_edits_win(self):
        first = self.send(request("stock", units="2", branch="West"))
        other = self.send(request("stock", units="4", branch="East"))
        inherited = self.send(request(), first["context"])
        self.assertEqual(inherited["inputs"], {"quantity": "2"})
        self.assertEqual(inherited["missing"], ["branch"])
        changed = self.send(request(quantity="1", branch="West"), other["context"])
        self.assertEqual(changed["inputs"], {"quantity": "1", "branch": "West"})
        self.send("Discard draft", other["context"])
        self.send({"confirm": changed["confirmation"]}, other["context"], expected=409)
        self.assertEqual(self.send(request(), other["context"])["inputs"], {})
        self.assertEqual(self.send("East", first["context"])["inputs"], FIELDS)
        self.assertEqual(self.send(request("ordinary"), first["context"])["inputs"], {})
        self.assertEqual(self.orders, [])

    def test_fresh_terms_after_a_decline_need_new_consent_and_compare_only_like_requests(self):
        def decline(store, name, message):
            if message["phase"] == "status":
                return {
                    "build": BUILD,
                    "result": {
                        "operation_id": message["operation_id"],
                        "offer_id": message["offer_id"],
                        "status": "declined",
                        "text": "Terms changed.",
                    },
                }
            return self.business(store, name, message)

        for replacement in (
            request(**FIELDS),
            request(quantity="4", branch="West"),
            request("ordinary", **FIELDS),
        ):
            self.cost = 45
            first = self.send(request(**FIELDS))
            code, ctx = first["confirmation"], first["context"]
            with patch.object(connectors, "_request", decline):
                refused = self.send({"confirm": code}, ctx)
            self.assertEqual(refused["status"], "declined")
            self.cost = 55
            renewed = self.send(replacement, ctx)
            summary = renewed["customer_summary"]
            self.assertIn("Total · 55", summary)
            self.assertEqual("(was 45)" in summary, replacement == request(**FIELDS))
            self.assertNotIn(renewed["confirmation"], summary)
            self.assertNotIn(refused["reference"], summary)
            self.assertNotIn("{", renewed["reply"])
            self.assertIn("Confirm " + renewed["confirmation"], renewed["reply"])
            self.assertEqual(renewed["values"], {"total": 55})
            before = len(self.orders)
            self.send({"confirm": code}, ctx, expected=409)
            self.assertEqual(len(self.orders), before)
            receipt = self.send({"confirm": renewed["confirmation"]}, ctx)
            self.assertEqual(receipt["status"], "confirmed")
            self.assertEqual(receipt["values"], renewed["values"])
            self.assertEqual(len(self.orders), before + 1)
            self.cost = 60
            next_order = self.send(replacement, ctx)
            self.assertNotIn("was", next_order["customer_summary"])

    def test_invalid_change_never_reuses_previous_choice_or_approval(self):
        for edit in (request(branch="North"), request(branch=2), "branch: North"):
            with self.subTest(edit=edit):
                first = self.send(request(**FIELDS))
                context = first["context"]
                priced = len(self.previews)
                revised = self.send(edit, context)
                self.assertEqual(revised["status"], "needs_details")
                self.assertEqual(revised["missing"], ["branch"])
                self.assertEqual(revised["inputs"], {"quantity": "2"})
                self.send({"confirm": first["confirmation"]}, context, expected=409)
                self.assertEqual(self.send("just 3", context)["missing"], ["branch"])
                self.assertEqual(len(self.previews), priced)
                corrected = self.send("West", context)
                self.assertEqual(corrected["inputs"], {"quantity": "3", "branch": "West"})
                self.assertNotEqual(first["confirmation"], corrected["confirmation"])
                self.assertFalse(self.orders)

    def test_failed_requote_cannot_leave_the_previous_approval_active(self):
        first = self.send(request(**FIELDS))
        self.before_quote = Mock(side_effect=Problem("The business is unavailable.", 503))
        revised = self.send(request(branch="West"), first["context"], expected=None)
        self.assertEqual(self.previews[-1]["branch"], "West")
        self.assertTrue(revised.get("error") == 503 or revised.get("status") == "needs_details")
        self.send({"confirm": first["confirmation"]}, first["context"], expected=409)
        self.before_quote = None
        updated = self.send("just 3", first["context"])
        self.assertEqual(updated["inputs"], {"branch": "West", "quantity": "3"})
        self.assertNotEqual(updated["confirmation"], first["confirmation"])
        self.assertEqual(self.previews[-1], updated["inputs"])
        self.assertFalse(self.orders)

    def test_late_quote_error_replays_the_successful_correction(self):
        first = self.send(request(**FIELDS))
        mid = uuid.uuid4().hex
        checking, release = threading.Event(), threading.Event()

        def delayed():
            if not checking.is_set():
                checking.set()
                self.assertTrue(release.wait(5))
                raise Problem("Unavailable", 503)

        def edit():
            return self.send(request(branch="West"), first["context"], mid=mid)

        self.before_quote = delayed
        with ThreadPoolExecutor(max_workers=1) as pool:
            waiting = pool.submit(edit)
            try:
                self.assertTrue(checking.wait(5))
                current = edit()
            finally:
                release.set()
            self.assertEqual(waiting.result(), current)
        self.assertEqual(current["inputs"]["branch"], "West")
        self.assertFalse(self.orders)

    def test_a_failed_edit_cannot_save_the_previous_branch(self):
        first = self.send(request(**FIELDS))
        self.before_quote = Mock(side_effect=Problem("The business is unavailable.", 503))
        self.send(request(branch="West"), first["context"], expected=503)
        saved = self.send(SAVE, first["context"])
        self.before_quote = None
        renewed = self.send(resume(saved))
        self.assertEqual(renewed["inputs"], {**FIELDS, "branch": "West"})
        self.assertEqual(renewed["status"], "awaiting_confirmation")
        self.assertFalse(self.orders)

    def test_model_must_explicitly_continue_a_valid_draft(self):
        for continued, uncertain, fields in [
            (True, False, {"quantity": "2"}),
            (False, False, {}),
            (True, True, {}),
        ]:
            first = self.send(request("stock", units="2", branch="East"))
            decision = {**request(), "continue_draft": continued, "uncertain": uncertain}
            with patch.object(language, "query", side_effect=[{"remote": False}, decision]) as model:
                result = self.send("What would those cost?", first["context"])
                self.assertNotIn("East", model.call_args.args[1].model_dump_json())
            self.assertEqual(result["inputs"], fields)
        self.assertFalse(self.previews)

    def test_a_model_flag_cannot_reuse_a_draft_over_an_unexplained_edit(self):
        for text in (
            "Do not quote that",
            "Same but not West",
            "New order for West",
            "Cancel those",
            "Same but make it four",
            "Stessi, ma ora quattro",
            "Quote those for West instead",
        ):
            with self.subTest(text=text):
                first = self.send(request("stock", units="2", branch="East"))
                decision = {**request(), "continue_draft": True}
                with patch.object(language, "query", side_effect=[{"remote": False}, decision]):
                    reply = self.send(text, first["context"])
                self.assertEqual(reply["inputs"], {})
                self.assertNotIn("confirmation", reply)
        self.assertFalse(self.previews)

    def test_disallowed_or_incompatible_policies_are_rejected(self):
        for memory in (
            {"preferences": ["branch"]},
            {"request_hours": 1},
            {"request_fields": ["branch"], "request_hours": 721},
            {"request_fields": ["unknown"], "request_hours": 1},
        ):
            with self.assertRaises(ValueError):
                Connected.model_validate(
                    {**tool("guest", **memory), "connector": "desk", "build": BUILD, "kind": "connected"}
                )
        caps = connectors.catalog(self.store, "desk")
        for origin, key in [("member", "quantity"), ("stock", "branch"), ("stock", "absent")]:
            changed = caps["reserve"].model_copy(deep=True)
            changed.memory.carry_from = {origin: {"quantity": key}}
            with self.assertRaises(ValueError):
                changed.check_sources(caps)
        ordinary = self.send(request("ordinary", **FIELDS))
        self.send(SAVE, ordinary["context"], expected=400)
        self.assertEqual(
            customer_memory.overview(self.store)["counts"]["request_memory"]["unexpired"], 0
        )

    def test_customer_guide_explains_only_enabled_memory_options(self):
        catalog = {tool["name"]: tool for tool in self.client.get("/agent/tools").json()["tools"]}
        self.assertEqual(catalog["stock"]["requestMemory"], {"hours": 2, "fields": ["units"]})
        self.assertEqual(catalog["member"]["customerPreferences"], ["branch"])
        self.assertNotIn("customerPreferences", catalog["reserve"])
        self.assertNotIn("requestMemory", catalog["ordinary"])
        methods = (
            "save_request",
            "resume_request",
            "forget_request",
            "set_preferences",
            "show_preferences",
            "forget_preferences",
        )
        guide = self.client.get("/agent").text
        self.names = ["ordinary"]
        self.start()
        plain = self.client.get("/agent").text
        for method in methods:
            self.assertIn(method, guide)
            self.assertNotIn(method, plain)

    def test_private_references_stay_out_of_model_calls_and_business_inputs(self):
        provider = Mock(calls=0, remote=False)
        provider.complete.side_effect = AssertionError("A private reference reached the provider.")
        agent = language.Agent(self.store, provider)
        cap = connectors.catalog(self.store, "desk")["ordinary"].model_copy(deep=True)
        cap.fields = [ConnectedField(key="note", label="Note", example="Pickup")]
        for ref in ("draft_" + "a" * 48, "op_" + "b" * 40, "OK-" + "C" * 16):
            message = "Lookup" + ref
            with self.assertRaises(Problem):
                agent.ask(language.Question(question=message))
            with self.assertRaises(Problem):
                runtime.connected_inputs(cap, {"note": message})
        provider.complete.assert_not_called()

    def test_explicit_save_keeps_only_allowed_fields_and_hides_references(self):
        first = self.send(request("stock", units="2", branch="West"))
        with patch.object(language, "query", side_effect=AssertionError("Unnecessary model call")):
            saved = self.send("Salva bozza", first["context"])
            self.assertEqual(saved["saved_fields"], ["units"])
            self.assertEqual(saved["expires_in_seconds"], 7200)
            self.assertTrue(language.PRIVATE.search("My draft is " + saved["reference"]))
            self.send("Resume draft_bad", expected=400)
            with self.store.connect() as db:
                row = db.execute("SELECT * FROM saved_requests").fetchone()
                self.assertEqual(json.loads(row["fields"]), {"units": "2"})
                self.assertNotIn(saved["reference"], json.dumps(dict(row)))
            summary = customer_memory.overview(self.store)
            self.assertNotIn(saved["reference"], json.dumps(summary))
            self.assertNotIn("West", json.dumps(summary))
            self.send(resume(saved), first["context"], expected=400)
            restored = self.send("Riprendi " + saved["reference"])
            self.assertEqual(restored["missing"], ["branch"])
            self.assertEqual(restored["inputs"], {"units": "2"})

    def test_offer_expires_with_the_original_conversation(self):
        contexts = [self.send(request(quantity="2"))["context"] for _ in range(2)]
        self.clock.return_value += 3600 - 30
        offers = [self.send(request(branch="East"), cid) for cid in contexts]
        for offer in offers:
            self.assertEqual(offer["expires_in_seconds"], 30)
            self.assertIn("30 seconds", offer["reply"])
            self.assertEqual(offer["expires_at"], int(self.clock.return_value) + 30)
            self.assertIn("UTC", offer["reply"])
        self.clock.return_value += 29
        result = self.send({"confirm": offers[0]["confirmation"]}, contexts[0])
        self.assertEqual(result["status"], "confirmed")
        self.clock.return_value += 1
        self.send({"confirm": offers[1]["confirmation"]}, contexts[1], expected=404)
        self.assertEqual(len(self.orders), 1)

    def test_offer_must_still_be_valid_after_checking_the_adapter(self):
        offer = self.send(request(**FIELDS))

        def delayed(*_):
            self.clock.return_value = offer["expires_at"]

        with patch.object(connectors, "checked", side_effect=delayed):
            self.send({"confirm": offer["confirmation"]}, offer["context"], expected=409)
        self.assertFalse(self.orders)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM operations").fetchone()[0], 0)

    def test_offer_requires_one_more_turn_for_confirmation(self):
        def partial_request(turns):
            context = None
            for _ in range(turns):
                context = self.send(request(quantity="2"), context)["context"]
            return context

        rejected = self.send(request(branch="East"), partial_request(23), expected=409)
        self.assertIn("new conversation", rejected["reply"].lower())
        self.assertNotIn("OK-", rejected["reply"])
        self.assertFalse(self.orders)
        offer = self.send(request(branch="East"), partial_request(22))
        result = self.send({"confirm": offer["confirmation"]}, offer["context"])
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(len(self.orders), 1)

    def test_poppy_receipt_survives_expiry_during_dispatch(self):
        scope = Exposure.select(self.store.read(), ["reserve"], False, actions=True)

        def send(data, previous=None):
            path = BASE
            params = {"wait": "1"}
            body = {"id": uuid.uuid4().hex, "message": {"author": {"type": "agent"}, "data": data}}
            if previous:
                path += f"/{previous['conversation_id']}/messages"
                params["cursor"] = previous["cursor"]
            page, status = poppy(self.store, scope, "test", "POST", path, params, body)
            self.assertEqual(status, 202 if previous else 201)
            self.assertEqual([e["message"]["role"] for e in page["events"]], ["user", "company"])
            return page

        def delayed_status(store, name, message):
            if message["phase"] == "status":
                self.clock.return_value += 2
                # Another customer's turn can sweep expired rows while the business replies.
                customer_memory.overview(store, purge=True)
            return self.business(store, name, message)

        first = send(request(quantity="2"))
        self.clock.return_value += 3600 - 30
        offer = send(request(branch="East"), first)
        code = offer["events"][-1]["message"]["data"]["confirmation"]
        self.clock.return_value += 29
        with patch.object(connectors, "_request", delayed_status):
            page = send({"confirm": code}, offer)
        receipt = page["events"][-1]["message"]["data"]
        self.assertEqual(receipt["status"], "confirmed")
        with self.assertRaises(Problem) as expired:
            poppy(self.store, scope, "test", "GET", f"{BASE}/{first['conversation_id']}/events", {}, {})
        self.assertEqual(expired.exception.status, 404)
        with self.store.connect() as db:
            row = db.execute(
                "SELECT outcome FROM operations WHERE reference=?", (receipt["reference"],)
            ).fetchone()
            self.assertEqual(json.loads(row["outcome"])["status"], "confirmed")
        self.assertEqual(len(self.orders), 1)

    def test_resuming_after_restart_requires_fresh_terms_and_approval(self):
        first = self.send(request(**FIELDS))
        mid = uuid.uuid4().hex
        saved = self.send(SAVE, first["context"], mid=mid)
        self.assertEqual(self.send(SAVE, first["context"], mid=mid), saved)
        self.send({"confirm": first["confirmation"]}, first["context"], expected=409)
        self.clock.return_value += 3601
        self.store = Store("rental", self.root)
        self.start()
        self.cost = 55
        new = self.send(resume(saved))
        self.assertTrue(new["resumed"])
        self.assertEqual(new["values"], {"total": 55})
        self.assertNotEqual(first["confirmation"], new["confirmation"])
        self.send({"confirm": first["confirmation"]}, new["context"], expected=409)
        self.clock.return_value += 900
        self.send({"confirm": new["confirmation"]}, new["context"], expected=409)
        self.assertFalse(self.orders)

    def test_simultaneous_resumes_and_confirmation_retries_create_one_order(self):
        saved = self.send(SAVE, self.send(request(**FIELDS))["context"])
        self.before_quote = threading.Barrier(2, timeout=5).wait
        with ThreadPoolExecutor(max_workers=2) as pool:
            resumes = list(pool.map(lambda _: self.send(resume(saved), expected=None), range(2)))
            self.assertEqual([r["error"] for r in resumes if "error" in r], [404])
            new = next(r for r in resumes if "error" not in r)
            self.assertFalse(self.orders)
            self.before_quote = None
            mid = uuid.uuid4().hex

            def confirm(_):
                return self.send({"confirm": new["confirmation"]}, new["context"], mid=mid)

            approvals = list(pool.map(confirm, range(2)))
        # A later message with its own ID should also find the first receipt.
        approvals.append(self.send({"confirm": new["confirmation"]}, new["context"]))
        self.assertEqual(len({r["reference"] for r in approvals}), 1)
        self.assertEqual(len(self.orders), 1)
        self.send(resume(saved), expected=404)

    def test_late_adapter_check_failure_returns_the_completed_retry(self):
        offer = self.send(request(**FIELDS))
        mid = uuid.uuid4().hex
        checking, release = threading.Event(), threading.Event()
        checked = connectors.checked

        def delayed(*args, **kwargs):
            if checking.is_set():
                return checked(*args, **kwargs)
            checking.set()
            self.assertTrue(release.wait(5))
            raise Problem("Unavailable", 503)

        def confirm():
            return self.send({"confirm": offer["confirmation"]}, offer["context"], mid=mid)

        with patch.object(connectors, "checked", delayed), ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(confirm)
            try:
                self.assertTrue(checking.wait(5))
                completed = confirm()
            finally:
                release.set()
            self.assertEqual(completed["status"], "confirmed")
            self.assertEqual(first.result(), completed)
        self.assertEqual(len(self.orders), 1)

    def test_expiry_revocation_and_cleanup_leave_business_receipts_alone(self):
        first = self.send(request(**FIELDS))
        confirmed = self.send({"confirm": first["confirmation"]}, first["context"])
        saved = self.send(SAVE, self.send(request(**FIELDS))["context"])
        self.send({"memory": "forget_request", "reference": saved["reference"]})
        self.send(resume(saved), expected=404)
        expiring = self.send(SAVE, self.send(request(**FIELDS))["context"])
        self.clock.return_value += expiring["expires_in_seconds"]
        self.send(resume(expiring), expected=404)
        self.assertEqual(customer_memory.overview(self.store)["counts"]["request_memory"]["expired"], 1)
        self.assertGreater(customer_memory.overview(self.store, purge=True)["removed"], 0)
        result = self.send(request("operation_status", reference=confirmed["reference"]))
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(len(self.orders), 1)

    @contextmanager
    def pending_preview(self, *args, **kwargs):
        started, release = threading.Event(), threading.Event()

        def wait_for_reply():
            started.set()
            self.assertTrue(release.wait(5))

        self.before_quote = wait_for_reply
        with ThreadPoolExecutor(max_workers=1) as pool:
            attempt = pool.submit(self.send, *args, **kwargs)
            self.assertTrue(started.wait(5))
            try:
                yield
            finally:
                release.set()
                self.before_quote = None
            attempt.result()

    def test_edit_invalidates_old_confirmation_before_the_business_replies(self):
        first = self.send(request(**FIELDS))
        with self.pending_preview(request(branch="West"), first["context"]):
            self.send({"confirm": first["confirmation"]}, first["context"], expected=409)
        self.assertFalse(self.orders)

    def test_private_edits_and_restart_preserve_a_saved_request_and_approved_preferences(self):
        saved = self.send(SAVE, self.send(request(**FIELDS))["context"])
        self.send(PREFER, who="alice")
        preferences = self.send(SHOW, who="alice")["preferences"]
        self.assertTrue(preferences)
        settings = self.store.read()
        settings.config.local_model = "another-local-model"
        self.assertEqual(self.store.save(settings)["service_effect"], "private")
        self.start()
        self.assertEqual(self.send(SHOW, who="alice")["preferences"], preferences)
        self.assertEqual(self.send(SHOW, who="bob")["preferences"], {})
        self.assertTrue(self.send(resume(saved))["resumed"])
        self.assertFalse(self.orders)

    def test_revocation_before_new_preview_and_changed_revision_block_resume(self):
        saved = self.send(SAVE, self.send(request(**FIELDS))["context"])
        with self.pending_preview(resume(saved), expected=404):
            self.send({"memory": "forget_request", "reference": saved["reference"]})
        another = self.send(SAVE, self.send(request(**FIELDS))["context"])
        snapshot = self.store.read()
        snapshot.config.business.name = "New rental service"
        self.store.save(snapshot)
        self.start()
        self.send(resume(another), expected=404)
        self.assertFalse(self.orders)

    def test_preference_revocation_during_preview_requires_a_fresh_request(self):
        self.send(PREFER, who="alice")
        with self.pending_preview(request("member", quantity="2"), who="alice", expected=409):
            self.send(FORGET, who="alice")
        self.assertEqual(self.send(SHOW, who="alice")["preferences"], {})
        self.assertFalse(self.orders)

    def test_expiry_is_checked_after_obtaining_the_write_lock(self):
        saved = self.send(SAVE, self.send(request(**FIELDS))["context"])
        original = self.store.connect

        @contextmanager
        def delayed(*, write=False):
            with original(write=write) as db:
                if write:
                    self.clock.return_value += saved["expires_in_seconds"]
                yield db

        with patch.object(self.store, "connect", delayed):
            self.send(resume(saved), expected=404)
        self.assertFalse(self.orders)

    def test_account_preferences_are_opt_in_and_apply_only_to_new_structured_requests(self):
        self.send(PREFER, who=None, expected=401)
        self.send(PREFER, who="phone", expected=403)
        for invalid in ({"branch": "North"}, {"quantity": "4"}):
            self.send({**PREFER, "inputs": invalid}, who="alice", expected=400)
        self.assertEqual(self.send(SHOW, who="alice")["preferences"], {})
        mid = uuid.uuid4().hex
        self.send(PREFER, who="alice", mid=mid)
        self.assertEqual(self.send(SHOW, who="bob")["preferences"], {})
        self.assertEqual(self.send({**SHOW, "tool": "other"}, who="alice")["preferences"], {})
        self.assertEqual(self.send("member", who="alice")["inputs"], {})
        fresh = self.send(request("member", quantity="2"), who="alice")
        self.assertEqual(fresh["inputs"]["branch"], "West")
        self.assertEqual(fresh["applied_preferences"], ["branch"])
        explicit = self.send(request("member", **FIELDS), who="alice")
        self.assertEqual(explicit["inputs"], FIELDS)
        self.assertNotIn("applied_preferences", explicit)
        self.send(FORGET, who="alice")
        # A late retry must not restore a choice the customer has removed.
        self.send(PREFER, who="alice", mid=mid)
        self.assertEqual(self.send(SHOW, who="alice")["preferences"], {})
        self.assertEqual(self.send(request("member", quantity="2"), who="alice")["missing"], ["branch"])
        self.assertFalse(self.orders)

    def test_resumption_is_bound_to_customer_and_independent_of_new_preferences(self):
        quote = self.send(request("member", **FIELDS), who="alice")
        saved = self.send(SAVE, quote["context"], who="alice")
        self.send(PREFER, who="alice")
        for who in (None, "bob", "phone"):
            self.send(resume(saved), who=who, expected=404)
        self.assertEqual(self.send(resume(saved), who="alice")["inputs"], FIELDS)
        self.clock.return_value += customer_memory.PREFERENCE_DAYS * 86400
        self.assertEqual(self.send(SHOW, who="alice")["preferences"], {})
        self.assertFalse(self.orders)
