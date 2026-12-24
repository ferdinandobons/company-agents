"""The contract shared by the console, the CLI and the local tool server."""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    model_validator,
)

import company_agent as planner

Json = dict[str, Any]
MAX_BYTES = 2_000_000
SLUG = r"^[a-z][a-z0-9_]{0,39}$"
KEY = r"^[a-z0-9][a-z0-9-]{0,39}$"
PRIVATE = planner.SENSITIVE
PRIVATE_REFERENCE = re.compile(
    r"(?i)(?:draft_[a-f0-9]{48}|(?:op|req)_[a-f0-9]{40}|cnv_[a-f0-9]{48}|OK-[a-f0-9]{16})"
)


class Problem(ValueError):
    """User-safe errors. Never attach a submitted value or a raw exception."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def text(value: str) -> str:
    if not value.strip() or any(unicodedata.category(c).startswith("C") and c != "\n" for c in value):
        raise ValueError("Use readable text.")
    if PRIVATE.search(value):
        raise ValueError("Do not enter credentials.")
    return value.strip()


def line(value: str) -> str:
    if "\n" in value:
        raise ValueError("Use one line.")
    return text(value)


Short = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80), AfterValidator(line)
]
BusinessName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120), AfterValidator(line)
]


def model_name(value: str) -> str:
    if "://" in value:
        raise ValueError("Supply the local model name without a server address.")
    return line(value)


LocalModel = Annotated[
    str, StringConstraints(pattern=r"^[a-zA-Z0-9_][a-zA-Z0-9_./:-]{0,126}$"), AfterValidator(model_name)
]
Description = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240), AfterValidator(line)
]
Content = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1600), AfterValidator(text)
]
Handle = Annotated[str, StringConstraints(pattern=SLUG)]
Workspace = Annotated[str, StringConstraints(pattern=KEY)]
Slug = TypeAdapter(Workspace)
AnswerText = TypeAdapter(Content)
FieldValue = TypeAdapter(Description)


def json_value(raw: bytes) -> Any:
    """Bound document size and depth. Do not silently drop duplicate fields."""
    if len(raw) > MAX_BYTES:
        raise Problem("Use a JSON file smaller than 2 MB.", 413)
    try:
        data = json.loads(
            raw.decode("utf-8-sig"),
            object_pairs_hook=planner.unique_keys,
            parse_constant=reject_constant,
        )
        json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
        return data
    except (ValueError, RecursionError, UnicodeError):
        raise Problem("Use a UTF-8 JSON object with unique fields and finite numbers.") from None


def parse(raw: bytes) -> Json:
    data = json_value(raw)
    if not isinstance(data, dict):
        raise Problem("Use a UTF-8 JSON object with unique fields and finite numbers.")
    return data


def reject_constant(_: str) -> None:
    raise ValueError


def describe(error: ValidationError) -> str:
    first = error.errors(include_input=False, include_context=False, include_url=False)[0]
    location = [str(x) for x in first["loc"] if re.fullmatch(r"[a-z_]{1,28}|[0-9]{1,3}", str(x))]
    name = " / ".join(location[:5]) or "configuration"
    reason = first["type"]
    if reason == "extra_forbidden":
        return f"Remove the unexpected field in {name}."
    if reason == "missing":
        return f"Fill in {name}."
    if reason == "string_pattern_mismatch":
        return f"Check the format of {name}. Use a short lowercase identifier."
    if reason in {"string_too_long", "too_long"}:
        return f"Shorten {name}."
    if reason == "value_error" and first["msg"].startswith("Value error, "):
        # Only the fixed error messages from our own validators are shown.
        return f"Check {name}. " + first["msg"].removeprefix("Value error, ")
    return f"Check {name}. Enter a valid value of the expected type."


class Model(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", validate_default=True)


class Business(Model):
    name: BusinessName
    domain: Annotated[str, AfterValidator(planner.hostname)]
    runtime_host: Annotated[str, AfterValidator(planner.hostname)]

    @model_validator(mode="after")
    def check_runtime(self) -> Self:
        if self.runtime_host != self.domain and not self.runtime_host.endswith("." + self.domain):
            raise ValueError("Choose your business domain or a subdomain for your company agent.")
        if self.runtime_host == "admin." + self.domain:
            raise ValueError("Reserve the admin host for the dashboard.")
        return self


class BaseCapability(Model):
    id: Handle
    name: Short
    description: Description
    enabled: bool = False

    @model_validator(mode="after")
    def check_reserved(self) -> Self:
        if self.id in {
            "ask_business",
            "request_status",
            "request_id",
            "confirm_staff_request",
            "confirm_operation",
            "operation_status",
            "constructor",
            "prototype",
        }:
            raise ValueError("This identifier is reserved.")
        return self


class Answer(BaseCapability):
    kind: Literal["answer"]
    answer: Content


class Record(Model):
    key: Short
    value: Content


class Lookup(BaseCapability):
    kind: Literal["lookup"]
    label: Short
    records: list[Record] = Field(min_length=1, max_length=150)

    @model_validator(mode="after")
    def check_unique(self) -> Self:
        if len({r.key.casefold() for r in self.records}) != len(self.records):
            raise ValueError("Give each entry a different lookup key.")
        return self


class Question(Model):
    key: Handle
    label: Short
    example: Description

    @model_validator(mode="after")
    def check_key(self) -> Self:
        if self.key in {"request_id", "constructor", "prototype"}:
            raise ValueError("Choose a different field identifier.")
        return self


class Intake(BaseCapability):
    kind: Literal["intake"]
    paused: bool = False
    fields: list[Question] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if len({f.key for f in self.fields}) != len(self.fields):
            raise ValueError("Use a different identifier for each question.")
        return self


class Feed(BaseCapability):
    """Look up one approved field in an operator-managed snapshot."""

    kind: Literal["feed"]
    feed: Handle
    label: Short
    example_key: Short


class FeedData(Model):
    name: Short
    records: list[Record] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def check_keys(self) -> Self:
        if len({r.key.casefold() for r in self.records}) != len(self.records):
            raise ValueError("Each public record must have a unique key.")
        return self


class ConnectedField(Question):
    format: Literal["text", "quantity", "date", "time"] = "text"
    choices: list[Short] = Field(default_factory=list, max_length=32)
    aliases: dict[Short, Short] = Field(default_factory=dict, max_length=48, exclude_if=lambda v: not v)

    @model_validator(mode="before")
    @classmethod
    def distinct_aliases(cls, raw: Any) -> Any:
        # Reject duplicates before validation can strip whitespace from a key.
        aliases = raw.get("aliases") if isinstance(raw, dict) else None
        if isinstance(aliases, dict) and any(
            not isinstance(key, str) or key != " ".join(key.split()) for key in aliases
        ):
            raise ValueError("Use single spaces between words in an alias.")
        return raw

    @model_validator(mode="after")
    def valid_choices(self) -> Self:
        if self.choices and (
            self.example not in self.choices or len(self.choices) != len(set(self.choices))
        ):
            raise ValueError("Choose distinct values and use one of them as the example.")
        if self.aliases:
            if self.format != "text" or not set(self.aliases.values()) <= set(self.choices):
                raise ValueError("Map each alias to an exact choice on a text field.")
            names = [*self.choices, *self.aliases]
            if len({" ".join(n.casefold().split()) for n in names}) != len(names) or any(
                PRIVATE_REFERENCE.search(name) for name in names
            ):
                raise ValueError("Use distinct public choices and aliases, without private codes.")
        return self


Access = Literal["guest", "verified_contact", "signed_in"]


class MemoryPolicy(Model):
    """Only fields named by the business may leave the current tool or conversation."""

    carry_from: dict[Handle, dict[Handle, Handle]] = Field(default_factory=dict, max_length=8)
    request_hours: int = Field(default=0, ge=0, le=720)
    request_fields: list[Handle] = Field(default_factory=list, max_length=16)
    preferences: list[Handle] = Field(default_factory=list, max_length=8)


class Connected(BaseCapability):
    """Only a reviewed, named operation on a private adapter. No user-defined URLs or code."""

    kind: Literal["connected"]
    connector: Handle
    build: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
    mode: Literal["read", "action"]
    fields: list[ConnectedField] = Field(max_length=16)
    outputs: list[Handle] = Field(max_length=24)
    access: Access = "guest"
    memory: MemoryPolicy = Field(default_factory=MemoryPolicy)

    @model_validator(mode="after")
    def contract(self) -> Self:
        if len({f.key for f in self.fields}) != len(self.fields):
            raise ValueError("Use a different identifier for each field.")
        private = {"offer_id", "operation_id", "confirmation", "reference", "constructor", "prototype"}
        if len(set(self.outputs)) != len(self.outputs) or private.intersection(self.outputs):
            raise ValueError("Use distinct public output identifiers. Keep internal references private.")
        if self.mode == "action" and (not self.fields or not self.outputs):
            raise ValueError("An action requires inputs and public terms for the customer to approve.")
        fields = {f.key: f for f in self.fields}
        policy = self.memory
        if bool(policy.request_hours) != bool(policy.request_fields):
            raise ValueError("Choose both the request fields and the number of hours to keep them.")
        for keys in (policy.request_fields, policy.preferences):
            if len(keys) != len(set(keys)) or not set(keys) <= fields.keys():
                raise ValueError("Choose distinct memory fields from this tool's inputs.")
        if policy.preferences and (
            self.access != "signed_in" or any(not fields[k].choices for k in policy.preferences)
        ):
            raise ValueError("Preferences require signed-in customers and fields with fixed choices.")
        for source, mapping in policy.carry_from.items():
            if source == self.id or not mapping or not mapping.keys() <= fields.keys():
                raise ValueError("Map inputs from another tool to named fields on this tool.")
        return self

    def check_sources(self, operations: dict[str, Connected]) -> None:
        targets = {field.key: field for field in self.fields}
        for name, mapping in self.memory.carry_from.items():
            other = operations.get(name)
            if not other or other.access != self.access or other.connector != self.connector:
                raise ValueError("Carry fields only between tools with the same adapter and access.")
            sources = {f.key: f for f in other.fields}
            for dest, key in mapping.items():
                origin = sources.get(key)
                target = targets[dest]
                if (
                    not origin
                    or origin.format != target.format
                    or (
                        target.choices
                        and (not origin.choices or not set(origin.choices) <= set(target.choices))
                    )
                ):
                    raise ValueError("Choose compatible source fields, formats and choices.")


Capability = Annotated[Answer | Lookup | Intake | Feed | Connected, Field(discriminator="kind")]
CapabilityAdapter = TypeAdapter(Capability)
SourceID = Annotated[str, AfterValidator(planner.label), AfterValidator(line)]


class Operation(Model):
    id: SourceID
    method: Literal["GET", "PUT", "POST", "DELETE", "OPTIONS", "HEAD", "PATCH", "TRACE"] | None = None
    columns: list[SourceID] | None = Field(default=None, max_length=100)


class Source(Model):
    name: Short
    kind: Literal["mcp", "openapi", "views"]
    items: list[Operation] = Field(min_length=1, max_length=250)

    @model_validator(mode="after")
    def check_items(self) -> Self:
        if len({i.id for i in self.items}) != len(self.items):
            raise ValueError("Give each operation a different name.")
        for item in self.items:
            if (item.method is not None) != (self.kind == "openapi") or (item.columns is not None) != (
                self.kind == "views"
            ):
                raise ValueError("The operation does not match the type of source.")
            if item.columns is not None and (
                not item.columns or len(set(item.columns)) != len(item.columns)
            ):
                raise ValueError("Use distinct column names.")
        return self


class Config(Model):
    format: int = Field(default=1, ge=1, le=1)
    business: Business
    local_model: LocalModel | None = None
    capabilities: list[Capability] = Field(default_factory=list, max_length=60)
    sources: list[Source] = Field(default_factory=list, max_length=15)

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len({c.id for c in self.capabilities}) != len(self.capabilities):
            raise ValueError("Each capability needs a different identifier.")
        if len({s.name.casefold() for s in self.sources}) != len(self.sources):
            raise ValueError("Use a different name for each source.")
        if len(self.model_dump_json().encode()) > 1_300_000:
            raise ValueError("Use a smaller configuration.")
        return self

    def find(self, key: str, *, enabled: bool = False) -> Capability:
        for item in self.capabilities:
            if item.id == key and (item.enabled or not enabled):
                return item
        raise Problem("This capability is unavailable. Refresh the list of tools.", 404)


class Snapshot(Model):
    workspace: Workspace
    revision: int = Field(ge=1)
    config: Config
    _service_revision: int | None = PrivateAttr(default=None)

    @property
    def service_revision(self) -> int:
        """Only the workspace store assigns a generation. Exports contain just the edit number."""
        return self._service_revision if self._service_revision is not None else self.revision


class NewWorkspace(Model):
    workspace: Workspace
    business: Business


class TestRequest(Model):
    revision: int = Field(ge=1)
    capability: Capability
    inputs: Json = Field(default_factory=dict)


class SendRequest(Model):
    revision: int = Field(ge=1)
    capability_id: Handle
    inputs: Json


class Decision(Model):
    outcome: Literal["answered", "declined"]
    reply: Content


class Revert(Model):
    revision: int = Field(ge=1)
    target: int = Field(ge=1, le=2**53 - 1)
    preview: bool = False


class Inventory(Model):
    name: Short
    metadata: str
