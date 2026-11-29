import json
import unittest
from unittest.mock import Mock, patch

from compliance import Chunk, Retriever, analyse, build_prompt, ollama_status, response_schema, to_markdown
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
                "source": "S1", "gap": "Does the award notice state the reasons?", "severity": "High",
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
        rows = [
            row for row in chunk_file(DATA_DIR / "dspcr/dspcr_2011_part_01.md")
            if row["meta"]["section"].startswith("DSPCR Regulation 9 -")
        ]
        retriever = Retriever.__new__(Retriever)
        retriever.col = Mock()
        retriever.col.get.side_effect = [
            {"ids": [row["id"] for row in rows], "documents": [row["text"] for row in rows],
             "metadatas": [row["meta"] for row in rows]},
            {"documents": [], "metadatas": []},
        ]

        source, = retriever._cited(notice)

        self.assertIn("£70,778", source.text)
        self.assertIn("less than 20% of the aggregate value", source.text)
        self.assertNotIn("(11) Subject to", source.text)
        self.assertIn("less than 20% of the aggregate value", build_prompt(notice, [source]))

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
