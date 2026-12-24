"""A bounded private interface to owner-managed business software. Never import its code."""

from __future__ import annotations

import hashlib
import os
import re
import socket
import stat
import time
from pathlib import Path
from typing import Any

from pydantic import Field

from . import onboarding, preparation, runtime
from .connector_sdk import LIMIT, PROTOCOL, encode
from .customer_access import DENIED, Customer, credentials
from .models import SLUG, AnswerText, Connected, FieldValue, Handle, Json, Model, Problem, parse
from .storage import HOME, STATE, inside
from .store import Store, unresolved

CHANGED = "The business adapter changed. Inspect and review its operations again."
INVALID = "The business system returned an incomplete or inconsistent reply."
ID = re.compile(r"[A-Za-z0-9._:-]{1,160}")


class Inspect(Model):
    connector: Handle


class Probe(Inspect):
    operation: Handle
    inputs: Json | None = None


class Propose(Inspect):
    operations: list[Handle] = Field(min_length=1, max_length=8)
    revision: int = Field(ge=1)
    build: str = Field(pattern=r"^[a-f0-9]{64}$")
    preview: bool = False


def endpoint(store: Store, name: str) -> Path:
    if not re.fullmatch(SLUG, name):
        raise Problem("Use a short lowercase connector name.")
    local = store.folder / f"adapter-{name}.sock"
    if len(os.fsencode(local)) <= 103:
        return local
    tag = hashlib.sha256(os.fsencode(local)).hexdigest()[:40]
    return Path("/tmp").resolve() / f"company-sockets-{os.getuid()}" / (tag + ".sock")


def address(store: Store, name: str, *, create: bool = False) -> Path:
    path = endpoint(store, name)
    parent = path.parent
    if create:
        store.read()
        parent.mkdir(mode=0o700, exist_ok=True)
    info = parent.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or parent.resolve() != parent
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise Problem("Keep the adapter directory private to the service account.")
    return path


def initialize(store: Store, name: str, project: Path) -> Json:
    path = address(store, name, create=True)
    dest = Path(os.path.abspath(project.expanduser()))
    if (
        dest != dest.resolve()
        or any(name.casefold() == ".git" for name in dest.parts)
        or inside(dest, HOME)
        or inside(dest, STATE)
        or inside(dest, store.folder.parent)
    ):
        raise Problem("Choose a new adapter folder in the business project outside Company Agents.")
    files = (
        (Path(__file__).with_name("connector_sdk.py"), "company_adapter.py"),
        (Path(__file__).with_name("adapter_starter.py"), "starter.py"),
        (HOME / "docs" / "adapter.md", "adapter.md"),
    )
    contents = [(dest / name, source.read_bytes()) for source, name in files]
    dest.mkdir(mode=0o700)
    created: list[Path] = []
    try:
        for target, data in contents:
            with target.open("xb") as stream:
                created.append(target)
                stream.write(data)
    except OSError:
        for target in created:
            target.unlink(missing_ok=True)
        dest.rmdir()
        raise
    return {
        "project": str(dest),
        "socket": str(path),
        "next": "Read adapter.md and run python3 starter.py for a fictional example. Build adapter.py here for the approved operations. Start it separately with python3 adapter.py --socket PATH, then run connector inspect.",
    }


def _request(store: Store, name: str, message: Json) -> Json:
    """One local request. Never retry a write, follow a redirect or expose a raw transport error."""
    packet = encode({"protocol": PROTOCOL, **message})
    if len(packet) > LIMIT:
        raise Problem("Use shorter inputs for this operation.")
    try:
        path = address(store, name)
        info = path.lstat()
        if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise OSError
        with socket.socket(socket.AF_UNIX) as link:
            end = time.monotonic() + 4
            link.settimeout(4)
            link.connect(str(path))
            link.sendall(packet)
            data = bytearray()
            while len(data) <= LIMIT and not data.endswith(b"\n"):
                left = end - time.monotonic()
                if left <= 0:
                    raise TimeoutError
                link.settimeout(left)
                block = link.recv(8192)
                if not block:
                    raise OSError
                data.extend(block)
    except OSError:
        raise Problem(
            "The private business adapter is unavailable. Check its service and permissions.", 503
        ) from None
    if len(data) > LIMIT:
        raise Problem(INVALID, 502)
    try:
        response = parse(bytes(data))
    except ValueError:
        raise Problem(INVALID, 502) from None
    if response.get("error") == "changed":
        raise Problem(CHANGED, 409)
    if response.get("error") == "denied":
        raise Problem(DENIED, 403)
    if "error" in response:
        raise Problem("The business system could not complete this check.", 503)
    return response


def catalog(store: Store, name: str) -> dict[str, Connected]:
    raw = _request(store, name, {"phase": "describe"})
    source = raw.get("operations")
    if (
        set(raw) != {"protocol", "build", "operations"}
        or raw.get("protocol") != PROTOCOL
        or not isinstance(source, list)
        or not 1 <= len(source) <= 60
    ):
        raise Problem("Check the adapter protocol and its list of operations.", 502)
    caps: dict[str, Connected] = {}
    for spec in source:
        if not isinstance(spec, dict) or set(spec) - {"access", "memory"} != {
            "id",
            "name",
            "description",
            "mode",
            "fields",
            "outputs",
        }:
            raise Problem("Declare exactly the documented fields for each adapter operation.", 502)
        cap = Connected.model_validate(
            {**spec, "kind": "connected", "connector": name, "build": raw["build"]}
        )
        if cap.id in caps:
            raise Problem("Use distinct adapter operation names.", 502)
        runtime.normalized(cap, runtime.example(cap))
        caps[cap.id] = cap
    for cap in caps.values():
        try:
            cap.check_sources(caps)
        except ValueError as exc:
            raise Problem(str(exc), 502) from None
    return caps


def checked(store: Store, cap: Connected) -> None:
    try:
        actual = catalog(store, cap.connector).get(cap.id)
    except Problem:
        raise
    except ValueError:
        raise Problem(INVALID, 502) from None
    if actual != cap.model_copy(update={"enabled": False}):
        raise Problem(CHANGED, 409)


def public_values(cap: Connected, values: Any) -> Json:
    if not isinstance(values, dict) or not set(values) <= set(cap.outputs):
        raise Problem(INVALID, 502)
    for item in values.values():
        if isinstance(item, str):
            if FieldValue.validate_python(item, strict=True) != item:
                raise Problem(INVALID, 502)
        elif not (type(item) is bool or (type(item) is int and abs(item) <= 2**53 - 1)):
            raise Problem(INVALID, 502)
    return values


def _validate(cap: Connected, phase: str, result: Json) -> Json:
    status = result.get("status")
    allowed = {
        "read": ("answered", "unavailable"),
        "prepare": ("offered", "unavailable"),
        "commit": ("submitted",),
        "status": ("confirmed", "verifying", "declined"),
    }
    keys = {
        "answered": {"text", "values"},
        "unavailable": {"text", "values"},
        "offered": {"text", "values", "offer_id", "expires_at"},
        "submitted": set(),
        "verifying": set(),
        "confirmed": {"text", "operation_id", "offer_id", "values", "external_id"},
        "declined": {"text", "operation_id", "offer_id"},
    }
    if status not in allowed[phase] or set(result) != keys[status] | {"status"}:
        raise Problem(INVALID, 502)
    for key in ("offer_id", "operation_id", "external_id"):
        if key in result and (not isinstance(result[key], str) or not ID.fullmatch(result[key])):
            raise Problem(INVALID, 502)
    if "text" in result:
        result["text"] = AnswerText.validate_python(result["text"], strict=True)
    if "values" in result:
        public_values(cap, result["values"])
        if status in {"offered", "confirmed"} and not result["values"]:
            raise Problem(INVALID, 502)
    # Accidental copies of private receipts must never reach customer messages.
    public = [result.get("text", ""), result.get("external_id", ""), *result.get("values", {}).values()]
    for key in ("operation_id", "offer_id"):
        if key in result:
            token = result[key]
            if any(token == str(value) or (len(token) >= 8 and token in str(value)) for value in public):
                raise Problem(INVALID, 502)
    if status == "offered" and (
        type(result["expires_at"]) is not int or result["expires_at"] <= time.time()
    ):
        raise Problem("This offer expired. Ask for a new offer.", 409)
    return result


def authorize(store: Store, cap: Connected, credential: str) -> Json:
    reply = _request(
        store,
        cap.connector,
        {
            "build": cap.build,
            "operation": cap.id,
            "phase": "authorize",
            "credential": credential,
        },
    )
    if (
        reply.get("build") != cap.build
        or set(reply) != {"build", "customer"}
        or not isinstance(reply["customer"], dict)
    ):
        raise Problem(DENIED, 403)
    return dict(reply["customer"])


def call(
    store: Store, cap: Connected, phase: str, *, customer: Customer | None = None, **fields: Any
) -> Json:
    if set(fields) & {"credential", "customer", "expected_subject", "build", "operation", "phase"}:
        raise Problem(DENIED, 403)
    fields.update(credentials(cap, customer))
    packet = {"build": cap.build, "operation": cap.id, "phase": phase, **fields}
    reply = _request(store, cap.connector, packet)
    if reply.get("build") != cap.build:
        raise Problem(CHANGED, 409)
    if set(reply) != {"build", "result"} or not isinstance(reply["result"], dict):
        raise Problem(INVALID, 502)
    if customer and customer.credential.encode() in encode(reply["result"]):
        raise Problem(INVALID, 502)
    try:
        return _validate(cap, phase, reply["result"])
    except Problem:
        raise
    except ValueError:
        raise Problem(INVALID, 502) from None


def preview(store: Store, cap: Connected, inputs: Json, *, customer: Customer | None = None) -> Json:
    credentials(cap, customer)
    clean = runtime.normalized(cap, inputs)
    checked(store, cap)
    return call(
        store, cap, "prepare" if cap.mode == "action" else "read", inputs=clean, customer=customer
    )


def setup(store: Store, form: Inspect) -> Json:
    snapshot = store.read()
    specs = catalog(store, form.connector)
    build = next(iter(specs.values())).build
    if isinstance(form, Probe):
        cap = specs.get(form.operation)
        if cap is None:
            raise Problem("Choose an operation from connector inspect.")
        inputs = runtime.example(cap) if form.inputs is None else form.inputs
        reply = preview(store, cap, inputs)
        reply.pop("offer_id", None)
        return {
            "operation": cap.id,
            "build": build,
            "inputs": inputs,
            "result": reply,
            "submitted": False,
        }
    if isinstance(form, Propose):
        if form.build != build:
            raise Problem(CHANGED, 409)
        if len(set(form.operations)) != len(form.operations) or not set(form.operations) <= specs.keys():
            raise Problem("Choose distinct operations from connector inspect.")
        changes = [
            preparation.Change(
                capability=specs[key], tests=[preparation.Trial(inputs=runtime.example(specs[key]))]
            )
            for key in form.operations
        ]
        return onboarding.setup(
            store,
            onboarding.Setup(
                domain=snapshot.config.business.domain,
                revision=form.revision,
                preview=form.preview,
                tasks=list(changes),
            ),
        )
    bound = [
        c
        for c in snapshot.config.capabilities
        if isinstance(c, Connected) and c.enabled and c.connector == form.connector
    ]
    with store.connect() as db:
        pending = unresolved(db, connector=form.connector)
    return {
        "connector": form.connector,
        "unresolved_actions": pending,
        "revision": snapshot.revision,
        "needs_review": [
            c.id for c in bound if specs.get(c.id) != c.model_copy(update={"enabled": False})
        ],
        "build": build,
        "operations": [
            cap.model_dump(exclude={"connector", "build", "kind", "enabled"}) for cap in specs.values()
        ],
        "next": f"Review ./companyagents -w {store.key} operations before replacing the adapter. Never repeat an action."
        if pending
        else "Probe guest operations with test data. For protected tools, check customer access on a test backend. Review the build, permissions and memory fields before activation.",
    }
