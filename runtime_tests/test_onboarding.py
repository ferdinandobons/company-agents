"""Check a coding session from a new workspace to customer calls without a browser."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from mcp import Client, StdioServerParameters
from pydantic import ValidationError

from company_runtime import assistant, bridge, onboarding, preparation
from company_runtime.discovery import Routes
from company_runtime.models import Problem
from company_runtime.onboarding import Setup
from company_runtime.storage import HOME, STATE, private_dir
from company_runtime.store import Store

BUSINESS = {"domain": "company.example", "name": "Example Studio"}
HOURS = {"template": "opening_hours", "answer": "Monday to Friday, 9 am to 5 pm London time."}
CONTACT = {"template": "contact_details", "answer": "Email hello@company.example."}
MESSAGE = {"template": "leave_message"}
RENTAL = {"template": "request_rental"}
START = {**BUSINESS, "tasks": [CONTACT, HOURS, MESSAGE]}


class SetupFlow(unittest.TestCase):
    def setUp(self):
        private_dir(STATE)
        folder = tempfile.TemporaryDirectory(dir=STATE)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = Store("studio", self.root)

    def prepare(self, payload):
        return onboarding.setup(self.store, Setup.model_validate(payload))

    def test_assistants_use_company_context_without_approving_suggestions(self):
        new = onboarding.workspace(self.store)
        self.assertIn("business memories", new["guidance"])
        self.assertIn("business memories", (HOME / "PROMPT.txt").read_text())
        self.assertFalse(self.store.folder.exists())
        proposal = self.prepare({**BUSINESS, "tasks": [HOURS]})
        key = proposal["request"]
        prompt = assistant.prompt(self.store.key, key)
        self.assertIn("brief " + key, prompt)
        self.assertIn("business memories", prompt)
        self.assertIn("separately", prompt)
        self.assertNotIn("setup-mcp", prompt)
        self.assertEqual(proposal["planned"], ["opening_hours"])
        self.assertEqual(onboarding.status(self.store)["customer_tools"], [])

    def test_setup_examples_match_main_website_and_runtime_hosts_only(self):
        website = "www.company.example"
        for agent in (website, "agent." + website):
            preview = self.prepare({**START, "preview": True, "domain": website, "runtime_host": agent})
            routes = Routes().addresses(website, agent)
            self.assertEqual(preview["discovery_url"], routes["ard"])
            self.assertEqual(preview["poppy_manifest_url"], routes["manifest"])
            self.assertEqual(preview["agent_card_url"], routes["agent_card"])
            self.assertEqual(preview["assistant_guide_url"], routes["guide"])
            self.assertEqual(preview["conversation_url"], routes["customer_messages"])
            self.assertIn("main agent", preview["address_note"])
            self.assertIn("--agent-path", preview["address_note"])
            self.assertFalse(preview["published"])
            self.assertFalse(self.store.folder.exists())

    def test_preview_and_missing_answers_never_write_or_invent_facts(self):
        draft = self.prepare({**START, "preview": True})
        self.assertEqual(draft["status"], "preview")
        self.assertFalse(draft["published"])
        self.assertEqual(draft["conversation_url"], "https://company.example/agent/message:send")
        self.assertEqual(draft["discovery_url"], "https://company.example/.well-known/ard.json")
        self.assertIn("poppy_manifest_url", draft)
        self.assertIn("assistant_guide_url", draft)
        missing = self.prepare(
            {
                **BUSINESS,
                "tasks": [{"template": "contact_details"}, {"template": "opening_hours"}, MESSAGE],
            }
        )
        self.assertEqual(missing["status"], "needs_input")
        self.assertEqual(
            [x["template"] for x in missing["questions"]], ["contact_details", "opening_hours"]
        )
        self.assertNotIn("hello@company.example", str(missing))
        self.assertFalse(self.store.folder.exists())

    def test_existing_request_and_direct_changes_share_one_review(self):
        created = self.prepare(BUSINESS)
        job = preparation.request(self.store, preparation.Brief(text="Please add hours."))
        form = {
            **BUSINESS,
            "revision": created["revision"],
            "request": job["id"],
            "request_version": job["version"],
            "tasks": [HOURS],
        }
        for field in ("revision", "request", "request_version"):
            with self.assertRaises(ValidationError):
                self.prepare({k: v for k, v in form.items() if k != field})
        with self.assertRaises(Problem):
            self.prepare({**form, "request_version": job["version"] + 1})
        trial = self.prepare({**form, "preview": True})
        self.assertEqual(preparation.details(self.store, job["id"])["status"], "waiting")
        saved = self.prepare(form)
        self.assertEqual(saved["reports"], trial["reports"])
        self.assertEqual(saved["request"], job["id"])
        self.assertEqual(saved["proposed"][0]["answer"], HOURS["answer"])
        self.assertEqual(saved["active_changes"], 0)
        with self.assertRaises(Problem):
            self.prepare(form)
        self.assertEqual(len(preparation.listing(self.store)), 1)
        self.assertEqual(onboarding.status(self.store)["customer_tools"], [])
        preparation.review(
            self.store, job["id"], preparation.Review(action="approve", version=saved["version"])
        )
        self.assertEqual(onboarding.status(self.store)["customer_tools"], ["opening_hours"])

    def test_repeated_request_preserves_one_pending_review(self):
        proposal = self.prepare(START)
        self.assertEqual(proposal["active_changes"], 0)
        self.assertEqual(len(proposal["reports"]), 3)
        self.assertEqual(self.prepare(START)["request"], proposal["request"])
        self.assertEqual(len(preparation.listing(self.store)), 1)
        self.assertFalse(self.store.read().config.capabilities)
        self.assertEqual(self.store.inbox(), [])
        with self.assertRaises(Problem):
            self.prepare(
                {**START, "tasks": [CONTACT, {**HOURS, "answer": "A different answer."}, MESSAGE]}
            )
        self.assertEqual(self.store.read().revision, 1)
        self.assertFalse(self.prepare(START)["outdated"])
        preparation.review(
            self.store,
            proposal["request"],
            preparation.Review(action="approve", version=proposal["version"]),
        )
        self.assertEqual(self.prepare(START)["status"], "unchanged")
        self.assertEqual(self.store.read().revision, 2)
        self.assertEqual(len(self.store.read().config.capabilities), 3)

    def test_no_domain_switch_or_silent_reconfiguration(self):
        self.prepare(BUSINESS)
        for payload in [
            {"domain": "different.example"},
            {"name": "Replacement"},
            {"revision": 42},
            {"runtime_host": "new.company.example"},
        ]:
            with self.assertRaises(Problem):
                self.prepare({**BUSINESS, **payload})
        self.assertEqual(self.store.read().config.business.name, BUSINESS["name"])
        self.assertEqual(self.store.read().revision, 1)

    def test_input_rejects_bad_options_and_does_not_store_credentials(self):
        cases = [
            {"domain": "localhost"},
            {"tasks": [{"template": "unknown"}]},
            {"tasks": [{"template": "leave_message", "answer": "Use this"}]},
            {"tasks": [{"template": "request_rental", "fields": ["item", "item"]}]},
            {"tasks": [{"template": "request_rental", "fields": ["unknown"]}]},
            {"tasks": [{"template": "product_availability", "feed": "live"}]},
            {"tasks": [HOURS, HOURS]},
            {"tasks": [{**CONTACT, "answer": "password=not-for-public-use"}]},
            {"tasks": [{**MESSAGE, "enabled": True}]},
            {"approve": True},
            {"workspace": "another"},
            {"runtime_host": "unrelated.example"},
        ]
        for data in cases:
            with self.subTest(data=data), self.assertRaises((ValidationError, Problem)):
                self.prepare({**BUSINESS, **data})
        self.assertFalse(self.store.folder.exists())

    def test_failed_custom_test_rolls_back_the_proposal(self):
        self.prepare(BUSINESS)
        custom = {
            "capability": {
                "kind": "answer",
                "id": "entrance",
                "name": "Entrance",
                "description": "Find the entrance.",
                "answer": "West entrance.",
            },
            "tests": [{"inputs": {}, "contains": "East"}],
        }
        with self.assertRaises(Problem):
            self.prepare({**BUSINESS, "tasks": [HOURS, custom]})
        self.assertEqual(preparation.listing(self.store), [])
        self.assertEqual(self.store.read().revision, 1)
        self.assertFalse(self.store.read().config.capabilities)
        custom["tests"][0]["contains"] = "West"
        job = self.prepare({**BUSINESS, "tasks": [HOURS, custom]})
        self.assertEqual(len(job["reports"]), 2)
        self.assertEqual(job["active_changes"], 0)

    def test_every_template_produces_a_real_local_check(self):
        catalog = onboarding.catalog()
        self.assertEqual(
            [x["id"] for x in catalog["common"]],
            [
                "business_info",
                "contact_details",
                "opening_hours",
                "locations",
                "products_services",
                "leave_message",
            ],
        )
        self.assertEqual(len(onboarding.TEMPLATES), 10)
        for item in catalog["common"] + catalog["specialized"]:
            self.assertTrue(item["customer_question"].endswith("?"))
            self.assertTrue(item["needs"])
            task = {"template": item["id"]}
            if item["kind"] == "answer":
                task["answer"] = "Approved public information."
            if item["kind"] == "lookup":
                task["records"] = [{"key": "LMP-04", "value": "Out of stock."}]
            proposal = self.prepare({**BUSINESS, "tasks": [task]})
            self.assertEqual(proposal["reports"][0]["id"], item["id"])
            self.assertEqual(len(proposal["reports"][0]["tests"]), 1)
        self.assertEqual(self.store.read().revision, 1)
        self.assertEqual(self.store.inbox(), [])

    def test_fields_are_scoped_and_changes_need_fresh_checks(self):
        before = self.prepare({**BUSINESS, "tasks": [{**RENTAL, "fields": ["item", "quantity"]}]})
        self.assertEqual(
            before["reports"][0]["tests"][0]["inputs"], {"item": "Projector", "quantity": "2"}
        )
        other = self.prepare(START)
        preparation.review(
            self.store, other["request"], preparation.Review(action="approve", version=other["version"])
        )
        stale = onboarding.review(self.store, before["request"])
        self.assertTrue(stale["outdated"])
        self.assertNotIn("after_approval", stale)
        self.assertIn("retest " + before["request"], stale["next"])
        with self.assertRaises(Problem):
            preparation.review(
                self.store,
                before["request"],
                preparation.Review(action="approve", version=before["version"]),
            )
        self.assertNotIn("request_rental", [c.id for c in self.store.read().config.capabilities])

    def test_setup_mcp_cannot_make_operator_decisions(self):
        async def run():
            async with Client(assistant.server(self.store)) as setup:
                first = await setup.call_tool("workspace_context", {})
                self.assertEqual(first.structured_content["status"], "new")
                job = (await setup.call_tool("prepare_workspace", START)).structured_content
                visible = (
                    await setup.call_tool("review_setup_request", {"request": job["request"]})
                ).structured_content
                self.assertEqual(visible["proposal"]["reports"], job["reports"])
                for key in ["approve", "enable", "decide", "request_status"]:
                    self.assertTrue((await setup.call_tool(key, {})).is_error)
                self.assertTrue(
                    (await setup.call_tool("prepare_workspace", {**START, "approve": True})).is_error
                )
                async with Client(bridge.server(self.store)) as customer:
                    self.assertEqual((await customer.list_tools()).tools, [])
                    self.assertTrue((await customer.call_tool("prepare_workspace", START)).is_error)

        asyncio.run(run())


class CodingSession(unittest.TestCase):
    """Use actual CLI processes and real MCP stdio with isolated business data."""

    def setUp(self):
        private_dir(STATE)
        folder = tempfile.TemporaryDirectory(dir=STATE)
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.env = {
            "HOME": str(root),
            "PATH": os.environ["PATH"],
            "TMPDIR": str(root),
            "COMPANY_AGENT_HOME": str(root),
            "LANG": "en_US.UTF-8",
        }
        self.base = [str(HOME / "companyagents"), "-w", "north"]

    def tool(self, *args, body=None, code=0):
        result = subprocess.run(
            [*self.base, *args],
            input=json.dumps(body) if body is not None else "",
            text=True,
            capture_output=True,
            env=self.env,
            cwd=self.env["HOME"],
            timeout=20,
            check=False,
        )
        self.assertEqual(result.returncode, code, result.stderr[:350])
        return json.loads(result.stderr if code else result.stdout)

    def test_end_to_end_without_a_dashboard(self):
        self.assertEqual(self.tool("context")["status"], "new")
        missing = self.tool("setup", "-", body={**BUSINESS, "tasks": [{"template": "opening_hours"}]})
        self.assertEqual(missing["status"], "needs_input")
        prepared = self.tool("setup", "-", body=START)
        review = self.tool("review", prepared["request"])
        self.assertEqual(review["proposal"]["reports"], prepared["reports"])
        self.assertEqual(self.tool("tools"), [])
        self.tool("decide", prepared["request"], "approve", "--version", "1", code=2)
        self.assertEqual(self.tool("tools"), [])
        decision = ["decide", prepared["request"], "approve", "--version", str(review["version"])]
        self.assertEqual(prepared["after_approval"], "./companyagents -w north " + " ".join(decision))
        self.assertEqual(review["after_approval"], prepared["after_approval"])
        activated = self.tool(*decision)
        self.assertEqual(activated["status"], "approved")
        self.assertEqual(activated["next"], "./companyagents -w north verify")
        self.assertEqual(activated["external_access"], "unverified")
        self.tool(*decision, code=2)
        self.assertEqual(self.tool("setup", "-", body=START)["status"], "unchanged")
        self.assertEqual(self.tool("test", "opening_hours")["text"], HOURS["answer"])
        self.assertEqual(self.tool("test", "leave_message")["status"], "preview")
        connection = self.tool("client")["mcpServers"]["north"]

        async def run():
            self.assertEqual(connection["env"], {"COMPANY_AGENT_HOME": self.env["COMPANY_AGENT_HOME"]})
            async with Client(StdioServerParameters(**connection)) as customer:
                names = {t.name for t in (await customer.list_tools()).tools}
                self.assertEqual(
                    names, {"opening_hours", "contact_details", "leave_message", "request_status"}
                )
                answer = (await customer.call_tool("contact_details", {})).structured_content
                self.assertEqual(answer["text"], CONTACT["answer"])
                sent = await customer.call_tool(
                    "leave_message",
                    {"message": "Do you deliver?", "request_id": "fictional_message_order_1234"},
                )
                self.assertEqual(sent.structured_content["status"], "pending")
                self.assertNotIn("Do you deliver?", str(self.tool("context")))
                self.assertFalse(names.intersection(assistant.TOOLS))
                reference = {"reference": sent.structured_content["reference"]}
                summary = self.tool("inbox")
                self.assertEqual(len(summary), 1)
                self.assertEqual(set(summary[0]), {"name", "created", "channel", "status"})
                self.assertEqual(summary[0]["channel"], "MCP")
                self.assertEqual(
                    self.tool("inbox", "--details")[0]["inputs"], {"message": "Do you deliver?"}
                )
                self.tool("erase", body={**reference, "confirm": True}, code=2)
                decision = {**reference, "outcome": "answered", "reply": "Delivery is available."}
                self.assertEqual(self.tool("reply", body=decision)["status"], "answered")
                self.tool("reply", body=decision, code=2)
                status = await customer.call_tool("request_status", reference)
                self.assertEqual(status.structured_content["text"], decision["reply"])
                self.tool("erase", body=reference, code=2)
                self.assertTrue(self.tool("erase", body={**reference, "confirm": True})["removed"])
                self.assertEqual(self.tool("inbox"), [])
                self.assertTrue((await customer.call_tool("request_status", reference)).is_error)

        asyncio.run(run())

    def test_hosting_separates_discovery_customer_and_admin(self):
        body = {**START, "runtime_host": "agent.company.example"}
        proposal = self.tool("setup", "-", body=body)
        self.tool("decide", proposal["request"], "approve", "--version", str(proposal["version"]))
        self.tool("hosting", "--expose", "leave_message", code=2)
        self.tool("hosting", "--admin-port", "8124", code=2)
        self.tool("hosting", "--nginx", "other.example", code=2)
        read_only = self.tool("hosting")
        self.assertEqual(
            {row["id"] for row in read_only["customer_tools"]}, {"contact_details", "opening_hours"}
        )
        self.assertFalse(read_only["admin_owner_set"])
        self.assertFalse(read_only["paid_questions"])
        self.assertFalse(read_only["signed_poppy"])
        admin = self.tool("admin")
        self.assertIsNone(admin["local_url"])
        self.assertEqual(admin["origin"], "https://admin.company.example")
        flags = ["hosting", "--expose", "leave_message", "--accept-requests", "--poppy"]
        report = self.tool(*flags)
        self.assertEqual(report["external_access"], "unverified")
        self.assertEqual(report["addresses"]["guide"], "https://agent.company.example/agent")
        self.assertIn(f"--revision {report['revision']}", report["after_approval"]["customer"])
        self.assertIn("--expose leave_message", report["after_approval"]["customer"])
        self.assertEqual(
            {row["id"] for row in report["customer_tools"]}, {"leave_message", "request_status"}
        )
        for host, settings in report["https_routes"].items():
            result = subprocess.run(
                [*self.base, *flags, "--nginx", host],
                env=self.env,
                cwd=self.env["HOME"],
                check=True,
                capture_output=True,
                text=True,
                timeout=20,
            ).stdout
            self.assertIn("proxy_pass " + settings["upstream"] + ";", result)
            self.assertEqual("127.0.0.1:8123" in result, host == "admin.company.example")
            self.assertEqual("127.0.0.1:8124" in result, host != "admin.company.example")
            self.assertEqual("location = /agent/message:send" in result, host == "agent.company.example")
            self.assertEqual("location ^~ / {" in result, host == "admin.company.example")
        self.assertEqual(self.tool("inbox"), [])

    def test_stdio_setup_from_scratch_and_operator_answers(self):
        async def run():
            session = StdioServerParameters(
                command=self.base[0], args=[*self.base[1:], "setup-mcp"], env=self.env
            )
            async with Client(session) as setup:

                async def use(name, fields):
                    result = await setup.call_tool(name, fields)
                    self.assertFalse(result.is_error, result.content[0].text[:140])
                    return result.structured_content

                self.assertEqual((await use("workspace_context", {}))["status"], "new")
                self.assertEqual(len((await use("list_templates", {}))["common"]), 6)
                initial = await use("prepare_workspace", {**BUSINESS, "tasks": [RENTAL]})
                self.assertEqual(self.tool("tools"), [])
                self.assertEqual(
                    self.tool(
                        "decide",
                        initial["request"],
                        "revise",
                        "--version",
                        str(initial["version"]),
                        body={"text": "Include pickup location."},
                    )["status"],
                    "waiting",
                )
                job = (await use("read_setup_request", {"request": initial["request"]}))["request"]
                self.assertEqual(job["feedback"], "Include pickup location.")
                question = await use(
                    "ask_operator",
                    {
                        "request": job["id"],
                        "request_version": job["version"],
                        "text": "Which pickup desk?",
                    },
                )
                reply = self.tool(
                    "decide",
                    job["id"],
                    "answer",
                    "--version",
                    str(question["version"]),
                    body={"text": "Front desk."},
                )
                self.assertEqual(reply["status"], "waiting")
                detail = await use("review_setup_request", {"request": job["id"]})
                self.assertEqual(detail["dialogue"][-1]["text"], "Front desk.")
                self.assertEqual(
                    self.tool("decide", job["id"], "dismiss", "--version", str(reply["version"]))[
                        "status"
                    ],
                    "dismissed",
                )
                self.assertEqual(self.tool("tools"), [])

        asyncio.run(run())
