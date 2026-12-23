"""Check the real conversation router against fictional cases. Stop before any business call."""

from __future__ import annotations

from pydantic import Field, ValidationError

from . import dialogue, exchange, language, runtime
from .catalog import field_format
from .models import (
    Capability,
    Config,
    Connected,
    ConnectedField,
    Description,
    Handle,
    Intake,
    Json,
    Model,
    Problem,
)
from .store import Store

MAX_ATTEMPTS = 100


class Step(Model):
    text: Description
    tool: Handle | None
    inputs: dict[Handle, Description] = Field(default_factory=dict, max_length=16)
    missing: list[Handle] | None = Field(default=None, max_length=16)
    clarify: bool = False


class Case(Model):
    language: str = Field(default="und", pattern=r"^[a-z]{2,3}(-[A-Z]{2})?$")
    turns: list[Step] = Field(min_length=1, max_length=exchange.MAX_MESSAGES)


class Suite(Model):
    tools: list[Handle] = Field(min_length=1, max_length=60)
    cases: list[Case] = Field(min_length=1, max_length=60)


def _smoke(tools: dict[str, Capability]) -> Suite:
    """Check exact identifiers, missing fields and unambiguous corrections. Never use live rows."""
    cases = []
    for key, cap in tools.items():
        keys = list(language.labels(cap))
        steps = [Step(text=key, tool=key, missing=keys)]
        if isinstance(cap, (Connected, Intake)):
            counts = [
                f.key
                for f in cap.fields
                if (
                    (f.format == "quantity" and not f.choices)
                    if isinstance(f, ConnectedField)
                    else field_format(key, f.key) == "quantity"
                )
            ]
            if len(counts) == 1:
                missing = [k for k in keys if k != counts[0]]
                steps.extend(
                    [
                        Step(text="Just two", tool=key, inputs={counts[0]: "2"}, missing=missing),
                        Step(text="Allora uno solo", tool=key, inputs={counts[0]: "1"}, missing=missing),
                    ]
                )
        cases.append(Case(turns=steps))
    return Suite(tools=list(tools), cases=cases)


def _fields(cap: Capability, inputs: Json) -> Json:
    if isinstance(cap, Connected):
        return runtime.connected_inputs(cap, inputs)
    if isinstance(cap, Intake):
        return runtime.intake_inputs(cap, inputs)
    return runtime.normalized(cap, inputs) if inputs else {}


def _access(cap: Capability) -> tuple[str, str, str]:
    if isinstance(cap, Connected) and cap.access != "guest":
        return cap.access, cap.connector, cap.build
    return "guest", "", ""


def _validate(suite: Suite, tools: dict[str, Capability], *, with_model: bool) -> None:
    """Validate the entire test set before permitting even one model request."""
    allowed = set(suite.tools)
    if len(allowed) != len(suite.tools) or not allowed <= tools.keys():
        raise Problem("Choose distinct enabled tools. Leave out paused services.")
    if with_model and len({_access(tools[key]) for key in allowed}) != 1:
        raise Problem(
            "Evaluate guest tools separately. Group protected tools by access level and adapter build."
        )
    for case in suite.cases:
        for step in case.turns:
            if language.PRIVATE.search(step.text):
                raise Problem(
                    "Use fictional questions without contact details, links or private references."
                )
            if step.tool is None:
                if step.inputs or step.missing or step.clarify:
                    raise Problem("Leave fields empty when no tool should match.")
                continue
            if step.tool not in allowed:
                raise Problem("Include every expected tool in the approved test list.")
            cap = tools[step.tool]
            keys = set(language.labels(cap))
            if not step.inputs.keys() <= keys or _fields(cap, step.inputs) != step.inputs:
                raise Problem("Use valid, normalized expected fields for each test tool.")
            if step.missing is not None:
                missing = set(step.missing)
                if len(missing) != len(step.missing) or not missing <= keys:
                    raise Problem("Check the list of expected missing fields.")
                if not step.clarify and missing != keys - step.inputs.keys():
                    raise Problem("Expected missing fields must match the fields left out.")
            if step.clarify and not step.missing:
                raise Problem("Specify the field names that need clarification.")


def _observe(choice: Json, draft: Json, tools: dict[str, Capability]) -> tuple[Json, Json]:
    if "clarify" in choice:
        # Match exchange.process after a rejected edit. Never reuse the previous value.
        keys = choice["clarify"]
        dialogue.clarify(draft, keys)
        return {
            "tool": draft["tool"],
            "inputs": draft["inputs"],
            "missing": keys,
            "clarify": True,
        }, draft
    key = choice.get("tool")
    if key is None:
        return {"tool": None, "inputs": {}, "missing": []}, {}
    cap = tools[key]
    inputs = _fields(cap, choice.get("inputs", {}))
    missing = [k for k in language.labels(cap) if k not in inputs]
    observed = {"tool": key, "inputs": inputs, "missing": missing}
    next_draft = {"tool": key, "inputs": inputs} if isinstance(cap, (Connected, Intake)) else {}
    return observed, next_draft


def _check(step: Step, actual: Json) -> list[str]:
    if step.tool != actual["tool"]:
        return ["tool"]
    errors = []
    if step.inputs != actual["inputs"]:
        errors.append("inputs")
    if step.missing is not None and set(step.missing) != set(actual["missing"]):
        errors.append("missing")
    if step.clarify != actual.get("clarify", False):
        errors.append("clarification")
    return errors


def _options(provider: str, limit: int | None, confirm_paid: bool, custom: bool) -> None:
    if provider not in {"off", "local", "deepseek"}:
        raise Problem("Choose off, local or deepseek.")
    if provider == "off":
        if confirm_paid or limit is not None:
            raise Problem("Choose a model provider to use an attempt limit or approve paid calls.")
    elif not custom or type(limit) is not int or not 1 <= limit <= MAX_ATTEMPTS:
        raise Problem("Supply fictional cases and --limit between 1 and 100 to test a model.")
    elif (provider == "deepseek") is not confirm_paid:
        raise Problem(
            "Only DeepSeek requires --confirm-paid. It receives test questions and charges for usage."
        )


def _run(
    store: Store,
    config: Config,
    scope: exchange.Exposure,
    suite: Suite,
    tools: dict[str, Capability],
    limit: int | None,
) -> tuple[int, list[Json]]:
    attempts = 0
    decision = "rules"

    def reserve() -> None:
        nonlocal attempts
        if limit is None or attempts >= limit:
            raise Problem("Evaluation attempt limit reached.", 429)
        attempts += 1

    def inspect(reply: Json) -> None:
        nonlocal decision
        if reply.get("status") == "no_match":
            decision = "no_match"
        elif reply.get("tool") in scope.allowed:
            decision = "uncertain" if reply.get("uncertain") else "selected"
        else:
            decision = "invalid"

    results = []
    for index, case in enumerate(suite.cases, 1):
        draft: Json = {}
        for number, step in enumerate(case.turns, 1):
            turn = exchange.Turn("A2A", "evaluation", f"{index}-{number}", None, step.text, {})
            decision = "rules"
            try:
                choice = exchange.select_request(
                    store,
                    scope,
                    config,
                    turn,
                    draft,
                    before_inference=reserve,
                    after_inference=inspect,
                )
                actual, draft = _observe(choice, draft, tools)
            except (Problem, ValidationError) as error:
                message = (
                    "Check the attempt limit and the model session."
                    if scope.questions != "off"
                    else "Check the example inputs."
                )
                raise Problem(
                    f"Stopped at case {index}, turn {number}. Model attempts so far: {attempts}. {message}",
                    error.status if isinstance(error, Problem) else 400,
                ) from None
            errors = _check(step, actual)
            source = "rules" if decision == "rules" else "model"
            if decision == "uncertain":
                errors.append("discarded_fields")
                source = "rejected"
            elif decision == "invalid":
                errors.append("invalid_model_reply")
                source = "fallback" if actual["tool"] else "rejected"
            elif decision == "no_match" and actual["tool"]:
                errors.append("model_missed_tool")
                source = "fallback"
            results.append(
                {
                    "case": index,
                    "turn": number,
                    "language": case.language,
                    "source": source,
                    "expected": step.tool,
                    "selected": actual["tool"],
                    "mismatch": errors,
                }
            )
            if errors:
                break  # Only test a follow-up when the previous turn established the expected draft.
    return attempts, results


def evaluate(
    store: Store,
    data: Json | None = None,
    *,
    provider: str = "off",
    limit: int | None = None,
    confirm_paid: bool = False,
) -> Json:
    """Return only case positions, approved tool identifiers and comparison results."""
    _options(provider, limit, confirm_paid, data is not None)
    current = store.read()
    tools = {
        c.id: c
        for c in current.config.capabilities
        if c.enabled and not (isinstance(c, Intake) and c.paused)
    }
    if not tools:
        raise Problem("Enable at least one service before evaluating conversations.")
    try:
        suite = _smoke(tools) if data is None else Suite.model_validate(data)
    except ValidationError:
        raise Problem(
            "Check your test cases against docs/evaluation.md. Use only fictional data."
        ) from None
    if data is not None:
        _validate(suite, tools, with_model=provider != "off")
    scope = exchange.Exposure.select(current, suite.tools, True, provider, actions=True)
    attempts, results = _run(store, current.config, scope, suite, tools, limit)
    if store.read().revision != current.revision:
        raise Problem(
            f"Settings changed during evaluation. Discard results from {attempts} model attempts.", 409
        )
    failures = sum(bool(t["mismatch"]) for t in results)
    checked = {r["selected"] for r in results if not r["mismatch"]}
    model_tested = any(t["source"] == "model" and t["selected"] is not None for t in results)
    model_skipped = provider != "off" and not model_tested
    return {
        "workspace": store.key,
        "revision": current.revision,
        "ok": failures == 0 and not model_skipped,
        "notice": "The model selected no tool. Check its responses and include a question that needs a model."
        if model_skipped
        else None,
        "suite": "smoke" if data is None else "custom",
        "cases": len(suite.cases),
        "failed_cases": failures,
        "skipped_turns": sum(len(case.turns) for case in suite.cases) - len(results),
        "untested_tools": sorted(set(suite.tools) - checked),
        "excluded_tools": sorted(tools.keys() - set(suite.tools)),
        "provider": provider,
        "model_attempts": attempts,
        "model_tested": model_tested,
        "business_calls": 0,
        "turns": results,
    }
