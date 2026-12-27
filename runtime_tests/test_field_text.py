"""Verify language suggestions without provider calls or a running company backend."""

import json
import tempfile
import unittest
from pathlib import Path

from company_runtime import dialogue, field_text, language, runtime
from company_runtime.models import Business, Config, Connected, ConnectedField, Intake, Problem
from company_runtime.storage import STATE, private_dir
from company_runtime.store import Store

COUNT = {"key": "count", "label": "Quantity", "format": "quantity", "example": "2"}
BRANCH = {
    "key": "city",
    "label": "City",
    "example": "MI",
    "choices": ["MI", "TO", "York", "New York"],
    "aliases": {"Milan": "MI", "Milano": "MI", "Turin": "TO", "Torino": "TO"},
}
DATES = [
    {"key": key, "format": "date", "example": "2027-05-04", "label": key.title()}
    for key in ("start", "end")
]
ITEM = {
    "key": "item",
    "label": "Product",
    "example": "Model 4",
    "choices": ["Model 4", "Other"],
    "aliases": {"dispositivo": "Model 4"},
}


def operation(*fields):
    return Connected.model_validate(
        {
            "kind": "connected",
            "id": "quote",
            "name": "Request a quote",
            "enabled": True,
            "description": "Calculate a price.",
            "connector": "desk",
            "mode": "action",
            "build": "b" * 64,
            "fields": list(fields),
            "outputs": ["total"],
        }
    )


class Verification(unittest.TestCase):
    def test_choice_mapping_is_only_for_verifiable_text(self):
        cap = operation(COUNT, BRANCH)
        for text, city, expected in (
            ("Mi servono due", "MI", {}),
            ("I want to rent two", "TO", {}),
            ("I want to rent two in Milano", "Milan", {"city": "MI"}),
            ("Mi servono due a Torino", "Torino", {"city": "TO"}),
            ("Two in MI", "MI", {"city": "MI"}),
            ("Two in MI or TO", "MI", {}),
            ("Two in New York", "York", {}),
            ("Two in New York", "New York", {"city": "New York"}),
            ("Two in London", "MI", {}),
        ):
            with self.subTest(text=text):
                self.assertEqual(field_text.extract(cap, text, {"city": city})[0], expected)
        self.assertEqual(dialogue.short_answer(cap, {}, "Milano"), {"city": "MI"})
        self.assertEqual(dialogue.short_answer(cap, {}, "city: Turin"), {"city": "TO"})
        self.assertEqual(dialogue.short_answer(cap, {}, "mi"), {"city": "MI"})
        self.assertNotIn("Milano", json.dumps(language.manifest([cap])))
        with self.assertRaises(Problem):
            runtime.connected_inputs(cap, {"city": "Milano"})
        self.assertEqual(runtime.connected_inputs(cap, {"city": "MI"}), {"city": "MI"})

    def test_ambiguous_or_unreviewed_aliases_are_rejected(self):
        for aliases in (
            {"Milan": "Rome"},
            {"Milan": "MI", "milan": "TO"},
            {"Mi": "MI"},
            {" Milan": "MI"},
            {"City  centre": "MI"},
            {"OK-" + "a" * 16: "MI"},
        ):
            with self.subTest(aliases=aliases), self.assertRaises(ValueError):
                ConnectedField.model_validate({**BRANCH, "aliases": aliases})
        with self.assertRaises(ValueError):
            ConnectedField.model_validate({**COUNT, "choices": ["2"], "aliases": {"two": "2"}})
        self.assertNotIn("aliases", ConnectedField.model_validate(COUNT).model_dump())

    def test_dont_take_a_number_out_of_a_date_price_range_time_or_product_name(self):
        cap = operation(COUNT, ITEM)
        for bad, value in (
            ("2–4", "4"),
            ("2 – 4", "2"),
            ("31 April 2027", "2027"),
            ("May 4", "4"),
            ("May 4th, 2027", "2027"),
            ("2027-02-15", "2027"),
            ("4 maggio 2027", "4"),
            ("3 pm", "3"),
            ("alle 20", "20"),
            ("15:30", "15"),
            ("15:30", "30"),
            ("one hundred", "1"),
            ("twenty one", "1"),
            ("payment due in Paris", "2"),
            ("Sei a Torino?", "6"),
            ("Model 4", "4"),
            ("4K", "4"),
            ("2 days", "2"),
            ("due giorni", "2"),
            ("2.50", "2"),
            ("2,50", "50"),
            ("€ 12", "12"),
            ("2 EUR", "2"),
            ("-2", "2"),
            ("one or two", "2"),
            ("two", "1"),
            ("1/2", "2"),
            ("3%", "3"),
        ):
            with self.subTest(bad=bad, value=value):
                self.assertEqual(field_text.extract(cap, bad, {"count": value})[0], {})

    def test_verify_counts_with_context_and_restricted_choices(self):
        cap = operation({**COUNT, "choices": ["1", "2", "10"]}, ITEM)
        numeric_code = operation(COUNT, {**ITEM, "choices": ["0", "1"], "example": "0", "aliases": {}})
        self.assertEqual(dialogue.short_answer(numeric_code, {}, "0"), {"item": "0"})
        for text, value in (
            ("10 Model 4", "10"),
            ("two Model 4", "2"),
            ("due dispositivi per 4 giorni", "2"),
            ("from 4 to 7 May 2027, two", "2"),
            ("qty: 2", "2"),
            ("un solo dispositivo", "1"),
        ):
            with self.subTest(text=text):
                found = field_text.extract(cap, text, {"count": value})[0]
                self.assertEqual(found, {"count": value})
                self.assertEqual(runtime.connected_inputs(cap, found), found)
        for answer in ("un solo", "una sola", "quantity: una", "just one"):
            self.assertEqual(dialogue.short_answer(cap, {}, answer), {"count": "1"})

    def test_only_explicit_dates_can_be_normalized(self):
        cap = operation(*DATES)
        both = {"start": "2027-05-04", "end": "2027-05-09"}
        for text in (
            "Dal 4 al 9 maggio 2027",
            "May 4-9, 2027",
            "4 through 9 May 2027",
            "From 2027-05-04 to 2027-05-09",
            "4 May 2027 to 9 May 2027",
        ):
            with self.subTest(text=text):
                self.assertEqual(field_text.extract(cap, text, both)[0], both)
                self.assertTrue(dialogue.covers_reply(cap, text, both, {}))
        for bad in (
            "4–9 May",
            "9–4 May 2027",
            "May 4 to 32, 2027",
            "4 Aprıl 2027",
            "4 ſeptember 2027",
            "tomorrow",
        ):
            self.assertEqual(field_text.extract(cap, bad, both)[0], {})
        repeated = {"start": "2027-05-04", "end": "2027-05-04"}
        self.assertEqual(field_text.extract(cap, "4 May 2027", repeated)[0], {})
        for answer in ("il 4 maggio 2027", "on May 4, 2027"):
            self.assertEqual(dialogue.short_answer(cap, both, answer), ["start", "end"])
            self.assertEqual(
                dialogue.short_answer(cap, {"end": both["end"]}, answer), {"start": both["start"]}
            )

    def test_calendar_examples_for_english_and_italian_customers(self):
        cap = operation(*DATES)
        for day, phrase in (
            (9, "May 9 to 11, 2027"),
            (9, "dal 9 all’11 maggio 2027"),
            (8, "dall'8 all'11 maggio 2027"),
        ):
            expected = {"start": f"2027-05-{day:02d}", "end": "2027-05-11"}
            self.assertTrue(dialogue.covers_reply(cap, phrase, expected, {}))

    def test_literal_notes_keep_the_customers_words(self):
        cap = operation(*DATES, {"key": "note", "label": "Notes", "example": "Outside"})
        text = "Pickup May 4, 2027"
        self.assertEqual(field_text.extract(cap, text, {"note": text})[0], {"note": text})
        for phrase, invented in ((text, "Pickup 2027-05-04"), ("dal 3 al 4 maggio 2027", "to")):
            self.assertEqual(field_text.extract(cap, phrase, {"note": invented})[0], {})
        self.assertEqual(field_text.extract(cap, text, {"note": text, "start": "2027-05-04"})[0], {})

    def test_private_codes_are_never_staff_fields(self):
        cap = Intake.model_validate(
            {
                "kind": "intake",
                "id": "request_rental",
                "name": "Rental",
                "description": "Request a rental.",
                "fields": [{"key": "item", "label": "Item", "example": "Projector"}],
            }
        )
        for prefix, length in (("OK-", 16), ("op_", 40), ("req_", 40), ("draft_", 48), ("cnv_", 48)):
            value = "Item " + prefix + "a" * length
            self.assertEqual(dialogue.short_answer(cap, {}, "item: " + value), ["item"])
            with self.assertRaises(Problem):
                runtime.intake_inputs(cap, {"item": value})

    def test_repeated_option_is_safe_but_an_unexplained_change_blocks_reuse(self):
        cap = operation(COUNT, ITEM, BRANCH, *DATES)
        prior = {"count": "2", "item": "Model 4", "city": "MI"}
        edit = (
            "Rettifico il preventivo, mi serve un solo dispositivo. Lascia invariate le date e la sede."
        )
        self.assertTrue(dialogue.covers_reply(cap, edit, {"count": "1"}, prior))
        for text in ("One Other", "one in Turin", "not one", "one next week", "one for €4"):
            self.assertFalse(dialogue.covers_reply(cap, text, {"count": "1"}, prior))
        self.assertTrue(dialogue.covers_reply(cap, "one in Turin", {"count": "1", "city": "TO"}, prior))

    def test_code_in_a_correction_is_not_a_connecting_word(self):
        cap = operation(COUNT, BRANCH)
        prior = {"count": "2", "city": "MI"}
        for text in ("Mi servono quattro a TO", "4 in TO"):
            self.assertFalse(dialogue.covers_reply(cap, text, {"count": "4"}, prior))
            self.assertTrue(dialogue.covers_reply(cap, text, {"count": "4", "city": "TO"}, prior))
        for text in ("Mi servono quattro a to", "4 in To", "Mi servono quattro per to", "4, To"):
            self.assertFalse(dialogue.covers_reply(cap, text, {"count": "4"}, prior))
        self.assertTrue(dialogue.covers_reply(cap, "Mi servono quattro", {"count": "4"}, prior))
        for text in (
            "What would those cost in MI?",
            "What would those cost in mi?",
            "What would those cost for mi?",
            "Preventivo per quelle, una",
        ):
            self.assertFalse(dialogue.refers_back(cap, text, {}))
        for text in ("How much are those?", "Mi fai un preventivo per gli stessi?"):
            self.assertTrue(dialogue.refers_back(cap, text, {}))
        self.assertTrue(dialogue.refers_back(cap, "What would those cost in MI?", {"city": "MI"}))

    def test_model_cannot_turn_a_negation_into_an_offer(self):
        private_dir(STATE)
        folder = tempfile.TemporaryDirectory(dir=STATE)
        self.addCleanup(folder.cleanup)
        store = Store("example", Path(folder.name) / "workspaces")
        store._initialize(
            Config(
                business=Business(name="Example", domain="test.example", runtime_host="test.example"),
                capabilities=[operation(COUNT, BRANCH)],
            )
        )
        raw = json.dumps({"tool": "quote", "inputs": {"count": "2", "city": "MI"}})
        for question in (
            "Do not book two in Milan",
            "Non prenotare due a Milano",
            "Don't book 2 in Milan",
        ):
            result = language._preview(store, store.read().revision, question, raw, route_only=True)
            self.assertEqual(result["status"], "needs_details")
            self.assertNotIn("tool", result)
