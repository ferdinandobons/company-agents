"""A read-only checklist shared by first setup and an operator resuming a session."""

from __future__ import annotations

import json
from pathlib import Path

from . import language, model_access, onboarding, owner
from .models import Json, Problem
from .store import Store

STAGES: list[Json] = json.loads(Path(__file__).with_name("stages.json").read_text(encoding="utf-8"))


def guide(store: Store | None, phase: int | None = None) -> Json:
    prefix = f"./company -w {store.key if store else 'ID'} "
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
        }
        local = response["observed"]
        if not profile["owner_set"]:
            local["private_registration"] = prefix + "admin setup"
        for step in steps:
            step["commands"] = [
                cmd.replace("./company setup ", prefix + "setup ")
                if cmd.startswith("./company setup ")
                else cmd
                for cmd in step["commands"]
                if not (profile["owner_set"] and cmd.endswith(" admin setup"))
            ]
    return response
