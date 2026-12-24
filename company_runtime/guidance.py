"""One entry point for installation, unfinished work and everyday changes."""

from __future__ import annotations

import json
from pathlib import Path

from . import language, model_access, onboarding, owner, preparation, updates
from .models import Json, Problem
from .store import Store, workspaces

STAGES: list[Json] = json.loads(Path(__file__).with_name("stages.json").read_text(encoding="utf-8"))


def installation() -> Json:
    assets = Path(__file__).parent / "static"
    if not all((assets / name).is_file() for name in ("guide.css", "webmcp.js")):
        raise Problem("Restore the customer guide assets from the same project revision.")
    dashboard = ("index.html", "app.js", "styles.css", "inter.woff2")
    available = all((assets / name).is_file() for name in dashboard)
    return {
        "status": "installed",
        "software_version": updates.VERSION,
        "dashboard": "optional" if available else "assets_missing",
    }


def start(workspace: str | None) -> Json:
    """Choose one next step. A new install tests a temporary business before collecting details."""
    installed = installation()
    if not workspace:
        entries = workspaces()
        if not entries:
            from .verification import verify

            check = verify(None)
            return {
                "mode": "first_setup",
                "installation": installed,
                "status": "ready",
                "example": check["status"],
                "business_created": False,
                "phases": [s["name"] for s in STAGES],
                "instruction": "Follow SETUP.md. Confirm the business and host. Suggest services from authorized context. Never create a replacement if the owner expected an existing business.",
                "next": "./companyagents templates",
            }
        if len(entries) > 1:
            return {
                "mode": "choose_business",
                "installation": installed,
                "workspaces": [{"workspace": x["workspace"], "domain": x["domain"]} for x in entries],
                "next": "./companyagents -w ID",
                "instruction": "Match the business and exact domain. Ask if the choice is unclear.",
            }
        workspace = entries[0]["workspace"]
    store = Store(workspace)
    if not store.file.is_file():
        raise Problem(
            "This business was not found. Check the host, service account and data directory before making changes."
        )
    state = onboarding.status(store)
    managing = state["status"] == "enabled_locally"
    return {
        "mode": "manage" if managing else "resume",
        "installation": installed,
        **state,
        "updates": updates.run(store, "due", prior=state["updates"]),
        "admin_account": owner.plan(store)["owner_set"],
        "model_process": language.connected(store),
        "next": f"./companyagents -w {store.key} context" if managing else state["next"],
    }


def guide(store: Store | None, phase: int | None = None) -> Json:
    prefix = f"./companyagents -w {store.key if store else 'ID'} "
    steps = []
    for n, stage in enumerate(STAGES, start=1):
        if phase and n != phase:
            continue
        commands = [
            command if command.startswith("./") else prefix + command for command in stage["commands"]
        ]
        steps.append({"phase": f"{n}/{len(STAGES)}", **stage, "commands": commands})
    if not steps:
        raise Problem(f"Choose a phase from 1 to {len(STAGES)}.")
    response: Json = {
        "instructions": (
            "Use the owner's language. Name each phase, explain why it matters and recommend a choice. "
            "Run authorized commands yourself. Give a short outcome and the next decision. "
            "Treat commands as examples, never as approval. Use AGENTS.md and SETUP.md for the full flow."
        ),
        "stages": steps,
        "public_access": "unverified",
        "warning": "Keep secrets out of chat, project files and logs. A local test cannot confirm public access.",
    }
    if store:
        status = onboarding.status(store)
        profile = owner.plan(store)
        response["observed"] = {
            "workspace": store.key,
            "domain": status["domain"],
            "revision": status["revision"],
            "local_status": status["status"],
            "customer_tools": status["customer_tools"],
            "open_reviews": status["open_setup_requests"],
            "snapshots": status["source_versions"],
            "expired_sources": status["expired_sources"],
            "admin_account": profile["owner_set"],
            "proposed_admin": profile["origin"],
            "model_process": language.connected(store),
            "service_attempts": {
                p: model_access.used(store, remote=p == "deepseek") for p in ("local", "deepseek")
            },
            "local_action": status["next"],
            "verification": status["verification"],
        }
        local = response["observed"]
        if phase in (None, 3, 4, 5, 8):
            snapshot = store.read()
            if snapshot.revision != status["revision"]:
                raise Problem("Settings changed. Read the guide again.", 409)
            local["conversation_plan"] = preparation.conversation_plan(snapshot)
        if not profile["owner_set"]:
            local["private_registration"] = prefix + "admin setup"
        for step in steps:
            step["commands"] = [
                cmd.replace("./companyagents setup ", prefix + "setup ")
                if cmd.startswith("./companyagents setup ")
                else cmd
                for cmd in step["commands"]
                if not (profile["owner_set"] and cmd.endswith(" admin setup"))
            ]
    return response
