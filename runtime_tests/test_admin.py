"""Sign-in checks against isolated workspaces. No certificate, DNS change or real owner."""

import asyncio
import json
import secrets
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from mcp import Client

from company_runtime import bridge, language, owner, providers, website
from company_runtime.admin_auth import Site
from company_runtime.api import build, serve_admin
from company_runtime.models import Business, Config, Connected, Intake, Problem, TestRequest
from company_runtime.storage import STATE, private_dir
from company_runtime.store import Store

SITE = Site("proxy", "admin.company.example", 443)
VIA = {"X-Forwarded-Proto": "https", "Origin": SITE.origin}
LOCAL = "127.0.0.1:4912"
EMAIL = "owner@company.example"


class AdminTests(unittest.TestCase):
    def setUp(self):
        private_dir(STATE)
        folder = tempfile.TemporaryDirectory(dir=STATE)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = Store("sample", self.root)
        self.store.create(
            Config(
                business=Business(
                    name="Example", domain="company.example", runtime_host="agent.company.example"
                )
            )
        )
        self.other = Store("other", self.root)
        self.other.create(
            Config(
                business=Business(
                    name="Other", domain="other.example", runtime_host="agent.other.example"
                )
            )
        )
        self.secret = secrets.token_urlsafe(27)
        self.credentials = {"email": EMAIL, "password": self.secret}
        self.app = build("", "", "sample", self.root, site=SITE)
        self.client = self.make_client()

    def make_client(self, app=None, base=SITE.origin, ip="127.0.0.1", headers=VIA):
        client = TestClient(app or self.app, base_url=base, client=(ip, 46100), headers=headers)
        self.addCleanup(client.close)
        return client

    def provision(self):
        return owner.create(self.store, EMAIL, self.secret)

    def test_tab_icon_is_available_before_sign_in(self):
        self.assertIn('rel="icon" href="/assets/favicon.svg"', self.client.get("/").text)
        icon = self.client.get("/assets/favicon.svg")
        self.assertEqual(icon.status_code, 200)
        self.assertIn("image/svg+xml", icon.headers["content-type"])
        self.assertEqual(icon.content, (website.STATIC / "favicon.svg").read_bytes())

    def test_check_published_admin_never_asks_for_credentials(self):
        self.provision()
        requests = []

        def public_get(host, path, mime):
            self.assertEqual(host, "admin.company.example")
            requests.append(path)
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertIn(mime, response.headers["Content-Type"])
            return response.content

        with patch.object(website, "get", side_effect=public_get):
            result = website.admin(self.store)
            self.assertEqual(result["sign_in_url"], SITE.origin + "/")
            self.assertEqual(requests, ["/", "/auth/status"])
            self.assertFalse(result["signed_in"])
            self.assertNotIn(EMAIL, str(result))
        with patch.object(
            website,
            "get",
            side_effect=[(website.STATIC / "index.html").read_bytes(), b'{"signedIn":true}'],
        ):
            with self.assertRaises(Problem):
                website.admin(self.store)
        with patch.object(website, "PublicConnection") as remote:
            with self.assertRaises(Problem):
                website.admin(self.store)
            remote.assert_not_called()

    def test_setup_token_is_local_one_time_and_cannot_replace_an_owner(self):
        invitation = secrets.token_urlsafe(32)
        local_site = Site("preview", "localhost", 4915)
        local = build("", "", "sample", self.root, site=local_site, enrollment=invitation)
        web = self.make_client(local, local_site.origin, headers={"Origin": local_site.origin})
        with self.assertRaises(Problem):
            build("", "", "sample", self.root, site=SITE, enrollment=invitation)
        response = web.post("/auth/enroll", json={**self.credentials, "invite": "invalid"})
        self.assertEqual(response.status_code, 403)
        self.assertIsNone(owner.read(self.store))
        post = {**self.credentials, "invite": invitation}
        self.assertEqual(web.post("/auth/enroll", json=post).status_code, 200)
        self.assertTrue(web.get("/auth/status").json()["signedIn"])
        self.assertEqual(web.post("/auth/enroll", json=post).status_code, 403)
        self.assertNotIn(invitation, web.get("/api/sample/details").text)
        with self.assertRaises(Problem):
            build("", "", "sample", self.root, site=local_site, enrollment=secrets.token_urlsafe(32))

    def test_enrollment_expires_even_when_the_browser_keeps_the_tab(self):
        invite = secrets.token_urlsafe(32)
        site = Site("preview", "localhost", 4990)
        with patch("company_runtime.admin_auth.time.monotonic", return_value=-1200):
            app = build("", "", "sample", self.root, site=site, enrollment=invite)
        web = self.make_client(app, site.origin, headers={"Origin": site.origin})
        response = web.post("/auth/enroll", json={**self.credentials, "invite": invite})
        self.assertEqual(response.status_code, 403)
        self.assertIsNone(owner.read(self.store))

    def test_address_discovery_reports_only_active_login_page(self):
        self.assertIsNone(owner.local_address(self.store))
        with owner.advertise(self.store, 4920):
            self.assertIsNone(owner.local_address(self.store))
            self.provision()
            self.assertEqual(owner.local_address(self.store), "http://localhost:4920/")
        self.assertIsNone(owner.local_address(self.store))

    def login(self, client=None):
        response = (client or self.client).post("/auth/login", json=self.credentials)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"signedIn": True})
        return response

    def test_release_checks_are_opt_in_and_limited_to_the_signed_in_workspace(self):
        self.provision()
        path = "/api/sample/updates"
        with patch("company_runtime.updates._latest", return_value="v12.0.0") as fetch:
            self.assertEqual(self.client.post(path, json={"action": "check"}).status_code, 401)
            self.login()
            self.assertEqual(
                self.client.post("/api/other/updates", json={"action": "check"}).status_code, 403
            )
            self.assertEqual(
                self.client.post(
                    path, json={"action": "check", "url": "https://other.example"}
                ).status_code,
                422,
            )
            self.assertEqual(
                self.client.post(path, json={"action": "due"}).json()["status"], "unchecked"
            )
            fetch.assert_not_called()
            self.assertTrue(self.client.post(path, json={"action": "enable"}).json()["enabled"])
            self.assertEqual(
                self.client.get("/api/sample/details").json()["updates"]["latest"], "v12.0.0"
            )
            self.assertFalse(self.other.details()["updates"]["enabled"])
            self.assertFalse(self.client.post(path, json={"action": "disable"}).json()["enabled"])
            fetch.assert_called_once()

    def test_dashboard_addresses_and_owner_domain_follow_the_workspace(self):
        self.assertIsNone(self.store.details()["domain_lock"])
        self.provision()
        self.login()
        self.assertNotIn("launcher", self.client.get("/api/workspaces").json())
        info = self.client.get("/api/sample/details").json()
        self.assertEqual(info["domain_lock"], "admin")
        self.assertEqual(self.client.get("/api/sample/status").json()["domain_lock"], "admin")
        self.assertNotIn("published", info)
        example = info["website_example"]
        self.assertEqual(example["guide"], "https://agent.company.example/agent")
        self.assertNotIn("admin.", json.dumps(example))
        self.assertNotIn("other.example", json.dumps(example))
        for key in ("agent_card", "manifest", "ard", "ai_catalog"):
            self.assertTrue(example[key].startswith("https://company.example/.well-known/"))
        body = self.store.read().model_dump()
        business = body["config"]["business"]
        business["runtime_host"] = business["domain"]
        self.assertEqual(self.client.put("/api/sample/config", json=body).status_code, 200)
        same = self.client.get("/api/sample/details").json()["website_example"]
        self.assertEqual(same["guide"], "https://company.example/agent")
        self.assertEqual(same["agent_card"], example["agent_card"])
        self.assertIn(same["guide"], same["website_link"])
        body["revision"] += 1
        business.update(domain="other.example", runtime_host="other.example")
        self.assertEqual(self.client.put("/api/sample/config", json=body).status_code, 409)

    def test_staff_receipts_stay_in_the_body_and_are_scoped_to_the_owner(self):
        snapshot = self.store.read()
        cap = Intake.model_validate(
            {
                "id": "message",
                "name": "Message",
                "description": "Message for staff.",
                "kind": "intake",
                "enabled": True,
                "fields": [{"key": "text", "label": "Message", "example": "When do you open?"}],
            }
        )
        snapshot.config.capabilities.append(cap)
        self.store.test(TestRequest(revision=snapshot.revision, capability=cap, inputs={"text": "Hi"}))
        self.store.save(snapshot)
        reference = self.store.invoke("message", {"request_id": str(uuid.uuid4()), "text": "Hi"})[
            "reference"
        ]
        receipt = {"reference": reference}
        reply = {**receipt, "outcome": "answered", "reply": "Hello."}
        url = "/api/sample/inbox/"
        self.assertEqual(self.client.post(url + "reply", json=reply).status_code, 401)
        self.provision()
        self.login()
        self.assertEqual(self.client.post("/api/other/inbox/reply", json=reply).status_code, 403)
        self.assertEqual(self.client.post(url + "remove", json=receipt).status_code, 409)
        self.assertEqual(self.client.post(url + "reply", json=reply).status_code, 200)
        self.assertEqual(self.store.invoke("request_status", receipt)["text"], "Hello.")
        self.assertNotEqual(self.client.post(url + "remove", json=reply).status_code, 200)
        self.assertEqual(self.client.post(url + "remove", json=receipt).status_code, 200)
        self.assertEqual(self.store.inbox(), [])
        with self.assertRaises(Problem):
            self.store.invoke("request_status", receipt)

    def test_guest_model_preview_limits_the_catalog_before_inference(self):
        snapshot = self.store.read()
        for name, mode, access in [
            ("stock", "read", "guest"),
            ("order", "action", "guest"),
            ("member", "read", "signed_in"),
            ("verified", "read", "verified_contact"),
        ]:
            cap = Connected.model_validate(
                {
                    "id": name,
                    "name": name,
                    "kind": "connected",
                    "description": "Example service.",
                    "mode": mode,
                    "connector": "stockroom",
                    "build": "d" * 64,
                    "access": access,
                    "enabled": True,
                    "outputs": ["total"],
                    "fields": [{"key": "units", "label": "Units", "example": "2"}],
                }
            )
            self.store.test(
                TestRequest(revision=snapshot.revision, capability=cap, inputs={"units": "2"})
            )
            snapshot.config.capabilities.append(cap)
        self.store.save(snapshot)
        self.provision()
        self.login()
        model = providers.DeepSeek(secrets.token_hex(18))
        agent = language.Agent(self.store, model, limit=2)
        form = {
            "question": "Show stock for 2 units.",
            "expected_provider": "deepseek",
            "expected_model": model.name,
            "revision": self.store.read().revision,
            "confirm_paid": True,
        }
        returned = {
            "model": model.name,
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"content": json.dumps({"tool": "member", "inputs": {}})},
                }
            ],
            "usage": {"prompt_tokens": 25, "completion_tokens": 11},
        }
        url = "/api/sample/query"
        with (
            patch.object(language, "query", side_effect=lambda _, q: agent.ask(q)),
            patch.object(model, "_request", return_value=returned) as inference,
        ):
            for change in (
                {"revision": 1},
                {"confirm_paid": False},
                {"expected_model": "changed"},
                {"expected_model": None},
                {"allowed_tools": ["member"]},
                {"active_tool": "verified"},
            ):
                with self.subTest(change=change):
                    self.assertGreaterEqual(
                        self.client.post(url, json={**form, **change}).status_code, 400
                    )
            inference.assert_not_called()
            answer = self.client.post(url, json=form)
            self.assertEqual(answer.status_code, 200)
            self.assertNotIn("member", answer.text)
            self.assertEqual(answer.json()["remaining"], 1)
            packet = json.loads(inference.call_args.args[0]["messages"][-1]["content"])
            self.assertEqual([t["id"] for t in packet["tools"]], ["stock", "order"])

            # Use an in-process MCP client so a change to the actual handler is covered.
            async def ask_via_mcp():
                async with Client(bridge.server(self.store, with_model=True)) as customer:
                    advertised = {tool.name for tool in (await customer.list_tools()).tools}
                    self.assertEqual(advertised, {"stock", "ask_business"})
                    result = await customer.call_tool("ask_business", form)
                    self.assertFalse(result.is_error)
                    self.assertNotIn("member", str(result.structured_content))

            with patch.object(language, "connected", return_value=True):
                asyncio.run(ask_via_mcp())
            self.assertEqual(inference.call_count, 2)
            packet = json.loads(inference.call_args.args[0]["messages"][-1]["content"])
            self.assertEqual([t["id"] for t in packet["tools"]], ["stock"])

    def test_owner_requires_local_operator_and_never_appears_in_exports(self):
        token = secrets.token_urlsafe(32)
        setup = self.make_client(
            build(LOCAL, token, "sample", self.root),
            base="http://" + LOCAL,
            headers={"Origin": "http://" + LOCAL},
        )
        path = "/api/sample/admin"
        self.assertFalse(owner.plan(self.store)["owner_set"])
        self.assertEqual(setup.post(path, json=self.credentials).status_code, 401)
        self.assertEqual(self.client.post(path, json=self.credentials).status_code, 401)
        self.assertEqual(self.client.post("/auth/login", json=self.credentials).status_code, 403)
        self.assertIsNone(owner.read(self.store))
        setup.headers.update({"Authorization": "Bearer " + token})
        for email, secret in [
            ("invalid", self.secret),
            (EMAIL, "short"),
            (EMAIL, "123456789012345"),
            (EMAIL, "x" * 129),
            (EMAIL, "\x00" + self.secret),
        ]:
            reply = setup.post(path, json={"email": email, "password": secret})
            self.assertEqual(reply.status_code, 400)
            self.assertNotIn(self.secret, reply.text)
        self.assertIsNone(owner.read(self.store))
        answer = setup.post(path, json=self.credentials)
        self.assertEqual(answer.status_code, 200)
        self.assertTrue(answer.json()["owner_set"])
        self.assertEqual(answer.json()["origin"], SITE.origin)
        self.assertEqual(answer.json()["preview"], "http://localhost:4912")
        self.assertEqual(setup.post(path, json=self.credentials).status_code, 409)
        self.assertIsNone(owner.read(self.other))
        account = owner.read(self.store)
        self.assertTrue(account.password_hash.startswith("$argon2id$"))
        self.assertNotIn(self.secret.encode(), self.store.file.read_bytes())
        public = answer.text + json.dumps(self.store.details()) + self.store.read().model_dump_json()
        for value in (EMAIL, self.secret, account.password_hash, token):
            self.assertNotIn(value, public)

    def test_session_scopes_reads_writes_and_blocks_remote_setup(self):
        self.provision()
        c = self.client
        self.assertEqual(c.get("/auth/status").json(), {"signedIn": False})
        self.assertEqual(c.get("/api/workspaces").status_code, 401)
        self.assertEqual(c.get("/api/sample/details").status_code, 401)
        response = self.login()
        header = response.headers["set-cookie"]
        for flag in ("Secure", "HttpOnly", "SameSite=strict", "Path=/", "__Host-company-admin="):
            self.assertIn(flag, header)
        self.assertNotIn("Domain=", header)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(
            c.get("/auth/status").json(), {"signedIn": True, "email": EMAIL, "passkeys": []}
        )
        index = c.get("/api/workspaces").json()
        self.assertTrue(index["admin"])
        self.assertEqual([w["workspace"] for w in index["workspaces"]], ["sample"])
        self.assertEqual(c.get("/api/sample/details").status_code, 200)
        self.assertEqual(c.get("/api/other/details").status_code, 403)
        self.assertEqual(
            c.post("/api/other/briefs", json={"text": "Please review a new task."}).status_code, 403
        )
        self.assertEqual(c.post("/api/workspaces", json={}).status_code, 403)
        self.assertEqual(c.post("/api/sample/admin", json=self.credentials).status_code, 404)
        self.assertEqual(c.post("/auth/create", json=self.credentials).status_code, 404)
        self.assertEqual(
            c.get("/api/sample/inbox", headers={"Authorization": "Bearer invalid"}).status_code, 401
        )
        self.assertEqual(self.other.read().revision, 1)

    def test_host_scheme_and_request_origin(self):
        self.provision()
        for fields in [
            {"Host": "agent.company.example"},
            {"X-Forwarded-Proto": "http"},
            {"Origin": "null"},
            {"Origin": "https://company.example"},
            {"X-Forwarded-Host": "company.example"},
            {"Forwarded": "proto=https"},
            {"Sec-Fetch-Site": "same-site"},
        ]:
            with self.subTest(headers=list(fields)):
                response = self.client.post("/auth/login", json=self.credentials, headers=fields)
                self.assertEqual(response.status_code, 403)
        self.assertEqual(self.make_client(headers={}).get("/").status_code, 403)
        self.assertEqual(self.make_client(ip="192.0.2.1").get("/").status_code, 403)
        self.assertEqual(
            self.make_client(headers={"X-Forwarded-Proto": "https"})
            .post("/auth/login", json=self.credentials)
            .status_code,
            403,
        )
        tls = build("", "", "sample", self.root, site=Site("tls", SITE.hostname, 443))
        self.assertEqual(
            self.make_client(tls, base="http://" + SITE.hostname, headers={}).get("/").status_code, 403
        )
        self.assertEqual(self.make_client(tls).get("/").status_code, 403)
        direct = self.make_client(tls, ip="192.0.2.1", headers={"Origin": SITE.origin})
        self.assertEqual(direct.get("/").status_code, 200)
        self.login(direct)
        self.assertEqual(direct.get("/api/sample/details").status_code, 200)
        self.assertEqual(direct.get("/").headers["strict-transport-security"], "max-age=31536000")

    def test_rotation_logout_reset_and_expiry(self):
        self.provision()
        c = self.client
        self.login()
        old = c.cookies[SITE.cookie]
        self.login()
        fresh = c.cookies[SITE.cookie]
        self.assertTrue(old != fresh)
        self.assertEqual(
            c.get("/api/workspaces", headers={"Cookie": SITE.cookie + "=" + old}).status_code, 401
        )
        duplicate = (SITE.cookie + "=" + fresh + "; ") * 2
        self.assertEqual(c.get("/api/workspaces", headers={"Cookie": duplicate}).status_code, 401)
        self.assertEqual(c.post("/auth/logout", json={}).status_code, 200)
        self.assertEqual(
            c.get("/api/workspaces", headers={"Cookie": SITE.cookie + "=" + fresh}).status_code, 401
        )
        self.login()
        owner.create(self.store, EMAIL, self.secret, replace=True)
        self.assertEqual(c.get("/api/workspaces").status_code, 401)
        with patch("company_runtime.admin_auth.SESSION_SECONDS", -1):
            self.login()
        self.assertEqual(c.get("/api/workspaces").status_code, 401)

    def test_limits_and_errors_do_not_echo_passwords(self):
        self.provision()
        c = self.client
        for fields, code in [
            ({"password": self.secret}, 422),
            ({**self.credentials, "unknown": True}, 422),
            ({"password": self.secret, "email": 777}, 422),
            ({"password": self.secret, "body": "x" * 66000}, 413),
        ]:
            response = c.post("/auth/login", json=fields)
            self.assertEqual(response.status_code, code)
            self.assertNotIn(self.secret, response.text)
        with patch("company_runtime.admin_auth.PASSWORD_ATTEMPTS", 2):
            a = c.post("/auth/login", json={**self.credentials, "email": "other@company.example"})
            b = c.post("/auth/login", json={**self.credentials, "password": self.secret + "x"})
            self.assertEqual(a.status_code, 401)
            self.assertEqual(a.json(), b.json())
            self.assertEqual(c.post("/auth/login", json=self.credentials).status_code, 429)
        self.assertFalse(c.get("/auth/status").json()["signedIn"])

    def test_passkey_requests_are_single_use_and_bound_to_the_session(self):
        self.provision()
        c = self.client
        label = {"name": "Test phone", "password": self.secret}
        self.assertEqual(c.post("/auth/register", json=label).status_code, 401)
        options = c.post("/auth/authenticate", json={}).json()
        self.assertEqual(options["rpId"], SITE.hostname)
        self.assertEqual(options["userVerification"], "required")
        self.assertNotIn(EMAIL, json.dumps(options))
        challenge_cookie = SITE.cookie + "-challenge"
        invalid = {"credential": {}}
        first = c.post("/auth/authenticate-finish", json=invalid)
        self.assertEqual(first.status_code, 401)
        repeat = c.post("/auth/authenticate-finish", json=invalid)
        self.assertEqual(repeat.status_code, 401)
        self.assertIn("fresh", repeat.text)
        self.assertFalse(c.get("/auth/status").json()["signedIn"])
        self.login()
        self.assertEqual(c.post("/auth/register", json={**label, "password": "wrong"}).status_code, 401)
        options = c.post("/auth/register", json=label).json()
        self.assertEqual(options["rp"]["id"], SITE.hostname)
        self.assertEqual(options["authenticatorSelection"]["residentKey"], "required")
        self.assertEqual(options["authenticatorSelection"]["userVerification"], "required")
        another = self.make_client()
        self.login(another)
        another.cookies.set(challenge_cookie, c.cookies[challenge_cookie])
        refused = another.post("/auth/register-finish", json=invalid)
        self.assertEqual(refused.status_code, 401)
        self.assertIn("fresh", refused.text)
        self.assertEqual(c.get("/auth/status").json()["passkeys"], [])

    def test_passkey_removal_ends_sessions_on_every_device_and_scopes_sites(self):
        account = self.provision()
        record = owner.Passkey(secrets.token_hex(12), "Test key", secrets.token_bytes(32), b"fixture", 0)
        owner.register(self.store, account, SITE.hostname, record)
        self.assertEqual(owner.keys(self.store, account, "localhost"), [])
        self.login()
        device = self.make_client()
        self.login(device)
        c = self.client
        self.assertEqual(
            c.get("/auth/status").json()["passkeys"], [{"name": "Test key", "id": record.id}]
        )
        self.assertEqual(
            c.post("/auth/revoke", json={"id": record.id, "password": "wrong"}).status_code, 401
        )
        self.assertEqual(
            c.post("/auth/revoke", json={"id": record.id, "password": self.secret}).status_code, 200
        )
        self.assertEqual(device.get("/api/workspaces").status_code, 401)
        self.assertEqual(c.get("/api/workspaces").status_code, 401)
        self.assertEqual(owner.keys(self.store, owner.read(self.store), SITE.hostname), [])

    def test_addresses_and_invalid_launch_modes_fail_before_binding(self):
        with self.assertRaises(Problem):
            serve_admin(self.store, mode="preview")
        self.provision()
        for site in [
            Site("tls", "admin.other.example", 443),
            Site("preview", SITE.hostname, 1234),
            Site("proxy", SITE.hostname, 8443),
        ]:
            with self.assertRaises(Problem):
                build("", "", "sample", self.root, site=site)
        for settings in [
            {"mode": "tls"},
            {"mode": "proxy", "bind": "0.0.0.0"},
            {"mode": "preview", "bind": "0.0.0.0"},
            {"mode": "proxy", "port": 99999},
        ]:
            with self.assertRaises(Problem):
                serve_admin(self.store, **settings)
        saved = self.store.read()
        saved.config.business = Business(
            name="Other", domain="other.example", runtime_host="agent.other.example"
        )
        with self.assertRaises(Problem):
            self.store.save(saved)
        self.assertEqual(self.store.read().config.business.domain, "company.example")
