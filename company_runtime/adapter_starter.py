"""Fictional label printer. Run `python3 starter.py` for one offline check.

The sample has no server, accounts or real orders. Keep it as a test fixture.
In adapter.py, import serve from company_adapter. Define your approved operations
and a handle(message) function, then call serve(operations, handle) under a main guard.
Map the four phases below to your business API. See adapter.md for the contract.
The business system must store outcomes durably and check permissions on every call.
"""

from __future__ import annotations

import secrets
import sys
import threading
import time
from typing import Any

Packet = dict[str, Any]
COLOR = {"key": "color", "label": "Color", "example": "Blue", "choices": ["Blue", "Green"]}
COPIES = {"key": "copies", "label": "Copies", "example": "2", "format": "quantity"}
OPERATIONS: list[Packet] = [
    {
        "id": "label_stock",
        "name": "Sample label stock",
        "description": "Check the number of sample labels left in a color.",
        "mode": "read",
        "access": "guest",
        "fields": [COLOR],
        "outputs": ["available"],
    },
    {
        "id": "print_labels",
        "name": "Sample label order",
        "description": "Get a price for sample labels and confirm a fictional order.",
        "mode": "action",
        "access": "guest",
        "fields": [COLOR, COPIES],
        "outputs": ["color", "copies", "total_cents", "currency"],
        "memory": {
            "carry_from": {"label_stock": {"color": "color"}},
            "request_hours": 24,
            "request_fields": ["color", "copies"],
        },
    },
]


class SamplePress:
    """A tiny in-memory business system for tests. All records disappear on exit."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.stock = {"Blue": 3, "Green": 3}
        self.results: dict[str, tuple[Packet, Packet]] = {}
        self.quotes: dict[str, tuple[Packet, int]] = {}

    def terms(self, fields: Packet) -> Packet | None:
        color, number = fields["color"], fields["copies"]
        if set(fields) != {"color", "copies"} or color not in self.stock:
            raise ValueError("Check the sample order fields.")
        if number not in ("1", "2", "3") or int(number) > self.stock[color]:
            return None
        copies = int(number)
        return {"color": color, "copies": copies, "total_cents": 100 * copies, "currency": "EUR"}

    def quote(self, fields: Packet) -> Packet:
        terms = self.terms(fields)
        if terms is None:
            return {"status": "unavailable", "text": "No current sample quote.", "values": {}}
        # Two customers can ask for identical terms. A quote never reserves stock.
        offer = secrets.token_hex(16)
        expires = int(time.time()) + 600
        self.quotes[offer] = (terms.copy(), expires)
        copies, color = terms["copies"], terms["color"]
        return {
            "status": "offered",
            "offer_id": offer,
            "expires_at": expires,
            "text": f"Sample order of {copies} labels in {color} for EUR {copies}. No payment.",
            "values": terms,
        }

    def handle(self, message: Packet) -> Packet:
        # In a real adapter the backend owns the transaction, including duplicate protection.
        with self.lock:
            operation, phase = message["operation"], message["phase"]
            if (operation, phase) == ("label_stock", "read"):
                fields = message["inputs"]
                if set(fields) != {"color"} or fields["color"] not in self.stock:
                    raise ValueError("Choose a sample color.")
                left = self.stock[fields["color"]]
                return {
                    "status": "answered",
                    "text": f"{left} sample labels left.",
                    "values": {"available": left},
                }
            if operation != "print_labels":
                raise ValueError("Unknown operation.")
            if phase == "prepare":
                return self.quote(message["inputs"])
            key, offer = message["operation_id"], message["offer_id"]
            previous = self.results.get(key)
            if phase == "status":
                if previous and previous[1]["offer_id"] == offer:
                    return previous[1]
                return {"status": "verifying"}
            if phase != "commit":
                raise ValueError("Unknown phase.")
            fields = message["inputs"]
            if previous:
                if previous[0] != fields or previous[1]["offer_id"] != offer:
                    raise ValueError("This operation ID belongs to another request.")
                return {"status": "submitted"}
            terms = self.terms(fields)
            quoted = self.quotes.get(offer)
            receipt: Packet = {"operation_id": key, "offer_id": offer}
            if terms and quoted and terms == quoted[0] and time.time() < quoted[1]:
                del self.quotes[offer]
                self.stock[terms["color"]] -= terms["copies"]
                receipt.update(
                    status="confirmed",
                    text="Sample order saved.",
                    values=terms,
                    external_id=f"SAMPLE-{len(self.results) + 1}",
                )
            else:
                receipt.update(status="declined", text="Request a new sample quote.")
            self.results[key] = (fields.copy(), receipt)
            return {"status": "submitted"}


def check() -> None:
    press = SamplePress()
    read = {"operation": "label_stock", "phase": "read", "inputs": {"color": "Blue"}}
    before = press.handle(read)["values"]["available"]
    request = {"operation": "print_labels", "inputs": {"color": "Blue", "copies": "2"}}
    quote = press.handle({**request, "phase": "prepare"})
    if press.handle(read)["values"]["available"] != before:
        raise RuntimeError("The quote changed sample stock.")
    ids = {"operation_id": "sample-order", "offer_id": quote["offer_id"]}
    submit = {**request, **ids, "phase": "commit"}
    press.handle(submit)
    press.handle(submit)  # Simulate delivery of the same command twice.
    result = press.handle({"operation": "print_labels", "phase": "status", **ids})
    if result["status"] != "confirmed" or result["values"] != quote["values"]:
        raise RuntimeError("The receipt did not match the sample quote.")
    if press.handle(read)["values"]["available"] != before - 2 or len(press.results) != 1:
        raise RuntimeError("Expected exactly one sample order.")
    print(
        "Offline sample passed. Stock checked, quote unchanged, one fictional order after two deliveries."
    )


if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise SystemExit("Run python3 starter.py without arguments. This sample cannot serve customers.")
    check()
