"""Check what someone sees before approving, independent of the client transport."""

import unittest
from copy import deepcopy

from company_runtime.confirmation import summary
from company_runtime.models import Connected, ConnectedField


class CustomerSummary(unittest.TestCase):
    def setUp(self):
        self.cap = Connected(
            id="reserve",
            name="Reserve seats",
            kind="connected",
            description="Reserve seats at a workshop.",
            build="a" * 64,
            connector="lab",
            mode="action",
            fields=[
                ConnectedField(key="seats", label="Seats", format="quantity", example="2"),
                ConnectedField(key="location", label="Location", example="West"),
            ],
            outputs=["seats", "location", "total_cents", "currency", "refundable", "pickup_time"],
        )
        self.inputs = {"seats": "2", "location": "West"}

    def test_revised_amount_changed_condition_and_no_longer_listed_term(self):
        previous = {"currency": "EUR", "total_cents": 2400, "refundable": True, "pickup_time": "12:30"}
        values = {
            "location": "West",
            "seats": 2,
            "currency": "EUR",
            "total_cents": 2601,
            "refundable": False,
        }
        offer = {"text": "Pay on arrival.", "values": values, "offer_id": "private"}
        original = deepcopy((offer, previous, self.inputs))
        lines = summary(self.cap, self.inputs, offer=offer, previous=previous).splitlines()
        self.assertEqual(
            lines,
            [
                "Reserve seats",
                "Pay on arrival.",
                "",
                "Seats · 2",
                "Location · West",
                "",
                "Offer",
                "Total · EUR 26.01 (was EUR 24.00)",
                "Refundable · No (was Yes)",
                "Pickup time · No longer listed (was 12:30)",
            ],
        )
        self.assertEqual((offer, previous, self.inputs), original)

    def test_arbitrary_terms_and_different_offered_values_stay_visible(self):
        offer = {
            "text": "Collect in person.",
            "values": {
                "location": "East",
                "total_cents": 0,
                "refundable": False,
                "pickup_time": "09:15",
            },
        }
        preview = summary(self.cap, self.inputs, offer=offer)
        for field in (
            "Location · West",
            "Location · East",
            "Total cents · 0",
            "Refundable · No",
            "Pickup time · 09:15",
        ):
            self.assertIn(field, preview)
        self.assertNotIn("EUR", preview)

    def test_smaller_and_zero_totals_are_explicit_and_never_rounded(self):
        for total, formatted in (
            (0, "0.00"),
            (1, "0.01"),
            (-9, "-0.09"),
            (2**53 - 1, "90071992547409.91"),
        ):
            offer = {"text": "Current terms.", "values": {"total_cents": total, "currency": "USD"}}
            line = summary(self.cap, self.inputs, offer=offer)
            self.assertIn("Total · USD " + formatted, line)
