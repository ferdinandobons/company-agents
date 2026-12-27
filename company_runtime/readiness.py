"""Check one business at one revision. External checks are independent and opt-in."""

from __future__ import annotations

from argparse import Namespace
from collections.abc import Sequence
from pathlib import Path

from . import (
    connectors,
    guidance,
    hosting,
    language,
    model_access,
    onboarding,
    operations,
    runtime,
    verification,
    website,
)
from .models import Connected, Intake, Json, Problem, Snapshot
from .store import Store


def _unchanged(store: Store, state: Json) -> None:
    current = store.status()
    if current["revision"] != state["revision"] or current["source_version"] != state["source_version"]:
        raise Problem(
            "Settings or data changed. Review the current revision before checking again.", 409
        )


def _test_tool(snapshot: Snapshot, selected: hosting.Selection | None, provider: str) -> str:
    if selected and selected.questions != provider:
        raise Problem("The requested model differs from the hosting selection. Check them separately.")
    for cap in snapshot.config.capabilities:
        if not cap.enabled or (selected and cap.id not in selected.expose):
            continue
        if isinstance(cap, Intake) and cap.paused:
            continue
        if isinstance(cap, Connected) and cap.access != "guest":
            continue
        return cap.id
    raise Problem("A model check needs one enabled guest tool in the selected services.")


def _model_check(
    store: Store,
    snapshot: Snapshot,
    provider: str,
    paid: bool,
    tool: str,
    selected: hosting.Selection | None,
) -> Json:
    """Run one routing question. The broker limits the prompt to one reviewed tool's labels."""
    session = language.query(store)
    if session["remote"] != (provider == "deepseek"):
        raise Problem("The running provider differs from the requested check.")
    policy = None
    if selected:
        policy = language.ServicePolicy.selected(
            provider, selected.model, selected.limit, selected.model_port
        )
        policy.check(session)
    cap = snapshot.config.find(tool, enabled=True)
    question = language.RouteOnly(
        question=f"I would like to use {cap.name}.",
        allowed_tools=[tool],
        revision=snapshot.revision,
        expected_provider=provider,
        expected_model=session.get("model"),
        expected_service=policy,
        confirm_paid=paid,
    )
    result = language.query(store, question)
    if result.get("tool") != tool:
        return {
            "status": "responded",
            "provider": provider,
            "matched_example": False,
            "reason": "no_match",
        }
    # This check names a service but supplies no field values.
    unexpected = bool(result.get("uncertain") or result.get("inputs"))
    return {
        "status": "responded",
        "provider": provider,
        "matched_example": not unexpected,
        **({"reason": "unexpected_inputs"} if unexpected else {}),
    }


def report(
    store: Store,
    *,
    probes: Sequence[str] = (),
    check_site: Path | None = None,
    check_model: str | None = None,
    confirm_paid: bool = False,
) -> Json:
    """Never infer deployment, backend writes or answer quality from local checks."""
    installed = guidance.installation()
    state = onboarding.status(store)
    snapshot = store.read()
    if snapshot.revision != state["revision"]:
        raise Problem("Settings changed. Review the current revision and check again.", 409)
    active = [cap for cap in snapshot.config.capabilities if cap.enabled]
    bound = {cap.id: cap for cap in active if isinstance(cap, Connected)}
    if len(set(probes)) != len(probes) or any(
        name not in bound or bound[name].access != "guest" for name in probes
    ):
        raise Problem("Use --probe once per enabled guest operation. Test customer access separately.")
    if check_model not in (None, "deepseek", "local") or confirm_paid != (check_model == "deepseek"):
        raise Problem("Only a DeepSeek check needs both --check-model deepseek and --confirm-paid.")

    flags = Namespace(reuse=check_site)
    # Validate a supplied selection before any adapter call or model request.
    selected = None
    if check_site:
        plan = hosting.plan(store, flags)
        if plan["revision"] != snapshot.revision:
            raise Problem("Settings changed. Review the current hosting selection.", 409)
        selected = hosting.SavedSelection.model_validate(plan["selection_record"]).selection
    test_tool = _test_tool(snapshot, selected, check_model) if check_model else None

    services: Json = {
        "status": state["status"],
        "enabled": state["enabled"],
        "local_check": "not_run",
    }
    backend: Json = {
        name: {
            "connector": cap.connector,
            "mode": cap.mode,
            "access": cap.access,
            "status": "requires_customer" if cap.access != "guest" else "not_requested",
        }
        for name, cap in bound.items()
    }
    model: Json = {
        "optional": True,
        "local_model_saved": bool(snapshot.config.local_model),
        "deepseek_key_saved": model_access.stored(store),
        "session_available": language.connected(store),
        "status": "not_run" if check_model else "not_requested",
    }
    for name in probes:
        backend[name]["status"] = "not_run"
    site: Json = {"status": "not_run" if check_site else "not_requested"}
    if selected:
        model["hosting_selection"] = selected.questions
    result: Json = {
        "workspace": store.key,
        "revision": snapshot.revision,
        "installation": installed,
        "services": services,
        "model": model,
        "backend": backend,
        "https": site,
        "note": "Only requested checks count. Skipped checks are unverified. No order, payment or customer login was attempted.",
    }
    prefix = f"./companyagents -w {store.key} "

    def finish(status: str, next_step: str) -> Json:
        # A receipt can change during a probe without a settings revision.
        # Read current counts locally. Never reconcile during a readiness check.
        review = operations.review(store)
        pending = review["unresolved"]
        result["unresolved_actions"] = pending["total"]
        if pending["total"]:
            result["action_review"] = {
                "oldest_seconds": max(group["oldest_seconds"] for group in pending["groups"]),
                "guest": pending["guest"],
                "customer_required": pending["customer_required"],
                "configuration_changed": pending["configuration_changed"],
                "next": review["next"],
            }
            if status in {"local_only", "checks_passed"}:
                next_step = prefix + "operations"
        return {**result, "status": status, "next": next_step}

    if state["status"] != "enabled_locally":
        return finish("needs_setup", state["next"])
    try:
        checked = verification.verify(store)
    except Problem:
        services["local_check"] = "failed"
        return finish("check_failed", prefix + "verify")
    services["local_check"] = checked["status"]
    services["connected_schema_only"] = checked["connected_schema_only"]
    services["requires_customer_access"] = checked["requires_customer_access"]

    issues: list[str] = []
    for name in probes:
        _unchanged(store, state)
        cap = bound[name]
        try:
            answer = connectors.preview(store, cap, runtime.example(cap))
            backend[name]["status"] = answer["status"]
        except Problem:
            backend[name]["status"] = "failed"
            issues.append(prefix + f"connector inspect {cap.connector}")

    if check_site:
        _unchanged(store, state)
        try:
            verified = website.customer(store, flags)
            site.update(status=verified["status"], guide=verified["guide"])
            site["homepage_markup"] = verified.get("homepage_markup", {})
            site["listed_agent_cards"] = verified.get("listed_agent_cards", [])
            if any(value != "found" for value in site["homepage_markup"].values()):
                site["suggestion"] = (
                    "Review the optional discovery tags and footer link in the website template."
                )
        except Problem:
            site["status"] = "failed"
            issues.append(
                "Check HTTPS and the reviewed hosting bundle with hosting --reuse DIR --check."
            )

    if check_model and test_tool:
        _unchanged(store, state)
        try:
            model.update(_model_check(store, snapshot, check_model, confirm_paid, test_tool, selected))
            if not model["matched_example"]:
                issues.append(
                    "The model suggested fields for a request without values. Check the tool labels and run evaluate."
                    if model["reason"] == "unexpected_inputs"
                    else "The model returned no valid match for the service. Check its name and run evaluate."
                )
        except Problem:
            model["status"] = "failed"
            issues.append(prefix + "model-status")

    _unchanged(store, state)
    if issues:
        return finish("check_failed", issues[0])
    requested = bool(check_site or check_model or probes)
    return finish(
        "checks_passed" if requested else "local_only",
        "Review the evidence and agree on any remaining tests with the owner."
        if requested
        else "Ask which model, business operations or HTTPS routes to test before going live.",
    )
