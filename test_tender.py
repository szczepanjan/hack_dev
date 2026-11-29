import json
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from config import SAMPLE_DIR
from tender import OUTCOMES, assessment_markdown, parse_inputs, review_tender


class TenderDemoTest(unittest.TestCase):
    def setUp(self):
        demo = SAMPLE_DIR / "tender_demo"
        self.criteria, self.passages = parse_inputs(
            (demo / "buyer.txt").read_text(),
            (demo / "supplier.md").read_text().replace("\n\n", "\r\n\r\n\r\n\r\n"),
        )
        self.reply = {"M1": ["supports", "E1"], "M2": ["conflicts", "E2"], "M3": ["missing", "none"],
                      "M4": ["supports", "E4"]}

    def test_assessment_uses_exact_quotes_and_attachment_location(self):
        with patch("tender.stream_structured_ollama", return_value=iter([json.dumps(self.reply)])) as generate:
            rows = review_tender(self.criteria, self.passages)

        self.assertEqual([row.outcome for row in rows], [OUTCOMES[k] for k in ("supports", "conflicts", "missing", "supports")])
        self.assertTrue(rows[1].evidence.location.endswith("paragraph 2"))
        self.assertIsNone(rows[2].evidence)
        self.assertIn("Attachment A", rows[3].evidence.location)
        self.assertIn("14 business days", assessment_markdown(rows, "local-test"))
        self.assertIn("Alex Morgan", generate.call_args.args[0])
        self.assertIn("Attachment A — Replacement procedure, page 4", generate.call_args.args[0])

    def test_invalid_source_and_missing_row_leave_reviewable_criteria(self):
        self.reply["M1"] = ["supports", "E99"]
        del self.reply["M2"]
        with patch("tender.stream_structured_ollama", return_value=iter([json.dumps(self.reply)])):
            rows = review_tender(self.criteria, self.passages)
        self.assertEqual([row.requirement_id for row in rows], ["M1", "M2", "M3", "M4"])
        self.assertTrue(all(row.outcome == OUTCOMES["unclear"] and row.evidence is None for row in rows[:2]))

    def test_demo_page_clears_report_when_criteria_change(self):
        with patch("compliance.ollama_status", return_value=(True, "Ollama is ready")), patch(
            "tender.stream_structured_ollama", side_effect=lambda *args, **kwargs: iter([json.dumps(self.reply)]),
        ):
            app = AppTest.from_file("pages/1_Supplier_Tender.py").run()
            self.assertTrue(app.button[1].proto.disabled)
            app.button[0].click().run()
            app.button[1].click().run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.dataframe[0].value), 4)
            self.assertEqual(len(app.get("download_button")), 1)
            # Visiting another page discards widget state; the draft and its report must survive.
            widget_keys = {area.key for area in app.text_area}
            kept = {key: app.session_state[key] for key in (
                "tender_requirements", "tender_submission", "tender_review_basis", "tender_review_rows",
            ) if key not in widget_keys}
            app = AppTest.from_file("pages/1_Supplier_Tender.py")
            for key, value in kept.items():
                app.session_state[key] = value
            app.run()
            self.assertFalse(app.exception)
            self.assertIn("M4 |", app.text_area[0].value)
            self.assertEqual(len(app.get("download_button")), 1)
            app.text_area[0].set_value("M1 | Other requirement").run()
            self.assertFalse(app.get("download_button"))
