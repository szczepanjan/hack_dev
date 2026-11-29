import json
import unittest
from unittest.mock import Mock, patch

from compliance import Chunk, Result, Retriever, analyse, build_prompt, build_report, ollama_status, response_schema, to_markdown
from config import DATA_DIR
from ingest import chunk_file


class ComplianceTest(unittest.TestCase):
    def setUp(self):
        self.chunk = Chunk(
            "S1", "DSPCR Regulation 16\n\nGive procedural reasons in the award notice.",
            {"section": "DSPCR Regulation 16 - Negotiated procedure", "url": "https://www.legislation.gov.uk/"},
        )
        self.retriever = Mock()
        self.retriever.retrieve.return_value = [self.chunk]
        self.raw = {
            "summary": "Negotiated procurement.",
            "clauses": [{"source": "S1", "why": "The notice uses the negotiated procedure."}],
            "gaps": [{
                "claim": "Procurement notice", "source": "S1", "gap": "Does the award notice state the reasons?", "severity": "High",
                "action": "Check the award notice for reasons.", "evidence": "Published award notice",
            }],
        }

    def test_quick_review_shows_sources_before_generating_and_reuses_gap_actions(self):
        on_chunks = Mock()

        def generate(prompt, chunks, url, model, quick):
            on_chunks.assert_called_once_with([self.chunk])
            self.assertTrue(quick)
            self.assertIn("[S1]", prompt)
            yield json.dumps(self.raw)

        with patch("compliance.stream_ollama", side_effect=generate):
            result = analyse("Procurement notice", self.retriever, on_chunks=on_chunks, quick=True)

        self.assertEqual(result.analysis["applicable_clauses"][0]["reference"], "DSPCR Regulation 16")
        self.assertEqual(result.analysis["checklist"][0]["item"], self.raw["gaps"][0]["action"])
        self.assertIn("- [ ] Check the award notice for reasons. — _DSPCR Regulation 16_ (S1)", to_markdown(result))
        self.assertEqual(result.warnings, [])

    def test_unknown_sources_do_not_become_findings_or_checklist_items(self):
        self.raw["gaps"][0]["source"] = "S99"
        self.raw["clauses"][0]["source"] = "S99"
        with patch("compliance.stream_ollama", return_value=iter([json.dumps(self.raw)])):
            result = analyse("Procurement notice", self.retriever)
        for section in ("applicable_clauses", "gaps", "checklist"):
            self.assertFalse(result.analysis[section])
        self.assertEqual(len(result.warnings), 2)

    def test_exact_regulation_retrieval_keeps_the_whole_paragraph(self):
        notice = "The procurement relies on DSPCR Regulation 9(10)."
        source = self.cited_regulation(notice, 1, 9)

        self.assertIn("£70,778", source.text)
        self.assertIn("less than 20% of the aggregate value", source.text)
        self.assertNotIn("(11) Subject to", source.text)
        self.assertIn("less than 20% of the aggregate value", build_prompt(notice, [source]))

    def test_late_subparagraph_reaches_the_model_with_its_enclosing_context(self):
        notice = "The procurement relies on DSPCR Regulation 25(2)(m)."
        source = self.cited_regulation(notice, 4, 25)
        prompt = build_prompt(notice, [source])

        self.assertIn("(2) The means referred to in paragraph (1)", prompt)
        self.assertIn("(m) in the case of contracts involving", prompt)
        self.assertIn("the level of protection required by the contracting authority", prompt)
        self.assertNotIn("(l) certification by official quality control", prompt)

    def test_letter_suffixed_paragraph_is_distinct_and_resolves_case_insensitively(self):
        paragraph = self.cited_regulation("DSPCR Regulation 6(3).", 1, 6)
        amended = self.cited_regulation("DSPCR Regulation 6(3a).", 1, 6)

        self.assertIn("(3) Subject to", paragraph.text)
        self.assertNotIn("(3A) These Regulations", paragraph.text)
        self.assertIn("(3A) These Regulations", amended.text)
        self.assertNotIn("(3B)", amended.text)

    def test_focused_subparagraph_keeps_the_condition_after_the_list(self):
        with patch("compliance.EXACT_PASSAGE_CHARS", 200):
            source = self.cited_regulation("DSPCR Regulation 9(10)(a).", 1, 9)

        self.assertIn("(a) £70,778", source.text)
        self.assertNotIn("(b) £884,720", source.text)
        self.assertIn("less than 20% of the aggregate value", source.text)

    def test_nested_citation_keeps_siblings_when_the_enclosing_branch_fits(self):
        cases = (
            ("53(3)(b)(i)", 9, 53, ("whichever of the following periods ends first", "(i) 15 days", "(ii) 10 days")),
            ("25(2)(b)(iii)", 4, 25, ("(i) the value", "(ii) when and where", "(iii) specifying whether")),
        )
        for citation, part, regulation, conditions in cases:
            with self.subTest(citation=citation):
                notice = f"DSPCR Regulation {citation}."
                prompt = build_prompt(notice, [self.cited_regulation(notice, part, regulation)])
                for condition in conditions:
                    self.assertIn(condition, prompt)

    def cited_regulation(self, notice, part, regulation):
        rows = [
            row for row in chunk_file(DATA_DIR / "dspcr" / f"dspcr_2011_part_{part:02}.md")
            if row["meta"]["section"].startswith(f"DSPCR Regulation {regulation} -")
        ]
        retriever = Retriever.__new__(Retriever)
        retriever.col = Mock()
        retriever.col.get.side_effect = [
            {"ids": [row["id"] for row in rows], "documents": [row["text"] for row in rows],
             "metadatas": [row["meta"] for row in rows]},
            {"documents": [], "metadatas": []},
        ]
        source, = retriever._cited(notice)
        return source

    def test_transitional_citation_retrieves_the_saving_provision(self):
        notice = (
            "It continues to be regulated by the Defence and Security Public Contracts Regulations 2011 in accordance "
            "with regulation 3(c) of The Procurement Act 2023 (Commencement No 3 and Transitional and Saving "
            "Provisions) Regulations 2024."
        )
        rows = [
            row for row in chunk_file(DATA_DIR / "current" / "procurement_act_transitional_regulations_2024_all.md")
            if " regulation 3 -" in row["meta"]["section"]
        ]
        retriever = Retriever.__new__(Retriever)
        retriever.col = Mock()
        retriever.col.get.return_value = {"metadatas": [row["meta"] for row in rows]}
        source, = retriever._cited(notice)

        self.assertEqual(source.score, 1.0)
        self.assertIn("commence the negotiated procedure without prior publication", source.text)

    def test_report_is_built_on_cited_passages_and_states_the_governing_basis(self):
        cited = Chunk("S1", "Heading\n\nCited provision text", {"section": "DSPCR Regulation 16 - Negotiated"}, 1.0)
        other = Chunk("S2", "Heading\n\nUnrelated cyber text", {"section": "Cyber guidance"}, 0.1)
        prompt = build_prompt("Notice citing regulation 16", [cited, other])

        self.assertIn("Cited provision text", prompt)
        self.assertNotIn("Unrelated cyber text", prompt)
        self.assertEqual(response_schema([cited, other], False)["properties"]["clauses"]["items"]["properties"]["source"]["enum"], ["S1"])
        self.raw["basis"] = "It continues to be regulated by the DSPCR under regulation 3(c)."
        self.raw["reason"] = "The supplier holds exclusive rights."
        self.raw["gaps"][0]["claim"] = "RBSL is the OEM."
        with patch("compliance.stream_ollama", return_value=iter([json.dumps(self.raw)])):
            result = analyse("Notice. It continues to be regulated by the DSPCR under regulation 3(c). RBSL is the OEM.", self.retriever)
        self.assertIn("“It continues to be regulated by the DSPCR under regulation 3(c).”", result.analysis["summary"])
        self.assertEqual(sum("not word for word" in warning for warning in result.warnings), 1)

    def test_gap_must_test_a_claim_quoted_from_the_document(self):
        gap = self.raw["gaps"][0]
        self.raw["gaps"] = [dict(gap, claim="RBSL is the OEM"), dict(gap, claim="exclusive rights", gap="Other?")]
        with patch("compliance.stream_ollama", return_value=iter([json.dumps(self.raw)])):
            result = analyse("Notice. RBSL is the OEM.", self.retriever)
        self.assertEqual(len(result.analysis["gaps"]), 1)
        self.assertIn("(Document: “RBSL is the OEM”)", result.analysis["gaps"][0]["gap"])
        self.assertTrue(any("not in the document" in warning for warning in result.warnings))

    def test_blank_claim_cannot_produce_a_flag_or_checklist_item(self):
        for candidate in ("", "  “  ” ", None):
            with self.subTest(candidate=candidate):
                self.raw["gaps"][0]["claim"] = candidate
                report, warnings = build_report(self.raw, [self.chunk], "Procurement notice")
                self.assertFalse(report["gaps"])
                self.assertFalse(report["checklist"])
                self.assertIn("no document quote", warnings[0])

    def test_deduplication_keeps_distinct_supported_claims(self):
        gap = self.raw["gaps"][0]
        self.raw["gaps"] = [dict(gap, claim=claim) for claim in (
            "exclusive rights", "OEM capability", "technical reasons", "OEM capability",
        )]
        report, warnings = build_report(self.raw, [self.chunk], "The notice cites OEM capability and technical reasons.")

        self.assertEqual(len(report["gaps"]), 2)
        self.assertIn("“OEM capability”", report["gaps"][0]["gap"])
        self.assertIn("“technical reasons”", report["gaps"][1]["gap"])
        self.assertEqual(len(report["checklist"]), 2)
        self.assertEqual(len(warnings), 1)
        markdown = to_markdown(Result("Notice", [self.chunk], report, "test", 0))
        checklist = markdown.split("## Compliance checklist\n", 1)[1]
        tasks = checklist.split("- [ ] ")[1:]
        self.assertEqual(len(tasks), 2)
        self.assertIn("Document claim: “OEM capability”", tasks[0])
        self.assertIn("Document claim: “technical reasons”", tasks[1])

    def test_blank_action_does_not_create_an_empty_checkbox(self):
        self.raw["gaps"][0]["action"] = " \t\n"
        with patch("compliance.stream_ollama", return_value=iter([json.dumps(self.raw)])):
            result = analyse("Procurement notice", self.retriever)

        self.assertEqual(len(result.analysis["gaps"]), 1)
        self.assertFalse(result.analysis["checklist"])
        self.assertNotIn("- [ ]", to_markdown(result))
        self.assertIn("did not include an action", result.warnings[0])

    def test_quick_schema_has_a_smaller_budget_and_requires_real_source_ids(self):
        quick = response_schema([self.chunk], True)["properties"]["gaps"]
        standard = response_schema([self.chunk], False)["properties"]["gaps"]
        self.assertLess(quick["maxItems"], standard["maxItems"])
        self.assertEqual(quick["items"]["properties"]["source"]["enum"], ["S1"])

    @patch("compliance._local_session")
    def test_rejects_remote_url_or_cloud_model_without_a_request(self, session):
        self.assertFalse(ollama_status("https://example.org")[0])
        self.assertFalse(ollama_status(model="some-model:cloud")[0])
        session.assert_not_called()


if __name__ == "__main__":
    unittest.main()
