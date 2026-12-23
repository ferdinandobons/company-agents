"""Verify public discovery contracts without a network or a model."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
import uuid
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from starlette.testclient import TestClient

from company_runtime import gateway, hosting, onboarding, preparation, website
from company_runtime.catalog import TEMPLATES
from company_runtime.discovery import Routes
from company_runtime.exchange import Exposure
from company_runtime.models import Problem
from company_runtime.storage import STATE, private_dir
from company_runtime.store import Store

DOMAIN = "www.studio.example"
PUBLISHER = "https://" + DOMAIN
ORIGIN = "https://agent." + DOMAIN
ARD = "/.well-known/ard.json"
CATALOG = "/.well-known/ai-catalog.json"
MEDIA = "application/ai-catalog+json"
RESOURCE = "/.well-known/oauth-protected-resource"


class PoppyAudience(unittest.TestCase):
    def test_domain_audience_requires_a_verified_absence_of_an_issuer(self):
        host = "agent.example.org"
        origin = "https://" + host
        valid = {"resource": origin}
        for status, mime, body, accepted in (
            (404, "text/html", b"", True),
            (200, "application/json", valid, True),
            (200, "application/json", {**valid, "authorization_servers": []}, True),
            (
                200,
                "application/json",
                {**valid, "authorization_servers": ["https://login.example"]},
                False,
            ),
            (200, "application/json", {**valid, "authorization_servers": None}, False),
            (200, "application/json", {**valid, "issuer": "https://login.example"}, False),
            (200, "application/json", {**valid, "error": "unavailable"}, False),
            (200, "application/json", {"resource": origin + "/"}, False),
            (200, "application/json", {"resource": "https://example.org"}, False),
            (200, "application/json", b"{}", False),
            (200, "application/json", b"<html>Studio</html>", False),
            (200, "text/html", b"<html>Studio</html>", False),
            (302, "application/json", valid, False),
            (503, "application/json", valid, False),
            (None, "", b"", False),
        ):
            with (
                self.subTest(status=status, body=body),
                patch.object(website, "PublicConnection") as remote,
            ):
                conn = remote.return_value
                response = conn.getresponse.return_value
                if status is None:
                    conn.getresponse.side_effect = TimeoutError
                response.status = status
                response.getheader.return_value = mime
                response.read.return_value = (
                    body if isinstance(body, bytes) else json.dumps(body).encode()
                )
                if accepted:
                    website._poppy_audience(host, origin)
                else:
                    with self.assertRaisesRegex(Problem, "Poppy audience") as failure:
                        website._poppy_audience(host, origin)
                    self.assertNotIn("login.example", str(failure.exception))
                self.assertEqual(remote.call_count, 1)
                self.assertEqual(remote.call_args.args, (host,))
                self.assertEqual(conn.request.call_count, 1)
                self.assertEqual(conn.request.call_args.args, ("GET", RESOURCE))
                conn.close.assert_called_once()


class AgentCatalog(unittest.TestCase):
    def setUp(self):
        private_dir(STATE)
        folder = tempfile.TemporaryDirectory(dir=STATE)
        self.addCleanup(folder.cleanup)
        self.store = Store("private-workspace", Path(folder.name))
        request = onboarding.setup(
            self.store,
            onboarding.Setup.model_validate(
                {
                    "domain": DOMAIN,
                    "runtime_host": "agent." + DOMAIN,
                    "name": "Example Studio",
                    "tasks": [
                        {"template": "opening_hours", "answer": "Tuesday afternoon."},
                        {"template": "leave_message"},
                    ],
                }
            ),
        )
        preparation.review(
            self.store,
            request["request"],
            preparation.Review(action="approve", version=request["version"]),
        )
        self.flags = Namespace(reuse=None, expose=["opening_hours"])

    def client(self):
        state = self.store.read()
        endpoint = gateway.Endpoint(
            self.store,
            Exposure.select(state, self.flags.expose, False),
            state.config.business,
            ORIGIN,
            proxy=True,
        )
        client = TestClient(
            gateway.build(endpoint),
            base_url=PUBLISHER,
            headers={"X-Forwarded-Proto": "https"},
            client=("127.0.0.1", 50000),
            follow_redirects=False,
        )
        self.addCleanup(client.close)
        return client

    def test_both_names_serve_one_anonymous_inventory_without_customer_data(self):
        web = self.client()
        plan = hosting.plan(self.store, self.flags)
        before = web.get(ARD)
        receipt = self.store.invoke(
            "leave_message", {"request_id": str(uuid.uuid4()), "message": "A fictional private request."}
        )
        for path, rel in ((ARD, "ard"), (CATALOG, "ai-catalog")):
            response = web.get(path, headers={"Origin": "https://finder.example"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["content-type"], MEDIA)
            self.assertEqual(response.headers["access-control-allow-origin"], "*")
            self.assertNotIn("access-control-allow-credentials", response.headers)
            self.assertNotIn("set-cookie", response.headers)
            self.assertEqual(response.content, before.content)
            self.assertEqual(response.json(), plan["discovery"]["primary_files"][path])
            head = web.head(path)
            self.assertEqual(head.status_code, 200)
            self.assertEqual(head.content, b"")
            self.assertEqual(head.headers["content-type"], MEDIA)
            self.assertEqual(web.get(path, headers={"Authorization": "Bearer example"}).status_code, 403)
            link = f'<{PUBLISHER}{path}>; rel="{rel}"'
            self.assertIn(link, plan["discovery"]["http_link"])
            self.assertIn(link, web.get(ORIGIN + "/agent").headers["link"])
        for private in (
            receipt["reference"],
            "fictional private",
            "private-workspace",
            "leave_message",
            "Tuesday",
        ):
            self.assertNotIn(private, before.text)
        self.assertEqual(len(self.store.inbox()), 1)
        doc = before.json()
        self.assertEqual(doc["specVersion"], "0.9")
        self.assertEqual(doc["host"], {"displayName": "Example Studio", "identifier": DOMAIN})
        self.assertNotIn("collections", doc)
        [main] = doc["entries"]
        self.assertEqual(main["identifier"], f"urn:air:{DOMAIN}:agent:a2a")
        self.assertEqual(main["capabilities"], ["opening_hours"])
        self.assertEqual(main["url"], PUBLISHER + "/.well-known/agent-card.json")
        self.assertEqual(web.get(main["url"]).json()["name"], main["displayName"])
        self.assertIn(TEMPLATES["opening_hours"]["customer_question"], main["representativeQueries"])
        self.assert_entry(main)

    def assert_entry(self, entry):
        self.assertEqual(entry["type"], "application/a2a-agent-card+json")
        self.assertTrue(entry["displayName"].strip())
        self.assertRegex(entry["url"], r"^https://[^?#]+/agent-card\.json$")
        self.assertNotIn("data", entry)
        self.assertNotIn("trustManifest", entry)
        queries = entry["representativeQueries"]
        self.assertTrue(2 <= len(queries) <= 5)
        self.assertEqual(len({q.strip() for q in queries if q.strip()}), len(queries))

    def test_identity_survives_new_examples_and_every_department_has_its_own_card(self):
        self.flags.list_agent = ["tech-support", "sales"]
        original = hosting.plan(self.store, self.flags)["discovery"]["catalog"]
        main_questions = ["What time can I visit?", "Is the studio open on 2027-01-08?"]
        sales_questions = [f"Can I get a quote for {n} units?" for n in range(1, 6)]
        self.flags.example_query = [*main_questions, *("sales=" + q for q in sales_questions)]
        doc = hosting.plan(self.store, self.flags)["discovery"]["catalog"]
        names = [e["identifier"] for e in doc["entries"]]
        self.assertEqual(names, [e["identifier"] for e in original["entries"]])
        self.assertEqual(
            names, [f"urn:air:{DOMAIN}:{s}:a2a" for s in ("agent", "tech-support", "sales")]
        )
        for entry in doc["entries"]:
            self.assert_entry(entry)
        main, support, sales = doc["entries"]
        self.assertEqual(main["representativeQueries"], main_questions)
        self.assertEqual(sales["representativeQueries"], sales_questions)
        self.assertEqual(support, original["entries"][1])
        self.assertEqual(support["url"], ORIGIN + "/agent/tech-support/agent-card.json")
        self.assertEqual(sales["url"], ORIGIN + "/agent/sales/agent-card.json")

    def test_many_skills_still_advertise_one_agent_with_bounded_queries(self):
        tools = [
            {"name": f"service_{i}", "title": f"Service {i}", "description": "Internal setup details"}
            for i in range(10)
        ]
        routes = Routes()
        doc = routes.catalog(DOMAIN, ORIGIN, PUBLISHER + routes.card, "Studio", tools)
        [entry] = doc["entries"]
        self.assert_entry(entry)
        self.assertEqual(entry["capabilities"], [item["name"] for item in tools])
        self.assertNotIn("Internal setup details", json.dumps(doc))

    def test_generated_examples_get_the_same_checks_as_authored_questions(self):
        private_titles = ("example@studio.test", "www.studio.test", "123 456 789", "OK-" + "A" * 16)
        tools = [{"name": f"tool_{i}", "title": title} for i, title in enumerate(private_titles)]
        routes = Routes(listed=("customer-support-and-service-team",))
        for business in ("Example 654321", "A" * 120):
            doc = routes.catalog(DOMAIN, ORIGIN, PUBLISHER + routes.card, business, tools)
            for entry in doc["entries"]:
                self.assert_entry(entry)
                questions = entry["representativeQueries"]
                Routes(queries=tuple(questions))
                for phrase in (business, *private_titles):
                    self.assertNotIn(phrase, " ".join(questions))

    def test_reject_ambiguous_or_private_examples_without_echoing_them(self):
        first = "What are your hours?"
        invalid = [
            (first,),
            (first, " " + first),
            tuple(f"Can I order {n} items?" for n in range(6)),
            ("sales=Can I get a quote?",),
            ("other=Is that available?", "other=How much is it?"),
        ]
        for private in (
            "name@example.org",
            "https://private.example/",
            "www.private.example/",
            "55555555",
            "Call 555 555 5555",
            "draft_" + "a" * 48,
            "OK-" + "A" * 16,
            "Bearer " + "x" * 20,
            "multiple\nlines",
            "x" * 161,
        ):
            invalid.append(("sales=Is that available?", "sales=" + private))
        for index, examples in enumerate(invalid):
            with self.subTest(case=index), self.assertRaises(Problem) as failure:
                Routes(listed=("sales",), queries=examples)
            self.assertNotIn(examples[-1].split("=")[-1], str(failure.exception))

    def test_homepage_hints_must_be_in_the_head_and_guide_links_must_be_visible(self):
        targets = {"guide": ORIGIN + "/agent", "ard": PUBLISHER + ARD, "ai-catalog": PUBLISHER + CATALOG}
        hints = f'<link rel="ard" href="{ARD}"><link rel="AI-CATALOG" href="{CATALOG}">'
        link = f'<a href="{ORIGIN}/agent">Ask</a>'
        for html in (
            f"<body>{hints}<div hidden><span>{link}</span></div></body>",
            f'<footer style="display: none">{link}</footer>',
            f"<head><template>{hints}</template></head><footer inert>{link}</footer>",
            f'<head></head>{hints}<div aria-hidden="true"><div>Hidden</div>{link}</div>',
            f'<head><link rel="ard" type="text/html" href="{ARD}"></head>',
        ):
            with self.subTest(html=html), patch.object(website, "get", return_value=html.encode()):
                self.assertEqual(website.markup(DOMAIN, targets), dict.fromkeys(targets, "missing"))
        conflict = '<link rel="ard" href="https://other.example/ard.json">'
        html = f"<html><head><title>Studio</title>{conflict}{hints}</head><footer>{link}</footer></html>"
        with patch.object(website, "get", return_value=html.encode()) as read:
            self.assertEqual(
                website.markup(DOMAIN, targets),
                {"guide": "found", "ard": "unverified", "ai-catalog": "found"},
            )
            read.assert_called_once_with(DOMAIN, "/", "text/html")

    def test_a_department_needs_a_complete_card_at_its_own_address(self):
        routes = Routes(listed=("sales",))
        guide = ORIGIN + "/agent/sales"
        card = self.client().get(routes.card).json()
        card["documentationUrl"] = guide
        for item in card["supportedInterfaces"]:
            item["url"] = guide if item["protocolBinding"] == "HTTP+JSON" else guide + "/rpc"
        with patch.object(website, "get", return_value=json.dumps(card).encode()):
            website.listed_cards("agent." + DOMAIN, routes)
        skill = card["skills"][0]
        http = card["supportedInterfaces"][0]
        for change in (
            {"name": " "},
            {"description": None},
            {"version": 1.0},
            {"capabilities": []},
            {"capabilities": {"streaming": "true"}},
            {"defaultInputModes": []},
            {"defaultInputModes": ["application/unsupported"]},
            {"defaultOutputModes": [None]},
            {"skills": []},
            {"skills": [skill, skill]},
            {"skills": [{**skill, "tags": []}]},
            {"skills": [{**skill, "id": {}}]},
            {"documentationUrl": PUBLISHER + "/agent/sales"},
            {"url": "https://other.example/agent"},
            {"supportedInterfaces": [http, http]},
            {"supportedInterfaces": [{**http, "protocolBinding": []}]},
            {"supportedInterfaces": [{**http, "url": guide + "?redirect=yes"}]},
        ):
            raw = json.dumps({**card, **change}).encode()
            with self.subTest(change=change), patch.object(website, "get", return_value=raw) as read:
                with self.assertRaisesRegex(Problem, "sales"):
                    website.listed_cards("agent." + DOMAIN, routes)
                read.assert_called_once_with(
                    "agent." + DOMAIN, "/agent/sales/agent-card.json", "application/json"
                )

    def test_existing_catalog_can_keep_independent_entries_and_extra_host_metadata(self):
        web = self.client()
        doc = web.get(ARD).json()
        doc["host"]["logo"] = "https://assets.example/logo.svg"
        extra = {
            "identifier": "urn:air:other.example:directory:mcp",
            "type": "application/vnd.mcp.server+json",
            "url": "https://other.example/mcp.json",
        }
        doc["entries"] = [
            {**extra, "version": "1.0"},
            *doc["entries"],
            {**extra, "version": "2.0"},
            {"identifier": "urn:air:other.example:reference", "type": "application/json", "data": {}},
        ]
        raw = json.dumps(doc).encode()

        def read(host, path, mime):
            self.assertIn(host, (DOMAIN, "agent." + DOMAIN))
            if path in (ARD, CATALOG):
                self.assertEqual(host, DOMAIN)
                return raw
            if path == "/":
                return b"<html></html>"
            return web.get(path, headers={"Host": host}).content

        with patch.object(website, "get", side_effect=read) as get:
            result = website.customer(self.store, self.flags)
        self.assertEqual(result["status"], "discovery_matches")
        requested = [call.args[:2] for call in get.call_args_list]
        self.assertNotIn(RESOURCE, [path for host, path in requested])
        for path in (ARD, CATALOG):
            self.assertEqual(requested.count((DOMAIN, path)), 1)
        for host in (DOMAIN, "agent." + DOMAIN):
            self.assertEqual(requested.count((host, "/.well-known/agent-card.json")), 1)

    def test_matching_aliases_still_require_the_reviewed_inventory_and_unambiguous_identity(self):
        web = self.client()
        doc = web.get(ARD).json()
        [main] = doc["entries"]
        other = {"identifier": "urn:air:other.example:agent:a2a", "type": main["type"]}
        removed = {"identifier": f"urn:air:{DOMAIN}:sales:a2a", "type": main["type"]}
        for change in (
            {"specVersion": "0.1"},
            {"host": {**doc["host"], "identifier": "other.example"}},
            {"entries": []},
            {"entries": [main, main]},
            {"entries": [{**main, "representativeQueries": ["Fake", "Examples"]}]},
            {"entries": [{**main, "url": "https://other.example/agent-card.json"}]},
            {"entries": [main, {**other, "url": main["url"]}]},
            {"entries": [main, {**other, "url": ORIGIN + "/.well-known/agent-card.json"}]},
            *(
                {"entries": [main, {**removed, "url": ORIGIN + "/agent/sales/agent-card.json" + suffix}]}
                for suffix in ("", "?v=3", "#link")
            ),
            {"entries": [main, {**other, "url": "https://other.example/", "data": {}}]},
            {"entries": [main, {**other, "data": {}}, {**other, "data": {}, "version": "1.0"}]},
        ):
            raw = json.dumps({**doc, **change}).encode()

            def read(host, path, mime, body=raw):
                self.assertIn(host, (DOMAIN, "agent." + DOMAIN))
                if path in (ARD, CATALOG):
                    return body
                return web.get(path, headers={"Host": host}).content

            with self.subTest(change=change), patch.object(website, "get", side_effect=read):
                with self.assertRaises(Problem) as failure:
                    website.customer(self.store, self.flags)
                self.assertEqual(failure.exception.status, 409)

    def test_a_changed_card_on_either_host_fails_the_whole_check(self):
        web = self.client()
        for stale in (DOMAIN, "agent." + DOMAIN):

            def read(host, path, mime, changed_host=stale):
                if host == changed_host and path == "/.well-known/agent-card.json":
                    return b'{"name":"Old studio"}'
                return web.get(path, headers={"Host": host}).content

            with self.subTest(stale=stale), patch.object(website, "get", side_effect=read):
                with self.assertRaises(Problem) as failure:
                    website.customer(self.store, self.flags)
                self.assertEqual(failure.exception.status, 409)

    def test_https_check_rejects_different_alias_bytes_and_never_follows_a_changed_card(self):
        web = self.client()
        doc = web.get(ARD).json()
        changed = copy.deepcopy(doc)
        changed["entries"][0]["url"] = "https://other.example/agent-card.json"
        for replacement in (json.dumps(doc, indent=2), json.dumps(changed)):

            def read(host, path, mime, body=replacement):
                if path == CATALOG:
                    return body.encode()
                return web.get(path, headers={"Host": host}).content

            with (
                patch.object(website, "get", side_effect=read) as get,
                self.assertRaises(Problem) as error,
            ):
                website.customer(self.store, self.flags)
            self.assertEqual(error.exception.status, 409)
            self.assertIn((DOMAIN, CATALOG), [call.args[:2] for call in get.call_args_list])
            self.assertTrue(
                all(call.args[0] in (DOMAIN, "agent." + DOMAIN) for call in get.call_args_list)
            )
