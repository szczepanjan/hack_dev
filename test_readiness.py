import json
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from config import SAMPLE_DIR
from readiness import ACTIONS, DISCLAIMER, NO_REFERENCE, NOT_CHECKED, check_readiness, readiness_markdown, readiness_summary, reference
from tender import parse_inputs


class BidReadinessTest(unittest.TestCase):
    def setUp(self):
        demo = SAMPLE_DIR / "bid_readiness"
        self.criteria, self.passages = parse_inputs((demo / "buyer.txt").read_text(), (demo / "draft.md").read_text())
        self.reply = {"M1": ("E1", "yes"), "M2": ("E2", "no"), "M3": ("none", "no"), "M4": ("E4", "yes")}

    def generate(self, prompt, *args, **kwargs):
        """Answer the single requirement named at the end of the prompt, as the local model would."""
        key = prompt.rpartition("REQUIREMENT ")[2].partition(":")[0]
        if key not in self.reply:
            return iter(["not json"])
        evidence, meets = self.reply[key]
        return iter([json.dumps({"evidence": evidence, "requires": "", "offers": "", "meets": meets})])

    def check(self):
        with patch("tender.stream_structured_ollama", side_effect=self.generate):
            return check_readiness(self.criteria, self.passages)

    def test_rows_quote_the_draft_and_unmet_rows_carry_an_action(self):
        rows = self.check()
        self.assertEqual([row.status for row in rows], ["Met", "Conflict", "Missing", "Met"])
        self.assertEqual([row.action for row in rows], ["", ACTIONS["Conflict"], ACTIONS["Missing"], ""])
        self.assertIn("24-month", rows[1].evidence.text)
        self.assertIsNone(rows[2].evidence)
        self.assertEqual(reference(rows[3]), "Annex B — Support contacts, paragraph 1")
        self.assertEqual(reference(rows[2]), NO_REFERENCE)

    def test_summary_is_a_count_of_the_rows(self):
        rows = self.check()
        self.assertEqual(readiness_summary(rows), "2 of 4 mandatory requirements evidenced; 1 conflict; 1 missing")
        self.reply.update(M1=("E1", "partly"), M3=("E3", "no"), M4=("E4", "no"))
        self.assertEqual(readiness_summary(self.check()), "0 of 4 mandatory requirements evidenced; 3 conflicts; 1 unclear")
        self.assertEqual(readiness_summary(rows[:1]), "1 of 1 mandatory requirement evidenced")

    def test_unusable_model_answer_asks_for_a_manual_check(self):
        self.reply["M1"] = ("E99", "yes")
        del self.reply["M2"]
        self.reply["M4"] = ("E4", "partly")
        rows = self.check()
        self.assertEqual([row.status for row in rows], ["Unclear", "Unclear", "Missing", "Unclear"])
        self.assertEqual([row.action for row in rows[:2]], [ACTIONS["Unverified"]] * 2)
        self.assertEqual(rows[3].action, ACTIONS["Unclear"])
        self.assertEqual([reference(row) for row in rows[:3]], [NOT_CHECKED, NOT_CHECKED, NO_REFERENCE])
        self.assertEqual(readiness_summary(rows), "0 of 4 mandatory requirements evidenced; 3 unclear; 1 missing")

    def test_markdown_has_count_disclaimer_quotes_and_actions(self):
        report = readiness_markdown(self.check(), "local-test")
        self.assertIn("**2 of 4 mandatory requirements evidenced; 1 conflict; 1 missing**", report)
        self.assertIn(DISCLAIMER, report)
        self.assertIn("not a prediction of the buyer's decision", DISCLAIMER)
        self.assertIn("## M2 — Conflict", report)
        self.assertIn("**Document reference:** Draft response, section 1 — Specification, paragraph 2", report)
        self.assertIn(f"**Document reference:** {NO_REFERENCE}", report)
        self.assertIn("> Each unit is covered by a 24-month return-to-base warranty.", report)
        self.assertEqual(report.count("**Fix:**"), 2)
        self.assertNotIn("%", report)

    def test_page_shows_count_actions_and_download_and_clears_on_edit(self):
        with patch("compliance.ollama_status", return_value=(True, "Ollama is ready")), patch(
            "tender.stream_structured_ollama", side_effect=self.generate,
        ):
            app = AppTest.from_file("pages/2_Bid_Readiness.py").run()
            self.assertTrue(app.button[1].proto.disabled)
            app.button[0].click().run()
            app.button[1].click().run()
            self.assertFalse(app.exception)
            shown = " ".join(item.value for item in [*app.subheader, *app.markdown, *app.caption])
            self.assertIn("2 of 4 mandatory requirements evidenced; 1 conflict; 1 missing", shown)
            self.assertIn("not a prediction of the buyer's decision", shown)
            self.assertEqual(shown.count("**Fix:**"), 2)
            self.assertNotIn("36 months", shown)
            self.assertIn("Provide a warranty of at least 36 months on every unit.", [item.value for item in app.text])
            self.assertEqual([item.value for item in app.code], [
                "Draft response, section 1 — Specification, paragraph 1\n\n" + self.passages["E1"].text,
                "Draft response, section 1 — Specification, paragraph 2\n\n" + self.passages["E2"].text,
                NO_REFERENCE,
                "Annex B — Support contacts, paragraph 1\n\n" + self.passages["E4"].text,
            ])
            self.assertEqual(len(app.get("download_button")), 1)
            app.text_area[1].set_value("## Page 1\n\nOther draft.").run()
            self.assertFalse(app.get("download_button"))


if __name__ == "__main__":
    unittest.main()
