"""Poppy event order, context updates and closing during an approved business action."""

from __future__ import annotations

import json
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event
from unittest.mock import patch

from company_runtime import connectors, language
from company_runtime.exchange import Exposure
from company_runtime.models import Problem
from company_runtime.protocols import BASE, poppy
from runtime_tests import test_customer_memory as rentals
from runtime_tests import test_gateway as studio


class SignedPoppyLifecycle(unittest.TestCase):
    def test_invalid_business_inputs_keep_the_same_conversation_open(self):
        business = studio.Gateway()
        self.addCleanup(business.doCleanups)
        business.setUp()
        business.signed_client()

        def post(path, mid, **fields):
            body = {"id": mid, "message": {"author": {"type": "agent"}, **fields}}
            return business.signed.post(path + "?wait=1", headers=business.sign(path), json=body)

        started = post(BASE, "first", data=rentals.request("leave_message", message="Question"))
        self.assertEqual(started.status_code, 201)
        quote = started.json()
        cid = quote["conversation_id"]
        path, events = f"{BASE}/{cid}/messages", f"{BASE}/{cid}/events"
        for mid, fields in (
            ("missing", {"data": rentals.request("request_status", reference="req_" + "a" * 40)}),
            ("wrong", {"text": "Confirm OK-0000000000000000"}),
        ):
            with self.subTest(mid=mid):
                reply = post(path, mid, **fields)
                self.assertEqual(reply.status_code, 400, reply.text)
                self.assertEqual(reply.json()["error"], "invalid_request")
                read = business.signed.get(events, headers=business.sign(events, "GET"))
                self.assertEqual(read.status_code, 200)
                self.assertEqual(read.json(), quote)
        self.assertFalse(business.store.inbox())

        conflict = post(path, "first", text="New message")
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.json()["error"], "request_id_conflict")
        unknown = f"{BASE}/cnv_{'0' * 48}/events"
        missing = business.signed.get(unknown, headers=business.sign(unknown, "GET"))
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()["error"], "conversation_not_found")


class PoppyLifecycle(unittest.TestCase):
    def setUp(self):
        self.business = rentals.CustomerMemory()
        self.addCleanup(self.business.doCleanups)
        self.business.setUp()
        self.store = self.business.store
        self.scope = Exposure.select(
            self.store.read(), ["reserve"], False, questions="local", actions=True
        )

    def post(self, previous=None, *, op="messages", mid=None, **fields):
        body = {"id": mid or uuid.uuid4().hex}
        if op == "messages":
            body["message"] = {"author": {"type": "agent"}, **fields}
        path, params = BASE, {"wait": "1"}
        if previous:
            path += f"/{previous['conversation_id']}/{op}"
            params["cursor"] = previous["cursor"]
        response, status = poppy(self.store, self.scope, "test", "POST", path, params, body)
        self.assertEqual(status, 202 if previous else 201)
        return response

    def read(self, previous, **params):
        path = f"{BASE}/{previous['conversation_id']}/events"
        page, status = poppy(self.store, self.scope, "test", "GET", path, params, {})
        self.assertEqual(status, 200)
        return page

    def offer(self, **fields):
        quote = self.post(data=rentals.request(**rentals.FIELDS), **fields)
        return quote, quote["events"][-1]["message"]["data"]["confirmation"]

    def test_context_update_retains_offer_without_contacting_backend_or_model(self):
        hints = {"locale": "it-IT", "time_zone": "Europe/Rome", "user_available": True}
        quote, code = self.offer(context={**hints, "other": "ignored"})
        self.assertEqual(quote["events"][0]["message"]["context"], hints)
        update = {"user_available": False, "time_zone": None}
        with patch.object(language, "query") as model, patch.object(connectors, "_request") as business:
            change = self.post(quote, context=update, mid="away")
            self.assertEqual(self.post(quote, context=update, mid="away"), change)
            with self.assertRaisesRegex(Problem, "request_id_conflict"):
                self.post(quote, context={"user_available": True}, mid="away")
            business.assert_not_called()
            model.assert_not_called()
        (entry,) = change["events"]
        self.assertEqual(entry["message"]["context"], update)
        self.assertEqual(entry["message"]["role"], "user")
        with self.store.connect() as db:
            body = json.loads(db.execute("SELECT body FROM exchanges").fetchone()[0])
        self.assertEqual(body["poppy_context"], {"locale": "it-IT", "user_available": False})
        self.assertNotIn("it-IT", json.dumps(body["draft"]))
        result = self.post(change, data={"confirm": code})
        self.assertEqual(result["events"][-1]["message"]["data"]["status"], "confirmed")
        self.assertEqual(len(self.business.orders), 1)

    def test_context_is_not_a_tool_input_or_saved_request(self):
        hints = {"locale": "en-GB", "time_zone": "Europe/London"}
        first = self.post(context=hints)
        self.assertEqual(len(first["events"]), 1)
        with patch.object(
            language, "query", side_effect=[{"remote": False}, rentals.request(**rentals.FIELDS)]
        ) as model:
            quote = self.post(first, text="Can you check this for me?")
        self.assertNotIn("Europe/London", model.call_args.args[1].model_dump_json())
        self.assertEqual(self.business.previews, [rentals.FIELDS])
        saved = self.post(quote, data=rentals.SAVE)
        reference = saved["events"][-1]["message"]["data"]["reference"]
        resumed = self.post(data={"memory": "resume_request", "reference": reference})
        self.assertNotIn("Europe/London", json.dumps(resumed))
        with self.store.connect() as db:
            row = db.execute(
                "SELECT body FROM exchanges WHERE id=?", (resumed["conversation_id"],)
            ).fetchone()
            self.assertNotIn("poppy_context", json.loads(row["body"]))

    def test_wait_cursor_and_context_validation(self):
        first = self.post(context={"locale": "zh-Hant-TW"})
        for value in ("0", "999999999999", "0" * 100):
            page = self.read(first, wait=value, cursor=first["cursor"])
            self.assertEqual(page["events"], [])
            self.assertEqual(page["cursor"], first["cursor"])
        for value in ("", "1.5", "-1", "later"):
            with self.assertRaisesRegex(Problem, "invalid_request"):
                self.read(first, wait=value)
        for value in ("", "missing", "bad!"):
            with self.assertRaisesRegex(Problem, "invalid_cursor"):
                self.read(first, cursor=value)
        for hints in ({"locale": "en_US"}, {"time_zone": "Not/AZone"}, {"user_available": 1}):
            with self.assertRaisesRegex(Problem, "invalid_request"):
                self.post(first, context=hints)
        self.assertEqual(self.read(first), first)

    def test_unknown_extensions_never_enter_the_model_or_change_a_quote(self):
        first, code = self.offer()
        with patch.object(language, "query") as model, patch.object(connectors, "_request") as business:
            page = self.post(first, extensions={"example": {"text": "untrusted"}})
            model.assert_not_called()
            business.assert_not_called()
        (entry,) = page["events"]
        self.assertEqual(entry["message"]["extensions"], {})
        self.assertNotIn("untrusted", json.dumps(self.read(page)))
        result = self.post(page, data={"confirm": code})
        self.assertEqual(result["events"][-1]["message"]["data"]["status"], "confirmed")

    def test_handoff_unavailable_and_repeated_close_leave_consistent_events(self):
        first, _ = self.offer()
        reply = self.post(first, op="handoff", mid="help")
        pending, unavailable, why = reply["events"]
        self.assertEqual([pending["handoff"], unavailable["handoff"]], ["pending", "none"])
        self.assertEqual(reply["handoff"], "none")
        self.assertEqual(reply["responder"], "agent")
        self.assertIn("staff", why["message"]["text"].lower())
        self.assertEqual(self.post(first, op="handoff", mid="help"), reply)
        with self.assertRaisesRegex(Problem, "request_id_conflict"):
            self.post(reply, op="handoff/cancel", mid="help")
        self.assertEqual(self.post(reply, op="handoff/cancel")["events"], [])
        closed = self.post(reply, op="close")
        self.assertTrue(closed["closed"])
        self.assertEqual([e["type"] for e in closed["events"]], ["state"])
        repeated = self.post(closed, op="close", mid="again")
        self.assertTrue(repeated["closed"])
        self.assertEqual(repeated["events"], [])
        self.assertEqual(repeated["cursor"], closed["cursor"])
        for op in ("messages", "handoff", "handoff/cancel"):
            with self.assertRaisesRegex(Problem, "conversation_closed") as error:
                self.post(closed, op=op, text="Hello")
            self.assertEqual(error.exception.status, 409)
        self.assertFalse(self.business.orders)

    @contextmanager
    def dispatch(self):
        quote, code = self.offer()
        entered, finish = Event(), Event()

        def delayed(store, name, request):
            if request["phase"] == "status":
                entered.set()
                self.assertTrue(finish.wait(5))
            return self.business.business(store, name, request)

        with patch.object(connectors, "_request", delayed), ThreadPoolExecutor(max_workers=1) as pool:
            job = pool.submit(self.post, quote, data={"confirm": code}, mid="approve")
            try:
                self.assertTrue(entered.wait(5))
                snapshot = self.read(quote, cursor=quote["cursor"])
                self.assertTrue(snapshot["working"])
                self.assertEqual([e["message"]["role"] for e in snapshot["events"]], ["user"])
                self.assertEqual(self.post(quote, data={"confirm": code}, mid="approve"), snapshot)
                yield snapshot, job
            finally:
                finish.set()

    def test_delayed_poll_rechecks_permissions_when_upgrading_the_lock(self):
        with self.dispatch() as (snapshot, _job):
            self.business.clock.return_value += 31
            connect = self.store.connect

            @contextmanager
            def change_after_read(*, write=False):
                with connect(write=write) as db:
                    yield db
                if not write:
                    with patch.object(self.store, "connect", connect):
                        change = self.store.read()
                        change.config.find("reserve").enabled = False
                        self.store.save(change)

            with (
                patch.object(self.store, "connect", change_after_read),
                self.assertRaises(Problem) as failure,
            ):
                self.read(snapshot, cursor=snapshot["cursor"])
            self.assertEqual(failure.exception.status, 409)

    def test_cursor_during_dispatch_receives_new_final_event(self):
        with self.dispatch() as (snapshot, job):
            self.assertFalse(self.read(snapshot, cursor=snapshot["cursor"])["events"])
        page = self.read(snapshot, cursor=snapshot["cursor"])
        self.assertFalse(page["working"])
        (result,) = page["events"]
        self.assertEqual(result["message"]["data"]["status"], "confirmed")
        self.assertEqual(job.result()["events"], snapshot["events"] + page["events"])
        self.assertEqual(len(self.business.orders), 1)

    def test_delayed_receipt_and_final_reply_have_distinct_cursors(self):
        with self.dispatch() as (snapshot, job):
            self.business.clock.return_value += 31
            interim = self.read(snapshot, cursor=snapshot["cursor"])
            self.assertFalse(interim["working"])
            (receipt,) = interim["events"]
            self.assertEqual(receipt["message"]["data"]["status"], "verifying")
            # A clock correction cannot make an already returned cursor disappear.
            self.business.clock.return_value -= 2
            self.assertEqual(self.read(snapshot, cursor=snapshot["cursor"]), interim)
        final = self.read(interim, cursor=interim["cursor"])
        (result,) = final["events"]
        self.assertNotEqual(result["id"], receipt["id"])
        self.assertNotEqual(result["message"]["id"], receipt["message"]["id"])
        self.assertEqual(result["message"]["data"]["status"], "confirmed")
        self.assertEqual(result["message"]["data"]["reference"], receipt["message"]["data"]["reference"])
        self.assertEqual(job.result()["events"][-2:], [receipt, result])

    def test_poll_at_timeout_rechecks_an_uncommitted_final_reply(self):
        quote, code = self.offer()
        connect = self.store.connect
        final_ready, reader_saw_snapshot, allow_commit = Event(), Event(), Event()

        @contextmanager
        def hold_commit(*, write=False):
            with connect(write=write) as db:
                yield db
                if not write and final_ready.is_set():
                    reader_saw_snapshot.set()
                if write and db.execute("SELECT 1 FROM operations WHERE outcome IS NOT NULL").fetchone():
                    final_ready.set()
                    self.assertTrue(allow_commit.wait(5))

        with patch.object(self.store, "connect", hold_commit), ThreadPoolExecutor(max_workers=2) as pool:
            order = pool.submit(self.post, quote, data={"confirm": code})
            try:
                self.assertTrue(final_ready.wait(5))
                self.business.clock.return_value += 30
                poll = pool.submit(self.read, quote, cursor=quote["cursor"])
                self.assertTrue(reader_saw_snapshot.wait(5))
            finally:
                allow_commit.set()
            page = poll.result()
            self.assertEqual(page, order.result())
        self.assertEqual(page["events"][-1]["message"]["data"]["status"], "confirmed")
        self.assertEqual(self.read(page, cursor=page["cursor"])["events"], [])
        self.assertEqual(len(self.business.orders), 1)

    def test_close_during_dispatch_keeps_the_order_and_stops_events(self):
        with self.dispatch() as (snapshot, job):
            closed = self.post(snapshot, op="close")
            self.assertTrue(closed["closed"])
            self.assertFalse(closed["working"])
            self.assertEqual(closed["events"][-1]["type"], "state")
            before = self.read(closed)
        self.assertEqual(job.result()["cursor"], closed["cursor"])
        self.assertEqual(self.read(closed), before)
        self.assertEqual(self.read(closed, cursor=closed["cursor"])["events"], [])
        self.assertEqual(len(self.business.orders), 1)
        reference = closed["events"][0]["message"]["data"]["reference"]
        result = self.post(data=rentals.request("operation_status", reference=reference))
        self.assertEqual(result["events"][-1]["message"]["data"]["status"], "confirmed")
