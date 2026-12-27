"""The product can call a separate, owner-reviewed program. All operations here are fictional."""

from __future__ import annotations

import asyncio
import json
import os
import selectors
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from mcp import Client, StdioServerParameters
from starlette.testclient import TestClient

from company_runtime import (
    actions,
    assistant,
    connectors,
    gateway,
    language,
    onboarding,
    operations,
    preparation,
    runtime,
)
from company_runtime.exchange import Exposure
from company_runtime.models import Problem
from company_runtime.protocols import CARD, SEND
from company_runtime.storage import HOME, STATE, private_dir
from company_runtime.store import Store

# A test double for the private socket. It records calls for assertions and has no network access.
DOUBLE = """
import json
import time
from pathlib import Path
from company_adapter import serve

operations=[
    dict(id="label_colors",name="Label colors",description="List colors.",mode="read",fields=[],outputs=["colors"]),
    dict(id="print_labels",name="Print labels",description="Print sample labels.",mode="action",
        fields=[dict(key="copies",label="Copies",format="quantity",example="3"),
                dict(key="color",label="Color",choices=["Blue","Green"],example="Blue")],
        outputs=["copies","color"]),
    dict(id="retire_printer",name="Retire printer",description="For staff only.",mode="action",
        fields=[dict(key="name",label="Name",example="Demo")],outputs=["name"]),
]
def handle(msg):
    mode=Path("mode").read_text()
    with Path("calls").open("a") as out:
        print(msg["phase"],file=out)
    if msg["phase"]=="read":
        return dict(status="answered",text="Blue or green.",values={"colors":"Blue, Green"})
    if msg["phase"]=="prepare":
        inputs=msg["inputs"]
        if mode=="leak": return dict(status="unavailable",text="Invalid.",values={"private":"internal"})
        if mode=="echo": return dict(status="offered",text="Use internal-price",values={"color":"Blue"},offer_id="internal-price",expires_at=int(time.time())+600)
        if int(inputs["copies"])>5:
            return dict(status="unavailable",text="Only five labels are left.",values={"copies":5})
        return dict(status="offered",text="Ready to print.",values={"copies":int(inputs["copies"]),"color":inputs["color"]},
            offer_id="internal-price",expires_at=int(time.time())+600)
    key=msg["operation_id"]
    path=Path(key)
    if msg["phase"]=="commit":
        with path.open("x") as out:
            json.dump(msg,out)
        if mode=="lost": raise TimeoutError("Do not disclose this internal failure")
        return {"status":"submitted"}
    if mode=="pending" or not path.exists(): return dict(status="verifying")
    data=json.loads(path.read_text())
    ids=dict(operation_id=data["operation_id"],offer_id=data["offer_id"])
    if mode=="decline": return dict(status="declined",text="No paper.",**ids)
    values=dict(copies=int(data["inputs"]["copies"]),color=data["inputs"]["color"])
    if mode=="mismatch": values["copies"]=True
    if mode=="wrong": ids["operation_id"]="different"
    if mode=="wrong-offer": ids["offer_id"]="different"
    return dict(status="confirmed",text="Printed.",values=values,external_id="PRINT-1",**ids)
serve(operations,handle)
"""
PRINT = {"color": "Blue", "copies": "3"}


class Adapters(unittest.TestCase):
    def setUp(self):
        private_dir(STATE)
        data = tempfile.TemporaryDirectory(dir=STATE)
        self.addCleanup(data.cleanup)
        external = tempfile.TemporaryDirectory()
        self.addCleanup(external.cleanup)
        self.data = Path(data.name)
        self.store = Store("example", self.data / "workspaces")
        self.base = [str(HOME / "companyagents"), "-w", "example"]
        self.env = {
            "PATH": os.environ.get("PATH", os.defpath),
            "COMPANY_AGENT_HOME": str(self.data),
            "COMPANY_AGENT_SERVICE_MODE": "1",
            "UV_OFFLINE": "1",
        }
        onboarding.setup(self.store, onboarding.Setup(domain="labels.example"))
        self.project = Path(external.name).resolve() / "labels"
        init = connectors.initialize(self.store, "press", self.project)
        self.path = Path(init["socket"])
        self.mode = self.project / "mode"
        self.mode.write_text("ok")
        self.script = self.project / "adapter.py"
        self.script.write_text(DOUBLE)
        self.start()
        self.info = assistant.dispatch(self.store, "inspect_connector", {"connector": "press"})
        self.options = {
            "connector": "press",
            "operations": ["print_labels", "label_colors"],
            "revision": 1,
            "build": self.info["build"],
        }

    def start(self):
        self.server = subprocess.Popen(
            [sys.executable, "-B", self.script.name, "--socket", str(self.path)],
            env={"PATH": os.defpath},
            cwd=self.project,
            stdout=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(self.stop, self.server)
        with selectors.DefaultSelector() as selector:
            selector.register(self.server.stdout, selectors.EVENT_READ)
            self.assertTrue(selector.select(6), "The adapter did not start")
        output = self.server.stdout.readline()
        self.assertTrue(output)
        self.assertTrue(json.loads(output)["ready"])

    def stop(self, server):
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=5)
        server.stdout.close()
        if self.path.is_socket():
            self.path.unlink()

    def calls(self):
        path = self.project / "calls"
        return path.read_text().splitlines() if path.exists() else []

    def activate(self, *, questions="off"):
        form = assistant.dispatch(self.store, "prepare_connector", self.options)
        self.assertFalse(any(c.enabled for c in self.store.read().config.capabilities))
        preparation.review(
            self.store, form["request"], preparation.Review(action="approve", version=form["version"])
        )
        snap = self.store.read()
        scope = Exposure.select(
            snap, self.options["operations"], False, questions=questions, actions=True
        )
        base = "http://127.0.0.1:8124"
        ep = gateway.Endpoint(self.store, scope, snap.config.business, base)
        self.client = TestClient(gateway.build(ep), base_url=base, client=("127.0.0.1", 50000))
        self.addCleanup(self.client.close)

    def send(
        self,
        tool="print_labels",
        inputs=None,
        *,
        context=None,
        confirm=None,
        code=200,
        mid=None,
        text=None,
    ):
        part = {"data": {"tool": tool, "inputs": inputs if inputs is not None else PRINT}}
        if text is not None:
            part = {"text": text}
        if confirm is not None:
            part = {"text": "Confirm " + confirm}
        msg = {"role": "ROLE_USER", "messageId": mid or str(uuid.uuid4()), "parts": [part]}
        if context:
            msg["contextId"] = context
        response = self.client.post(SEND, headers={"A2A-Version": "1.0"}, json={"message": msg})
        self.assertEqual(response.status_code, code, response.text[:180])
        if code != 200:
            return {}
        message = response.json()["message"]
        self.assertNotIn("internal-price", response.text)
        self.assertNotIn("operation_id", response.text)
        return {**message["metadata"], "context": message["contextId"]}

    def confirm(self, offer, **kw):
        return self.send(context=offer["context"], confirm=offer["confirmation"], **kw)

    def cli(self, *args, body=None):
        output = subprocess.run(
            [*self.base, *args],
            cwd=self.project,
            timeout=50,
            text=True,
            input=json.dumps(body) if body is not None else "",
            env=self.env,
            capture_output=True,
        )
        self.assertEqual(output.returncode, 0, output.stderr[:350])
        return json.loads(output.stdout)

    def test_business_project_and_real_setup_client(self):
        # The business owns one manifest. The CLI and MCP pull definitions from it.
        other = self.project.parent / "another"
        init = self.cli("connector", "init", "another", str(other))
        self.assertEqual(init["project"], str(other))
        self.assertEqual(
            {x.name for x in other.iterdir()}, {"company_adapter.py", "adapter.md", "starter.py"}
        )
        self.assertEqual(self.cli("connector", "address", "another")["socket"], init["socket"])
        self.assertNotEqual(init["socket"], str(self.path))
        self.assertEqual(self.cli("connector", "address", "press")["socket"], str(self.path))
        info = self.cli("connector", "inspect", "press")
        self.assertEqual(info, self.info)
        trial = self.cli("connector", "probe", "press", "print_labels", "--inputs", "-", body=PRINT)
        self.assertFalse(trial["submitted"])
        self.assertEqual(trial["result"]["status"], "offered")
        self.assertNotIn("internal-price", json.dumps(trial))

        async def use_setup():
            params = StdioServerParameters(
                command=self.base[0], args=[*self.base[1:], "setup-mcp"], env=self.env
            )
            async with asyncio.timeout(35), Client(params) as client:
                tools = {t.name for t in (await client.list_tools()).tools}
                self.assertTrue({"inspect_connector", "probe_connector", "prepare_connector"} <= tools)
                self.assertFalse(
                    {"decide", "confirm_operation", "print_labels", "retire_printer"} & tools
                )
                inspect = await client.call_tool("inspect_connector", {"connector": "press"})
                self.assertEqual(inspect.structured_content, info)
                preview = await client.call_tool(
                    "probe_connector", {"connector": "press", "operation": "label_colors"}
                )
                self.assertFalse(preview.structured_content["submitted"])
                self.assertEqual(preview.structured_content["result"]["status"], "answered")
                proposal = await client.call_tool("prepare_connector", self.options)
                self.assertFalse(proposal.is_error)
                return proposal.structured_content

        proposal = asyncio.run(use_setup())
        self.assertEqual(self.cli("tools"), [])
        self.assertEqual(set(proposal["planned"]), {"print_labels", "label_colors"})
        self.assertEqual(
            self.cli("decide", proposal["request"], "approve", "--version", str(proposal["version"]))[
                "status"
            ],
            "approved",
        )
        check = self.cli("verify")
        self.assertEqual(set(check["connected_schema_only"]), set(self.options["operations"]))
        self.assertEqual(check["isolated_drafts"], ["print_labels"])
        plan = assistant.dispatch(self.store, "workspace_context", {})["conversation_plan"]
        rows = {item["tool"]: item for item in plan["services"]}
        self.assertEqual(rows["print_labels"]["effect"], "quote_then_confirm")
        self.assertEqual(rows["label_colors"]["effect"], "read")
        self.assertNotIn("retire_printer", rows)
        self.assertNotIn("internal-price", str(plan))
        self.assertEqual(check["mcp_stdio"], ["label_colors"])
        self.assertEqual(check["a2a_examples"], [])
        self.assertEqual(self.calls(), ["prepare", "read"])

        async def use_customer():
            params = StdioServerParameters(
                command=self.base[0], args=[*self.base[1:], "mcp"], env=self.env
            )
            async with asyncio.timeout(35), Client(params) as client:
                self.assertEqual([t.name for t in (await client.list_tools()).tools], ["label_colors"])
                read = await client.call_tool("label_colors", {})
                self.assertEqual(read.structured_content["values"]["colors"], "Blue, Green")
                self.assertTrue((await client.call_tool("print_labels", PRINT)).is_error)

        asyncio.run(use_customer())
        self.assertEqual(self.calls(), ["prepare", "read", "read"])

    def test_supervisor_can_keep_the_workspace_private(self):
        self.stop(self.server)
        # A manager passes its existing private listener to a worker as descriptor 3.
        launcher = """
import os,sys
os.dup2(int(sys.argv[1]),3,inheritable=True)
os.set_inheritable(3,True)
os.environ.update(LISTEN_PID=str(os.getpid()),LISTEN_FDS="1")
os.execv(sys.executable,[sys.executable,"-B","adapter.py","--socket",sys.argv[2]])
"""
        self.addCleanup(self.path.unlink, missing_ok=True)
        with socket.socket(socket.AF_UNIX) as listener:
            listener.bind(str(self.path))
            self.path.chmod(0o600)
            listener.listen(4)
            server = subprocess.Popen(
                [sys.executable, "-B", "-c", launcher, str(listener.fileno()), str(self.path)],
                pass_fds=(listener.fileno(),),
                cwd=self.project,
                env={"PATH": os.defpath},
                stdout=subprocess.PIPE,
                text=True,
            )
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(server.stdout, selectors.EVENT_READ)
                    self.assertTrue(selector.select(6))
                self.assertEqual(json.loads(server.stdout.readline())["build"], self.info["build"])
                self.assertEqual(self.cli("connector", "inspect", "press"), self.info)
            finally:
                server.terminate()
                server.wait(timeout=5)
                server.stdout.close()
            self.assertTrue(self.path.is_socket())

    def test_setup_permissions_and_reuse(self):
        self.assertEqual(self.info["revision"], 1)
        for key in ["label_colors", "print_labels"]:
            probe = assistant.dispatch(
                self.store, "probe_connector", {"connector": "press", "operation": key}
            )
            self.assertFalse(probe["submitted"])
            self.assertNotIn("offer_id", probe["result"])
        self.assertEqual(self.calls(), ["read", "prepare"])
        with self.assertRaises(Problem):
            assistant.dispatch(self.store, "prepare_connector", {**self.options, "build": "0" * 64})
        self.assertEqual(
            assistant.dispatch(self.store, "prepare_connector", {**self.options, "preview": True})[
                "status"
            ],
            "preview",
        )
        self.activate()
        self.assertEqual(self.calls(), ["read", "prepare"])
        snapshot = self.store.read()
        again = assistant.dispatch(
            self.store, "prepare_connector", {**self.options, "revision": snapshot.revision}
        )
        self.assertEqual(again["status"], "unchanged")
        self.assertEqual(Exposure.select(snapshot, [], True).allowed, {"label_colors"})
        with self.assertRaises(Problem):
            Exposure.select(snapshot, ["print_labels"], True)
        with self.assertRaises(Problem):
            Exposure.select(snapshot, [], True, actions=True)
        names = [s["id"] for s in self.client.get(CARD).json()["skills"]]
        self.assertEqual(set(names), {"label_colors", "print_labels", "operation_status"})
        self.send("retire_printer", {}, code=400)
        self.send("label_colors", {"unexpected": "field"}, code=400)
        self.send(inputs={"color": "Grey", "copies": "1"}, code=400)
        self.send(inputs={"color": "Blue", "copies": "-1"}, code=400)
        self.assertEqual(self.calls(), ["read", "prepare"])
        self.assertEqual(self.send("label_colors", {})["values"], {"colors": "Blue, Green"})
        self.assertEqual(self.store.invoke("print_labels", PRINT)["status"], "preview")
        self.assertNotIn("commit", self.calls())

    def test_free_text_asks_for_unclear_fields_without_reusing_old_terms(self):
        self.activate(questions="local")
        original = self.send()
        calls = self.calls()

        def answer(question, values):
            return language._preview(
                self.store,
                self.store.read().revision,
                question,
                json.dumps({"tool": "print_labels", "inputs": values}),
                ["print_labels"],
            )

        phrase = "Print 2 grey labels"
        partial = answer(phrase, {"copies": "2", "color": "grey"})
        self.assertEqual(partial["status"], "needs_details")
        self.assertEqual(partial["inputs"], {"copies": "2"})
        self.assertIn("Blue, Green", partial["text"])
        with patch.object(language, "query", side_effect=[{"remote": False}, partial]):
            missing = self.send(text=phrase, context=original["context"])
        self.assertEqual(missing["status"], "needs_details")
        self.assertEqual(missing["missing"], ["color"])
        self.assertEqual(missing["inputs"], {"copies": "2"})
        self.confirm(original, code=409)
        self.assertEqual(self.calls(), calls)
        self.assertEqual(answer("Print 2", {"copies": "2", "color": "Green"})["inputs"], {"copies": "2"})
        self.assertEqual(
            answer("Print three blue labels", {"copies": "three", "color": "blue"})["inputs"],
            PRINT,
        )
        self.assertEqual(answer("3 blue", {"copies": "3", "color": "Blue"})["inputs"], PRINT)
        self.send(inputs={"copies": "3", "color": "blue"}, code=400)
        self.assertEqual(self.calls(), calls)
        fixed = self.send(inputs={"color": "Green"}, context=missing["context"])
        self.assertEqual(fixed["values"], {"copies": 2, "color": "Green"})
        self.assertNotIn("commit", self.calls())

    def test_two_customers_change_separate_orders_in_parallel(self):
        self.activate(questions="local")
        # Short follow-ups work without a model, including while its service is down.
        with patch.object(language, "query", side_effect=AssertionError("Unnecessary model call")):
            a = self.send(inputs={"color": "Blue"})
            b = self.send(inputs={"copies": "4"})
            self.assertNotEqual(a["context"], b["context"])
            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(self.send, context=a["context"], text="Make it 3 please")
                second = pool.submit(self.send, context=b["context"], text="Green")
                blue, green = first.result(), second.result()
            self.assertEqual(blue["values"], {"copies": 3, "color": "Blue"})
            self.assertEqual(green["values"], {"copies": 4, "color": "Green"})
            self.send(confirm=green["confirmation"], context=a["context"], code=409)
            revised = self.send(context=a["context"], text="Allora uno solo.")
            self.assertEqual(revised["values"], {"copies": 1, "color": "Blue"})
            self.confirm(blue, code=409)
            self.assertNotIn("commit", self.calls())
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(self.confirm, [green, revised]))
            self.assertEqual([r["values"] for r in results], [green["values"], revised["values"]])
            self.assertEqual(len({r["reference"] for r in results}), 2)
            self.assertEqual(self.calls().count("commit"), 2)
            self.assertEqual(
                self.send(inputs={"copies": "5"}, context=a["context"])["missing"], ["color"]
            )

    def test_follow_up_only_sends_public_field_names_and_rejects_missed_changes(self):
        self.activate(questions="local")
        draft = self.send(inputs={"copies": "4"})
        update = {"tool": "print_labels", "inputs": {"color": "Green"}}
        with patch.object(language, "query", side_effect=[{"remote": False}, update]) as service:
            quote = self.send(context=draft["context"], text="In Green please")
            form = service.call_args.args[1]
            self.assertEqual(form.active_tool, "print_labels")
            self.assertEqual(form.missing, ["color"])
            self.assertNotIn("4", str(form.model_dump()))
        self.assertEqual(quote["values"], {"copies": 4, "color": "Green"})
        # The model extracted a color but missed the correction to the quantity.
        with patch.object(language, "query", side_effect=[{"remote": False}, update]):
            correction = self.send(context=draft["context"], text="Green and make it two, please")
        self.assertEqual(correction["status"], "needs_details")
        self.assertEqual(correction["inputs"], {"color": "Green"})
        self.assertEqual(correction["missing"], ["copies"])
        self.confirm(quote, code=409)
        self.assertNotIn("commit", self.calls())

    def test_partial_correction_confirmation_and_authoritative_status(self):
        self.activate()
        start = self.send(inputs={"copies": "9"})
        self.assertEqual(start["missing"], ["color"])
        refusal = self.send(inputs={"color": "Blue"}, context=start["context"])
        self.assertEqual(refusal["status"], "unavailable")
        offer = self.send(inputs={"copies": "2"}, context=start["context"])
        self.assertEqual(offer["values"], {"copies": 2, "color": "Blue"})
        summary = offer["customer_summary"]
        self.assertIn("Ready to print.", summary)
        self.assertEqual(summary.count("Copies · 2"), 1)
        self.assertEqual(summary.count("Color · Blue"), 1)
        self.assertNotIn(offer["confirmation"], summary)
        self.assertNotIn("internal-price", summary)
        changed = self.send(inputs={"color": "Green"}, context=start["context"])
        self.confirm(offer, code=409)
        self.send(confirm=changed["confirmation"], code=409)
        self.assertNotIn("commit", self.calls())
        saved = self.confirm(changed)
        self.assertEqual(saved["status"], "confirmed")
        self.assertEqual(self.calls()[-2:], ["commit", "status"])
        self.assertEqual(self.confirm(changed)["reference"], saved["reference"])
        self.assertEqual(
            self.send("operation_status", {"reference": saved["reference"]})["external_id"], "PRINT-1"
        )
        self.assertEqual(self.calls().count("commit"), 1)
        self.assertFalse(self.store.inbox())

    def test_response_lost_and_simultaneous_retries(self):
        self.activate()
        self.mode.write_text("lost")
        offer = self.send()
        mid = str(uuid.uuid4())
        with ThreadPoolExecutor(max_workers=5) as pool:
            outcomes = list(pool.map(lambda _: self.confirm(offer, mid=mid), range(5)))
        self.assertTrue({o["status"] for o in outcomes} <= {"confirmed", "verifying"})
        self.assertEqual(len({o["reference"] for o in outcomes}), 1)
        self.assertEqual(self.confirm(offer, mid=mid)["status"], "confirmed")
        self.assertEqual(self.calls().count("commit"), 1)

    def test_owner_checks_after_interruption_before_or_after_dispatch(self):
        self.activate()
        # A terminated process leaves the original message and receipt durable.
        with patch.object(actions.Job, "execute", side_effect=InterruptedError):
            self.confirm(self.send(), code=503)
        self.assertNotIn("commit", self.calls())
        with patch.object(actions, "save", side_effect=InterruptedError):
            self.confirm(self.send(), code=503)
        self.assertEqual(self.calls().count("commit"), 1)
        history = self.calls()
        report = self.cli("operations")
        self.assertEqual(self.calls(), history)
        self.assertEqual(report["unresolved"]["guest"], 2)
        self.assertEqual(self.cli("connector", "inspect", "press")["unresolved_actions"], 2)
        report = self.cli("operations", "--reconcile", "--limit", "1")
        self.assertEqual(report["batch"]["verifying"], 1)
        report = self.cli("operations", "--reconcile", "--tool", "print_labels", "--limit", "1")
        self.assertEqual(report["batch"]["confirmed"], 1)
        self.assertEqual(report["unresolved"]["total"], 1)
        self.assertEqual(self.calls()[len(history) :], ["status", "status"])
        self.assertEqual(onboarding.status(self.store)["unresolved_actions"], 1)
        with self.store.connect() as db:
            for row in db.execute("SELECT reference,operation_id,offer,terms FROM operations"):
                for private in (*row, "Blue", "PRINT-1", "Printed."):
                    self.assertNotIn(private, json.dumps(report))
        with self.assertRaises(Problem):
            operations.review(self.store, limit=26)

    def test_late_status_stays_available_for_seven_days_after_resolution(self):
        self.activate()
        self.mode.write_text("pending")
        receipt = self.confirm(self.send())
        ref = {"reference": receipt["reference"]}
        self.mode.write_text("ok")
        now = int(time.time()) + 8 * 86400
        with patch("time.time", return_value=now):
            self.cli("memory", "--purge-expired")
            self.assertEqual(operations.review(self.store, limit=1)["batch"]["confirmed"], 1)
            self.assertEqual(self.send("operation_status", ref)["status"], "confirmed")
            self.assertEqual(self.send("operation_status", ref)["external_id"], "PRINT-1")
        with patch("time.time", return_value=now + actions.RETENTION - 1):
            self.assertEqual(self.send("operation_status", ref)["status"], "confirmed")
        with patch("time.time", return_value=now + actions.RETENTION):
            self.send("operation_status", ref, code=404)
        self.assertEqual(self.calls().count("commit"), 1)

    def test_owner_checks_require_the_original_evidence_and_current_configuration(self):
        self.activate()
        self.mode.write_text("pending")
        receipt = self.confirm(self.send())
        for mode in ("wrong", "wrong-offer", "mismatch", "pending"):
            self.mode.write_text(mode)
            self.assertEqual(operations.review(self.store, limit=1)["batch"]["verifying"], 1)
        self.mode.write_text("decline")
        self.assertEqual(operations.review(self.store, limit=1)["batch"]["declined"], 1)
        self.assertEqual(
            self.send("operation_status", {"reference": receipt["reference"]})["status"], "declined"
        )
        self.mode.write_text("pending")
        self.confirm(self.send())
        self.mode.write_text("ok")
        original = actions.Job.status

        def while_checking(job, store, customer=None):
            result = original(job, store, customer)
            edit = store.read()
            edit.config.find("print_labels").enabled = False
            store.save(edit)
            return result

        with patch.object(actions.Job, "status", while_checking):
            report = operations.review(self.store, limit=1)
        self.assertEqual(report["batch"]["changed"], 1)
        self.assertEqual(report["unresolved"]["configuration_changed"], 1)
        history = self.calls()
        self.assertEqual(operations.review(self.store, limit=5)["unresolved"]["total"], 1)
        self.assertEqual(self.calls(), history)
        self.assertEqual(self.calls().count("commit"), 2)

    def test_overlapping_owner_batches_check_each_candidate_once(self):
        self.activate()
        self.mode.write_text("pending")
        self.confirm(self.send())
        batch = operations._batch(self.store, None, 1)
        history = self.calls()
        with patch.object(operations, "_batch", return_value=batch):
            self.assertEqual(operations.review(self.store, limit=1)["batch"]["verifying"], 1)
            self.assertEqual(operations.review(self.store, limit=1)["batch"]["skipped"], 1)
        self.assertEqual(self.calls()[len(history) :], ["status"])

    def test_owner_and_customer_can_check_the_same_result_concurrently(self):
        self.activate()
        self.mode.write_text("pending")
        receipt = self.confirm(self.send())
        self.stop(self.server)
        self.assertEqual(operations.review(self.store, limit=1)["batch"]["unavailable"], 1)
        self.mode.write_text("ok")
        self.start()
        with ThreadPoolExecutor(max_workers=2) as pool:
            owner = pool.submit(operations.review, self.store, limit=1)
            client = pool.submit(self.send, "operation_status", {"reference": receipt["reference"]})
            self.assertEqual(client.result()["status"], "confirmed")
            self.assertEqual(owner.result()["unresolved"]["total"], 0)
        self.assertEqual(self.calls().count("commit"), 1)

    def test_ambiguous_evidence_is_never_success(self):
        self.activate()
        for mode in ("pending", "mismatch", "wrong", "decline"):
            with self.subTest(mode=mode):
                self.mode.write_text(mode)
                offer = self.send(inputs={**PRINT, "copies": "1"})
                outcome = self.confirm(offer)
                self.assertEqual(outcome["status"], "declined" if mode == "decline" else "verifying")
                self.mode.write_text("ok")
                receipt = self.send("operation_status", {"reference": outcome["reference"]})
                self.assertEqual(receipt["status"], "declined" if mode == "decline" else "confirmed")
        self.assertEqual(self.calls().count("commit"), 4)

    def test_only_the_original_adapter_may_check_receipts_and_tool_filters_stay_narrow(self):
        self.activate()
        self.assertEqual(operations.review(self.store, tool="print_labels")["unresolved"]["total"], 0)
        self.mode.write_text("pending")
        self.confirm(self.send())
        for invalid in ("print_label", "label_colors", "retire_printer"):
            with self.assertRaises(Problem):
                operations.review(self.store, tool=invalid, limit=1)
        report = operations.review(self.store, tool="print_labels")
        self.assertEqual(report["tool"], "print_labels")
        self.assertIn("-w example operations --tool print_labels --reconcile", report["next"][0])
        history = self.calls()
        self.stop(self.server)
        self.script.write_text(DOUBLE + "\n# Replacement\n")
        self.start()
        result = operations.review(self.store, limit=1)
        self.assertEqual(result["batch"]["adapter_changed"], 1)
        self.assertIn("original", result["next"][0])
        self.assertEqual(self.calls(), history)
        self.assertEqual(result["unresolved"]["total"], 1)

    def test_revoked_permissions_and_changed_adapter(self):
        self.activate()
        for mode in ("leak", "echo"):
            self.mode.write_text(mode)
            self.send(code=502)
        self.mode.write_text("ok")
        offer = self.send()
        self.stop(self.server)
        self.send("label_colors", {}, code=503)
        self.script.write_text(DOUBLE + "\n# New build\n")
        self.start()
        self.send(code=409)
        self.confirm(offer, code=409)
        self.assertNotIn("commit", self.calls())
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM operations").fetchone()[0], 0)

    def test_restore_rechecks_pending_results_between_preview_and_commit(self):
        self.activate()
        active = self.store.read().revision
        self.assertEqual(self.store.restore(active, 1, preview=True)["unresolved_actions"], 0)
        self.mode.write_text("pending")
        self.confirm(self.send())
        with self.assertRaisesRegex(Problem, "pending status check for print_labels"):
            self.store.restore(active, 1)
        self.assertEqual(self.store.read().revision, active)
        # An unrelated edit and a restore that keeps the original build are safe.
        update = self.store.read()
        update.config.local_model = "local-example"
        changed = self.store.save(update)
        restored = self.store.restore(changed["revision"], active)
        self.assertEqual(restored["unresolved_actions"], 1)
        self.mode.write_text("ok")
        self.assertEqual(operations.review(self.store, limit=1)["batch"]["confirmed"], 1)
        self.assertEqual(self.store.restore(restored["revision"], 1)["unresolved_actions"], 0)
        self.assertEqual(self.calls().count("commit"), 1)

    def test_shared_adapter_rejects_partial_build_changes_without_enabling_other_tools(self):
        self.activate()
        self.stop(self.server)
        self.script.write_text(DOUBLE + "\n# New build\n")
        self.start()
        current = assistant.dispatch(self.store, "inspect_connector", {"connector": "press"})
        revision = self.store.read().revision
        self.assertCountEqual(current["needs_review"], ["print_labels", "label_colors"])
        for preview in (True, False):
            with self.assertRaisesRegex(Problem, "print_labels"):
                assistant.dispatch(
                    self.store,
                    "prepare_connector",
                    {
                        **self.options,
                        "preview": preview,
                        "operations": ["label_colors"],
                        "build": current["build"],
                        "revision": revision,
                    },
                )
        edit = self.store.read()
        edit.config.find("label_colors").build = current["build"]
        with self.assertRaisesRegex(Problem, "one build"):
            self.store.save(edit)
        self.assertEqual(self.store.read().revision, revision)
        # Revocation must stay possible even during a build change.
        edit = self.store.read()
        edit.config.find("print_labels").enabled = False
        self.store.save(edit)
        proposal = assistant.dispatch(
            self.store,
            "prepare_connector",
            {
                **self.options,
                "operations": ["label_colors"],
                "build": current["build"],
                "revision": self.store.read().revision,
            },
        )
        preparation.review(
            self.store,
            proposal["request"],
            preparation.Review(action="approve", version=proposal["version"]),
        )
        self.assertFalse(self.store.read().config.find("print_labels").enabled)
        self.assertNotIn("commit", self.calls())

    def test_review_warns_before_replacing_an_action_build(self):
        self.activate()
        self.stop(self.server)
        self.script.write_text(DOUBLE + "\n# New build\n")
        self.start()
        current = assistant.dispatch(self.store, "inspect_connector", {"connector": "press"})
        update = assistant.dispatch(
            self.store,
            "prepare_connector",
            {**self.options, "build": current["build"], "revision": current["revision"]},
        )
        reports = preparation.details(self.store, update["request"])["proposal"]["reports"]
        effects = {report["id"]: report["effect"] for report in reports}
        self.assertIn("earlier receipts", effects["print_labels"])
        self.assertNotIn("earlier receipts", effects["label_colors"])
        self.assertNotIn("commit", self.calls())
        # A customer accepts the old offer after the owner has read the proposal.
        self.stop(self.server)
        self.script.write_text(DOUBLE)
        self.start()
        self.mode.write_text("pending")
        self.confirm(self.send())
        self.assertTrue(preparation.details(self.store, update["request"])["outdated"])
        with self.assertRaisesRegex(Problem, "changed after testing"):
            preparation.review(
                self.store,
                update["request"],
                preparation.Review(action="approve", version=update["version"]),
            )
        self.assertEqual(self.calls().count("commit"), 1)
        self.assertEqual(onboarding.status(self.store)["unresolved_actions"], 1)
        preparation.retest(self.store, update["request"], update["version"])
        review = onboarding.review(self.store, update["request"])
        self.assertFalse(review["outdated"])
        self.assertTrue(any("1 unresolved action" in r["effect"] for r in review["proposal"]["reports"]))
        # A finishes and B starts. The count alone has not changed.
        with self.store.connect() as db:
            receipt = db.execute("SELECT reference FROM operations").fetchone()[0]
        self.assertNotIn(receipt, json.dumps(review))
        self.mode.write_text("ok")
        self.assertEqual(operations.review(self.store, limit=1)["batch"]["confirmed"], 1)
        self.mode.write_text("pending")
        self.confirm(self.send())
        self.assertEqual(onboarding.status(self.store)["unresolved_actions"], 1)
        with self.assertRaisesRegex(Problem, "changed after testing"):
            preparation.review(
                self.store,
                update["request"],
                preparation.Review(action="approve", version=review["version"]),
            )

    def test_preflight_outage_allows_the_same_confirmation_after_recovery(self):
        self.activate()
        offer = self.send()
        mid = str(uuid.uuid4())
        self.stop(self.server)
        self.confirm(offer, mid=mid, code=503)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM operations").fetchone()[0], 0)
        self.start()
        saved = self.confirm(offer, mid=mid)
        self.assertEqual(saved["status"], "confirmed")
        self.assertEqual(self.confirm(offer, mid=mid), saved)
        self.assertEqual(self.calls().count("commit"), 1)

    def test_offline_preview_and_expiry(self):
        self.activate()
        cap = self.store.read().config.find("print_labels")
        self.assertEqual(runtime.answer(cap, PRINT)["status"], "preview")
        self.assertEqual(self.calls(), [])
        mid = str(uuid.uuid4())
        offer = self.send(mid=mid)
        import time

        with patch("company_runtime.exchange.time.time", return_value=time.time() + 620):
            replay = self.send(mid=mid)
            self.assertEqual(replay, offer)
            self.assertLess(replay["expires_at"], time.time())
            self.confirm(offer, code=409)
        self.assertNotIn("commit", self.calls())
