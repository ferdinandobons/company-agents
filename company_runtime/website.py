"""Read back the exact HTTPS routes selected by the operator. Never follow links or sign in."""

from __future__ import annotations

import http.client
import ssl
from argparse import Namespace

import company_agent as planner

from . import hosting, owner
from .exchange import Exposure
from .gateway import STATIC, Endpoint
from .identity import BadSession, PublicConnection
from .models import Json, Problem, parse
from .protocols import AGENT, CARD, MANIFEST
from .store import Store

LIMIT = 1_000_000


def get(host: str, path: str, content_type: str) -> bytes:
    # Callers supply only validated workspace hosts and literal, fixed paths.
    url = "https://" + host + path
    if host.split(".")[-1] in {"example", "invalid", "test", "lan", "home", "arpa"}:
        raise Problem("Use a deployed business domain for this check. Use verify for local examples.")
    connection = PublicConnection(host, timeout=4, context=ssl.create_default_context())
    try:
        connection.request("GET", path, headers={"Accept": content_type, "Cache-Control": "no-cache"})
        response = connection.getresponse()
        if response.status != 200:
            raise Problem(f"Received HTTP {response.status} at {url}. Check the proxy route.")
        mime = response.getheader("Content-Type", "").split(";")[0].strip().lower()
        body = response.read(LIMIT + 1)
        if mime not in content_type.split(", ") or len(body) > LIMIT:
            raise Problem(f"Unexpected response at {url}. Check the hostname and proxy route.")
        return body
    except (OSError, http.client.HTTPException, BadSession):
        raise Problem(f"Could not reach {url}. Check public IPv4 DNS, HTTPS and the service.") from None
    finally:
        connection.close()


def compare(host: str, path: str, expected: Json | bytes, mime: str = "application/json") -> None:
    raw = get(host, path, mime)
    if isinstance(expected, bytes):
        matches = raw == expected
    else:
        matches = planner.canonical(parse(raw)) == planner.canonical(expected)
    if not matches:
        raise Problem(
            f"The response at https://{host}{path} differs from this installation. Review the services and proxy routes.",
            409,
        )


def admin(store: Store) -> Json:
    host = owner.hostname(store.read().config.business)
    compare(host, "/", (STATIC / "index.html").read_bytes(), "text/html")
    compare(host, "/auth/status", {"signedIn": False})
    return {
        "workspace": store.key,
        "sign_in_url": "https://" + host + "/",
        "address_status": "sign_in_page_responding",
        "signed_in": False,
        "note": "The login page responded. No account or password was tested.",
    }


def customer(store: Store, flags: Namespace) -> Json:
    plan = hosting.plan(store, flags)
    args = hosting.SavedSelection.model_validate(plan["selection_record"]).selection
    snapshot = store.read()
    scope = Exposure.select(
        snapshot, args.expose, args.accept_requests, args.questions, args.allow_actions
    )
    business = snapshot.config.business
    host = business.runtime_host
    endpoint = Endpoint(store, scope, business, "https://" + host, True, args.poppy)
    tools = endpoint.catalog()
    for discovery in dict.fromkeys((business.domain, host)):
        compare(discovery, CARD, endpoint.card(tools))
        compare(discovery, MANIFEST, endpoint.manifest())
    compare(host, AGENT, endpoint.guide(tools).encode(), "text/html")
    compare(host, AGENT + "/tools", {"tools": tools})
    compare(
        host,
        AGENT + "/webmcp.js",
        (STATIC / "webmcp.js").read_bytes(),
        "application/javascript, text/javascript",
    )
    compare(host, AGENT + "/guide.css", (STATIC / "guide.css").read_bytes(), "text/css")
    if plan["revision"] != snapshot.revision or store.read().revision != snapshot.revision:
        raise Problem("Settings changed. Review the current hosting plan and check again.")
    return {
        "workspace": store.key,
        "revision": snapshot.revision,
        "status": "discovery_matches",
        "guide": plan["addresses"]["guide"],
        "customer_tools": [tool["name"] for tool in tools],
        "note": "The discovery files, guide, browser assets and tools match. No message, model call or booking was attempted.",
    }
