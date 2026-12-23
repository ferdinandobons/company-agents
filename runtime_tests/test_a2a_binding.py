"""Exercise both A2A 1.0 transports through the public gateway and a fictional business."""

from __future__ import annotations

import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from runtime_tests import test_customer_access as shop
from runtime_tests import test_gateway as studio

VERSION = {"A2A-Version": "1.0"}
SEND = "/agent/message:send"
RPC = "/agent/rpc"


def rpc(params, request_id=0, method="SendMessage"):
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}


class A2ABinding(unittest.TestCase):
    def business(self, fixture=studio.Gateway):
        # Reuse the isolated workspaces without inheriting their entire test suites.
        business = fixture()
        self.addCleanup(business.doCleanups)
        business.setUp()
        self.web = business.client
        return business

    def answer(self, path, body, **headers):
        response = self.web.post(path, json=body, headers={**VERSION, **headers})
        self.assertEqual(response.status_code, 200, response.text[:200])
        payload = response.json()
        if path == RPC:
            self.assertEqual(response.headers["content-type"], "application/json")
            self.assertEqual(set(payload), {"jsonrpc", "id", "result"})
            self.assertEqual((payload["jsonrpc"], payload["id"]), ("2.0", body["id"]))
            payload = payload["result"]
        else:
            self.assertEqual(response.headers["content-type"], "application/a2a+json")
        self.assertEqual(set(payload), {"message"})
        message = payload["message"]
        self.assertEqual(message["role"], "ROLE_AGENT")
        self.assertTrue(message["contextId"] and message["messageId"])
        self.assertEqual(message["metadata"]["channel"], "A2A")
        return message

    def test_follow_both_interfaces_and_request_a_direct_reply_while_polling(self):
        self.business()
        card = self.web.get("/.well-known/agent-card.json").json()
        endpoints = {row["protocolBinding"]: row["url"] for row in card["supportedInterfaces"]}
        self.assertEqual(endpoints["HTTP+JSON"] + "/message:send", studio.BASE_URL + SEND)
        self.assertEqual(endpoints["JSONRPC"], studio.BASE_URL + RPC)
        self.assertTrue(all(row["protocolVersion"] == "1.0" for row in card["supportedInterfaces"]))
        self.assertFalse(card["capabilities"]["streaming"])
        for path in (RPC, SEND):
            with self.subTest(path=path):
                params = studio.a2a(
                    {"text": "Opening hours", "mediaType": "text/plain", "metadata": {"source": "test"}}
                )
                params["message"].update(metadata={}, extensions=[], referenceTaskIds=[])
                params["configuration"] = {
                    "returnImmediately": True,
                    "historyLength": 0,
                    "acceptedOutputModes": ["text/plain", "application/json"],
                }
                message = self.answer(path, rpc(params) if path == RPC else params)
                self.assertEqual(message["parts"], [{"text": studio.HOURS}])
                self.assertEqual(message["metadata"]["status"], "answered")

    def test_uuid_variants_and_structured_output(self):
        self.business()
        for mid in (
            str(uuid.uuid4()),
            uuid.uuid4().hex,
            "msg-" + str(uuid.uuid4()),
            "msg_" + uuid.uuid4().hex,
        ):
            with self.subTest(mid=mid):
                params = studio.action("opening_hours", {}, mid=mid)
                params["configuration"] = {"acceptedOutputModes": ["application/json"]}
                params["message"]["parts"][0]["mediaType"] = "application/json"
                result = self.answer(RPC, rpc(params, "read"))
                self.assertEqual(result, self.answer(SEND, params))
                (part,) = result["parts"]
                self.assertEqual(set(part), {"data", "mediaType"})
                self.assertEqual(part["mediaType"], "application/json")
                self.assertEqual(part["data"]["text"], studio.HOURS)
                self.assertEqual(part["data"]["status"], "answered")

    def test_version_failure_and_request_method_errors(self):
        self.business()
        params = studio.a2a({"text": "Opening hours"})
        for headers in ({}, {"A2A-Version": "0.3"}, {"A2A-Version": "9.9"}):
            with self.subTest(headers=headers):
                rest = self.web.post(SEND, headers=headers, json=params)
                self.assertEqual(rest.status_code, 400)
                self.assertEqual(rest.json()["error"]["details"][0]["reason"], "VERSION_NOT_SUPPORTED")
                reply = self.web.post(RPC, headers=headers, json=rpc(params, "retry"))
                self.assertEqual(reply.json()["error"]["code"], -32009)
                self.assertEqual(reply.json()["id"], "retry")
        for method, code in (
            ("UnknownMethod", -32601),
            ("GetTask", -32001),
            ("SendStreamingMessage", -32004),
            ("CreateTaskPushNotificationConfig", -32003),
        ):
            with self.subTest(method=method):
                reply = self.web.post(RPC, headers=VERSION, json=rpc({"id": "missing"}, 1, method))
                self.assertEqual(reply.status_code, 200)
                self.assertEqual(reply.json()["error"]["code"], code)
                self.assertEqual(reply.json()["id"], 1)

    def test_stateless_task_bindings_never_expose_order_history(self):
        self.business()
        empty = {"tasks": [], "pageSize": 5, "nextPageToken": "", "totalSize": 0}
        self.assertEqual(self.web.get("/agent/tasks?pageSize=5", headers=VERSION).json(), empty)
        reply = self.web.post(RPC, headers=VERSION, json=rpc({"pageSize": 5}, method="ListTasks"))
        self.assertEqual(reply.json()["result"], empty)
        for verb, path, method, reason, code in (
            ("GET", "extendedAgentCard", "GetExtendedAgentCard", "UNSUPPORTED_OPERATION", -32004),
            ("POST", "message:stream", "SendStreamingMessage", "UNSUPPORTED_OPERATION", -32004),
            ("POST", "tasks/a:subscribe", "SubscribeToTask", "UNSUPPORTED_OPERATION", -32004),
            ("GET", "tasks/a", "GetTask", "TASK_NOT_FOUND", -32001),
            ("POST", "tasks/a:cancel", "CancelTask", "TASK_NOT_FOUND", -32001),
            (
                "GET",
                "tasks/a/pushNotificationConfigs",
                "ListTaskPushNotificationConfigs",
                "PUSH_NOTIFICATION_NOT_SUPPORTED",
                -32003,
            ),
            (
                "DELETE",
                "tasks/a/pushNotificationConfigs/b",
                "DeleteTaskPushNotificationConfig",
                "PUSH_NOTIFICATION_NOT_SUPPORTED",
                -32003,
            ),
        ):
            with self.subTest(path=path):
                reply = self.web.request(
                    verb, "/agent/" + path, headers=VERSION, json={} if verb == "POST" else None
                )
                self.assertEqual(reply.json()["error"]["details"][0]["reason"], reason)
                error = self.web.post(RPC, headers=VERSION, json=rpc({}, method=method))
                self.assertEqual(error.json()["error"]["code"], code)

    def test_patch_versions_and_valid_json_with_an_invalid_rpc_envelope(self):
        self.business()
        text = studio.a2a({"text": "Opening hours", "mediaType": 'Text/Plain; charset="UTF-8"'})
        text["configuration"] = {"acceptedOutputModes": ["APPLICATION/JSON; charset=utf-8"]}
        self.assertIn(
            "data", self.web.post(SEND, headers=VERSION, json=text).json()["message"]["parts"][0]
        )
        text["message"]["parts"][0]["mediaType"] = "text/plain; charset=ansi"
        self.assertEqual(self.web.post(SEND, headers=VERSION, json=text).status_code, 400)
        for version in ("1.0.0", "1.0.2"):
            reply = self.web.post(
                SEND, headers={"A2A-Version": version}, json=studio.a2a({"text": "Opening hours"})
            )
            self.assertEqual(reply.status_code, 200)
        rest = self.web.post(SEND, headers=VERSION, json={})
        self.assertEqual(rest.headers["content-type"], "application/a2a+json")
        for raw in ("[]", "true", "42", "null"):
            reply = self.web.post(
                RPC, headers={**VERSION, "Content-Type": "application/json"}, content=raw
            )
            self.assertEqual(reply.json()["error"]["code"], -32600)

    def test_invalid_envelopes_never_submit_a_message(self):
        self.business()
        malformed = self.web.post(
            RPC, headers={**VERSION, "Content-Type": "application/json"}, content=b'{"jsonrpc":'
        ).json()
        self.assertIsNone(malformed["id"])
        self.assertEqual(malformed["error"]["code"], -32700)
        params = studio.a2a({"text": "Opening hours"})
        for body, code, identifier in (
            (params, -32600, None),
            (rpc(params, True), -32600, None),
            (rpc(params, None), -32600, None),
            (rpc([], "not-an-object"), -32602, "not-an-object"),
        ):
            with self.subTest(code=code, identifier=identifier):
                response = self.web.post(RPC, headers=VERSION, json=body).json()
                self.assertEqual(set(response), {"jsonrpc", "error", "id"})
                self.assertEqual(response["error"]["code"], code)
                self.assertEqual(response["id"], identifier)

    def test_error_mapping_uses_the_same_reason_for_both_transports(self):
        self.business()
        params = studio.a2a({"text": "Opening hours"})
        task = {"message": {**params["message"], "taskId": "missing"}}
        push = {
            **params,
            "configuration": {"taskPushNotificationConfig": {"url": "https://test.example"}},
        }
        image = {"configuration": {"acceptedOutputModes": ["image/png"]}, **params}
        for body, code, reason, rpc_code in (
            (task, 404, "TASK_NOT_FOUND", -32001),
            (push, 400, "PUSH_NOTIFICATION_NOT_SUPPORTED", -32003),
            (image, 400, "CONTENT_TYPE_NOT_SUPPORTED", -32005),
            (
                studio.a2a({"url": "https://test.example/file"}),
                400,
                "CONTENT_TYPE_NOT_SUPPORTED",
                -32005,
            ),
        ):
            with self.subTest(reason=reason):
                rest = self.web.post(SEND, headers=VERSION, json=body)
                self.assertEqual(rest.status_code, code)
                error = rest.json()["error"]
                self.assertEqual(error["code"], code)
                self.assertTrue(error["message"])
                info = error["details"][0]
                self.assertEqual(info["@type"], "type.googleapis.com/google.rpc.ErrorInfo")
                self.assertEqual(info["domain"], "a2a-protocol.org")
                self.assertEqual(info["reason"], reason)
                reply = self.web.post(RPC, headers=VERSION, json=rpc(body, 3)).json()
                self.assertEqual(reply["error"]["code"], rpc_code)
                self.assertEqual(reply["id"], 3)

    def test_invalid_message_fields_fail_before_writing(self):
        business = self.business()
        valid = studio.action("request_rental", studio.RENTAL)
        for fields, configuration in (
            ({"messageId": "1"}, {}),
            ({"messageId": str(uuid.uuid4()) + "-more"}, {}),
            ({"role": "ROLE_AGENT"}, {}),
            ({"parts": [{"text": "hello", "data": {"confirm": "yes"}}]}, {}),
            ({"parts": [{"text": "hello", "metadata": ["invalid"]}]}, {}),
            ({}, {"historyLength": -1}),
            ({}, {"historyLength": True}),
            ({}, {"returnImmediately": 1}),
            ({}, {"acceptedOutputModes": ["text/plain", 5]}),
        ):
            with self.subTest(fields=fields, configuration=configuration):
                params = {"message": {**valid["message"], **fields}, "configuration": configuration}
                self.assertEqual(self.web.post(SEND, headers=VERSION, json=params).status_code, 400)
                self.assertIn("error", self.web.post(RPC, headers=VERSION, json=rpc(params)).json())
        with business.store.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM turns").fetchone()[0], 0)

    def test_guest_rental_stays_pending_for_staff_after_mixed_retries(self):
        business = self.business()
        request = studio.action("request_rental", studio.RENTAL)
        offer = self.answer(SEND, request)
        self.assertEqual(offer, self.answer(RPC, rpc(request, "preview")))
        self.assertEqual(offer["metadata"]["inputs"], studio.RENTAL)
        self.assertFalse(business.store.inbox())
        confirm = studio.a2a(
            {"data": {"confirm": offer["metadata"]["confirmation"]}}, offer["contextId"]
        )
        receipt = self.answer(SEND, confirm)
        self.assertEqual(receipt, self.answer(RPC, rpc(confirm, "retry")))
        self.assertEqual(receipt["metadata"]["status"], "pending")
        (saved,) = business.store.inbox()
        self.assertEqual(saved["reference"], receipt["metadata"]["reference"])
        self.assertEqual(saved["channel"], "A2A")

    def test_simultaneous_retries_across_transports_dispatch_one_business_action(self):
        business = self.business(shop.CustomerAccess)
        order = studio.action(shop.TOOL, {"count": "2"})
        auth = {"Authorization": "Bearer " + business.alice}
        offer = self.answer(RPC, rpc(order, "first"), **auth)
        self.assertEqual(offer, self.answer(SEND, order, **auth))
        self.assertEqual(business.calls().count("prepare"), 1)
        self.assertEqual(offer["metadata"]["status"], "awaiting_confirmation")
        confirm = studio.a2a(
            {"text": "Confirm " + offer["metadata"]["confirmation"]}, offer["contextId"]
        )
        alice = business.headers(business.alice, shop.TOOL)
        bob = business.headers(business.bob, shop.TOOL)
        blocked = self.web.post(RPC, json=rpc(confirm), headers=bob)
        self.assertIn("error", blocked.json())
        combined = {
            "message": {**confirm["message"], "parts": [*confirm["message"]["parts"], {"text": "Wait"}]}
        }
        self.assertIn("error", self.web.post(RPC, json=rpc(combined), headers=alice).json())
        self.assertNotIn("commit", business.calls())
        # A retry can arrive before the first caller has received its final receipt.
        attempts = [(RPC, rpc(confirm, "approve")), (SEND, confirm), (RPC, rpc(confirm, 7))]
        ready = Barrier(len(attempts), timeout=5)

        def retry(pair):
            ready.wait()
            return self.answer(*pair, **alice)

        with ThreadPoolExecutor(max_workers=len(attempts)) as workers:
            replies = list(workers.map(retry, attempts))
        receipt = self.answer(RPC, rpc(confirm, "check"), **alice)
        self.assertEqual(receipt["metadata"]["status"], "confirmed")
        self.assertEqual(receipt["metadata"]["external_id"], "ORDER-1")
        for reply in replies:
            self.assertEqual(reply["messageId"], receipt["messageId"])
            self.assertEqual(reply["metadata"]["reference"], receipt["metadata"]["reference"])
            self.assertIn(reply["metadata"]["status"], {"verifying", "confirmed"})
        self.assertEqual(receipt, self.answer(SEND, confirm, **alice))
        changed = studio.a2a({"text": "Cancel"}, offer["contextId"], confirm["message"]["messageId"])
        self.assertEqual(self.web.post(SEND, json=changed, headers=alice).status_code, 409)
        self.assertEqual(business.calls().count("commit"), 1)

    def test_protected_tool_challenges_both_clients_and_redacts_a_misplaced_token(self):
        business = self.business(shop.CustomerAccess)
        order = studio.action(shop.TOOL, {"count": "2"})
        for path, body in ((SEND, order), (RPC, rpc(order))):
            with self.subTest(path=path):
                reply = self.web.post(path, json=body)
                self.assertEqual(reply.status_code, 401)
                self.assertEqual(reply.headers["www-authenticate"], "Bearer")
                self.assertIn("error", reply.json())
        auth = business.headers(business.alice, shop.TOOL)
        response = self.web.post(RPC, headers=auth, json=rpc(order, business.alice))
        self.assertEqual(response.status_code, 403)
        self.assertNotIn(business.alice, response.text)
        self.assertIsNone(response.json()["id"])
        self.assertNotIn("prepare", business.calls())
