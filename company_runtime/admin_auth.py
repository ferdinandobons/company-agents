"""Browser login for one workspace. Passwords and public keys are stored separately from settings."""

from __future__ import annotations

import json
import re
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Literal

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import Field
from starlette.types import Scope
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import (
    parse_authentication_credential_json,
    parse_client_data_json,
    parse_registration_credential_json,
)
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from . import owner
from .models import Json, Model, Problem, Short
from .store import Store

SESSION_SECONDS = 12 * 3600
CHALLENGE_SECONDS = 120
MAX_AUTH_BODY = 65536
PASSWORD_ATTEMPTS = 8
PUBLIC_POST = {"login", "authenticate", "authenticate-finish", "logout"}
Mode = Literal["preview", "proxy", "tls"]


@dataclass(frozen=True)
class Site:
    mode: Mode
    hostname: str
    port: int

    @property
    def host(self) -> str:
        return (
            self.hostname
            if self.mode != "preview" and self.port == 443
            else f"{self.hostname}:{self.port}"
        )

    @property
    def origin(self) -> str:
        return ("http://" if self.mode == "preview" else "https://") + self.host

    @property
    def cookie(self) -> str:
        return "__Host-company-admin" if self.mode != "preview" else f"company-preview-{self.port}"

    def validate(self, store: Store) -> None:
        if self.mode not in ("tls", "proxy", "preview") or not 1 <= self.port <= 65535:
            raise Problem("Choose a supported dashboard endpoint.")
        expected = (
            "localhost" if self.mode == "preview" else owner.hostname(store.read().config.business)
        )
        if self.hostname != expected or (self.mode == "proxy" and self.port != 443):
            raise Problem("Use the configured admin host.")


class Credentials(Model):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256, repr=False)


class Registration(Model):
    name: Short
    password: str = Field(max_length=256, repr=False)


class Removal(Model):
    id: str = Field(pattern=r"^[a-f0-9]{24}$")
    password: str = Field(max_length=256, repr=False)


class Finish(Model):
    credential: Json


@dataclass(frozen=True)
class Session:
    handle: bytes
    generation: int
    until: float


@dataclass(frozen=True)
class Challenge:
    value: bytes
    session: str | None
    handle: bytes
    generation: int
    until: float
    label: str | None = None


def cookie(scope: Scope, name: str) -> str:
    values: list[str] = []
    for header, value in scope["headers"]:
        if header == b"cookie":
            for pair in value.decode("latin-1").split(";"):
                key, _, token = pair.strip().partition("=")
                if key == name:
                    values.append(token)
    if len(values) == 1 and re.fullmatch(r"[a-zA-Z0-9_-]{43}", values[0]):
        return values[0]
    return ""


def _check_client(raw: bytes) -> None:
    client = parse_client_data_json(raw)
    if client.cross_origin:
        raise Problem("Use the admin page directly.", 403)


class Access:
    """One bounded, single-process session registry. Every login rotates the session."""

    def __init__(
        self,
        store: Store,
        site: Site,
        *,
        enrollment: str | None = None,
        setup_done: threading.Event | None = None,
    ):
        site.validate(store)
        if setup_done is not None and not enrollment:
            raise Problem("Use a one-time link to create the first admin.")
        self.setup_done = setup_done
        if enrollment is not None and (
            site.mode != "preview" or len(enrollment) < 40 or owner.read(store)
        ):
            raise Problem("First sign-in is available only on this computer for a new admin.")
        self.enrollment = enrollment
        self.enroll_until = time.monotonic() + 600
        self.store = store
        self.site = site
        self.lock = threading.RLock()
        self.sessions: dict[str, Session] = {}
        self.pending: dict[str, Challenge] = {}
        self.password_times: deque[float] = deque()
        self.challenge_times: deque[float] = deque()
        self.key_cookie = site.cookie + "-challenge"
        self.worker = threading.BoundedSemaphore(2)

    def _account(self) -> owner.Owner:
        account = owner.read(self.store)
        if account is None:
            raise Problem("Create the first admin on the host computer.", 403)
        if self.site.mode != "preview" and "admin." + account.domain != self.site.hostname:
            raise Problem("Use this business’s configured admin address.", 403)
        return account

    def _prune(self) -> None:
        now = time.monotonic()
        self.sessions = {key: value for key, value in self.sessions.items() if value.until > now}
        self.pending = {key: value for key, value in self.pending.items() if value.until > now}

    def _limit(self, times: deque[float], maximum: int) -> None:
        with self.lock:
            now = time.monotonic()
            while times and times[0] <= now - 60:
                times.popleft()
            if len(times) >= maximum:
                raise Problem("Too many attempts. Try again in a minute.", 429)
            times.append(now)

    def authenticated(self, scope: Scope) -> owner.Owner:
        session_id = cookie(scope, self.site.cookie)
        with self.lock:
            self._prune()
            entry = self.sessions.get(session_id)
        if entry is not None:
            account = self._account()
            if account.handle == entry.handle and account.generation == entry.generation:
                return account
        raise Problem("Sign in to this business.", 401)

    def _set(self, reply: JSONResponse, name: str, value: str, seconds: int) -> None:
        reply.set_cookie(
            name,
            value,
            max_age=seconds,
            path="/",
            secure=self.site.mode != "preview",
            httponly=True,
            samesite="strict",
        )

    def _login(self, scope: Scope, account: owner.Owner) -> JSONResponse:
        token = secrets.token_urlsafe(32)
        with self.lock:
            self._prune()
            self.sessions.pop(cookie(scope, self.site.cookie), None)
            if len(self.sessions) >= 32:
                self.sessions.pop(next(iter(self.sessions)))
            self.sessions[token] = Session(
                account.handle, account.generation, time.monotonic() + SESSION_SECONDS
            )
        reply = JSONResponse({"signedIn": True})
        self._set(reply, self.site.cookie, token, SESSION_SECONDS)
        self._set(reply, self.key_cookie, "", 0)
        return reply

    def _logout(self, scope: Scope) -> JSONResponse:
        with self.lock:
            self.sessions.pop(cookie(scope, self.site.cookie), None)
            self.pending.pop(cookie(scope, self.key_cookie), None)
        reply = JSONResponse({"signedIn": False})
        self._set(reply, self.site.cookie, "", 0)
        self._set(reply, self.key_cookie, "", 0)
        return reply

    def _password(self, account: owner.Owner, value: str, address: str | None = None) -> None:
        self._limit(self.password_times, PASSWORD_ATTEMPTS)
        if not self.worker.acquire(blocking=False):
            raise Problem("Please try again in a moment.", 429)
        try:
            ok = owner.matches(account, value)
        finally:
            self.worker.release()
        if address is not None:
            try:
                allowed = owner.email_address(address) == account.email
            except Problem:
                allowed = False
            ok = ok and allowed
        if not ok:
            raise Problem("Check your email and password.", 401)

    def _start(
        self, scope: Scope, account: owner.Owner, registration: Registration | None
    ) -> JSONResponse:
        self._limit(self.challenge_times, 40)
        nonce = secrets.token_urlsafe(32)
        challenge = secrets.token_bytes(32)
        site = self.site
        if registration:
            self._password(account, registration.password)
            existing = owner.keys(self.store, account, site.hostname)
            if len(existing) >= owner.MAX_KEYS:
                raise Problem("Remove an unused passkey first.")
            options = options_to_json(
                generate_registration_options(
                    rp_id=site.hostname,
                    rp_name="Company Agents",
                    user_id=account.handle,
                    user_name=account.email,
                    challenge=challenge,
                    timeout=CHALLENGE_SECONDS * 1000,
                    authenticator_selection=AuthenticatorSelectionCriteria(
                        resident_key=ResidentKeyRequirement.REQUIRED,
                        require_resident_key=True,
                        user_verification=UserVerificationRequirement.REQUIRED,
                    ),
                    exclude_credentials=[
                        PublicKeyCredentialDescriptor(id=k.credential) for k in existing
                    ],
                )
            )
        else:
            options = options_to_json(
                generate_authentication_options(
                    rp_id=site.hostname,
                    challenge=challenge,
                    timeout=CHALLENGE_SECONDS * 1000,
                    user_verification=UserVerificationRequirement.REQUIRED,
                )
            )
        with self.lock:
            self._prune()
            self.pending.pop(cookie(scope, self.key_cookie), None)
            self.pending[nonce] = Challenge(
                challenge,
                cookie(scope, site.cookie) if registration else None,
                account.handle,
                account.generation,
                time.monotonic() + CHALLENGE_SECONDS,
                registration.name if registration else None,
            )
        reply = JSONResponse(json.loads(options))
        self._set(reply, self.key_cookie, nonce, CHALLENGE_SECONDS)
        return reply

    def _finish(
        self, scope: Scope, account: owner.Owner, credential: Json, *, enroll: bool
    ) -> JSONResponse:
        site = self.site
        with self.lock:
            self._prune()
            challenge = self.pending.pop(cookie(scope, self.key_cookie), None)
        if (
            not challenge
            or (challenge.label is not None) != enroll
            or challenge.handle != account.handle
            or challenge.generation != account.generation
            or (enroll and challenge.session != cookie(scope, site.cookie))
        ):
            raise Problem("Start a fresh passkey request.", 401)
        try:
            if enroll:
                created = parse_registration_credential_json(credential)
                _check_client(created.response.client_data_json)
                registration = verify_registration_response(
                    credential=created,
                    expected_challenge=challenge.value,
                    expected_origin=site.origin,
                    expected_rp_id=site.hostname,
                    require_user_verification=True,
                    require_user_presence=True,
                )
                owner.register(
                    self.store,
                    account,
                    site.hostname,
                    owner.Passkey(
                        secrets.token_hex(12),
                        challenge.label or "Passkey",
                        registration.credential_id,
                        registration.credential_public_key,
                        registration.sign_count,
                    ),
                )
                response = JSONResponse({"registered": True})
                self._set(response, self.key_cookie, "", 0)
                return response
            attempt = parse_authentication_credential_json(credential)
            _check_client(attempt.response.client_data_json)
            record = next(
                (
                    k
                    for k in owner.keys(self.store, account, site.hostname)
                    if k.credential == attempt.raw_id
                ),
                None,
            )
            if record is None or attempt.response.user_handle != account.handle:
                raise Problem("Use a passkey for this account.", 401)
            verification = verify_authentication_response(
                credential=attempt,
                expected_challenge=challenge.value,
                expected_origin=site.origin,
                expected_rp_id=site.hostname,
                credential_public_key=record.public_key,
                credential_current_sign_count=record.counter,
                require_user_verification=True,
            )
            owner.advance(self.store, account, site.hostname, record, verification.new_sign_count)
            return self._login(scope, account)
        except Problem:
            raise
        except (
            WebAuthnException,
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            AttributeError,
            OverflowError,
            UnicodeError,
        ):
            raise Problem("The passkey could not be verified. Try again.", 401) from None

    def status(self, request: Request) -> Json:
        if self.setup_done is not None:
            return {
                "signedIn": False,
                "setupOnly": True,
                "business": self.store.read().config.business.domain,
            }
        try:
            account = self.authenticated(request.scope)
        except Problem:
            return {"signedIn": False}
        return {
            "signedIn": True,
            "email": account.email,
            "passkeys": [
                {"id": key.id, "name": key.label}
                for key in owner.keys(self.store, account, self.site.hostname)
            ],
        }

    def action(self, request: Request, operation: str, fields: Json) -> JSONResponse:
        scope = request.scope
        if operation == "enroll":
            token = fields.pop("invite", None)
            with self.lock:
                if (
                    not isinstance(token, str)
                    or not self.enrollment
                    or time.monotonic() >= self.enroll_until
                    or not secrets.compare_digest(token.encode(), self.enrollment.encode())
                ):
                    raise Problem(
                        "Open admin access again on the host. This setup link is no longer valid.", 403
                    )
                credentials = Credentials.model_validate(fields)
                account = owner.create(self.store, credentials.email, credentials.password)
                self.enrollment = None
                if self.setup_done is not None:
                    self.setup_done.set()
                    return JSONResponse({"signedIn": False, "created": True})
                return self._login(scope, account)
        if self.setup_done is not None:
            raise Problem("This page is for first-time setup only.", 403)
        if operation == "logout" and not fields:
            return self._logout(scope)
        account = self._account() if operation in PUBLIC_POST else self.authenticated(scope)
        if operation == "login":
            login = Credentials.model_validate(fields)
            self._password(account, login.password, login.email)
            return self._login(scope, account)
        if operation == "authenticate" and not fields:
            return self._start(scope, account, None)
        if operation == "register":
            return self._start(scope, account, Registration.model_validate(fields))
        if operation in ("register-finish", "authenticate-finish"):
            return self._finish(
                scope,
                account,
                Finish.model_validate(fields).credential,
                enroll=operation == "register-finish",
            )
        if operation == "revoke":
            remove = Removal.model_validate(fields)
            self._password(account, remove.password)
            owner.revoke(self.store, account, self.site.hostname, remove.id)
            return self._logout(scope)
        raise Problem("Choose a supported sign-in action.", 404)
