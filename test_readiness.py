import json
import unittest
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest

from compliance import Chunk
from config import SAMPLE_DIR
from notice import fetch_notice, notice_from_pdf, notice_from_release, notice_id, requirements_from_description
import checklist
import pdfdoc
from readiness import (
    ACTIONS, DISCLAIMER, NO_REFERENCE, NOT_CHECKED, NOTES, RULES_NOTE, applicable_rules, check_readiness,
    combine_documents, draft_passages, readiness_markdown, readiness_summary, reference, rule_reference,
    split_location,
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


SUMMARY = ("5 of 11 requirements existing in your submission; 6 missing · "
           "11 of 14 compliance checks existing in your submission; 3 missing")


def sample_documents() -> list[dict]:
    return [pdfdoc.read_submission_pdf(p.stem.split("_", 1)[1], p.read_bytes())
            for p in sorted((DEMO / "submission").glob("*.pdf"))]


class BidReadinessTest(unittest.TestCase):
    def setUp(self):
        self.notice = notice_from_pdf((DEMO / "find_a_tender_019426-2025.pdf").read_bytes())
        self.docs = sample_documents()
        self.text = combine_documents(self.docs)
        self.passages = draft_passages(self.text)
        self.checks, self.skipped = checklist.relevant(checklist.case(self.notice, self.text))
        cite = lambda start: next(k for k, p in self.passages.items() if p.text.startswith(start))  # noqa: E731
        self.reply = {key: ("none", "no") for key in self.notice.requirements}
        self.reply.update(
            R1=(cite("We will supply 8 passenger"), "yes"), R2=(cite("We will supply 9 closed"), "yes"),
            R4=(cite("We will supply 2 ambulatory"), "no"), R8=(cite("We will supply 1 coach"), "yes"),
            R9=(cite("We will supply 3 x 19-seater"), "yes"), R11=(cite("All vehicles will be delivered"), "yes"),
        )
        self.reply.update(
            C01=(cite("We confirm that none"), "yes"), C02=(cite("We are not on the central"), "yes"), C03=("none", "no"),
            C04=(cite("Since 2009"), "yes"), C05=(cite("We have no conflicts"), "yes"), C06=(cite("None of our owners"), "yes"),
            C07=(cite("We will protect all"), "yes"), C08=("none", "no"), C09=(cite("We will keep full"), "yes"),
            C10=(cite("Every vehicle meets"), "yes"), C11=(cite("Each vehicle is sealed"), "yes"),
            C12=(cite("We commit to 95%"), "yes"), C13=("none", "no"), C14=(cite("We employ 38"), "yes"),
        )

    def generate(self, prompt, *args, **kwargs):
        """Answer the single requirement named at the end of the prompt, as the local model would."""
        key = prompt.rpartition("REQUIREMENT ")[2].partition(":")[0]
        if key not in self.reply:
            return iter(["not json"])
        evidence, meets = self.reply[key]
        return iter([json.dumps({"evidence": evidence, "requires": "", "offers": "", "meets": meets})])

    def check(self, progress=None):
        with patch("tender.stream_structured_ollama", side_effect=self.generate):
            return check_readiness(self.notice.requirements, self.passages, checks=self.checks, on_progress=progress)

    def test_only_compliance_rules_relevant_to_the_case_are_checked(self):
        self.assertEqual(len(checklist.LIBRARY), 22)
        self.assertEqual(list(self.checks), [f"C{n:02d}" for n in range(1, 15)])
        # Each rule left out says why: no prices, no personal data, no IP, not a DSPCR notice.
        self.assertEqual(self.skipped["C18"].why_not, "Your submission contains no prices yet.")
        self.assertIn("not the DSPCR", self.skipped["C20"].why_not)
        self.assertEqual(self.checks["C06"].why, "The buyer is the Ministry of Defence.")
        self.assertEqual(self.checks["C13"].why, "Your submission uses a subcontractor.")
        # Adding prices to the submission brings the VAT and invoicing rules in.
        priced, _ = checklist.relevant(checklist.case(self.notice, self.text + "\n\nThe price is £1.2m excluding VAT."))
        self.assertIn("C18", priced)
        self.assertIn("C19", priced)
        for check in checklist.LIBRARY.values():
            self.assertTrue(check.url.startswith("https://"), check.key)

    def test_documents_keep_their_names_in_every_reference(self):
        rows = self.check()
        self.assertEqual(reference(rows[3]), "Technical response › p.1 › Section 2 — 4x4 fleet offered, paragraph 4")
        self.assertEqual(split_location(rows[3].evidence), ("Technical response", "p.1 › Section 2 — 4x4 fleet offered", "4"))
        self.assertEqual(
            combine_documents([{"name": "Pricing", "text": "No heading here."}, {"name": "Empty", "text": " "}]),
            "## Pricing\n\nNo heading here.",
        )

    def test_rows_quote_the_submission_and_unmet_rows_carry_a_suggestion(self):
        seen = []
        rows = self.check(progress=lambda i, n, key: seen.append((i, n, key)))
        self.assertEqual(seen[0], (1, 25, "R1"))
        self.assertEqual(seen[-1], (25, 25, "C14"))
        self.assertEqual(
            [row.status for row in rows[:11]],
            ["Met", "Met", "Missing", "Conflict", "Missing", "Missing", "Missing", "Met", "Met", "Missing", "Met"],
        )
        self.assertEqual([row.requirement_id for row in rows if row.kind == "Compliance" and row.label == "Missing"],
                         ["C03", "C08", "C13"])
        self.assertEqual(rows[3].action, ACTIONS["Conflict"])
        self.assertEqual(rows[3].evidence.text, "We will supply 2 ambulatory 4x4 vehicles fitted for patient transfer.")
        self.assertEqual((reference(rows[2]), rows[2].action, rows[0].action), (NO_REFERENCE, ACTIONS["Missing"], ""))
        self.assertEqual(readiness_summary(rows), SUMMARY)
        self.assertEqual(readiness_summary(rows[:1]), "1 of 1 requirement existing in your submission")
        self.assertEqual([row.kind for row in rows[10:12]], ["Requirement", "Compliance"])
        self.assertTrue(rows[11].source[1].startswith("https://www.gov.uk/"))
        self.assertIsNone(rows[0].source)
        self.assertEqual({row.label for row in rows}, {"Existing", "Missing"})
        self.assertEqual((rows[3].note, rows[2].note), (NOTES["Conflict"], NOTES["Missing"]))

    def test_unusable_model_answer_is_not_reported_as_missing(self):
        self.reply["R1"] = ("E99", "yes")
        del self.reply["R2"]
        self.reply["R8"] = (self.reply["R8"][0], "partly")
        rows = self.check()
        self.assertEqual([row.status for row in rows[:2]], ["Unclear", "Unclear"])
        self.assertEqual([row.action for row in rows[:2]], [ACTIONS["Unverified"]] * 2)
        self.assertEqual([reference(row) for row in rows[:3]], [NOT_CHECKED, NOT_CHECKED, NO_REFERENCE])
        self.assertEqual(rows[7].action, ACTIONS["Unclear"])
        # An unusable answer is labelled Missing but its note says it was not checked, not that nothing was found.
        self.assertEqual([row.note for row in rows[:2]], [NOTES["Unverified"]] * 2)
        self.assertEqual(rows[7].note, NOTES["Unclear"])

    def test_each_finding_pinpoints_its_page_in_the_submission_and_the_notice(self):
        rows = self.check()
        name, section, number = split_location(rows[3].evidence)
        page, heading = pdfdoc.page_of(section)
        self.assertEqual((name, page, heading, number), ("Technical response", 1, "Section 2 — 4x4 fleet offered", "4"))
        doc = next(d for d in self.docs if d["name"] == name)
        index, rects = pdfdoc.locate(doc["pdf"], rows[3].evidence.text, page)
        self.assertEqual((index, len(rects)), (0, 1))
        self.assertTrue(pdfdoc.render(doc["pdf"], index, rects).startswith(b"\x89PNG"))
        # The buyer's requirement is found on page 2 of the real notice PDF.
        notice_pdf = (DEMO / "find_a_tender_019426-2025.pdf").read_bytes()
        self.assertEqual(pdfdoc.locate(notice_pdf, "3 x Ambulatory 4x4.")[0], 1)
        self.assertIsNone(pdfdoc.locate(notice_pdf, "This sentence is not in the notice at all."))

    def test_markdown_cites_both_documents_and_the_rules_left_out(self):
        report = readiness_markdown(self.check(), "local-test", self.notice, skipped=self.skipped)
        self.assertIn(f"**{SUMMARY}**", report)
        self.assertIn(DISCLAIMER, report)
        self.assertIn("not a prediction of the buyer's decision", DISCLAIMER)
        self.assertIn("https://www.find-tender.service.gov.uk/Notice/019426-2025", report)
        self.assertIn("## R4 — Missing", report)
        self.assertIn("# Compliance checks", report)
        self.assertIn("## C03 — Missing", report)
        self.assertIn("**Rule:** Procurement Act 2023 guidance: Conditions of Participation", report)
        self.assertIn("**Buyer document:** Find a Tender notice 019426-2025, Description, item 4", report)
        self.assertIn("**Your document:** Technical response › p.1 › Section 2 — 4x4 fleet offered, paragraph 4", report)
        self.assertIn("> We will supply 2 ambulatory 4x4 vehicles fitted for patient transfer.", report)
        self.assertEqual(report.count("**Suggestion:**"), 9)  # 6 requirements + 3 compliance
        self.assertIn("# Compliance checks not relevant to this case", report)
        self.assertIn("| C18 | VAT | Your submission contains no prices yet. |", report)
        self.assertEqual(report.count("**Your document:**"), 25)
        # The result is a count, never a percentage; only quoted submission text ("> ...") may contain one.
        self.assertNotIn("%", "\n".join(line for line in report.splitlines() if not line.startswith(">")))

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

    def test_page_reads_the_notice_and_the_submission_documents(self):
        with patch("compliance.ollama_status", return_value=(True, "Ollama is ready")), patch(
            "tender.stream_structured_ollama", side_effect=self.generate,
        ), patch("notice.requests.get", return_value=Mock(status_code=200, json=Mock(return_value=RELEASE))), patch(
            "compliance.Retriever",
        ), patch("readiness.applicable_rules", return_value=[RULE]):
            app = AppTest.from_file("pages/2_Bid_Readiness.py").run()
            check = lambda: next(button for button in app.button if button.label == "Run check")
            self.assertTrue(check().proto.disabled)
            next(button for button in app.button if button.label.startswith("Load sample")).click().run()
            self.assertFalse(app.exception)
            self.assertIn("R4  " + self.notice.requirements["R4"], app.code[0].value)
            self.assertEqual([d["file"] for d in app.session_state["bid_docs"]],
                             ["Technical response.pdf", "Delivery and service plan.pdf", "Selection questionnaire.pdf",
                              "Company profile.pdf"])
            self.assertFalse(app.text_area)
            self.assertIn("A pipeline notice sets out planned procurements.", app.code[1].value)
            check().click().run()
            self.assertFalse(app.exception)
            shown = " ".join(item.value for item in [*app.subheader, *app.markdown, *app.caption])
            self.assertIn(SUMMARY, shown)
            self.assertIn("not a prediction of the buyer's decision", shown)
            self.assertEqual(len(app.dataframe[0].value), 25)
            self.assertEqual(
                app.dataframe[0].value.iloc[3].tolist(),
                ["R4", "Requirement", "Missing", NOTES["Conflict"], "Technical response › p.1 › Section 2 — 4x4 fleet offered, paragraph 4"],
            )
            # Evidence lists the missing findings; each opens on the submission or the notice.
            self.assertEqual(app.radio[0].options, ["R3  2 x Open dual cab goods conveying 4x4.", "R4  3 x Ambulatory 4x4.",
                                                    "R5  1 x Combination Van.", "R6  2 x Delivery Van.", "R7  1 x Baggage Truck.",
                                                    "R10  1 x 21-Seater +1 Minibus.", "C03  Financial standing",
                                                    "C08  Cyber security", "C13  Paying subcontractors"])
            app.radio[0].set_value("R4").run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.get("download_button")), 1)
            # Fetching another notice replaces the requirements and clears the result.
            app.text_input[0].set_value("019426-2025").run()
            next(button for button in app.button if button.label == "Fetch notice").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.code[0].value, f"R1  {LEAD} 8 x Passenger conveying 4x4.\nR2  {LEAD} 1 x Coach.")
            self.assertFalse(app.get("download_button"))


if __name__ == "__main__":
    unittest.main()
