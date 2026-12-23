"""Read back the exact HTTPS routes selected by the operator. Never follow links or sign in."""

from __future__ import annotations

import http.client
import ssl
from argparse import Namespace
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlsplit

import company_agent as planner

from . import hosting, owner
from .discovery import ARD, CARD_TYPE, CATALOG, MEDIA, Routes
from .exchange import Exposure
from .gateway import STATIC, Endpoint
from .identity import BadSession, PublicConnection
from .models import Json, Problem, parse
from .protocols import AGENT, CARD, MANIFEST
from .store import Store

LIMIT = 1_000_000
PROTECTED_RESOURCE = "/.well-known/oauth-protected-resource"


class _Page(HTMLParser):
    """Inspect markup only. Never fetch a target or execute page code."""

    _HEAD = {"html", "head", "base", "meta", "title", "link", "style", "script", "template", "noscript"}
    _VOID = frozenset("area base br col embed hr img input link meta source track wbr".split())
    _SKIP = frozenset("template noscript textarea title iframe script style svg math".split())

    def __init__(self) -> None:
        super().__init__()
        self.base: str | None = None
        self.in_head = True  # HTML permits omission of the opening head tag.
        self.skip: list[str] = []
        self.links: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(reversed(attrs))
        if self.skip:
            if tag == self.skip[-1]:
                self.skip.append(tag)
            return
        if tag not in self._HEAD:
            self.in_head = False
        if tag in self._SKIP:
            self.skip.append(tag)
            return
        style = "".join((values.get("style") or "").lower().split())
        if (
            "hidden" in values
            or "inert" in values
            or (values.get("aria-hidden") or "").lower() == "true"
            or "display:none" in style
            or "visibility:hidden" in style
        ):
            if tag not in self._VOID:
                self.skip.append(tag)
            return
        href = values.get("href")
        if not href or len(href) > 2048:
            return
        if tag == "base" and self.base is None:
            self.base = href
        if tag == "a" and "download" not in values:
            self.links.append(("guide", href))
        if tag == "link" and self.in_head:
            rel = (values.get("rel") or "").lower().split()
            mime = (values.get("type") or "").split(";")[0].strip().lower()
            if "service-desc" in rel and mime in ("", "application/json", CARD_TYPE):
                self.links.append(("card", href))
            for name in ("ard", "ai-catalog"):
                if name in rel and mime in ("", "application/json", MEDIA):
                    self.links.append((name, href))

    def handle_endtag(self, tag: str) -> None:
        if self.skip and self.skip[-1] == tag:
            self.skip.pop()
        elif tag == "head" and not self.skip:
            self.in_head = False

    def handle_data(self, data: str) -> None:
        if not self.skip and data.strip():
            self.in_head = False


def markup(domain: str, targets: dict[str, str]) -> dict[str, str]:
    try:
        page = _Page()
        page.feed(get(domain, "/", "text/html").decode("utf-8", "replace"))
        page.close()
        base = urljoin("https://" + domain + "/", page.base or "")
        found = dict.fromkeys(targets, "missing")
        for kind, href in page.links:
            if kind not in targets:
                continue
            target = targets[kind]
            url = urljoin(base, href)
            if kind == "guide":
                if urldefrag(url).url in (target, target + "/"):
                    found[kind] = "found"
            elif url != target and kind in ("ard", "ai-catalog"):
                found[kind] = "unverified"
            elif url == target and found[kind] != "unverified":
                found[kind] = "found"
    except (Problem, ValueError, UnicodeError, AssertionError):
        return dict.fromkeys(targets, "unverified")
    return found


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _strings(value: object) -> bool:
    return isinstance(value, list) and bool(value) and all(_text(item) for item in value)


def _department_card(card: Json, guide: str) -> bool:
    """Check the minimum A2A card and the endpoints this installation advertises."""
    if not all(_text(card.get(key)) for key in ("name", "description", "version")):
        return False
    for key in ("defaultInputModes", "defaultOutputModes"):
        modes = card.get(key)
        if (
            not isinstance(modes, list)
            or not modes
            or any(mode not in ("text/plain", "application/json") for mode in modes)
        ):
            return False
    capabilities = card.get("capabilities")
    if not isinstance(capabilities, dict) or any(
        not isinstance(capabilities.get(key, False), bool)
        for key in ("streaming", "pushNotifications", "extendedAgentCard")
    ):
        return False
    skills = card.get("skills")
    if not isinstance(skills, list) or not skills:
        return False
    seen: set[str] = set()
    for skill in skills:
        if (
            not isinstance(skill, dict)
            or not all(_text(skill.get(key)) for key in ("id", "name", "description"))
            or not _strings(skill.get("tags"))
            or skill["id"] in seen
        ):
            return False
        seen.add(skill["id"])
    interfaces = card.get("supportedInterfaces")
    if (
        card.get("documentationUrl") != guide
        or card.get("url", guide) != guide
        or "additionalInterfaces" in card
        or not isinstance(interfaces, list)
    ):
        return False
    endpoints = {"HTTP+JSON": guide, "JSONRPC": guide + "/rpc"}
    bindings: set[str] = set()
    for item in interfaces:
        if not isinstance(item, dict) or item.get("protocolVersion") != "1.0":
            return False
        binding = item.get("protocolBinding")
        if (
            not isinstance(binding, str)
            or binding not in endpoints
            or binding in bindings
            or item.get("url") != endpoints[binding]
        ):
            return False
        bindings.add(binding)
    return "HTTP+JSON" in bindings


def listed_cards(host: str, routes: Routes) -> None:
    # Derive all locations from private operator choices, never from a remote response.
    for role in routes.listed:
        child = Routes(role)
        expected = "https://" + host + child.guide
        card = parse(get(host, child.card, "application/json"))
        if not _department_card(card, expected):
            raise Problem("Check the listed department's Agent Card and endpoint for " + role + ".")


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
            raise Problem(
                f"Received HTTP {response.status} at {url}. Check the proxy route.",
                404 if response.status == 404 else 400,
            )
        mime = response.getheader("Content-Type", "").split(";")[0].strip().lower()
        body = response.read(LIMIT + 1)
        if mime not in content_type.split(", ") or len(body) > LIMIT:
            raise Problem(f"Unexpected response at {url}. Check the hostname and proxy route.")
        return body
    except (OSError, http.client.HTTPException, BadSession):
        raise Problem(f"Could not reach {url}. Check public IPv4 DNS, HTTPS and the service.") from None
    finally:
        connection.close()


def _poppy_audience(host: str, origin: str) -> None:
    """Poppy 1.0 §3.2 permits this gateway's origin as audience only without an issuer."""
    try:
        metadata = parse(get(host, PROTECTED_RESOURCE, "application/json"))
    except Problem as error:
        if error.status == 404:
            return
    else:
        if (
            metadata.get("resource") == origin
            and metadata.get("authorization_servers", []) == []
            and not {"issuer", "error", "error_description"}.intersection(metadata)
        ):
            return
    raise Problem(
        f"Cannot verify the Poppy audience at {origin}{PROTECTED_RESOURCE}. "
        f"Expected HTTP 404 or JSON with resource {origin} and no authorization servers. "
        "Keep existing OAuth settings. Use a separate agent host or leave Poppy off.",
        409,
    )


def compare(
    host: str,
    path: str,
    expected: Json | bytes,
    mime: str = "application/json",
    *,
    catalog_origin: str | None = None,
) -> bytes:
    raw = get(host, path, mime)
    if isinstance(expected, bytes):
        matches = raw == expected
    elif catalog_origin:
        matches = _catalog_matches(parse(raw), expected, catalog_origin)
    else:
        matches = planner.canonical(parse(raw)) == planner.canonical(expected)
    if not matches:
        if path == CATALOG:
            raise Problem("Serve identical bytes for both public catalog addresses.", 409)
        if path == ARD:
            raise Problem(
                "Check both catalogs against the hosting plan. Keep existing resources and resolve conflicting entries.",
                409,
            )
        raise Problem(
            f"The response at https://{host}{path} differs from this installation. Review the services and proxy routes.",
            409,
        )
    return raw


def _catalog_matches(document: Json, expected: Json, origin: str) -> bool:
    """Only our reviewed entries are authoritative. Never resolve other resources."""
    host = document.get("host")
    entries = document.get("entries")
    if (
        document.get("specVersion") != expected["specVersion"]
        or not isinstance(host, dict)
        or any(host.get(key) != value for key, value in expected["host"].items())
        or not isinstance(entries, list)
    ):
        return False
    managed = {item["identifier"]: item for item in expected["entries"]}
    # The same main card can also be available on a separate gateway host.
    urls = [origin + CARD, *(item["url"] for item in managed.values())]
    reserved = {(parts.hostname, parts.path) for parts in map(urlsplit, urls)}
    seen: dict[str, set[str | None]] = {}
    for entry in entries:
        if (
            not isinstance(entry, dict)
            or not _text(entry.get("identifier"))
            or not _text(entry.get("type"))
            or ("url" in entry) == ("data" in entry)
            or ("url" in entry and not _text(entry["url"]))
            or ("version" in entry and not _text(entry["version"]))
        ):
            return False
        key, version = entry["identifier"], entry.get("version")
        versions = seen.setdefault(key, set())
        if versions and (version is None or None in versions or version in versions):
            return False
        versions.add(version)
        if key in managed:
            if entry != managed[key]:
                return False
        elif "url" in entry:
            try:
                url = urlsplit(entry["url"])
                if not url.scheme or (url.hostname, url.path) in reserved:
                    return False
            except ValueError:
                return False
            # A removed department can still be advertised by an old static catalog.
            slug = url.path.removeprefix(AGENT + "/").removesuffix("/agent-card.json")
            if (
                key == f"urn:air:{host['identifier']}:{slug}:a2a"
                and url.hostname == urlsplit(origin).hostname
                and url.path == f"{AGENT}/{slug}/agent-card.json"
            ):
                return False
    return managed.keys() <= seen.keys()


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
    paths = Routes(args.agent_path, tuple(args.list_agent), tuple(args.example_query))
    origin = "https://" + host
    endpoint = Endpoint(store, scope, business, origin, True, args.poppy, routes=paths)
    tools = endpoint.catalog()
    guide = paths.guide
    targets = {"guide": origin + guide, "card": plan["addresses"]["agent_card"]}
    if paths.agent_path:
        compare(host, paths.card, endpoint.card(tools))
    else:
        for discovery in dict.fromkeys((business.domain, host)):
            compare(discovery, CARD, endpoint.card(tools))
            compare(discovery, MANIFEST, endpoint.manifest(discovery))
        mime = MEDIA + ", application/json"
        first = compare(business.domain, ARD, plan["discovery"]["catalog"], mime, catalog_origin=origin)
        compare(business.domain, CATALOG, first, mime)
        targets.update({"ard": endpoint.publisher + ARD, "ai-catalog": endpoint.publisher + CATALOG})
    if paths.listed:
        listed_cards(host, paths)
    if args.poppy:
        _poppy_audience(host, endpoint.origin)
    compare(host, guide, endpoint.guide(tools).encode(), "text/html")
    compare(host, guide + "/tools", {"tools": tools})
    compare(
        host,
        guide + "/webmcp.js",
        (STATIC / "webmcp.js").read_bytes(),
        "application/javascript, text/javascript",
    )
    compare(host, guide + "/guide.css", (STATIC / "guide.css").read_bytes(), "text/css")
    homepage = markup(business.domain, targets) if not paths.agent_path else {}
    if plan["revision"] != snapshot.revision or store.read().revision != snapshot.revision:
        raise Problem("Settings changed. Review the current hosting plan and check again.")
    return {
        "workspace": store.key,
        "revision": snapshot.revision,
        "status": "discovery_matches",
        "guide": plan["addresses"]["guide"],
        "homepage_markup": homepage,
        "listed_agent_cards": list(paths.listed),
        "customer_tools": [tool["name"] for tool in tools],
        "note": "The reviewed discovery entries, guide, browser assets and tools match. "
        "Other catalog resources are unverified. No message, model call or booking was attempted.",
    }
