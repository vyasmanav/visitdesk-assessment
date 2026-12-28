import concurrent.futures
import json
from pathlib import Path
import tempfile
import unittest
import os
from visitdesk.store import Store, ROOT
from visitdesk.flow import build
from visitdesk.language import faq_answer, extract_rules

DAY = "2030-01-02"
CASES = json.loads((ROOT / "data/mock_calls.json").read_text(encoding="utf-8"))
EXPECTED = [
    "wrong_key",
    "no_answer",
    "human_review",
    "human_review",
    "human_review",
    "human_review",
    "human_review",
    "opt_out",
    "cancelled",
    "confirmed",
]


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.store.initialize(DAY)
        self.dispatch = build(self.store, os.getenv("VISITDESK_TEST_ENGINE", "text"))

    def tearDown(self):
        self.store.close()

    def test_assessment_cases(self):
        before = self.store.schedule(DAY)
        for index, (event, expected) in enumerate(zip(CASES, EXPECTED)):
            with self.subTest(case=event["title"]):
                doc = self.dispatch(event)
                self.assertEqual(doc["decision"]["outcome"], expected)
                self.assertTrue(doc["decision"]["reason"])
                self.assertEqual(
                    doc["decision"]["priority"], "urgent" if index == 5 else "normal"
                )
                if index < 8:
                    self.assertEqual(self.store.schedule(DAY), before)
                if index == 6:
                    self.assertIsNone(doc["faq"]["source"])
                if index == 8:
                    self.assertEqual(doc["decision"]["promoted"]["visit"], "W01")
                if index == 9:
                    self.assertEqual(doc["extracted"]["slot"], "16:00")
        self.assertEqual(len(self.store.audits()), 10)
        self.assertEqual(len(self.store.rows("SELECT * FROM handoffs")), 5)

    def test_opt_out_suppresses_next_contact(self):
        self.dispatch(CASES[7])
        doc = self.dispatch(dict(CASES[7], event_id="later", key="2"))
        self.assertEqual(doc["decision"]["outcome"], "suppressed")
        self.assertEqual(doc["transcript"], [])

    def test_idempotency_and_collision(self):
        self.assertEqual(self.dispatch(CASES[8]), self.dispatch(CASES[8]))
        with self.assertRaisesRegex(ValueError, "different input"):
            self.dispatch(dict(CASES[8], key="1"))
        self.assertEqual(len(self.store.audits()), 1)

    def test_supported_faq_resumes_details(self):
        event = dict(
            CASES[-1],
            reply="What is the inspection fee?",
            faq_reply="Fridge leaks; near Gate; 16:00",
        )
        doc = self.dispatch(event)
        self.assertEqual(doc["faq"]["source"], "F01")
        self.assertEqual(doc["decision"]["outcome"], "confirmed")
        self.assertIn("299", doc["faq"]["answer"])
        self.assertIsNone(faq_answer("How much will the repair cost?"))

    def test_reschedule_preserves_capacity(self):
        doc = self.dispatch(dict(CASES[4], reply="Fridge leaks; near Gate; 16:00"))
        self.assertEqual(doc["decision"]["outcome"], "rescheduled")
        self.assertEqual(doc["decision"]["promoted"]["visit"], "W02")
        sched = self.store.schedule(DAY)
        self.assertEqual(len({(r["technician"], r["slot"]) for r in sched}), len(sched))
        self.assertEqual(len(sched), 11)

    def test_failure_rolls_back(self):
        with self.assertRaisesRegex(ValueError, "Unknown visit"):
            self.dispatch(dict(CASES[0], visit_id="INVALID"))
        self.assertFalse(self.store.audits())
        self.assertEqual(len(self.store.schedule(DAY)), 10)

    def test_training_examples(self):
        rows = [
            json.loads(s)
            for s in (ROOT / "data/training.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
        ]
        self.assertEqual(len(rows), 10)
        for row in rows:
            result = extract_rules(row["input"])
            self.assertEqual(result, row["output"])

    def test_concurrent_claims(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "race.sqlite"
            base = Store(p)
            base.initialize(DAY)
            base.close()

            def claim(i):
                s = Store(p)
                try:
                    event = {
                        "event_id": f"race-{i}",
                        "visit_id": f"V0{i}",
                        "key": "3",
                        "reply": "Fridge leaks; near Gate; 16:00",
                    }
                    return build(s, os.getenv("VISITDESK_TEST_ENGINE", "text"))(event)[
                        "decision"
                    ]["outcome"]
                finally:
                    s.close()

            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                results = list(pool.map(claim, [1, 2, 3]))
            self.assertCountEqual(
                results, ["rescheduled", "rescheduled", "human_review"]
            )
