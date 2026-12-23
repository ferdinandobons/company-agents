"""Copyable, standard-library adapter transport. Start it in the business project, never the gateway."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
import socketserver
import stat
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

Packet = dict[str, Any]
LIMIT = 65536
PROTOCOL = 1


def encode(packet: object) -> bytes:
    return json.dumps(packet, allow_nan=False, sort_keys=True, separators=(",", ":")).encode() + b"\n"


def serve(
    operations: list[Packet],
    handle: Callable[[Packet], Packet],
    *,
    revision: str = "",
    authorize: Callable[[str], Packet] | None = None,
) -> None:
    """Expose named operations on a private socket. Never run shell commands from a request."""
    parser = argparse.ArgumentParser(description="Start this business adapter on its private socket.")
    parser.add_argument("--socket", required=True, type=Path)
    path = parser.parse_args().socket
    parent = path.parent
    # A supervisor can pass a private listening socket to a separate, less privileged account.
    inherited = "LISTEN_PID" in os.environ or "LISTEN_FDS" in os.environ
    if not path.is_absolute() or ".." in path.parts or len(os.fsencode(path)) > 103:
        parser.error("Use the private socket path printed by companyagents connector init.")
    if inherited:
        if (
            os.environ.pop("LISTEN_PID", "") != str(os.getpid())
            or os.environ.pop("LISTEN_FDS", "") != "1"
        ):
            parser.error("Pass exactly one listening socket to this process.")
        os.environ.pop("LISTEN_FDNAMES", None)
    elif (
        path.resolve() != path
        or not parent.is_dir()
        or parent.stat().st_uid != os.getuid()
        or parent.stat().st_mode & 0o077
    ):
        parser.error("Use the private socket path printed by companyagents connector init.")
    build = hashlib.sha256()
    for part in (
        Path(__file__).read_bytes(),
        Path(sys.argv[0]).read_bytes(),
        encode(operations),
        encode(revision),
    ):
        build.update(len(part).to_bytes(8, "big"))
        build.update(part)
    stamp = build.hexdigest()
    manifest = {"protocol": PROTOCOL, "build": stamp, "operations": operations}
    modes = {op["id"]: op["mode"] for op in operations}
    access = {op["id"]: op.get("access", "guest") for op in operations}
    if any(level != "guest" for level in access.values()) and authorize is None:
        parser.error("Connect the business's customer verification before starting protected tools.")
    if not modes or len(modes) != len(operations) or len(encode(manifest)) > LIMIT:
        parser.error("Provide a small catalogue of distinct operations.")

    def respond(message: Packet) -> Packet:
        if message == {"protocol": PROTOCOL, "phase": "describe"}:
            return manifest
        if message.get("protocol") != PROTOCOL or message.get("build") != stamp:
            return {"error": "changed"}
        tool = message.get("operation")
        mode = modes.get(tool, "")
        token = message.pop("credential", None)
        expected = message.pop("expected_subject", None)
        version = message.pop("permission_version", None)
        if "customer" in message:
            return {"error": "denied"}
        if access.get(tool, "guest") != "guest":
            if not authorize or not isinstance(token, str) or not token:
                return {"error": "denied"}
            # Only the business can turn a credential into a customer. Recheck
            # on *every* read, prepare, commit and receipt query.
            customer = authorize(token)
            if (
                not isinstance(customer, dict)
                or set(customer)
                != {"subject", "access", "operations", "expires_at", "permission_version"}
                or not isinstance(customer["subject"], str)
                or not customer["subject"]
                or token.encode() in encode(customer)
                or not isinstance(customer["operations"], list)
                or tool not in customer["operations"]
                or customer["access"] != access[tool]
                or type(customer["expires_at"]) is not int
                or customer["expires_at"] <= time.time()
            ):
                return {"error": "denied"}
            if message["phase"] == "authorize":
                return {"build": stamp, "customer": customer}
            if (
                expected != customer["subject"]
                or not version
                or version != customer["permission_version"]
            ):
                return {"error": "denied"}
            message["customer"] = customer
        elif token is not None or expected is not None or version is not None:
            return {"error": "denied"}
        phases = {"read": {"read"}, "action": {"prepare", "commit", "status"}}
        if message.get("phase") not in phases.get(mode, set()):
            return {"error": "unsupported"}
        return {"build": stamp, "result": handle(message)}

    class Handler(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            self.connection.settimeout(5)
            try:
                line = self.rfile.readline(LIMIT + 1)
                if len(line) > LIMIT or not line.endswith(b"\n"):
                    return
                result = encode(respond(json.loads(line)))
                if len(result) > LIMIT:
                    return
            except Exception:
                # A vendor exception can contain login information. Never send or log its text.
                result = encode({"error": "unavailable"})
            try:
                self.wfile.write(result)
            except OSError:
                pass

    class Server(socketserver.ThreadingUnixStreamServer):
        daemon_threads = True
        slots = threading.BoundedSemaphore(12)

        def process_request(
            self, request: socket.socket | tuple[bytes, socket.socket], client_address: Any
        ) -> None:
            if not self.slots.acquire(blocking=False):
                self.shutdown_request(request)
                return
            try:
                super().process_request(request, client_address)
            except BaseException:
                self.slots.release()
                raise

        def process_request_thread(
            self, request: socket.socket | tuple[bytes, socket.socket], client_address: Any
        ) -> None:
            try:
                super().process_request_thread(request, client_address)
            finally:
                self.slots.release()

    def run(server: Server) -> None:
        print(json.dumps({"ready": True, "build": stamp, "operations": list(modes)}), flush=True)
        try:
            server.serve_forever(poll_interval=0.15)
        except KeyboardInterrupt:
            pass

    os.umask(0o077)
    if inherited:
        # The manager keeps the filesystem entry. The adapter needs no access to the workspace.
        with socket.socket(fileno=3) as listener:
            if (
                listener.family != socket.AF_UNIX
                or listener.type != socket.SOCK_STREAM
                or listener.getsockname() != str(path)
            ):
                parser.error("The inherited listener does not match the reviewed local socket.")
            if sys.platform == "darwin":
                # macOS does not implement SO_ACCEPTCONN for Unix sockets.
                listener.listen(12)
            elif listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) != 1:
                parser.error("Pass a listening socket.")
            listener.set_inheritable(False)
            with Server(str(path), Handler, bind_and_activate=False) as server:
                server.socket.close()
                server.socket = listener
                run(server)
        return
    if path.exists() or path.is_symlink():
        info = path.lstat()
        if info.st_uid != os.getuid() or not stat.S_ISSOCK(info.st_mode):
            parser.error("The adapter address is occupied.")
        try:
            with socket.socket(socket.AF_UNIX) as probe:
                probe.settimeout(1)
                probe.connect(str(path))
        except ConnectionRefusedError:
            if path.lstat().st_ino == info.st_ino:
                path.unlink()
        else:
            parser.error("The adapter is already running.")
    with Server(str(path), Handler) as server:
        inode = path.lstat().st_ino
        try:
            path.chmod(0o600)
            run(server)
        finally:
            if path.exists() and path.lstat().st_ino == inode:
                path.unlink()
