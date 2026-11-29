import io
import unittest
from unittest.mock import patch

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from streamlit.testing.v1 import AppTest

from compliance import Chunk, Result


def pdf_upload(*pages: bytes | None) -> io.BytesIO:
    writer = PdfWriter()
    for operators in pages:
        page = writer.add_blank_page(200, 200)
        if operators is None:
            continue
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
        })
        contents = DecodedStreamObject()
        contents.set_data(operators)
        page.replace_contents(contents.flate_encode())
    upload = io.BytesIO()
    writer.write(upload)
    upload.name = "replacement.pdf"
    return upload


TEXT_PAGE = b"BT /F1 12 Tf 10 10 Td (Public procurement draft) Tj ET"
SCAN_PAGE = b"q BI /W 1 /H 1 /CS /RGB /BPC 8 ID \xff\x00\x00 EI Q"


class UploadTest(unittest.TestCase):
    def setUp(self):
        self.app = AppTest.from_file("app.py")
        mock_upload = patch("streamlit.file_uploader", return_value=None)
        self.addCleanup(mock_upload.stop)
        self.upload = mock_upload.start()
        status = patch("compliance.ollama_status", return_value=(True, "Ollama is ready"))
        self.addCleanup(status.stop)
        status.start()

    def button(self, label):
        return next(button for button in self.app.button if button.label == label)

    def test_failed_replacement_preserves_edited_draft_and_clears_download(self):
        self.app.run()
        self.app.text_area[0].set_value("Edited procurement draft").run()
        analyse_result = Result(
            "Edited procurement draft", [],
            {"summary": "Draft", "applicable_clauses": [], "gaps": [], "checklist": []}, "test", 0,
        )
        with patch("compliance.Retriever"), patch("compliance.analyse", return_value=analyse_result):
            self.button("Check document").click().run()
        self.assertEqual(len(self.app.get("download_button")), 1)

        self.upload.return_value = pdf_upload(TEXT_PAGE, SCAN_PAGE)
        self.app.run()
        self.assertIn("page(s) 2", self.app.error[0].value)
        self.assertEqual(self.app.text_area[0].value, "Edited procurement draft")
        self.assertTrue(self.button("Check document").proto.disabled)
        self.assertFalse(self.app.get("download_button"))

        self.upload.return_value = None
        self.app.run()
        self.assertFalse(self.app.error)
        self.assertEqual(self.app.text_area[0].value, "Edited procurement draft")
        self.assertFalse(self.button("Check document").proto.disabled)
        self.assertFalse(self.app.get("download_button"))

    def test_text_pdf_accepts_intentional_blank_pages(self):
        self.upload.return_value = pdf_upload(TEXT_PAGE, None, b" \n", TEXT_PAGE)
        self.app.run()
        self.assertFalse(self.app.error)
        self.assertEqual(self.app.text_area[0].value, "Public procurement draft\nPublic procurement draft")

    def test_wholly_blank_pdf_cannot_be_reviewed(self):
        self.upload.return_value = pdf_upload(None)
        self.app.run()
        self.assertIn("No text found", self.app.error[0].value)
        self.assertTrue(self.button("Check document").proto.disabled)

    def test_notice_review_shows_flags_citations_and_report_download(self):
        self.app.run()
        self.button("Load sample MOD notice").click().run()
        self.assertIn("CRARRV", self.app.text_area[0].value)
        source = Chunk("S1", "The cited regulation text", {"section": "DSPCR Regulation 16"})
        result = Result(
            "Sample MOD notice", [source],
            {
                "summary": "A sample review.",
                "applicable_clauses": [],
                "gaps": [{
                    "gap": "Can the buyer show <OEM evidence>?",
                    "requirement": "DSPCR Regulation 16",
                    "severity": "High",
                    "recommendation": "Check the procurement file.",
                    "sources": ["S1"],
                }],
                "checklist": [],
            },
            "test", 0,
        )
        with patch("compliance.Retriever"), patch("compliance.analyse", return_value=result):
            self.button("Check document").click().run()

        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.subheader[0].value, "1 flag")
        self.assertTrue(any("&lt;OEM evidence&gt;" in block.value for block in self.app.get("html")))
        self.assertEqual(self.app.text[0].value, source.text)
        self.assertEqual(len(self.app.get("download_button")), 1)
