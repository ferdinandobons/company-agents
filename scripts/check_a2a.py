"""Optional interoperability test using the upstream A2A Python client on loopback only.

Run ./companyagents install first. The SDK belongs in a separate development environment.
"""

from __future__ import annotations

import asyncio
import json
import os
import selectors
import subprocess
import tempfile
import uuid
from pathlib import Path

import httpx
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.types import SendMessageRequest
from google.protobuf.json_format import MessageToDict, ParseDict

ROOT = Path(__file__).resolve().parents[1]


def message(part: dict, context: str | None = None) -> SendMessageRequest:
    entry = {"messageId": str(uuid.uuid4()), "role": "ROLE_USER", "parts": [part]}
    if context:
        entry["contextId"] = context
    return ParseDict({"message": entry}, SendMessageRequest())


async def exercise(address: str, prefix: str) -> None:
    url = httpx.URL(address)
    assert url.scheme == "http" and url.host == "127.0.0.1" and url.port
    seen = []

    async def record(request: httpx.Request) -> None:
        assert str(request.url).startswith(address + "/")
        if request.method == "POST":
            seen.append(request.url.path)

    async with httpx.AsyncClient(
        trust_env=False, event_hooks={"request": [record]}, timeout=8.0
    ) as http:
        path = prefix + "/agent-card.json" if prefix != "/agent" else "/.well-known/agent-card.json"
        resolver = A2ACardResolver(http, base_url=address, agent_card_path=path)
        async with asyncio.timeout(10):
            while True:
                try:
                    (await http.get(address + prefix + "/tools")).raise_for_status()
                    break
                except httpx.ConnectError:
                    await asyncio.sleep(0.1)
            card = await resolver.get_agent_card()
        assert card.documentation_url == address + prefix
        default = ClientFactory(ClientConfig(httpx_client=http)).create(card)
        rest = ClientFactory(
            ClientConfig(httpx_client=http, supported_protocol_bindings=["HTTP+JSON"])
        ).create(card)

        async def send(client, request):
            events = [MessageToDict(event) async for event in client.send_message(request)]
            assert len(events) == 1
            return events[0]["message"]

        first = await send(default, message({"data": {"tool": "opening_hours", "inputs": {}}}))
        assert first["metadata"]["status"] == "answered"
        fixture = json.loads((ROOT / "examples/company.json").read_text())
        hours = next(t for t in fixture["tasks"] if t["template"] == "opening_hours")
        assert first["parts"][0]["text"] == hours["answer"]
        draft = await send(
            rest,
            message({"data": {"tool": "leave_message", "inputs": {"message": "Do you deliver?"}}}),
        )
        assert draft["metadata"]["status"] == "awaiting_confirmation"
        confirmation = message(
            {"text": "Confirm " + draft["metadata"]["confirmation"]}, draft["contextId"]
        )
        receipt = await send(default, confirmation)
        assert receipt["metadata"]["status"] == "pending"
        assert receipt["metadata"]["reference"].startswith("req_")
        assert receipt == await send(rest, confirmation)
        assert seen == [prefix + path for path in ("/rpc", "/message:send") * 2]


def check(home: str, department: bool) -> None:
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("COMPANY_AGENT_", "AWS_", "DEEPSEEK_", "PYTHON"))
    }
    env.update(
        COMPANY_AGENT_HOME=home, COMPANY_AGENT_SERVICE_MODE="1", UV_OFFLINE="1", OTEL_SDK_DISABLED="true"
    )
    command = [str(ROOT / "companyagents")]

    def run(*args):
        return json.loads(subprocess.check_output([*command, *args], env=env, cwd=ROOT, timeout=30))

    proposal = run("setup", "examples/company.json")
    command.extend(["-w", proposal["workspace"]])
    review = run("review", proposal["request"])
    assert review["version"] == proposal["version"]
    run("decide", proposal["request"], "approve", "--version", str(proposal["version"]))
    prefix = "/agent/sales" if department else "/agent"
    options = ["--agent-path", "sales"] if department else []
    with subprocess.Popen(
        [
            *command,
            "gateway",
            "--port",
            "0",
            "--expose",
            "opening_hours",
            "--expose",
            "leave_message",
            "--accept-requests",
            *options,
        ],
        env=env,
        cwd=ROOT,
        stdout=subprocess.PIPE,
    ) as process:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                if not selector.select(timeout=20):
                    raise TimeoutError("The gateway did not start.")
                info = json.loads(process.stdout.readline())
            asyncio.run(exercise(info["listener"], prefix))
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
    assert run("status")["staff_requests"] == 1
    print(f"{prefix} passed. The upstream client used both transports and saved one request.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run this check with assertions enabled.")
    os.umask(0o077)
    for child in (False, True):
        with tempfile.TemporaryDirectory(prefix="company-a2a-") as folder:
            check(str(Path(folder).resolve()), child)
