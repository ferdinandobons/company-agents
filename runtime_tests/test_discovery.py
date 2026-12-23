"""Follow the advertised customer routes through generated Nginx locations, offline."""

from __future__ import annotations

import io
import json
import re
import shlex
import tempfile
import unittest
import uuid
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from starlette.testclient import TestClient

from company_runtime import cli, cli_services, gateway, onboarding, preparation, readiness, website
from company_runtime.discovery import INDEX, Routes
from company_runtime.models import Problem
from company_runtime.protocols import CARD, MANIFEST
from company_runtime.storage import STATE, private_dir
from company_runtime.store import Store

DOMAIN = "studio.example"
HOST = "agent.studio.example"
ORIGIN = "https://" + HOST
SALES = "/agent/sales"
SALES_CARD = SALES + "/agent-card.json"


class Discovery(unittest.TestCase):
    def setUp(self):
        private_dir(STATE)
        folder = tempfile.TemporaryDirectory(dir=STATE)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.locations = {}
        self.home = b"<html><body>Studio</body></html>"

    def workspace(self, name, answer, host=HOST):
        store = Store(name, self.root)
        request = onboarding.setup(
            store,
            onboarding.Setup.model_validate(
                {
                    "domain": DOMAIN,
                    "name": "Example Studio",
                    "runtime_host": host,
                    "tasks": [
                        {"template": "opening_hours", "answer": answer},
                        {"template": "leave_message"},
                    ],
                }
            ),
        )
        preparation.review(
            store, request["request"], preparation.Review(action="approve", version=request["version"])
        )
        return store

    def hosting(self, store, *args):
        flags = cli.parser().parse_args(["-w", store.key, "hosting", *args])
        return cli_services.hosting_command(store, flags)

    def publish_locally(self, store, *options):
        bundle = self.root / (store.key + "-review")
        generated = self.hosting(
            store,
            "--expose",
            "opening_hours",
            "--service-user",
            "studio",
            "--bundle",
            str(bundle),
            *options,
        )
        self.assertFalse(generated["published"])
        plan = self.hosting(store, "--reuse", str(bundle))
        self.assertEqual(plan["discovery"], generated["discovery"])
        unit = (bundle / f"company-{store.key}-customer.service").read_text()
        command = shlex.split(unit.split("ExecStart=", 1)[1].splitlines()[0])
        self.assertEqual(command[1:], shlex.split(plan["after_approval"]["customer"])[1:])
        flags = cli.parser().parse_args(command[1:])
        client = self.start_gateway(store, flags)
        for nginx in bundle.glob("*.nginx"):
            text = nginx.read_text()
            paths = re.findall(r"^location = (\S+) \{", text, re.M)
            paths.extend(p + "*" for p in re.findall(r"^location \^~ (\S+) \{", text, re.M))
            self.assertCountEqual(paths, plan["https_routes"][nginx.stem]["paths"])
            self.assertEqual(text.count(f"proxy_pass http://127.0.0.1:{flags.port};"), len(paths))
            for path in paths:
                key = (nginx.stem, path)
                self.assertNotIn(key, self.locations)
                self.locations[key] = client
        return plan, bundle, client

    def start_gateway(self, store, flags):
        # Run the generated startup arguments. Replace only the socket and server loop.
        with (
            patch.object(gateway.socket, "create_server") as listen,
            patch.object(gateway.uvicorn, "Server") as server,
            redirect_stdout(io.StringIO()),
        ):
            listener = listen.return_value.__enter__.return_value
            listener.getsockname.return_value = ("127.0.0.1", flags.port)
            cli_services.gateway_command(store, flags)
            listen.assert_called_once_with(("127.0.0.1", flags.port))
        client = TestClient(
            server.call_args.args[0].app,
            base_url="https://" + store.read().config.business.runtime_host,
            headers={"X-Forwarded-Proto": "https"},
            client=("127.0.0.1", 50100),
            follow_redirects=False,
        )
        self.addCleanup(client.close)
        return client

    def get(self, host, path, mime):
        if (host, path) == (DOMAIN, "/"):
            return self.home
        if (host, path) not in self.locations:
            raise Problem("No HTTPS route.")
        response = self.locations[host, path].get(path, headers={"Host": host, "X-Forwarded-Host": host})
        self.assertEqual(response.status_code, 200)
        self.assertIn(response.headers["content-type"].split(";")[0], mime.split(", "))
        return response.content

    def test_single_agent_needs_no_department_or_homepage_changes(self):
        front = self.workspace("front", "Monday to Friday.", host=DOMAIN)
        plan, bundle, web = self.publish_locally(front)
        self.assertEqual(plan["discovery"]["hosting"], "same_domain")
        self.assertFalse((bundle / "website").exists())
        self.assertEqual(plan["discovery"]["primary_files"], {})
        self.assertEqual({host for host, _ in self.locations}, {DOMAIN})
        self.assertEqual(plan["addresses"]["guide"], "https://" + DOMAIN + "/agent")
        self.assertEqual(plan["addresses"]["agent_card"], "https://" + DOMAIN + CARD)
        self.assertEqual(plan["discovery"]["listed_agents"], [])
        self.assertIn(f'href="https://{DOMAIN}{CARD}"', plan["discovery"]["html_head"])
        self.assertEqual(web.get(SALES_CARD).status_code, 404)
        with patch.object(website, "get", side_effect=self.get):
            report = readiness.report(front, check_site=bundle)
            self.assertEqual(report["status"], "checks_passed")
            markup = report["https"]["homepage_markup"]
            self.assertEqual(markup["guide"], "missing")
            self.assertEqual(markup["card"], "missing")
            self.assertIn("suggestion", report["https"])
            self.home = (plan["discovery"]["html_head"] + plan["website_link"]).encode()
            checked = self.hosting(front, "--reuse", str(bundle), "--check")
            self.assertEqual(checked["homepage_markup"], dict.fromkeys(markup, "found"))

    def test_card_validators_check_access_and_revision_before_answering(self):
        front = self.workspace("front", "Weekdays only.", host=DOMAIN)
        _, _, web = self.publish_locally(front)
        first = web.get(CARD)
        tag = first.headers["etag"]
        self.assertIn("max-age=0", first.headers["cache-control"])
        self.assertIn("must-revalidate", first.headers["cache-control"])
        for method in (web.get, web.head):
            for value in (tag, "*", f'"earlier", W/{tag}'):
                cached = method(CARD, headers={"If-None-Match": value})
                self.assertEqual(cached.status_code, 304)
                self.assertFalse(cached.content)
                for name in ("etag", "cache-control"):
                    self.assertEqual(cached.headers[name], first.headers[name])
        self.assertEqual(web.get(CARD, headers={"If-None-Match": '"old"'}).status_code, 200)
        self.assertEqual(web.get(CARD, headers={"If-Match": "W/" + tag}).status_code, 412)
        self.assertEqual(web.get(CARD, headers={"If-Match": tag}).status_code, 200)
        conditional = {"If-None-Match": tag}
        denied = web.get(CARD, headers={**conditional, "Host": "other.example"})
        self.assertEqual(denied.status_code, 403)
        for path in (MANIFEST, "/agent/tools", "/agent", *INDEX):
            self.assertEqual(web.get(path, headers=conditional).headers["cache-control"], "no-store")
        front.restore(front.read().revision, 1)
        stale = web.get(CARD, headers=conditional)
        self.assertEqual(stale.status_code, 409)
        for error in (stale, denied):
            self.assertNotIn("etag", error.headers)
            self.assertEqual(error.headers["cache-control"], "no-store")

    def test_separate_workspaces_share_one_host_and_only_the_chosen_paths(self):
        front = self.workspace("front", "Monday to Friday.")
        sales = self.workspace("department", "Saturday only.")
        self.workspace("payroll", "Staff only.")
        main, first, front_web = self.publish_locally(
            front,
            "--list-agent",
            "sales",
            "--example-query",
            "sales=Is the sales team open on Saturday?",
            "--example-query",
            "sales=What are the sales team's hours?",
        )
        child, second, sales_web = self.publish_locally(sales, "--agent-path", "sales", "--port", "8125")
        self.assertEqual(main["https_routes"][HOST]["upstream"], "http://127.0.0.1:8124")
        self.assertEqual(child["https_routes"][HOST]["upstream"], "http://127.0.0.1:8125")
        self.assertEqual(set(child["https_routes"]), {HOST})
        self.assertTrue(
            all(
                path == SALES or path.startswith(SALES + "/")
                for path in child["https_routes"][HOST]["paths"]
            )
        )
        self.assertEqual(child["addresses"]["agent_card"], ORIGIN + SALES_CARD)
        self.assertNotIn("manifest", child["addresses"])
        self.assertIs(self.locations[DOMAIN, CARD], front_web)
        self.assertIs(self.locations[HOST, SALES_CARD], sales_web)
        self.assertIs(self.locations[HOST, "/agent/rpc"], front_web)
        self.assertIs(self.locations[HOST, SALES + "/rpc"], sales_web)
        self.assertFalse(any("payroll" in path for host, path in self.locations))
        for path in INDEX:
            self.assertIs(self.locations[DOMAIN, path], front_web)
            self.assertNotIn((HOST, path), self.locations)
            self.assertEqual(front_web.get(path).status_code, 403)
            self.assertNotIn("payroll", front_web.get(path, headers={"Host": DOMAIN}).text)
        for path in (CARD, MANIFEST, *INDEX, "/agent", "/agent/tools", "/agent/payroll"):
            self.assertEqual(sales_web.get(path).status_code, 404, path)
        self.assertEqual(front_web.get(SALES_CARD).status_code, 404)
        self.assertEqual(sales_web.get(SALES_CARD, headers={"Host": DOMAIN}).status_code, 403)
        main_tag = front_web.get(CARD).headers["etag"]
        department = sales_web.get(SALES_CARD, headers={"If-None-Match": main_tag})
        self.assertEqual(department.status_code, 200)
        self.assertNotEqual(department.headers["etag"], main_tag)

        self.assertIn(f'href="{ORIGIN}{SALES_CARD}"', front_web.get("/agent").text)
        self.assertIn(f'href="{ORIGIN}{SALES_CARD}"', child["discovery"]["html_head"])
        self.home = f"<head>{main['discovery']['html_head']}</head><footer>{main['website_link']}</footer>".encode()
        with patch.object(website, "get", side_effect=self.get) as read:
            checked = self.hosting(front, "--reuse", str(first), "--check")
            self.assertEqual(checked["listed_agent_cards"], ["sales"])
            self.assertEqual(checked["homepage_markup"]["card"], "found")
            self.assertEqual(set(checked["homepage_markup"].values()), {"found"})
            self.assertEqual(
                readiness.report(front, check_site=first)["https"]["listed_agent_cards"], ["sales"]
            )
            read.reset_mock()
            checked = self.hosting(sales, "--reuse", str(second), "--check")
            self.assertEqual(checked["homepage_markup"], {})
            self.assertTrue(
                all(c.args[0] == HOST and c.args[1].startswith(SALES) for c in read.call_args_list)
            )
            read.reset_mock()
            with self.assertRaises(Problem):
                self.hosting(sales, "--reuse", str(first), "--check")
            read.assert_not_called()
        context = self.ask("/agent", CARD, "Monday to Friday.")
        self.ask(SALES, SALES_CARD, "Saturday only.")
        # A customer switching to another department must start a fresh conversation.
        self.assertEqual(self.send(SALES, context).status_code, 404)

    def test_listing_a_department_does_not_start_or_verify_it(self):
        front = self.workspace("front", "Monday to Friday.")
        self.workspace("sales", "No public gateway.")
        main, bundle, _ = self.publish_locally(front, "--list-agent", "sales")
        self.assertNotIn((HOST, SALES_CARD), self.locations)
        self.assertEqual(main["external_access"], "unverified")
        with patch.object(website, "get", side_effect=self.get) as read:
            report = readiness.report(front, check_site=bundle)
            self.assertEqual(report["status"], "check_failed")
            self.assertEqual(report["https"]["status"], "failed")
            read.assert_any_call(HOST, SALES_CARD, "application/json")

    def send(self, guide, context=None):
        path = guide + "/message:send"
        message = {
            "role": "ROLE_USER",
            "messageId": str(uuid.uuid4()),
            "parts": [{"data": {"tool": "opening_hours", "inputs": {}}}],
        }
        if context:
            message["contextId"] = context
        return self.locations[HOST, path].post(
            path, headers={"A2A-Version": "1.0"}, json={"message": message}
        )

    def ask(self, guide, card_path, answer):
        web = self.locations[HOST, guide]
        page = web.get(guide)
        self.assertEqual(web.head(guide).headers["Link"], page.headers["Link"])
        self.assertEqual(web.get(guide + "/").text, page.text)
        self.assertIn(f'<{ORIGIN}{card_path}>; rel="service-desc"', page.headers["Link"])
        self.assertIn(f'href="{ORIGIN}{card_path}"', page.text.split("</head>")[0])
        self.assertIn(f'data-agent="{guide}" src="{guide}/webmcp.js"', page.text)
        self.assertIn(ORIGIN + guide + "/message:send", page.text)
        self.assertNotIn("payroll", page.text)
        card = json.loads(self.get(HOST, card_path, "application/json"))
        endpoints = {item["protocolBinding"]: item["url"] for item in card["supportedInterfaces"]}
        self.assertEqual(endpoints["HTTP+JSON"], ORIGIN + guide)
        self.assertEqual(card["documentationUrl"], ORIGIN + guide)
        self.assertEqual([item["id"] for item in card["skills"]], ["opening_hours"])
        reply = self.send(endpoints["HTTP+JSON"].removeprefix(ORIGIN))
        self.assertEqual(reply.status_code, 200)
        result = reply.json()["message"]
        self.assertEqual(result["parts"][0]["text"], answer)
        return result["contextId"]

    def test_untrusted_department_card_cannot_change_the_check_destination(self):
        routes = Routes(listed=("sales",))
        sales = self.workspace("department", "Saturday only.")
        self.publish_locally(sales, "--agent-path", "sales", "--port", "8125")
        card = json.loads(self.get(HOST, SALES_CARD, "application/json"))
        with patch.object(website, "get", return_value=json.dumps(card).encode()):
            website.listed_cards(HOST, routes)
        for url in (ORIGIN + "/agent", "https://other.example" + SALES):
            interfaces = [
                item for item in card["supportedInterfaces"] if item["protocolBinding"] == "HTTP+JSON"
            ]
            interfaces.append(
                {"protocolBinding": "JSONRPC", "protocolVersion": "1.0", "url": url + "/rpc"}
            )
            raw = json.dumps({**card, "supportedInterfaces": interfaces}).encode()
            with patch.object(website, "get", return_value=raw) as read:
                with self.assertRaisesRegex(Problem, "sales"):
                    website.listed_cards(HOST, routes)
                read.assert_called_once_with(HOST, SALES_CARD, "application/json")

    def test_homepage_only_counts_live_matching_links_and_never_follows_them(self):
        targets = {"guide": ORIGIN + "/agent", "card": ORIGIN + CARD}
        links = f'<link rel="SERVICE-DESC" href="{CARD}"><a href="/agent/#how">Ask us</a>'
        for markup, state in [
            (links, "found"),
            (f"<template>{links}</template><!--{links}--><script>{links}</script>", "missing"),
            (f'<base href="https://elsewhere.example">{links}', "missing"),
            ('<a hidden href="/agent">Ask</a><link rel="other" href="' + CARD + '">', "missing"),
        ]:
            with (
                self.subTest(markup=markup),
                patch.object(website, "get", return_value=markup.encode()) as read,
            ):
                self.assertEqual(website.markup(HOST, targets), dict.fromkeys(targets, state))
                read.assert_called_once_with(HOST, "/", "text/html")
        with patch.object(website, "get", side_effect=Problem("Unavailable")):
            self.assertEqual(website.markup(HOST, targets), dict.fromkeys(targets, "unverified"))

    def test_reserved_and_ambiguous_routes_are_rejected_before_publication(self):
        front = self.workspace("front", "Monday to Friday.")
        reserved = ["tools", "rpc", "admin", "agent", "catalog", "tasks"]
        invalid = ["", "Sales", "-sales", "sales-", "a--b", "a" * 41]
        paths = ["sales/other", "../sales", "sales%2F", "sales?x", "sales#x"]
        for name in reserved + invalid + paths:
            for options in ({"agent_path": name}, {"listed": (name,)}):
                with self.subTest(options=options), self.assertRaises(Problem):
                    Routes(**options)
        for flags in (
            ["--list-agent", "rpc"],
            ["--agent-path", "tools"],
            ["--list-agent", "sales", "--list-agent", "sales"],
            ["--agent-path", "sales", "--list-agent", "support"],
            ["--agent-path", "sales", "--include-admin"],
            ["--agent-path", "sales", "--poppy"],
        ):
            with self.subTest(flags=flags), self.assertRaises(Problem):
                self.hosting(front, *flags)
        with self.assertRaises(Problem):
            Routes(listed=tuple(f"team{i}" for i in range(17)))
