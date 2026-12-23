"""Public routes are an explicit hosting choice. Never enumerate local workspaces."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .catalog import TEMPLATES
from .identity import BadSession, https_url
from .models import FieldValue, Json, Problem
from .protocols import AGENT, CARD, MANIFEST

ARD = "/.well-known/ard.json"
CATALOG = "/.well-known/ai-catalog.json"
INDEX = (ARD, CATALOG)
MEDIA = "application/ai-catalog+json"
CARD_TYPE = "application/a2a-agent-card+json"
_PRIVATE_EXAMPLE = re.compile(
    r"@|://|\bwww\.|\d{6}|\d(?:[ ().-]*\d){8}|(?:req|op|cnv|draft)_[a-f0-9]{12}|OK-[A-F0-9]{10}", re.I
)


def _public_question(value: str) -> bool:
    if len(value.strip()) < 3 or len(value) > 160 or not value.isprintable():
        return False
    if "=" in value or _PRIVATE_EXAMPLE.search(value):
        return False
    try:
        FieldValue.validate_python(value)
    except ValueError:
        return False
    return True


def _examples(candidates: list[str], alternative: str) -> list[str]:
    """Apply the same checks to examples derived from public titles and business names."""
    examples: list[str] = []
    for question in candidates:
        if _public_question(question) and question not in examples:
            examples.append(question)
        if len(examples) == 5:
            break
    for question in (alternative, "What can I ask you about?", "How can I get started?"):
        if len(examples) >= 2:
            break
        if _public_question(question) and question not in examples:
            examples.append(question)
    return examples


@dataclass(frozen=True)
class Routes:
    """One gateway per workspace. Only the main gateway owns the well-known files."""

    agent_path: str | None = None
    listed: tuple[str, ...] = ()
    queries: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.agent_path is not None and self.listed:
            raise Problem("Use --list-agent only on the main agent.")
        if len(set(self.listed)) != len(self.listed) or len(self.listed) > 16:
            raise Problem("List each agent once. Choose up to 16 public agents.")
        names = self.listed if self.agent_path is None else (self.agent_path,)
        for name in names:
            if (
                len(name) > 40
                or not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", name)
                or name in {"tools", "admin", "agent", "rpc", "tasks", "catalog"}
            ):
                raise Problem("Choose a short public agent path like sales or tech-support.")

        for entry in self.queries:
            role, _, query = entry.rpartition("=")
            if (
                self.agent_path
                or ("=" in entry and role not in self.listed)
                or not _public_question(query)
            ):
                raise Problem(
                    "Use public example questions without personal details, links or private codes."
                )
        for key in ("", *self.listed):
            items = self.examples(key)
            if items and not 2 <= len(items) == len(set(items)) <= 5:
                raise Problem("Provide two to five distinct public example questions per agent.")

    def examples(self, key: str) -> list[str]:
        return [
            query.strip()
            for role, _, query in (item.rpartition("=") for item in self.queries)
            if role == key
        ]

    @property
    def guide(self) -> str:
        return AGENT + "/" + self.agent_path if self.agent_path else AGENT

    @property
    def card(self) -> str:
        return self.guide + "/agent-card.json" if self.agent_path else CARD

    @property
    def send(self) -> str:
        return self.guide + "/message:send"

    @property
    def rpc(self) -> str:
        return self.guide + "/rpc"

    def addresses(self, domain: str, agent: str) -> dict[str, str]:
        """Public contact points for a proposed route, independent of the selected tools."""
        origin = "https://" + agent
        publisher = "https://" + domain
        result = {
            "agent_card": (origin if self.agent_path else publisher) + self.card,
            "guide": origin + self.guide,
            "customer_messages": origin + self.send,
            "json_rpc": origin + self.rpc,
        }
        if not self.agent_path:
            result.update(
                manifest=publisher + MANIFEST, ard=publisher + ARD, ai_catalog=publisher + CATALOG
            )
        return result

    def footer(self, agent: str) -> str:
        return f'<a href="https://{agent}{self.guide}">For AI assistants</a>'

    def public(self) -> list[str]:
        base = self.guide
        files = [self.card] if self.agent_path else [CARD, MANIFEST]
        return [
            *files,
            base,
            base + "/",
            self.send,
            self.rpc,
            base + "/message:stream",
            base + "/extendedAgentCard",
            base + "/tasks",
            base + "/tasks/*",
            base + "/tools",
            base + "/webmcp.js",
            base + "/guide.css",
        ]

    def hints(self, publisher: str, card: str) -> list[tuple[str, str, str]]:
        hints = [("service-desc", "application/json", card)]
        if not self.agent_path:
            hints = [("ard", MEDIA, publisher + ARD), ("ai-catalog", MEDIA, publisher + CATALOG), *hints]
        return hints

    def head(self, publisher: str, card: str) -> str:
        return "\n".join(
            f'<link rel="{rel}" type="{kind}" href="{url}">'
            for rel, kind, url in self.hints(publisher, card)
        )

    def link_header(self, publisher: str, card: str) -> str:
        return ", ".join(
            f'<{url}>; rel="{rel}"; type="{kind}"' for rel, kind, url in self.hints(publisher, card)
        )

    def catalog(self, domain: str, origin: str, card: str, business: str, tools: list[Json]) -> Json:
        """One reviewed inventory, advertised under both ARD and AI Catalog names."""
        public = [t for t in tools if t["name"] not in ("operation_status", "request_status")] or tools
        questions = self.examples("")
        if not questions:
            candidates = []
            for tool in public:
                template = TEMPLATES.get(tool["name"], {})
                question = (
                    template["customer_question"]
                    if tool["title"] == template.get("name")
                    else f"Can you help me with {tool['title']}?"
                )
                candidates.append(question)
            questions = _examples(
                candidates, f"Ask {business} about {public[0]['title']}." if public else ""
            )
        entries = [
            {
                "identifier": f"urn:air:{domain}:agent:a2a",
                "displayName": business,
                "type": CARD_TYPE,
                "url": card,
                "capabilities": [t["name"] for t in tools],
                "representativeQueries": questions,
            }
        ]
        for slug, item in zip(self.listed, self.links(origin), strict=True):
            role = item["name"]
            entries.append(
                {
                    "identifier": f"urn:air:{domain}:{slug}:a2a",
                    "displayName": business + " · " + role,
                    "type": CARD_TYPE,
                    "url": item["agent_card"],
                    "representativeQueries": self.examples(slug)
                    or _examples(
                        [
                            f"How can I contact {role} at {business}?",
                            f"Ask the {role} team at {business} for help.",
                        ],
                        f"How can I contact {role}?",
                    ),
                }
            )
        return {
            "specVersion": "0.9",
            "host": {"displayName": business, "identifier": domain},
            "entries": entries,
        }

    def links(self, origin: str) -> list[Json]:
        return [
            {
                "name": name.replace("-", " ").title(),
                "guide": origin + Routes(name).guide,
                "agent_card": origin + Routes(name).card,
            }
            for name in self.listed
        ]

    def check_options(self, *, signed: bool, admin: bool = False) -> None:
        if self.agent_path and (signed or admin):
            raise Problem(
                "Keep the signed Poppy endpoint and public admin host on the main agent. "
                "Manage each additional agent from its own workspace."
            )


def validate_clients(signed: bool, clients: list[str]) -> None:
    if clients and not signed:
        raise Problem("Use --poppy to enable signed clients.")
    for issuer in clients:
        try:
            https_url(issuer)
        except (BadSession, ValueError):
            raise Problem("Choose an HTTPS client identity document.") from None
