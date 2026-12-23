"""A local owner, separate from exported business settings, requests and model inputs."""

from __future__ import annotations

import fcntl
import getpass
import os
import secrets
import sqlite3
import stat
import sys
import unicodedata
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from argon2.low_level import Type
from email_validator import EmailNotValidError, validate_email

import company_agent as planner

from .models import Business, Json, Problem
from .store import Store, latest

PASSWORD = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=1, type=Type.ID)
MAX_KEYS = 8


@dataclass(frozen=True)
class Owner:
    handle: bytes = field(repr=False)
    email: str
    password_hash: str = field(repr=False)
    domain: str
    generation: int


@dataclass(frozen=True)
class Passkey:
    id: str
    label: str
    credential: bytes = field(repr=False)
    public_key: bytes = field(repr=False)
    counter: int


def hostname(business: Business) -> str:
    try:
        host = planner.hostname("admin." + business.domain)
    except ValueError:
        raise Problem("Choose a shorter domain for the admin address.") from None
    if host == business.runtime_host:
        raise Problem("Reserve the admin host for the dashboard. Choose a different agent host.")
    return host


def email_address(raw: str) -> str:
    if not isinstance(raw, str) or len(raw) > 254:
        raise Problem("Enter a valid admin email.")
    try:
        return validate_email(
            raw.strip(), check_deliverability=False, allow_smtputf8=False
        ).normalized.casefold()
    except EmailNotValidError:
        raise Problem("Enter a valid admin email.") from None


def password(value: str) -> str:
    if not isinstance(value, str) or len(value) > 256:
        raise Problem("Use a password of 15 to 128 characters.")
    value = unicodedata.normalize("NFC", value)
    if (
        not 15 <= len(value) <= 128
        or not value.strip()
        or any(unicodedata.category(c) in ("Cc", "Cs") for c in value)
    ):
        raise Problem("Use a password of 15 to 128 characters.")
    return value


def matches(account: Owner, provided: str) -> bool:
    try:
        return PASSWORD.verify(account.password_hash, password(provided))
    except (VerificationError, InvalidHashError, Problem):
        return False


def _current(db: sqlite3.Connection) -> Owner | None:
    if not db.execute(
        "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='admin_owner'"
    ).fetchone():
        return None
    row = db.execute(
        "SELECT handle,email,password_hash,domain,generation FROM admin_owner WHERE id=1"
    ).fetchone()
    return Owner(*row) if row else None


def read(store: Store) -> Owner | None:
    with store.connect() as db:
        return _current(db)


def valid(db: sqlite3.Connection, expected: Owner) -> None:
    if _current(db) != expected:
        raise Problem("Sign in again.", 401)


def create(store: Store, email: str, secret: str, *, replace: bool = False) -> Owner:
    """Only callable from an authenticated local launcher, or the host's terminal."""
    address = email_address(email)
    value = password(secret)
    if (
        len(set(value.casefold())) < 5
        or value.casefold() == address
        or value.casefold()
        in {
            "password123456789",
            "123456789012345",
            "1234567890123456",
            "qwertyuiopasdfgh",
            "passwordpassword",
            "letmeinletmeinletmein",
        }
    ):
        raise Problem("Use a less predictable password or let your password manager create one.")
    # Run the expensive hash outside a write transaction. Recheck the owner inside it.
    previous = read(store)
    if previous is not None and not replace:
        raise Problem("An admin already exists. Sign in or reset access from the host.", 409)
    encoded = PASSWORD.hash(value)
    with store.connect(write=True) as db:
        if _current(db) != previous:
            raise Problem("Admin settings changed. Refresh first.", 409)
        business = latest(db, store.key).config.business
        hostname(business)
        db.execute("""CREATE TABLE IF NOT EXISTS admin_owner(
            id INTEGER PRIMARY KEY CHECK(id=1), handle BLOB NOT NULL UNIQUE,
            email TEXT NOT NULL, password_hash TEXT NOT NULL, domain TEXT NOT NULL,
            generation INTEGER NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS admin_passkeys(
            id TEXT PRIMARY KEY, site TEXT NOT NULL, credential BLOB UNIQUE NOT NULL, label TEXT NOT NULL,
            public_key BLOB NOT NULL,counter INTEGER NOT NULL)""")
        db.execute("DELETE FROM admin_passkeys")
        result = Owner(secrets.token_bytes(32), address, encoded, business.domain, 1)
        db.execute(
            "INSERT OR REPLACE INTO admin_owner VALUES (1,?,?,?,?,?)",
            (result.handle, result.email, result.password_hash, result.domain, result.generation),
        )
        return result


def keys(store: Store, account: Owner, site: str) -> list[Passkey]:
    with store.connect() as db:
        valid(db, account)
        return [
            Passkey(*row)
            for row in db.execute(
                "SELECT id,label,credential,public_key,counter FROM admin_passkeys WHERE site=? ORDER BY rowid",
                (site,),
            )
        ]


def register(store: Store, account: Owner, site: str, record: Passkey) -> None:
    with store.connect(write=True) as db:
        valid(db, account)
        if (
            db.execute("SELECT count(*) FROM admin_passkeys WHERE site=?", (site,)).fetchone()[0]
            >= MAX_KEYS
        ):
            raise Problem("Remove an unused passkey before adding another.", 409)
        try:
            db.execute(
                "INSERT INTO admin_passkeys VALUES (?,?,?,?,?,?)",
                (record.id, site, record.credential, record.label, record.public_key, record.counter),
            )
        except sqlite3.IntegrityError:
            raise Problem("That passkey is already registered.", 409) from None


def advance(store: Store, account: Owner, site: str, record: Passkey, counter: int) -> None:
    with store.connect(write=True) as db:
        valid(db, account)
        changed = db.execute(
            "UPDATE admin_passkeys SET counter=? WHERE id=? AND site=? AND counter=?",
            (counter, record.id, site, record.counter),
        )
        if changed.rowcount != 1:
            raise Problem("Start a new sign-in.", 401)


def revoke(store: Store, account: Owner, site: str, key_id: str) -> None:
    with store.connect(write=True) as db:
        valid(db, account)
        if db.execute("DELETE FROM admin_passkeys WHERE id=? AND site=?", (key_id, site)).rowcount != 1:
            raise Problem("Passkey not found.", 404)
        db.execute("UPDATE admin_owner SET generation=generation+1 WHERE id=1")


@contextmanager
def advertise(store: Store, port: int) -> Iterator[None]:
    """Keep only a port number on disk. A process lock makes stale entries harmless."""
    path = store.folder / "admin-local.port"
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, "r+b") as info:
        meta = os.fstat(fd)
        if (
            not stat.S_ISREG(meta.st_mode)
            or meta.st_nlink != 1
            or meta.st_mode & 0o077
            or meta.st_uid != os.getuid()
        ):
            raise Problem("Keep the admin port file private and free of links.")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Problem(
                "Local admin is already running. Finish setup in its browser tab or stop the running admin process and try again."
            ) from None
        info.truncate(0)
        info.write(str(port).encode())
        info.flush()
        try:
            yield
        finally:
            info.truncate(0)


def local_address(store: Store) -> str | None:
    if not read(store):
        return None
    try:
        fd = os.open(store.folder / "admin-local.port", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as info:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return None
            try:
                fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                port = int(info.read(6))
                if 1 <= port <= 65535:
                    return f"http://localhost:{port}/"
    except (OSError, ValueError):
        return None
    return None


def plan(store: Store) -> Json:
    business = store.read().config.business
    host = hostname(business)
    owner = read(store)
    configured = owner is not None and owner.domain == business.domain
    command = f"./companyagents -w {store.key} admin "
    return {
        "workspace": store.key,
        "origin": "https://" + host,
        "agent_host": business.runtime_host,
        "owner_set": configured,
        "published_by_command": False,
        "next": command + ("reset" if owner and not configured else "open"),
        "address_status": "proposed",
        "check_public_address": command + "check",
        "network": [
            "Point the admin hostname at your server.",
            "Serve the dashboard over HTTPS for that exact host.",
            "Register each passkey at the address where you will sign in.",
        ],
    }


def setup(store: Store, *, reset: bool = False) -> Json:
    if not sys.stdin.isatty():
        raise Problem("Open a private terminal to create the account or use Admin access on the host.")
    store.read()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            if (
                reset
                and input(
                    "Reset this workspace's password, sessions and passkeys? Enter its ID to confirm: "
                )
                != store.key
            ):
                raise Problem("Reset cancelled.")
            address = input("Admin email: ")
            secret = getpass.getpass("Password (hidden, at least 15 characters): ")
            if secret != getpass.getpass("Confirm password: "):
                raise Problem("The passwords did not match.")
            create(store, address, secret, replace=reset)
    except (getpass.GetPassWarning, EOFError, OSError, KeyboardInterrupt):
        raise Problem("Use a private terminal with hidden input.") from None
    return plan(store)
