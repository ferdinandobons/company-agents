"""A small, opt-in client for DeepSeek. Application code must authorize every action."""

from __future__ import annotations

import getpass
import http.client
import json
import os
import re
import ssl
import sys
import warnings
from typing import Any

HOST = "api.deepseek.com"
MODEL = "deepseek-flash"
MAX_OUTPUT = 384
DEFAULT_CALLS = 6
DEFAULT_LOCAL_CALLS = 1000
MAX_CALLS = 100000


class Unavailable(Exception):
    """Only operator-safe messages should reach the terminal."""


def key_from_terminal() -> str:
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        if not sys.stdin.isatty():
            raise Unavailable("Use an interactive terminal or configure DEEPSEEK_API_KEY.")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                key = getpass.getpass("DeepSeek API key (hidden, this session only): ")
        except (getpass.GetPassWarning, EOFError, OSError):
            raise Unavailable("A private terminal is required for key entry.") from None
    return validate_key(key)


def validate_key(key: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9._-]{16,256}", key):
        raise Unavailable("Check the API key format.")
    return key


def unique_object(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("Duplicate JSON field.")
        result[key] = value
    return result


def decode(text: str | bytes) -> Any:
    return json.loads(text, object_pairs_hook=unique_object)


class Provider:
    """Return one bounded JSON choice. The application owns the tools and all writes."""

    name: str
    remote: bool

    def __init__(self, name: str, *, remote: bool) -> None:
        self.name = name
        self.remote = remote
        self.calls = 0
        self.usage: list[dict[str, int]] = []

    def _request(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        raise NotImplementedError

    def check_model(self) -> None:
        entries = self._request().get("data")
        if not isinstance(entries, list) or not any(
            isinstance(item, dict) and item.get("id") == self.name for item in entries
        ):
            raise Unavailable("The model is unavailable on the chosen service. Check the model name.")

    def complete(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.name,
            "messages": messages,
            "stream": False,
            "temperature": 0,
            "max_tokens": MAX_OUTPUT,
            "response_format": {"type": "json_object"},
        }
        if self.remote:
            payload["thinking"] = {"type": "disabled"}
        self.calls += 1
        result = self._request(payload)
        if result.get("model") != self.name:
            raise Unavailable("The provider returned an unexpected model name.")
        usage = result.get("usage")
        if not isinstance(usage, dict):
            raise Unavailable("The provider did not return token counts.")
        input_tokens, output_tokens = usage.get("prompt_tokens"), usage.get("completion_tokens")
        cached = usage.get("prompt_cache_hit_tokens", 0)
        if (
            type(input_tokens) is not int
            or type(output_tokens) is not int
            or type(cached) is not int
            or not 0 <= cached <= input_tokens
            or not 0 <= output_tokens <= MAX_OUTPUT
        ):
            raise Unavailable("Unexpected token counts.")
        self.usage[:] = [{"input": input_tokens, "cached": cached, "output": output_tokens}]
        choices = result.get("choices")
        if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
            raise Unavailable("Expected a single response.")
        choice = choices[0]
        if choice.get("finish_reason") != "stop" or not isinstance(choice.get("message"), dict):
            raise Unavailable("The model response was incomplete.")
        return result


class DeepSeek(Provider):
    """No automatic retries, redirects, model switches or alternate hosts."""

    def __init__(self, key: str) -> None:
        super().__init__(MODEL, remote=True)
        self._key = key

    def _request(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        data = None if payload is None else json.dumps(payload, allow_nan=False).encode()
        if data and (len(data) > 8000 or self._key.encode() in data):
            raise Unavailable("The request failed the input checks.")
        conn = http.client.HTTPSConnection(HOST, timeout=25, context=ssl.create_default_context())
        try:
            headers = {"Authorization": "Bearer " + self._key, "Content-Type": "application/json"}
            conn.request(
                "GET" if data is None else "POST",
                "/models" if data is None else "/chat/completions",
                body=data,
                headers=headers,
            )
            response = conn.getresponse()
            if response.status != 200:
                errors = {
                    401: "Check the API key.",
                    402: "Check the prepaid balance.",
                    429: "The service is rate limited.",
                }
                reason = errors.get(response.status, "The request was not completed.")
                raise Unavailable(f"DeepSeek HTTP {response.status}. {reason}")
            raw = response.read(65537)
            if len(raw) > 65536:
                raise Unavailable("Model response too large.")
            result = decode(raw)
            if not isinstance(result, dict):
                raise Unavailable("Unexpected DeepSeek response.")
            return result
        except (OSError, ValueError, http.client.HTTPException, RecursionError):
            raise Unavailable("The verified HTTPS request or JSON response failed.") from None
        finally:
            conn.close()


class Local(Provider):
    """OpenAI-compatible models on the operator's loopback interface only."""

    def __init__(self, name: str, port: int) -> None:
        if (
            not 1 <= port <= 65535
            or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_./:-]{0,126}", name)
            or "://" in name
        ):
            raise Unavailable("Choose a local model name and a valid port.")
        super().__init__(name, remote=False)
        self.port = port

    def _request(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=25)
        try:
            data = json.dumps(payload, allow_nan=False).encode() if payload is not None else None
            conn.request(
                "POST" if data else "GET",
                "/v1/chat/completions" if data else "/v1/models",
                body=data,
                headers={"Content-Type": "application/json"},
            )
            response = conn.getresponse()
            raw = response.read(65537)
            if response.status != 200 or len(raw) > 65536:
                raise Unavailable("Check the local model server and its JSON response.")
            doc = decode(raw)
            if not isinstance(doc, dict):
                raise Unavailable("Expected a JSON object from the local model.")
            return doc
        except (OSError, ValueError, RecursionError, http.client.HTTPException):
            raise Unavailable("Start your local model server and check its port.") from None
        finally:
            conn.close()
