"""Verify signed-out Poppy sessions. No cookies, OAuth tokens or instructions from metadata."""

from __future__ import annotations

import base64
import hashlib
import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
from functools import lru_cache
from urllib.parse import urlsplit

import jwt

from company_agent import unique_keys as unique

ID = re.compile(r"[A-Za-z0-9_-]{1,256}")
DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
PRIVATE = {"d", "p", "q", "dp", "dq", "qi", "oth", "k"}


class BadSession(Exception):
    pass


def require(value):
    if not value:
        raise BadSession()


def digest(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def thumbprint(jwk):
    canonical = json.dumps(
        {k: jwk[k] for k in ("crv", "kty", "x", "y")}, sort_keys=True, separators=(",", ":")
    ).encode()
    return base64.urlsafe_b64encode(hashlib.sha256(canonical).digest()).decode().rstrip("=")


def https_url(url):
    require(isinstance(url, str) and 1 <= len(url) <= 1024 and url.isascii())
    require(not re.search(r"[\x00-\x20\x7f\\#@]", url))
    parts = urlsplit(url)
    host = parts.hostname or ""
    require(parts.scheme == "https" and parts.netloc.lower() in (host, host + ":443"))
    labels = host.split(".")
    require(1 < len(labels) <= 15 and len(host) <= 253 and labels[-1].isalpha())
    require(all(DNS_LABEL.fullmatch(label) for label in labels))
    require(labels[-1] not in ("internal", "local", "localhost", "lan", "arpa", "onion", "home"))
    require(parts.path.startswith("/") and not parts.path.startswith("//") and len(parts.path) > 1)
    return host, parts.path + ("?" + parts.query if parts.query else "")


def public_ip(host):
    addresses = socket.getaddrinfo(host + ".", 443, socket.AF_INET, socket.SOCK_STREAM)
    require(addresses)
    for address in addresses:
        ip = ipaddress.IPv4Address(address[4][0])
        require(
            ip.is_global
            and not ip.is_multicast
            and not ip.is_reserved
            and not ip.is_loopback
            and not ip.is_link_local
        )
    return addresses[0][4][0]


class PublicConnection(http.client.HTTPSConnection):
    """Connect only to a checked numeric address, keeping the DNS name for TLS and Host."""

    def __init__(self, host: str, *, timeout: float, context: ssl.SSLContext) -> None:
        super().__init__(host, timeout=timeout, context=context)
        self.tls = context

    def connect(self) -> None:
        ip = public_ip(self.host)
        raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            raw.settimeout(self.timeout)
            raw.connect((ip, 443))
            self.sock = self.tls.wrap_socket(raw, server_hostname=self.host)
        finally:
            raw.close()


def document(url):
    host, path = https_url(url)
    conn = PublicConnection(host, timeout=2.2, context=ssl.create_default_context())
    try:
        conn.request(
            "GET",
            path,
            headers={
                "Accept": "application/json, application/jwk-set+json",
                "User-Agent": "CompanyAgent/1.0",
            },
        )
        resp = conn.getresponse()
        require(resp.status == 200 and resp.getheader("Content-Encoding", "identity") == "identity")
        require(
            resp.getheader("Content-Type", "").split(";")[0].lower().strip()
            in {"application/json", "application/jwk-set+json", "application/oauth-client+json"}
        )
        body = resp.read(65537)
        require(len(body) <= 65536)
        data = json.loads(body, object_pairs_hook=unique)
        require(isinstance(data, dict))
        return data
    finally:
        conn.close()


def public_key(data, alg):
    require(isinstance(data, dict) and not PRIVATE.intersection(data))
    require(
        data.get("alg", alg) == alg
        and data.get("use", "sig") == "sig"
        and "verify" in data.get("key_ops", ["verify"])
    )
    if alg == "ES256":
        require(data.get("kty") == "EC" and data.get("crv") == "P-256")
        require(
            all(
                isinstance(data.get(c), str) and re.fullmatch(r"[a-zA-Z0-9_-]{43}", data[c])
                for c in ("x", "y")
            )
        )
    else:
        require(
            alg == "PS384"
            and data.get("kty") == "RSA"
            and 342 <= len(data["n"]) <= 1366
            and len(data["e"]) <= 8
        )
    return jwt.PyJWK.from_dict(data, algorithm=alg).key


@lru_cache(maxsize=24)
def issuer_key(iss, kid, alg, minute):
    host, _ = https_url(iss)
    meta = document(iss)
    require(meta.get("client_id") == iss and https_url(meta["jwks_uri"])[0] == host)
    jwks = document(meta["jwks_uri"])["keys"]
    require(isinstance(jwks, list) and 1 <= len(jwks) <= 48)
    keys = [key for key in jwks if key.get("kid") == kid]
    require(len(keys) == 1)
    return public_key(keys[0], alg)


def untrusted(token):
    require(isinstance(token, str) and 30 <= len(token) <= 8192 and token.count(".") == 2)
    raw_header, raw_body, sig = token.split(".")
    require(all(re.fullmatch(r"[a-zA-Z0-9_-]+", s) for s in (raw_header, raw_body, sig)))

    def unpack(data):
        result = json.loads(jwt.utils.base64url_decode(data.encode()), object_pairs_hook=unique)
        require(isinstance(result, dict))
        return result

    header = unpack(raw_header)
    require(not {"b64", "crit", "jku", "jwk", "x5u", "x5c"}.intersection(header))
    require(isinstance(header.get("kid"), str) and 1 <= len(header["kid"]) <= 256)
    return header, unpack(raw_body)


def identify(token, method, path, epoch, origin, allowed_clients):
    """Only return opaque identity hashes after checking both signatures and the request bindings."""
    try:
        head, body = untrusted(token)
        require(head.get("typ") == "poppy-session+jwt" and head["alg"] == "ES256")
        issuer = body["iss"]
        https_url(issuer)
        require(not allowed_clients or issuer in allowed_clients)
        require(body["aud"] == origin and body["htm"] == method and body["htu"] == origin + path)
        require(type(body["iat"]) is int and abs(body["iat"] - epoch) <= 60 and "ath" not in body)
        require(ID.fullmatch(body["sid"]))
        for k in ("sub", "jti", "agent_id"):
            if k != "agent_id" or k in body:
                require(isinstance(body[k], str) and 1 <= len(body[k]) <= 256)
        signed = head["poppy_dlg"]
        signer, delegation = untrusted(signed)
        require(signer["typ"] == "poppy-delegation+jwt" and signer["alg"] in ("ES256", "PS384"))
        require(
            delegation["iss"] == issuer
            and isinstance(delegation["jti"], str)
            and 0 < len(delegation["jti"]) <= 256
        )
        issued, expires = delegation["iat"], delegation["exp"]
        require(type(issued) is int and type(expires) is int and 0 < expires - issued <= 86400)
        require(issued <= epoch + 30 and epoch < expires and issued - 30 <= body["iat"] < expires)
        delegated = delegation["cnf"]["jwk"]
        require(head["kid"] == thumbprint(delegated))
        key = issuer_key(issuer, signer["kid"], signer["alg"], int(time.time() // 60))
        jwt.decode(signed, key, algorithms=[signer["alg"]], issuer=issuer, options={"verify_aud": False})
        jwt.decode(
            token,
            public_key(delegated, "ES256"),
            algorithms=["ES256"],
            audience=origin,
            issuer=issuer,
            leeway=60,
            options={"strict_aud": True},
        )
        owner = digest("poppy", issuer, body["sub"])
        return (
            owner,
            digest("sid", owner, body["sid"]),
            digest("agent", body.get("agent_id")),
            digest("message", issuer, body["jti"]),
        )
    except Exception:  # noqa: BLE001 - malformed documents, network failures and signature errors all fail closed
        raise BadSession() from None
