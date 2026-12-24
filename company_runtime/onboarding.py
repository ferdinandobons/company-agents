"""Local setup from one coding session. The console is an optional view of the same workspace."""

from __future__ import annotations

import re
from typing import Annotated, Self

from pydantic import AfterValidator, Field, model_validator

import company_agent as planner

from . import preparation, runtime
from .catalog import CATALOG, GUIDANCE, TEMPLATES
from .models import (
    Answer,
    Business,
    BusinessName,
    Capability,
    Config,
    Content,
    Feed,
    Handle,
    Intake,
    Json,
    Lookup,
    Model,
    Problem,
    Question,
    Record,
    Short,
)
from .store import Store

Host = Annotated[str, AfterValidator(planner.hostname)]


class Task(Model):
    template: Handle
    answer: Content | None = None
    fields: list[Handle] | None = Field(default=None, min_length=1, max_length=8)
    records: list[Record] | None = Field(default=None, min_length=1, max_length=150)
    feed: Handle | None = None
    example_key: Short | None = None

    @model_validator(mode="after")
    def options(self) -> Self:
        item = TEMPLATES.get(self.template)
        if item is None:
            raise ValueError("Choose a template from the templates command or the list_templates tool.")
        allowed = {
            "answer": {"answer"},
            "intake": {"fields"},
            "lookup": {"records", "feed", "example_key"},
        }
        if set(self.model_dump(exclude_none=True)) - {"template"} - allowed[item["kind"]]:
            raise ValueError("These options do not belong to this template.")
        if self.fields:
            options = {f["key"] for f in item["fields"]}
            if len(set(self.fields)) != len(self.fields) or not set(self.fields) <= options:
                raise ValueError("Choose distinct fields from this template.")
        if (self.feed is None) != (self.example_key is None) or (self.records and self.feed):
            raise ValueError("Use records or a feed with an example key.")
        return self

    def capability(self) -> Capability | None:
        item = TEMPLATES[self.template]
        base = {key: item[key] for key in ("id", "name", "description")}
        if item["kind"] == "answer":
            return Answer(**base, kind="answer", answer=self.answer) if self.answer else None
        if item["kind"] == "intake":
            fields = [
                Question(key=field["key"], label=field["label"], example=field["example"])
                for field in item["fields"]
                if (field["key"] in self.fields if self.fields else not field.get("optional"))
            ]
            return Intake(**base, kind="intake", fields=fields)
        if self.feed and self.example_key:
            return Feed(
                **base, kind="feed", label="Product code", feed=self.feed, example_key=self.example_key
            )
        if self.records:
            return Lookup(**base, kind="lookup", label="Product code", records=self.records)
        return None


class Setup(Model):
    domain: Host
    name: BusinessName | None = None
    runtime_host: Host | None = None
    revision: int | None = Field(default=None, ge=1)
    request: preparation.BriefId | None = None
    request_version: int | None = Field(default=None, ge=1)
    tasks: list[Task | preparation.Change] = Field(default_factory=list, max_length=8)
    preview: bool = False

    @model_validator(mode="after")
    def unique(self) -> Self:
        if (self.request is None) != (self.request_version is None) or (
            self.request is not None and (self.revision is None or not self.tasks)
        ):
            raise ValueError(
                "For an existing request include its ID, request_version, current revision and tasks."
            )
        names = {task.template if isinstance(task, Task) else task.capability.id for task in self.tasks}
        if len(names) != len(self.tasks):
            raise ValueError("Use a template or custom capability once per proposal.")
        for task in self.tasks:
            if isinstance(task, preparation.Change) and (task.capability.enabled):
                raise ValueError("Use disabled capabilities only.")
        return self


def catalog() -> Json:
    def option(item: Json) -> Json:
        result = {
            key: item[key] for key in ("id", "name", "kind", "description", "customer_question", "needs")
        }
        if item["kind"] == "answer":
            result["question"] = item["question"]
        elif item["kind"] == "intake":
            result["fields"] = [
                {
                    "key": f["key"],
                    "format": f.get("format", "text"),
                    "selected": not f.get("optional", False),
                }
                for f in item["fields"]
            ]
        else:
            result["question"] = "Which approved list or product records may your company agent use?"
        return result

    return {group: [option(t) for t in templates] for group, templates in CATALOG.items()}


def workspace(store: Store) -> Json:
    if not store.folder.exists() and not store.folder.is_symlink():
        return {
            "workspace": store.key,
            "status": "new",
            "guidance": GUIDANCE["understand"],
            "next": f"Use ./companyagents -w {store.key} setup - or prepare_workspace with the exact domain.",
        }
    return {**preparation.context(store), "progress": status(store)}


def status(store: Store) -> Json:
    """Report observable progress without inferring DNS or remote availability."""
    data = store.details()
    prefix = f"./companyagents -w {store.key} "
    tools = [t["name"] for t in data["tools"]]
    enabled = [t["id"] for t in data["config"]["capabilities"] if t["enabled"]]
    missing = [name for name in enabled if name not in data["tested"]]
    requests = [
        r for r in preparation.listing(store) if r["status"] in ("review", "question", "waiting")
    ]
    pending = next((r for r in requests if r["status"] == "review"), None)
    expired = [
        f["id"]
        for f in data["feeds"]
        if f["expired"]
        and any(c["enabled"] and c.get("feed") == f["id"] for c in data["config"]["capabilities"])
    ]
    if expired:
        stage, step = "needs_refresh", "refresh " + expired[0] + " APPROVED_FILE"
    elif missing:
        stage, step = "needs_test", "test " + missing[0]
    elif pending:
        stage, step = "awaiting_review", "review " + pending["id"]
    elif requests:
        stage, step = "waiting_for_input", "brief " + requests[0]["id"]
    elif tools:
        stage, step = "enabled_locally", "readiness"
    elif data["config"]["capabilities"]:
        stage, step = "draft", "context"
    else:
        stage, step = "empty", "templates"
    return {
        "workspace": store.key,
        "domain": data["config"]["business"]["domain"],
        "revision": data["revision"],
        "status": stage,
        "enabled": enabled,
        "needs_test": missing,
        "customer_tools": tools,
        "open_setup_requests": len(requests),
        "staff_requests": data["pending"],
        "service_revision": data["service_revision"],
        "updates": data["updates"],
        "unresolved_actions": data["unresolved_actions"],
        **({"review_actions": prefix + "operations"} if data["unresolved_actions"] else {}),
        "source_version": data["source_version"],
        "source_versions": {feed["id"]: feed["version"] for feed in data["feeds"]},
        "expired_sources": expired,
        "external_access": "unverified",
        "verification": {
            "command": prefix + "readiness",
            "connected_tools": [
                c["id"]
                for c in data["config"]["capabilities"]
                if c["enabled"] and c["kind"] == "connected"
            ],
            "scope": "Local tests only. Ask before checking a model, business system or public site.",
        },
        "admin": prefix + "admin plan",
        "next": prefix + step,
    }


def review(store: Store, request: str) -> Json:
    job = preparation.details(store, request)
    current = store.read()
    prefix = f"./companyagents -w {store.key} "
    steps: Json = {}
    if job["status"] == "review":
        version = job["version"]
        if job["outdated"]:
            steps["next"] = f"{prefix}retest {request} --version {version}"
        else:
            effect = job["service_effect"]
            steps["service_effect"] = effect
            steps["unresolved_actions"] = job["unresolved_actions"]
            impact = {
                "restart": "If online, agree on a restart and check unresolved actions first.",
                "live": "Published answers change immediately. Active conversations continue.",
                "private": "Live services stay unchanged.",
            }[effect]
            steps["next"] = (
                f"Show this version, proposed tools and test results. {impact} Wait for the owner's approval."
            )
            steps["after_approval"] = f"{prefix}decide {request} approve --version {version}"
    return {
        "workspace": store.key,
        "business": current.config.business.model_dump(),
        "revision": current.revision,
        "request": request,
        "version": job["version"],
        "status": job["status"],
        "outdated": job["outdated"],
        "proposal": job["proposal"],
        "dialogue": job["dialogue"],
        "feedback": job["feedback"],
        "published": False,
        **steps,
    }


def setup(store: Store, form: Setup) -> Json:
    """Never infer answers, replace a workspace, connect a service or enable a proposal."""
    exists = store.folder.exists() or store.folder.is_symlink()
    current = store.read() if exists else None
    business = current.config.business if current else None
    if business and business.domain != form.domain:
        raise Problem("The exact business domain does not match this workspace.", 409)
    suggested = re.sub(r"^www\.", "", form.domain).split(".")[0].replace("-", " ").title()
    proposed = Business(
        domain=form.domain,
        name=form.name or (business.name if business else suggested),
        runtime_host=form.runtime_host or (business.runtime_host if business else form.domain),
    )
    if business and proposed != business:
        raise Problem(
            "The workspace has different business details. Check the exact domain and workspace ID.", 409
        )
    if form.revision is not None and (not current or current.revision != form.revision):
        raise Problem("Read the current workspace revision before preparing changes.", 409)
    if form.request is not None:
        job = preparation.details(store, form.request)
        if job["status"] != "waiting" or job["version"] != form.request_version:
            raise Problem("This request changed. Read the current request before continuing.", 409)
    changes = []
    questions = []
    skipped = []
    existing = current.config.capabilities if current else []
    for task in form.tasks:
        if isinstance(task, Task):
            item = TEMPLATES[task.template]
            aliases = {task.template, *item.get("aliases", [])}
            match = next(
                (c for c in existing if c.id in aliases or c.name.casefold() == item["name"].casefold()),
                None,
            )
            if match and match.id != task.template:
                raise Problem(f"Inspect existing tool {match.id} before making a custom proposal.", 409)
            cap = task.capability()
            if cap is None:
                questions.append(
                    {
                        "template": task.template,
                        "question": item.get(
                            "question",
                            "Which approved list or product records may your company agent use?",
                        ),
                    }
                )
                continue
            trial = preparation.Trial(
                inputs=runtime.example(cap), contains=cap.answer if isinstance(cap, Answer) else None
            )
            change = preparation.Change(capability=cap, tests=[trial])
        else:
            change = task
        if change.capability.model_copy(update={"enabled": True}) in existing:
            skipped.append(change.capability.id)
        else:
            changes.append(change)
    response: Json = {
        "workspace": store.key,
        "business": proposed.model_dump(),
        "revision": current.revision if current else None,
        **planner.address_preview(proposed.domain, proposed.runtime_host),
        "published": False,
        "active_changes": 0,
        "already_enabled": skipped,
        "planned": [c.capability.id for c in changes],
        "created": False,
    }
    if questions:
        return {**response, "status": "needs_input", "questions": questions}
    if not current and any(isinstance(c.capability, Feed) for c in changes):
        raise Problem("Create the workspace first, then sync an approved list before adding a lookup.")
    initial = Config(business=proposed)
    if (
        current
        and form.revision is None
        and any(change.capability.id == cap.id for change in changes for cap in existing)
    ):
        raise Problem(
            "Read context and include its revision before replacing an existing capability.", 409
        )
    if changes and (form.preview or not current):
        package = preparation.preview_changes(
            store, initial, current.revision if current else None, changes
        )
        response["reports"] = package["reports"]
    if form.preview:
        return {
            **response,
            "status": "preview",
            "next": "Review the local examples. Submit again with preview false to save.",
        }
    if not current:
        current = store.create(initial)
        response.update(created=True, revision=current.revision)
    if not changes:
        active = any(c.enabled for c in existing)
        return {
            **response,
            "status": "unchanged" if active or existing else "empty",
            "next": (
                f"The tools already match. Show the current result and ask whether to dismiss request {form.request}."
                if form.request
                else f"./companyagents -w {store.key} " + ("tools" if active else "templates")
            ),
        }
    if form.request is not None and form.request_version is not None:
        key = form.request
        preparation.propose(
            store,
            preparation.Proposal(
                request=key,
                request_version=form.request_version,
                revision=current.revision,
                summary=preparation.change_summary(changes),
                changes=changes,
            ),
        )
    else:
        key = preparation.prepare_changes(store, current.revision, changes)
    evidence = review(store, key)
    package = evidence["proposal"]
    return {
        **response,
        "status": evidence["status"],
        "request": key,
        "version": evidence["version"],
        "outdated": evidence["outdated"],
        "reports": package["reports"] if package else [],
        **{k: evidence[k] for k in ("service_effect", "unresolved_actions") if k in evidence},
        "proposed": [change["capability"] for change in package["plan"]["changes"]] if package else [],
        "next": evidence.get("next", f"./companyagents -w {store.key} review {key}"),
        **({"after_approval": evidence["after_approval"]} if "after_approval" in evidence else {}),
    }
