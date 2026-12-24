"""Verify the customer interfaces on a disposable copy with no customer or admin data."""

from __future__ import annotations

import asyncio
import os
import tempfile
import uuid
from itertools import batched
from pathlib import Path

from mcp import Client, StdioServerParameters
from starlette.testclient import TestClient

from . import onboarding, preparation, runtime
from .exchange import Exposure
from .gateway import Endpoint, build
from .models import Capability, Connected, Decision, Feed, Intake, Json, Problem, Snapshot
from .protocols import AGENT, CARD, MANIFEST, SEND, a2a
from .storage import HOME, STATE, private_dir
from .store import Store, latest, source_version


def expect(condition: object, step: str) -> None:
    if not condition:
        raise Problem(f"Check failed for {step}. Check status and the configured examples.")


def copy_settings(source: Store, root: Path) -> tuple[Store, int]:
    """Only copy settings and lists that are used by enabled capabilities."""
    clone = Store(source.key, root / "workspaces")
    with source.connect() as db:
        snapshot = latest(db, source.key)
        feeds = {c.feed for c in snapshot.config.capabilities if c.enabled and isinstance(c, Feed)}
        clone._initialize(snapshot.config)
        with clone.connect(write=True) as out:
            out.execute(
                "UPDATE versions SET id=?, service_revision=? WHERE id=1",
                (snapshot.revision, snapshot.service_revision),
            )
            for feed in feeds:
                for table, column in (("feeds", "id"), ("record", "feed"), ("refresh_rules", "feed")):
                    for row in db.execute(f"SELECT * FROM {table} WHERE {column}=?", (feed,)):
                        out.execute(
                            f"INSERT INTO {table} VALUES (" + ",".join("?" for _ in row) + ")",
                            tuple(row),
                        )
        return clone, source_version(db)


async def check_stdio(store: Store, current: Snapshot) -> list[str]:
    params = StdioServerParameters(
        command=str(HOME / "companyagents"),
        args=["-w", store.key, "mcp"],
        env={
            "COMPANY_AGENT_HOME": str(store.folder.parent.parent),
            "PATH": os.environ.get("PATH", os.defpath),
        },
    )
    # Customer identity is carried by the authenticated HTTP channel only.
    guest_tools = [
        cap
        for cap in current.config.capabilities
        if not isinstance(cap, Connected) or cap.access == "guest"
    ]
    expected = sorted(
        row["name"] for row in runtime.tools(guest_tools) if row.get("connected") != "action"
    )
    async with asyncio.timeout(45), Client(params, read_timeout_seconds=15) as client:
        listing = await client.list_tools()
        expect(sorted(t.name for t in listing.tools) == expected, "MCP discovery")
        for cap in current.config.capabilities:
            if cap.id not in expected or isinstance(cap, Connected):
                continue
            fields = runtime.example(cap)
            if isinstance(cap, Intake):
                fields["request_id"] = uuid.uuid4().hex
            result = await client.call_tool(cap.id, fields)
            reply = result.structured_content or {}
            expect(
                not result.is_error
                and reply.get("status") == ("pending" if isinstance(cap, Intake) else "answered"),
                cap.id,
            )
            if isinstance(cap, Intake):
                retry = await client.call_tool(cap.id, fields)
                expect(retry.structured_content == reply, cap.id + " retry")
                store.decide(
                    reply["reference"], Decision(outcome="answered", reply="Local verification.")
                )
                status = await client.call_tool("request_status", {"reference": reply["reference"]})
                expect(
                    (status.structured_content or {}).get("text") == "Local verification.",
                    cap.id + " receipt",
                )
    return expected


def check_http(store: Store, current: Snapshot) -> tuple[list[str], list[str]]:
    scope = Exposure.select(
        current, [c.id for c in current.config.capabilities if c.enabled], True, actions=True
    )
    base = "http://127.0.0.1:8124"
    api = Endpoint(store, scope, current.config.business, base)
    checked: list[str] = []
    confirmed: list[str] = []
    # Each intake needs four POSTs. Give each batch a fresh in-process gateway
    # and keep the full discovery catalog and receipt ledger across batches.
    for batch in batched(scope.tools(current.config), 24, strict=False):
        _check_batch(api, batch, checked, confirmed)
    expect(sum(r["channel"] == "A2A" for r in store.inbox()) == len(confirmed), "A2A receipt count")
    return checked, confirmed


def _check_batch(
    api: Endpoint, batch: tuple[Capability, ...], checked: list[str], confirmed: list[str]
) -> None:
    store = api.store
    with TestClient(build(api), base_url=api.origin, client=("127.0.0.1", 11234)) as session:

        def send(part: Json, context: str | None = None, *, retry: bool = False) -> Json:
            message: Json = {
                "messageId": str(uuid.uuid4()),
                "role": "ROLE_USER",
                "parts": [part],
            }
            if context:
                message["contextId"] = context

            def post() -> Json:
                reply = session.post(SEND, headers={"A2A-Version": "1.0"}, json={"message": message})
                expect(reply.status_code == 200, "A2A message")
                return reply.json()["message"]

            response = post()
            if retry:
                expect(post() == response, "A2A confirmation retry")
            return response

        for path in (AGENT, CARD, MANIFEST, "/agent/tools", "/agent/webmcp.js", "/agent/guide.css"):
            expect(session.get(path).status_code == 200, path)
        listed = {row["id"] for row in session.get(CARD).json()["skills"]}
        expect(listed == {item["name"] for item in api.catalog()}, "Agent Card")
        for cap in batch:
            if cap.id not in listed:
                continue
            example = runtime.example(cap)
            if isinstance(cap, Connected):
                runtime.normalized(cap, example)
                continue
            reply = send({"data": {"tool": cap.id, "inputs": example}})
            result = reply["metadata"]
            if isinstance(cap, Intake):
                expect(
                    result["status"] == "awaiting_confirmation" and result["inputs"] == example,
                    "A2A preview " + cap.id,
                )
                expect(
                    sum(r["channel"] == "A2A" for r in store.inbox()) == len(confirmed),
                    "A2A preview isolation",
                )
                receipt = send(
                    {"text": "Confirm " + result["confirmation"]}, reply["contextId"], retry=True
                )["metadata"]
                expect(receipt["status"] == "pending", "A2A confirmation " + cap.id)
                ref = receipt["reference"]
                store.decide(ref, Decision(outcome="answered", reply="Local verification."))
                answer = send({"data": {"tool": "request_status", "inputs": {"reference": ref}}})
                expect(answer["parts"][0]["text"] == "Local verification.", "A2A receipt " + cap.id)
                confirmed.append(cap.id)
            else:
                expect(result["status"] == "answered", "A2A " + cap.id)
            checked.append(cap.id)


def check_drafts(store: Store, current: Snapshot) -> list[str]:
    """Interleave two anonymous customer drafts. No complete inputs reach a live adapter."""
    checked: list[str] = []
    for cap in current.config.capabilities:
        if not cap.enabled or not isinstance(cap, (Intake, Connected)) or len(cap.fields) < 2:
            continue
        if isinstance(cap, Intake) and cap.paused:
            continue
        if isinstance(cap, Connected) and cap.access != "guest":
            continue
        scope = Exposure.select(current, [cap.id], True, actions=True)

        def part(
            values: Json, context: str | None = None, *, tool: str = cap.id, selection: Exposure = scope
        ) -> Json:
            message: Json = {
                "role": "ROLE_USER",
                "messageId": uuid.uuid4().hex,
                "parts": [{"data": {"tool": tool, "inputs": values}}],
            }
            if context:
                message["contextId"] = context
            return dict(a2a(store, selection, {"message": message}, "A2A")["message"])

        fields = runtime.example(cap)
        first, last = cap.fields[0].key, cap.fields[-1].key
        left = part({first: fields[first]})
        right = part({last: fields[last]})
        expect(left["contextId"] != right["contextId"], "separate conversations")
        for draft, key in ((left, first), (right, last)):
            meta = draft["metadata"]
            expect(
                meta["status"] == "needs_details" and meta["inputs"] == {key: fields[key]},
                "partial request " + cap.id,
            )
        if isinstance(cap, Intake):
            ready = part({k: v for k, v in fields.items() if k != first}, left["contextId"])
            expect(
                ready["metadata"]["status"] == "awaiting_confirmation"
                and ready["metadata"]["inputs"] == fields,
                "continued request " + cap.id,
            )
        elif len(fields) > 2:
            # Keep at least one field missing. Connected reads and quotes are external calls.
            updated = part({last: fields[last]}, left["contextId"])
            expect(
                updated["metadata"]["status"] == "needs_details"
                and updated["metadata"]["inputs"] == {k: fields[k] for k in (first, last)},
                "isolated edit " + cap.id,
            )
        checked.append(cap.id)
    return checked


def verify(source: Store | None) -> Json:
    private_dir(STATE)
    with tempfile.TemporaryDirectory(dir=STATE, prefix=".verification-") as directory:
        root = Path(directory)
        if source:
            store, version = copy_settings(source, root)
        else:
            store = Store("example", root / "workspaces")
            proposal = onboarding.setup(
                store,
                onboarding.Setup.model_validate(
                    {
                        "name": "Example Studio",
                        "domain": "studio.example",
                        "tasks": [
                            {
                                "template": "opening_hours",
                                "answer": "Monday to Friday, 9 am to 5 pm London time.",
                            },
                            {"template": "leave_message"},
                        ],
                    }
                ),
            )
            preparation.review(
                store,
                proposal["request"],
                preparation.Review(action="approve", version=proposal["version"]),
            )
        current = store.read()
        if not runtime.tools(current.config.capabilities):
            raise Problem(
                "Enable at least one capability before verification. Review ./companyagents -w "
                + store.key
                + " status."
            )
        try:
            available = asyncio.run(check_stdio(store, current))
        except Problem:
            raise
        except Exception as exc:
            raise Problem(
                "Could not verify the local MCP client. Review the installed dependencies and enabled tools in docs/development.md."
            ) from exc
        tested, confirmed = check_http(store, current)
        drafts = check_drafts(store, current)
        if source:
            with source.connect() as db:
                latest(db, source.key, current.revision)
                expect(source_version(db) == version, "unchanged data sources")
        return {
            "workspace": store.key,
            "revision": current.revision,
            "status": "passed",
            "example": source is None,
            "mcp_stdio": available,
            "connected_schema_only": [
                c.id for c in current.config.capabilities if c.enabled and isinstance(c, Connected)
            ],
            "requires_customer_access": [
                c.id
                for c in current.config.capabilities
                if c.enabled and isinstance(c, Connected) and c.access != "guest"
            ],
            "a2a_examples": tested,
            "isolated_drafts": drafts,
            "a2a_confirmations_and_replies": confirmed,
            "http": "in_process",
            "inbox_tests": len(confirmed),
            "temporary_receipts": len(store.inbox()),
            "business_inbox_changed": False,
            "model_calls": 0,
            "external_access": "unverified",
            "next": "./companyagents templates" if not source else None,
        }
