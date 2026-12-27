"""Verify access at the HTTP, workspace and adapter boundaries with fictional customers."""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import selectors
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from mcp import Client, StdioServerParameters
from starlette.testclient import TestClient

from company_runtime import cli, connectors, gateway, hosting, language, onboarding, preparation
from company_runtime.exchange import Exposure
from company_runtime.models import Problem
from company_runtime.protocols import BASE, CARD, SEND
from company_runtime.storage import STATE, private_dir
from company_runtime.store import Store

ORIGIN = "https://agent.studio.example"
TOOL = "collect_order"
ADAPTER = """
import json
import time
from pathlib import Path
from company_adapter import serve

def read(name, access):
    return dict(id=name, name=name, description="Show a collection time.", mode="read",
                fields=[], outputs=["window"], access=access)

tools = [
    read("hours", "guest"), read("pickup_time", "verified_contact"),
    read("next_order", "signed_in"),
    dict(id="collect_order", name="Collect my order", description="Request collection.",
         mode="action", access="signed_in", outputs=["count"],
         memory=dict(request_hours=3, request_fields=["count"]),
         fields=[dict(key="count",label="Boxes",format="quantity",example="2")])
]
saved = {}

def record(phase):
    with Path("calls").open("a") as out:
        print(phase, file=out)

def authorize(token):
    record("authorize")
    grant = json.loads(Path("grants").read_text()).get(token)
    # Simulate the business changing its decision between authorization and execution.
    if Path("rotate").exists():
        if Path("rotated").exists():
            return {**grant, "permission_version":"v2"}
        Path("rotated").touch()
    return grant

def handle(message):
    assert "credential" not in message and "expected_subject" not in message
    phase = message["phase"]
    record(phase)
    if message["operation"] == "hours":
        assert "customer" not in message
        return dict(status="answered", text="Open today.", values={})
    customer = message["customer"]
    if phase == "read":
        window = "Morning" if customer["permission_version"] == "v1" else "Afternoon"
        return dict(status="answered", text=window, values={"window":window})
    if phase == "prepare":
        return dict(status="offered", text="Collect the boxes.", values={"count":message["inputs"]["count"]},
                    offer_id="internal-price", expires_at=int(time.time())+600)
    key = message["operation_id"]
    if phase == "commit":
        saved[key] = (customer["subject"], message["inputs"])
        return dict(status="submitted")
    assert phase == "status"
    subject, values = saved[key]
    assert customer["subject"] == subject
    ids = dict(operation_id=key, offer_id=message["offer_id"])
    if Path("declined").exists():
        return dict(status="declined", text="Unavailable now.", **ids)
    return dict(status="confirmed", text="Ready.", values=values, external_id="ORDER-1", **ids)

serve(tools, handle, authorize=authorize)
"""


class CustomerAccess(unittest.TestCase):
    def setUp(self):
        private_dir(STATE)
        data = self.enterContext(tempfile.TemporaryDirectory(dir=STATE))
        external = self.enterContext(tempfile.TemporaryDirectory())
        self.store = Store("studio", Path(data) / "workspaces")
        onboarding.setup(self.store, onboarding.Setup(domain="studio.example"))
        self.project = Path(external).resolve() / "shop"
        self.tools = self.start_adapter(self.project, ADAPTER)
        snapshot = self.store.read()
        self.scope = Exposure.select(snapshot, self.tools, False, actions=True)
        self.client = self.client_for(self.scope)
        self.alice, self.bob, self.contact = (secrets.token_urlsafe(24) for _ in range(3))
        self.grants = {}
        self.grant(self.alice, "demo_alice")
        self.grant(self.bob, "demo_bob")
        self.grant(self.contact, "demo_contact", access="verified_contact", operations=["pickup_time"])

    def start_adapter(self, project, script):
        name = project.name
        address = Path(connectors.initialize(self.store, name, project)["socket"])
        (project / "adapter.py").write_text(script)
        server = subprocess.Popen(
            [sys.executable, "-B", "adapter.py", "--socket", str(address)],
            cwd=project,
            env={"PATH": os.defpath},
            text=True,
            stdout=subprocess.PIPE,
        )
        self.addCleanup(self.stop, server, address)
        with selectors.DefaultSelector() as selector:
            selector.register(server.stdout, selectors.EVENT_READ)
            self.assertTrue(selector.select(6), "The test adapter did not start.")
        ready = json.loads(server.stdout.readline())
        self.assertTrue(ready["ready"])
        info = connectors.setup(self.store, connectors.Inspect(connector=name))
        tools = [op["id"] for op in info["operations"]]
        proposal = connectors.setup(
            self.store,
            connectors.Propose(
                connector=name, operations=tools, build=info["build"], revision=info["revision"]
            ),
        )
        preparation.review(
            self.store,
            proposal["request"],
            preparation.Review(action="approve", version=proposal["version"]),
        )
        return tools

    @staticmethod
    def stop(server, address):
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=5)
        server.stdout.close()
        if address.is_socket():
            address.unlink()

    def client_for(self, scope, *, proxy=True):
        business = self.store.read().config.business
        app = gateway.build(gateway.Endpoint(self.store, scope, business, ORIGIN, proxy=proxy))
        return self.enterContext(
            TestClient(
                app,
                base_url=ORIGIN,
                client=("127.0.0.1", 50000),
                headers={"X-Forwarded-Proto": "https", "A2A-Version": "1.0"}
                if proxy
                else {"A2A-Version": "1.0"},
            )
        )

    def grant(self, token, subject, **changes):
        self.grants[token] = {
            "access": "signed_in",
            "subject": subject,
            "expires_at": int(time.time()) + 300,
            "operations": [TOOL, "next_order"],
            "permission_version": "v1",
            **changes,
        }
        (self.project / "grants").write_text(json.dumps(self.grants))

    def calls(self):
        path = self.project / "calls"
        return path.read_text().splitlines() if path.exists() else []

    @staticmethod
    def headers(token, tool):
        return {"Authorization": "Bearer " + token, "X-Company-Tool": tool} if token else {}

    def send(
        self,
        token,
        tool=TOOL,
        *,
        data=None,
        context=None,
        mid=None,
        expected=200,
        client=None,
        rpc=False,
    ):
        if data is None:
            data = {"tool": tool, "inputs": {"count": "2"} if tool == TOOL else {}}
        message = {"role": "ROLE_USER", "messageId": mid or uuid.uuid4().hex, "parts": [{"data": data}]}
        if context:
            message["contextId"] = context
        packet = {"message": message}
        if rpc:
            packet = {"jsonrpc": "2.0", "id": 23, "method": "SendMessage", "params": packet}
        response = (client or self.client).post(
            "/agent/rpc" if rpc else SEND, json=packet, headers=self.headers(token, tool)
        )
        self.assertEqual(response.status_code, expected, response.text[:150])
        for value in (self.alice, self.bob, self.contact, "demo_alice", "demo_bob", "demo_contact"):
            self.assertNotIn(value, response.text)
        body = response.json()
        if rpc:
            self.assertEqual(body["jsonrpc"], "2.0")
            self.assertEqual(body["id"], 23)
        if expected != 200:
            self.assertIn("error", body)
            if expected == 401:
                self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
            return {}
        answer = (body["result"] if rpc else body)["message"]
        return {**answer["metadata"], "context": answer["contextId"]}

    def test_card_describes_access_and_both_transports(self):
        requirement = [{"schemes": {"customer": {"list": []}}}]
        card = self.client.get(CARD).json()
        self.assertNotIn("securityRequirements", card)
        self.assertEqual(
            card["securitySchemes"]["customer"]["httpAuthSecurityScheme"]["scheme"], "Bearer"
        )
        for skill in card["skills"]:
            self.assertEqual(
                skill.get("securityRequirements", []), [] if skill["id"] == "hours" else requirement
            )
        private_scope = Exposure.select(self.store.read(), [TOOL], False, actions=True)
        private = self.client_for(private_scope).get(CARD).json()
        self.assertEqual(private["securityRequirements"], requirement)
        self.assertEqual({s["id"] for s in private["skills"]}, {TOOL, "operation_status"})
        endpoints = {i["protocolBinding"]: i["url"] for i in card["supportedInterfaces"]}
        self.assertEqual(endpoints, {"HTTP+JSON": ORIGIN + "/agent", "JSONRPC": ORIGIN + "/agent/rpc"})
        for binding, base in endpoints.items():
            rpc = binding == "JSONRPC"
            for name, token in [
                ("hours", None),
                ("pickup_time", self.contact),
                ("next_order", self.alice),
            ]:
                with self.subTest(binding=binding, tool=name):
                    message = {
                        "role": "ROLE_USER",
                        "messageId": uuid.uuid4().hex,
                        "parts": [{"data": {"tool": name, "inputs": {}}}],
                    }
                    packet = {
                        "message": message,
                        "configuration": {"acceptedOutputModes": ["application/json"]},
                    }
                    if rpc:
                        packet = {
                            "jsonrpc": "2.0",
                            "id": "test",
                            "method": "SendMessage",
                            "params": packet,
                        }
                    headers = {"Authorization": "Bearer " + token} if token else {}
                    reply = self.client.post(
                        base if rpc else base + "/message:send", json=packet, headers=headers
                    )
                    self.assertEqual(reply.status_code, 200)
                    payload = reply.json()["result"] if rpc else reply.json()
                    part = payload["message"]["parts"][0]
                    self.assertEqual(part["mediaType"], "application/json")
                    self.assertEqual(part["data"]["status"], "answered")
                    if token:
                        self.assertNotIn(token, reply.text)
            self.send(None, "next_order", rpc=rpc, expected=401)
            self.send(self.contact, "next_order", rpc=rpc, expected=403)

    def test_same_protected_operation_survives_transport_changes(self):
        offer = self.send(self.alice)
        confirm = {
            "data": {"confirm": offer["confirmation"]},
            "context": offer["context"],
            "mid": uuid.uuid4().hex,
        }
        receipt = self.send(self.alice, rpc=True, **confirm)
        self.assertEqual(receipt["status"], "confirmed")
        self.assertEqual(self.send(self.alice, **confirm), receipt)
        self.send(self.alice, "next_order", **confirm, expected=409)
        status = {"tool": "operation_status", "inputs": {"reference": receipt["reference"]}}
        self.assertEqual(self.send(self.alice, rpc=True, data=status)["external_id"], "ORDER-1")
        self.send(self.bob, data=status, expected=404)
        self.grant(self.alice, "demo_alice", expires_at=1)
        self.send(self.alice, rpc=True, **confirm, expected=403)
        self.send(self.alice, rpc=True, data=status, expected=403)
        self.assertEqual(self.calls().count("commit"), 1)
        self.assertEqual(self.calls().count("status"), 2)

    def test_conflicting_tool_and_credential_headers_cannot_route_a_request(self):
        with patch.object(language, "query") as model:
            for rpc in (False, True):
                for tool in ("hours", "pickup_time", "next_order", "other_business"):
                    self.send(self.alice, TOOL, rpc=rpc, data={"tool": tool, "inputs": {}}, expected=403)
            model.assert_not_called()
        self.assertEqual(self.calls(), [])

    def test_gateway_rejects_unusable_access_before_opening_a_listener(self):
        other = self.project.with_name("warehouse")
        others = self.start_adapter(
            other,
            ADAPTER.replace(
                "serve(tools,",
                'serve([read("warehouse_order", "signed_in"), read("warehouse_hours", "guest")],',
            ),
        )
        self.assertCountEqual(others, ["warehouse_order", "warehouse_hours"])
        revision = self.store.read().revision
        for names, proxy, signed in [
            (["next_order"], False, False),
            (["next_order"], True, True),
            (["next_order", "warehouse_order"], True, False),
        ]:
            with (
                self.subTest(names=names, proxy=proxy, signed=signed),
                patch.object(
                    gateway.socket,
                    "create_server",
                    side_effect=AssertionError("Invalid service reached bind"),
                ),
            ):
                with self.assertRaises(Problem):
                    gateway.serve(
                        self.store,
                        port=0,
                        proxy=proxy,
                        revision=revision,
                        names=names,
                        accept=False,
                        questions="off",
                        signed=signed,
                        clients=[],
                    )
                if proxy:
                    flags = [arg for name in names for arg in ("--expose", name)]
                    if signed:
                        flags.append("--poppy")
                    with self.assertRaises(Problem):
                        hosting.plan(self.store, cli.parser().parse_args(["hosting", *flags]))
        flags = ["hosting", "--expose", "next_order", "--expose", "warehouse_hours", "--poppy"]
        hosting.plan(self.store, cli.parser().parse_args(flags))
        self.assertFalse((other / "calls").exists())
        self.assertEqual(self.calls(), [])

    def test_receipt_and_confirmation_use_the_original_action(self):
        for rpc in (False, True):
            with self.subTest(rpc=rpc):
                offer = self.send(self.alice, rpc=rpc)
                confirm = {
                    "data": {"confirm": offer["confirmation"]},
                    "context": offer["context"],
                    "rpc": rpc,
                }
                prior = self.calls().count("commit")
                self.send(self.alice, "next_order", **confirm, expected=403)
                self.assertEqual(self.calls().count("commit"), prior)
                receipt = self.send(self.alice, **confirm)
                self.assertEqual(receipt["status"], "confirmed")
                status = {"tool": "operation_status", "inputs": {"reference": receipt["reference"]}}
                before = self.calls().count("status")
                self.send(None, rpc=rpc, data=status, expected=401)
                self.send(self.alice, "next_order", rpc=rpc, data=status, expected=403)
                self.assertEqual(self.calls().count("status"), before)
                self.assertEqual(self.send(self.alice, rpc=rpc, data=status)["external_id"], "ORDER-1")

    def test_rpc_error_does_not_echo_a_numeric_or_text_bearer_in_the_id(self):
        credential = "1234567890123456"
        self.grant(credential, "demo_alice")
        for identifier in (credential, int(credential)):
            body = {
                "jsonrpc": "2.0",
                "id": identifier,
                "method": "SendMessage",
                "params": {
                    "message": {
                        "messageId": uuid.uuid4().hex,
                        "role": "ROLE_USER",
                        "parts": [{"data": {"tool": "next_order", "inputs": {}}}],
                    }
                },
            }
            response = self.client.post(
                "/agent/rpc", json=body, headers=self.headers(credential, "next_order")
            )
            self.assertEqual(response.status_code, 403)
            self.assertIsNone(response.json()["id"])
            self.assertNotIn(credential, response.text)
        self.assertNotIn("read", self.calls())

    def test_protected_draft_stays_with_its_customer_grant_and_selected_tool(self):
        offer = self.send(self.alice, rpc=True)
        save = {"data": {"memory": "save_request"}, "context": offer["context"]}
        self.send(self.alice, "next_order", **save, expected=403)
        saved = self.send(self.alice, **save)
        self.assertEqual(saved["status"], "saved")
        resume = {"memory": "resume_request", "reference": saved["reference"]}
        forget = {**resume, "memory": "forget_request"}
        changed = secrets.token_urlsafe(24)
        self.grant(changed, "demo_alice", permission_version="v2")
        for operation in (forget, resume):
            self.send(self.alice, "next_order", data=operation, expected=404)
            for other in (None, self.bob, changed):
                self.send(other, data=operation, expected=404)
        restored = self.send(self.alice, data=resume, rpc=True)
        self.assertEqual(restored["status"], "awaiting_confirmation")
        self.assertNotEqual(restored["confirmation"], offer["confirmation"])
        self.send(self.alice, data=resume, expected=404)
        self.assertEqual(self.calls().count("prepare"), 2)
        self.assertNotIn("commit", self.calls())

    def test_guest_contact_and_account_are_separate(self):
        catalog = {row["name"]: row for row in self.client.get("/agent/tools").json()["tools"]}
        self.assertEqual(catalog["hours"]["access"], "guest")
        self.assertEqual(catalog["pickup_time"]["access"], "verified_contact")
        self.assertEqual(catalog[TOOL]["access"], "signed_in")
        self.assertIn("X-Company-Tool", self.client.get("/agent").text)
        self.assertIn(TOOL, {row["id"] for row in self.client.get(CARD).json()["skills"]})
        self.assertEqual(self.send(None, "hours")["status"], "answered")
        self.assertEqual(self.send(self.contact, "pickup_time")["status"], "answered")
        self.assertEqual(self.send(self.alice, "next_order")["values"], {"window": "Morning"})
        self.send(self.contact, expected=403)
        self.send(self.alice, "pickup_time", expected=403)
        self.send(self.alice, "hours", expected=403)
        self.send(None, "next_order", expected=401)
        self.assertNotIn("prepare", self.calls())
        with self.assertRaises(Problem):
            connectors.setup(self.store, connectors.Probe(connector="shop", operation=TOOL))
        self.assertNotIn("prepare", self.calls())

    def test_only_guest_reads_are_available_over_stdio(self):
        async def interact():
            params = StdioServerParameters(
                command=sys.executable,
                args=["-B", "-m", "company_runtime.cli", "-w", self.store.key, "mcp"],
                env={"COMPANY_AGENT_HOME": str(self.store.folder.parent.parent), "PATH": os.defpath},
            )
            async with asyncio.timeout(30), Client(params) as client:
                listing = await client.list_tools()
                self.assertEqual([tool.name for tool in listing.tools], ["hours"])
                self.assertTrue((await client.call_tool("next_order", {})).is_error)
                self.assertTrue((await client.call_tool(TOOL, {"count": "1"})).is_error)

        asyncio.run(interact())
        self.assertEqual(self.calls(), [])

    def test_expiry_revocation_and_permission_change_precede_replay(self):
        mid = uuid.uuid4().hex
        first = self.send(self.alice, "next_order", mid=mid)
        self.assertEqual(self.send(self.alice, "next_order", mid=mid), first)
        self.assertEqual(self.calls().count("read"), 1)
        self.grant(self.alice, "demo_alice", expires_at=int(time.time()) - 1)
        self.send(self.alice, "next_order", mid=mid, expected=403)
        self.grant(self.alice, "demo_alice", operations=[TOOL])
        self.send(self.alice, "next_order", mid=mid, expected=403)
        self.grant(self.alice, "demo_alice", permission_version="v2")
        self.send(self.alice, "next_order", context=first["context"], expected=404)
        fresh = self.send(self.alice, "next_order", mid=mid)
        self.assertEqual(fresh["values"], {"window": "Afternoon"})
        self.assertNotEqual(first["context"], fresh["context"])

    def test_owner_never_contacts_an_adapter_on_behalf_of_a_customer(self):
        from company_runtime import actions, operations, readiness, verification

        offer = self.send(self.alice)
        with patch.object(actions.Job, "status", lambda job, _store, _customer: job.pending()):
            pending = self.send(
                self.alice, data={"confirm": offer["confirmation"]}, context=offer["context"]
            )
        self.assertEqual(pending["status"], "verifying")
        previous = self.calls()
        report = operations.review(self.store, limit=5)
        self.assertEqual(report["unresolved"]["customer_required"], 1)
        with patch.object(
            verification,
            "verify",
            return_value={
                "status": "passed",
                "connected_schema_only": [],
                "requires_customer_access": [TOOL],
            },
        ):
            local = readiness.report(self.store)
        self.assertEqual(local["unresolved_actions"], 1)
        self.assertEqual(local["action_review"]["customer_required"], 1)
        self.assertIn("same customer", " ".join(local["action_review"]["next"]))
        self.assertNotIn("--reconcile", str(local))
        self.assertEqual(self.calls(), previous)
        for value in (pending["reference"], self.alice, "demo_alice"):
            self.assertNotIn(value, json.dumps(report))
            self.assertNotIn(value, json.dumps(local))
        status = {"tool": "operation_status", "inputs": {"reference": pending["reference"]}}
        self.send(self.bob, data=status, expected=404)
        self.assertEqual(self.send(self.alice, data=status)["status"], "confirmed")
        self.assertEqual(operations.review(self.store)["unresolved"]["total"], 0)
        self.assertEqual(self.calls().count("commit"), 1)

    def test_confirmation_and_status_belong_to_one_customer(self):
        offer = self.send(self.alice)
        self.assertEqual(offer["status"], "awaiting_confirmation")
        self.assertNotIn("commit", self.calls())
        confirm = {
            "data": {"confirm": offer["confirmation"]},
            "context": offer["context"],
            "mid": uuid.uuid4().hex,
        }
        self.send(self.bob, **confirm, expected=404)
        self.grant(self.alice, "demo_alice", operations=["next_order"])
        self.send(self.alice, **confirm, expected=403)
        self.assertNotIn("commit", self.calls())
        self.grant(self.alice, "demo_alice")
        receipt = self.send(self.alice, **confirm)
        self.assertEqual(receipt["status"], "confirmed")
        self.assertEqual(self.send(self.alice, **confirm), receipt)
        self.assertEqual(self.calls().count("commit"), 1)
        status = {"tool": "operation_status", "inputs": {"reference": receipt["reference"]}}
        self.send(self.bob, data=status, expected=404)
        self.grant(self.alice, "demo_alice", expires_at=1)
        self.send(self.alice, data=status, expected=403)
        self.send(self.alice, **confirm, expected=403)
        replacement = secrets.token_urlsafe(24)
        self.grant(replacement, "demo_alice")
        self.assertEqual(self.send(replacement, data=status)["external_id"], "ORDER-1")
        (self.project / "declined").touch()
        self.assertEqual(self.send(replacement, data=status)["status"], "declined")
        self.assertEqual(self.calls().count("commit"), 1)
        self.assertEqual(self.calls().count("status"), 3)
        for value in (self.alice, self.bob, replacement, "demo_alice", "demo_bob"):
            self.assertNotIn(value.encode(), self.store.file.read_bytes())

    def test_adapter_checks_permission_version_again_before_commit(self):
        offer = self.send(self.alice)
        (self.project / "rotate").touch()
        answer = self.send(self.alice, data={"confirm": offer["confirmation"]}, context=offer["context"])
        self.assertEqual(answer["status"], "verifying")
        self.assertNotIn("commit", self.calls())
        self.assertNotIn("status", self.calls())
        self.assertNotIn("external_id", answer)

    def test_model_receives_only_the_selected_public_fields_and_question(self):
        approved = Exposure.select(self.store.read(), self.tools, False, questions="local", actions=True)
        client = self.client_for(approved)
        text = "When can I collect it?"
        for rpc in (False, True):
            for selection in ("next_order", TOOL):
                # Even a wider account grant does not expand the explicitly selected tool.
                operations = ["next_order"] if selection == "next_order" else ["next_order", TOOL]
                self.grant(self.alice, "demo_alice", operations=operations)
                message = {"role": "ROLE_USER", "messageId": uuid.uuid4().hex, "parts": [{"text": text}]}
                body = {"message": message}
                if rpc:
                    body = {"jsonrpc": "2.0", "id": 12, "method": "SendMessage", "params": body}
                with patch.object(
                    language, "query", side_effect=[{"remote": False}, {"tool": selection, "inputs": {}}]
                ) as model:
                    answer = client.post(
                        "/agent/rpc" if rpc else SEND,
                        json=body,
                        headers=self.headers(self.alice, "next_order"),
                    )
                self.assertEqual(answer.status_code, 200)
                result = answer.json()["result"] if rpc else answer.json()
                expected = "answered" if selection == "next_order" else "needs_details"
                self.assertEqual(result["message"]["metadata"]["status"], expected)
                self.assertNotEqual(result["message"]["metadata"].get("tool"), TOOL)
                packet = model.call_args.args[1]
                self.assertEqual(packet.allowed_tools, ["next_order"])
                self.assertEqual(packet.question, text)
                self.assertNotIn(self.alice, packet.model_dump_json())
                self.assertNotIn("demo_alice", packet.model_dump_json())
        self.assertNotIn("prepare", self.calls())

    def test_access_credentials_stay_out_of_the_model_and_other_channels(self):
        headers = self.headers(self.alice, TOOL)
        cases = [
            {"Authorization": headers["Authorization"]},
            {"X-Company-Tool": TOOL},
            {**headers, "X-Company-WebMCP": "1", "Origin": ORIGIN},
            {**headers, "Poppy-Session": "example"},
            [*headers.items(), ("Authorization", headers["Authorization"])],
            [*headers.items(), ("X-Company-Tool", TOOL)],
        ]
        for supplied in cases:
            response = self.client.post(SEND, headers=supplied, json={})
            self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.post(BASE, headers=headers, json={}).status_code, 403)
        self.assertEqual(self.client.get(CARD, headers=headers).status_code, 403)
        local = self.client_for(self.scope, proxy=False)
        self.send(self.alice, client=local, expected=403)
        packet = {"jsonrpc": "2.0", "id": 23, "method": "SendMessage", "params": {}}
        denied = local.post("/agent/rpc", json=packet, headers=headers)
        self.assertEqual(denied.status_code, 403)
        self.assertIsNone(denied.json()["id"])  # Rejected before parsing the request.
        self.assertEqual(self.calls(), [])
        self.grant(self.bob, "demo_bob", permission_version=self.bob)
        self.send(self.bob, "next_order", expected=403)
        approved = Exposure.select(self.store.read(), self.tools, False, questions="local", actions=True)
        client = self.client_for(approved)
        with patch.object(language, "query") as provider:
            body = {
                "message": {
                    "messageId": uuid.uuid4().hex,
                    "role": "ROLE_USER",
                    "parts": [{"text": self.alice}],
                }
            }
            self.assertEqual(client.post(SEND, headers=headers, json=body).status_code, 403)
            rpc = {"jsonrpc": "2.0", "id": 0, "method": "SendMessage", "params": body}
            self.assertEqual(client.post("/agent/rpc", headers=headers, json=rpc).status_code, 403)
            provider.assert_not_called()
        self.assertNotIn(self.alice.encode(), self.store.file.read_bytes())
