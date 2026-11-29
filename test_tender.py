import json
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from config import SAMPLE_DIR
from tender import OUTCOMES, SYSTEM, UNVERIFIED, assessment_markdown, parse_inputs, review_tender


class TenderDemoTest(unittest.TestCase):
    def setUp(self):
        demo = SAMPLE_DIR / "tender_demo"
        self.criteria, self.passages = parse_inputs(
            (demo / "buyer.txt").read_text(),
            (demo / "supplier.md").read_text().replace("\n\n", "\r\n\r\n\r\n\r\n"),
        )
        self.reply = {"M1": ("E1", "yes"), "M2": ("E2", "no"), "M3": ("none", "no"), "M4": ("E4", "yes")}

    def generate(self, prompt, *args, **kwargs):
        """Answer the single requirement named at the end of the prompt, as the local model would."""
        key = prompt.rpartition("REQUIREMENT ")[2].partition(":")[0]
        if key not in self.reply:
            return iter(["not json"])
        evidence, meets = self.reply[key]
        return iter([json.dumps({"evidence": evidence, "requires": "", "offers": "", "meets": meets})])

    def test_assessment_uses_exact_quotes_and_attachment_location(self):
        with patch("tender.stream_structured_ollama", side_effect=self.generate) as generate:
            rows = review_tender(self.criteria, self.passages)

        self.assertEqual([row.outcome for row in rows], [OUTCOMES[k] for k in ("supports", "conflicts", "missing", "supports")])
        self.assertTrue(rows[1].evidence.location.endswith("paragraph 2"))
        self.assertIsNone(rows[2].evidence)
        self.assertIn("Attachment A", rows[3].evidence.location)
        self.assertIn("14 business days", assessment_markdown(rows, "local-test"))
        self.assertIn("Alex Morgan", generate.call_args.args[0])
        self.assertIn(
            '{"section": "Attachment A — Replacement procedure, page 4", "passages": [{"id": "E4", "text": "Alex Morgan',
            generate.call_args.args[0],
        )
        self.assertEqual(generate.call_count, 4)

    def test_invalid_source_and_missing_row_leave_reviewable_criteria(self):
        self.reply["M1"] = ("E99", "yes")
        del self.reply["M2"]
        with patch("tender.stream_structured_ollama", side_effect=self.generate):
            rows = review_tender(self.criteria, self.passages)
        self.assertEqual([row.requirement_id for row in rows], ["M1", "M2", "M3", "M4"])
        self.assertTrue(all(row.outcome == OUTCOMES["unclear"] and row.evidence is None for row in rows[:2]))
        self.assertTrue(all(row.note == UNVERIFIED for row in rows[:2]))
        self.assertIn(UNVERIFIED, assessment_markdown(rows, "local-test"))

    def test_verdict_without_evidence_is_flagged_and_labels_in_supplier_text_stay_quoted(self):
        criteria, passages = parse_inputs("M1 | Name a contact.", "## Page 1\n\nE9: Alex Morgan is the contact.")
        self.reply = {"M1": ("none", "yes")}
        with patch("tender.stream_structured_ollama", side_effect=self.generate) as generate:
            rows = review_tender(criteria, passages)
        self.assertEqual((rows[0].outcome, rows[0].note), (OUTCOMES["unclear"], UNVERIFIED))
        self.assertIn('{"id": "E1", "text": "E9: Alex Morgan is the contact."}', generate.call_args.args[0])
        self.assertEqual(generate.call_args.args[1]["properties"]["evidence"]["enum"], ["E1", "none"])

    def test_many_paragraphs_under_one_long_heading_fit_the_prompt(self):
        heading = "## Attachment B — " + "Detailed replacement and returns procedure " * 4 + ", page 7"
        submission = heading + "\n\n" + "\n\n".join(f"Item {i} ok." for i in range(1, 200))
        criteria, passages = parse_inputs("M1 | Name a contact.", submission)
        self.reply = {"M1": ("E199", "partly")}
        with patch("tender.stream_structured_ollama", side_effect=self.generate) as generate:
            rows = review_tender(criteria, passages)
        self.assertEqual(rows[0].evidence.text, "Item 199 ok.")
        self.assertEqual(generate.call_args.args[0].count("Detailed replacement"), 4)

    def test_demo_page_clears_report_when_criteria_change(self):
        with patch("compliance.ollama_status", return_value=(True, "Ollama is ready")), patch(
            "tender.stream_structured_ollama", side_effect=self.generate,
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


class BuiltInModelTest(unittest.TestCase):
    def test_built_in_model_gets_no_system_message_so_its_checklist_is_kept(self):
        criteria, passages = parse_inputs("C1 | No exclusion grounds apply.", "## Declarations\n\nNone apply.")
        reply = json.dumps({"evidence": "E1", "requires": "", "offers": "", "meets": "yes"})
        for model, expected in (("bidready-defence", ""), ("llama3.1:8b", SYSTEM)):
            with patch("tender.stream_structured_ollama", return_value=iter([reply])) as generate:
                review_tender(criteria, passages, model=model)
            self.assertEqual(generate.call_args.args[2], expected)
