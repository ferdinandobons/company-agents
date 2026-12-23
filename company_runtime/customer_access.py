"""Short-lived authorization for one business adapter. Credentials never enter a Turn."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .identity import digest
from .models import Capability, Connected, Handle, Json, Model, Problem

if TYPE_CHECKING:
    from .store import Store

DENIED = "Use customer access from the business for this operation."
BEARER = re.compile(r"(?i:Bearer) ([a-zA-Z0-9._~+/-]{16,4096}={0,2})")


def check_gateway(tools: list[Capability], *, proxy: bool, signed: bool) -> None:
    """Never use a customer-supplied tool name to choose between credential verifiers."""
    protected = [c for c in tools if isinstance(c, Connected) and c.access != "guest"]
    if len({c.connector for c in protected}) > 1:
        raise Problem(
            "Use one protected connector per agent. Use one business verifier or separate agents for different sign-ins."
        )
    if protected and not proxy:
        raise Problem(
            "Protected tools need the HTTPS proxy. Local setup probes only support guest tools."
        )
    if signed and len(protected) == len(tools):
        raise Problem("Poppy needs a guest service. Choose one or omit --poppy.")


class Grant(Model):
    subject: str
    permission_version: str
    access: str
    operations: list[Handle]
    expires_at: int


@dataclass(frozen=True)
class Customer:
    """A trusted adapter selected by public tool ID, never by client-supplied path or URL."""

    connector: str
    build: str
    level: str
    allowed: frozenset[str]
    expires: int
    permission_version: str = field(repr=False)
    subject: str = field(repr=False)
    credential: str = field(repr=False)
    selected: str

    @property
    def key(self) -> str:
        return digest(self.connector, self.level, self.subject)

    @property
    def session(self) -> str:
        return digest(self.key, self.permission_version)

    def check_time(self) -> None:
        if self.expires <= time.time():
            raise Problem(DENIED, 403)

    def require(self, cap: Connected) -> None:
        self.check_time()
        if (
            self.connector != cap.connector
            or self.build != cap.build
            or self.level != cap.access
            or cap.id not in self.allowed
            or cap.id != self.selected
        ):
            raise Problem(DENIED, 403)


def authorize(store: Store, cap: Connected, header: str) -> Customer:
    from . import connectors

    match = BEARER.fullmatch(header)
    if not match or cap.access == "guest" or not cap.enabled:
        raise Problem(DENIED, 403)
    connectors.checked(store, cap)
    value = match[1]
    result = connectors.authorize(store, cap, value)
    try:
        grant = Grant.model_validate(result)
    except ValueError:
        raise Problem(DENIED, 403) from None
    if (
        not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,128}", grant.subject)
        or not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,128}", grant.permission_version)
        or any(value in s for s in (grant.subject, grant.permission_version, *grant.operations))
        or not 1 <= len(grant.operations) <= 60
    ):
        raise Problem(DENIED, 403)
    customer = Customer(
        cap.connector,
        cap.build,
        grant.access,
        frozenset(grant.operations),
        grant.expires_at,
        grant.permission_version,
        grant.subject,
        value,
        cap.id,
    )
    customer.require(cap)
    return customer


def credentials(cap: Connected, customer: Customer | None) -> Json:
    if cap.access == "guest" and customer is None:
        return {}
    if customer is None:
        raise Problem(DENIED, 403)
    customer.require(cap)
    return {
        "credential": customer.credential,
        "expected_subject": customer.subject,
        "permission_version": customer.permission_version,
    }
