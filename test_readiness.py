import json
import unittest
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest

from compliance import Chunk
from config import SAMPLE_DIR
from notice import fetch_notice, notice_from_pdf, notice_from_release, notice_id, requirements_from_description
from readiness import (
    ACTIONS, DISCLAIMER, NO_REFERENCE, NOT_CHECKED, RULES_NOTE, applicable_rules, check_readiness, draft_passages,
    readiness_markdown, readiness_summary, reference, rule_reference,
)

DEMO = SAMPLE_DIR / "bid_readiness"
LEAD = "The new fleet should comprise of the following:"
RELEASE = {"releases": [{
    "id": "019426-2025", "tag": ["planning"], "buyer": {"name": "Ministry of Defence"},
    "tender": {"title": "Fleet", "description": f"Background.\n{LEAD} \n1.\t8 x Passenger conveying 4x4. \n2.\t1 x Coach."},
}]}


META = {"title": "Guidance: Pipeline Notice", "section": "What is a pipeline notice?", "url": "https://www.gov.uk/pipeline"}
RULE = Chunk("What a pipeline notice means for suppliers", "A pipeline notice sets out planned procurements.", META)


class NoticeTest(unittest.TestCase):
    def test_pdf_notice_yields_numbered_scope_items_in_the_buyers_words(self):
        notice = notice_from_pdf((DEMO / "find_a_tender_019426-2025.pdf").read_bytes())
        self.assertEqual((notice.notice_id, notice.buyer, notice.stage), ("019426-2025", "Ministry of Defence", "pipeline"))
        self.assertEqual(notice.title, "British Gurkas Nepal White Fleet Vehicle Replacement")
        self.assertEqual(list(notice.requirements), [f"R{n}" for n in range(1, 12)])
        self.assertEqual(notice.requirements["R4"], f"{LEAD} 3 x Ambulatory 4x4.")
        self.assertEqual(notice.requirements["R11"], f"{LEAD} 1 x Water Tanker.")
        self.assertEqual(notice.url, "https://www.find-tender.service.gov.uk/Notice/019426-2025")
        self.assertEqual(notice.reference("R4"), "Find a Tender notice 019426-2025, Description, item 4")

    def test_api_release_matches_and_only_the_notice_id_is_sent(self):
        reply = Mock(status_code=200, json=Mock(return_value=RELEASE))
        with patch("notice.requests.get", return_value=reply) as get:
            notice = fetch_notice("https://www.find-tender.service.gov.uk/Notice/019426-2025?x=1")
        self.assertEqual(get.call_args.args[0], "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages/019426-2025")
        self.assertEqual(notice.requirements, {"R1": f"{LEAD} 8 x Passenger conveying 4x4.", "R2": f"{LEAD} 1 x Coach."})
        self.assertEqual(notice, notice_from_release(RELEASE))
        self.assertEqual(notice.regime, "pa2023")
        legacy = {"releases": [RELEASE["releases"][0] | {"tender": RELEASE["releases"][0]["tender"] | {"legalBasis": {"id": "32009L0081"}}}]}
        self.assertEqual(notice_from_release(legacy).regime, "dspcr")

    def test_only_the_numbered_list_becomes_requirements(self):
        text = "Scope:\n1) Two vans\nwith tow bars.\n2) One coach.\nBids close in May."
        self.assertEqual(
            requirements_from_description(text, wrapped=True),
            {"R1": "Scope: Two vans with tow bars.", "R2": "Scope: One coach."},
        )
        self.assertEqual(requirements_from_description("1. A van\nNotes follow."), {"R1": "A van"})
        self.assertEqual(
            requirements_from_description("1. A van.\nIt must tow.\n2. A coach.\nNotes follow."),
            {"R1": "A van. It must tow.", "R2": "A coach."},
        )
        self.assertEqual(
            requirements_from_description("1. A van\n2. A coach\nOptional extras:\n1. Radio\n2. Winch\n3. Rack", wrapped=True),
            {"R1": "A van", "R2": "A coach Optional extras:"},
        )
        self.assertEqual(
            requirements_from_description("1. A van\n2. A coach.\nOptional extras:\n1. Radio", wrapped=True),
            {"R1": "A van", "R2": "A coach."},
        )

    def test_unusable_sources_are_refused(self):
        with self.assertRaises(ValueError):
            notice_id("https://example.com/Notice/abc")
        with self.assertRaises(ValueError):
            requirements_from_description("We need vehicles. Details will follow.")
        with self.assertRaises(ValueError):
            requirements_from_description("\n".join(f"{n}. Item" for n in range(1, 14)))
        with patch("notice.requests.get", return_value=Mock(status_code=404)), self.assertRaises(ValueError):
            fetch_notice("000000-2025")


class BidReadinessTest(unittest.TestCase):
    def setUp(self):
        self.notice = notice_from_pdf((DEMO / "find_a_tender_019426-2025.pdf").read_bytes())
        self.passages = draft_passages((DEMO / "draft.md").read_text())
        self.reply = {key: ("none", "no") for key in self.notice.requirements}
        self.reply.update(R1=("E1", "yes"), R2=("E2", "yes"), R4=("E3", "no"), R8=("E4", "yes"), R9=("E5", "yes"), R11=("E6", "yes"))

    def generate(self, prompt, *args, **kwargs):
        """Answer the single requirement named at the end of the prompt, as the local model would."""
        key = prompt.rpartition("REQUIREMENT ")[2].partition(":")[0]
        if key not in self.reply:
            return iter(["not json"])
        evidence, meets = self.reply[key]
        return iter([json.dumps({"evidence": evidence, "requires": "", "offers": "", "meets": meets})])

    def check(self):
        with patch("tender.stream_structured_ollama", side_effect=self.generate):
            return check_readiness(self.notice.requirements, self.passages)

    def test_rows_quote_the_draft_and_unmet_rows_carry_a_fix(self):
        rows = self.check()
        self.assertEqual(
            [row.status for row in rows],
            ["Met", "Met", "Missing", "Conflict", "Missing", "Missing", "Missing", "Met", "Met", "Missing", "Met"],
        )
        self.assertEqual(rows[3].action, ACTIONS["Conflict"])
        self.assertEqual(rows[3].evidence.text, "We will supply 2 ambulance-configured 4x4 vehicles.")
        self.assertEqual(reference(rows[3]), "Draft response, section 2 — 4x4 vehicles offered, paragraph 3")
        self.assertEqual((reference(rows[2]), rows[2].action, rows[0].action), (NO_REFERENCE, ACTIONS["Missing"], ""))
        self.assertEqual(readiness_summary(rows), "5 of 11 requirements evidenced; 1 conflict; 5 missing")
        self.assertEqual(readiness_summary(rows[:1]), "1 of 1 requirement evidenced")

    def test_unusable_model_answer_is_not_reported_as_missing(self):
        self.reply["R1"] = ("E99", "yes")
        del self.reply["R2"]
        self.reply["R8"] = ("E4", "partly")
        rows = self.check()
        self.assertEqual([row.status for row in rows[:2]], ["Unclear", "Unclear"])
        self.assertEqual([row.action for row in rows[:2]], [ACTIONS["Unverified"]] * 2)
        self.assertEqual([reference(row) for row in rows[:3]], [NOT_CHECKED, NOT_CHECKED, NO_REFERENCE])
        self.assertEqual(rows[7].action, ACTIONS["Unclear"])
        self.assertEqual(readiness_summary(rows), "2 of 11 requirements evidenced; 1 conflict; 3 unclear; 5 missing")

    def test_markdown_cites_both_documents(self):
        report = readiness_markdown(self.check(), "local-test", self.notice)
        self.assertIn("**5 of 11 requirements evidenced; 1 conflict; 5 missing**", report)
        self.assertIn(DISCLAIMER, report)
        self.assertIn("not a prediction of the buyer's decision", DISCLAIMER)
        self.assertIn("https://www.find-tender.service.gov.uk/Notice/019426-2025", report)
        self.assertIn("## R4 — Conflict", report)
        self.assertIn("**Buyer document:** Find a Tender notice 019426-2025, Description, item 4", report)
        self.assertIn("**Your document:** Draft response, section 2 — 4x4 vehicles offered, paragraph 3", report)
        self.assertIn("> We will supply 2 ambulance-configured 4x4 vehicles.", report)
        self.assertEqual(report.count("**Fix:**"), 6)
        self.assertNotIn("%", report)

    def test_published_rules_are_looked_up_from_the_notice_and_cited_by_source(self):
        retriever = Mock()
        retriever.model.encode.return_value.tolist.return_value = [[0.0]] * 5
        retriever.col.query.return_value = {"documents": [[RULE.text], [], [], [], []], "metadatas": [[META], [], [], [], []]}
        rules = applicable_rules(self.notice, retriever)
        self.assertEqual(rules, [RULE])
        questions = retriever.model.encode.call_args.args[0]
        self.assertEqual(len(questions), 5)
        self.assertTrue(questions[0].endswith("What a pipeline notice means for suppliers"))
        self.assertEqual(retriever.col.query.call_args.kwargs["where"], {"regime": {"$in": ["pa2023", "both"]}})
        self.assertEqual(
            rule_reference(RULE), "Guidance: Pipeline Notice — What is a pipeline notice?\nhttps://www.gov.uk/pipeline",
        )
        report = readiness_markdown(self.check(), "local-test", self.notice, rules)
        self.assertIn(RULES_NOTE, report)
        self.assertIn("### What a pipeline notice means for suppliers", report)
        self.assertIn("**Source:** Guidance: Pipeline Notice — What is a pipeline notice?\nhttps://www.gov.uk/pipeline", report)
        self.assertIn("> A pipeline notice sets out planned procurements.", report)

    def test_page_reads_the_notice_and_shows_references_for_each_requirement(self):
        with patch("compliance.ollama_status", return_value=(True, "Ollama is ready")), patch(
            "tender.stream_structured_ollama", side_effect=self.generate,
        ), patch("notice.requests.get", return_value=Mock(status_code=200, json=Mock(return_value=RELEASE))), patch(
            "compliance.Retriever",
        ), patch("readiness.applicable_rules", return_value=[RULE]):
            app = AppTest.from_file("pages/2_Bid_Readiness.py").run()
            check = lambda: next(button for button in app.button if button.label == "Check my draft")
            self.assertTrue(check().proto.disabled)
            next(button for button in app.button if button.label.startswith("Load sample")).click().run()
            self.assertFalse(app.exception)
            self.assertIn("R4  " + self.notice.requirements["R4"], app.code[0].value)
            self.assertEqual(
                app.expander[0].label,
                "What a pipeline notice means for suppliers: **Guidance: Pipeline Notice — What is a pipeline notice?**",
            )
            self.assertIn("A pipeline notice sets out planned procurements.", app.code[1].value)
            check().click().run()
            self.assertFalse(app.exception)
            shown = " ".join(item.value for item in [*app.subheader, *app.markdown, *app.caption])
            self.assertIn("5 of 11 requirements evidenced; 1 conflict; 5 missing", shown)
            self.assertIn("not a prediction of the buyer's decision", shown)
            # The result is one table row per requirement; the detail appears only for the selected row.
            self.assertEqual(len(app.dataframe[0].value), 11)
            self.assertEqual(
                app.dataframe[0].value.iloc[3].tolist(),
                ["R4", "Conflict", "Draft response, section 2 — 4x4 vehicles offered, paragraph 3"],
            )
            self.assertNotIn("**Fix:**", shown)
            self.assertEqual(len(app.code), 2)
            with patch("streamlit.dataframe", return_value=Mock(selection=Mock(rows=[3]))):
                app.run()
            self.assertFalse(app.exception)
            self.assertEqual(" ".join(item.value for item in app.markdown).count("**Fix:**"), 1)
            self.assertEqual(
                app.code[2].value,
                "Buyer: Find a Tender notice 019426-2025, Description, item 4\n"
                "Yours: Draft response, section 2 — 4x4 vehicles offered, paragraph 3\n\n"
                "We will supply 2 ambulance-configured 4x4 vehicles.",
            )
            self.assertEqual(len(app.get("download_button")), 1)
            # Fetching another notice replaces the requirements and clears the result.
            app.text_input[0].set_value("019426-2025").run()
            next(button for button in app.button if button.label == "Get requirements").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.code[0].value, f"R1  {LEAD} 8 x Passenger conveying 4x4.\nR2  {LEAD} 1 x Coach.")
            self.assertFalse(app.get("download_button"))


if __name__ == "__main__":
    unittest.main()
