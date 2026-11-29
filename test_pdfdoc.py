import importlib.util
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfWriter

import pdfdoc
import ui

spec = importlib.util.spec_from_file_location("make_sample_pdfs", Path(__file__).parent / "scripts" / "make_sample_pdfs.py")
make_sample_pdfs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make_sample_pdfs)


def build(markdown: str) -> bytes:
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder) / "1_Plan.md", Path(folder) / "plan.pdf"
        source.write_text(markdown, encoding="utf-8")
        make_sample_pdfs.build(source, target)
        return target.read_bytes()


class SubmissionPdfTest(unittest.TestCase):
    def test_reads_headings_and_paragraphs_with_their_page_and_drops_headers_footers_and_figures(self):
        data = build("## Delivery\n\nAll vehicles arrive within 20 weeks.\n\n[[flowchart]]\n\nFigure 1. Delivery route.\n\n"
                     "## Support\n\nSpare parts are held in Kathmandu.")
        text, pages = pdfdoc.pdf_to_markdown(data)
        self.assertEqual(pages, 1)
        self.assertEqual(text, "## p.1 › Delivery\n\nAll vehicles arrive within 20 weeks.\n\nFigure 1. Delivery route.\n\n"
                               "## p.1 › Support\n\nSpare parts are held in Kathmandu.")
        self.assertEqual(pdfdoc.page_of("p.1 › Support"), (1, "Support"))
        index, rects = pdfdoc.locate(data, "Spare parts are held in Kathmandu.", 1)
        self.assertEqual(index, 0)
        self.assertTrue(rects)

    def test_a_pdf_without_text_says_to_run_ocr(self):
        writer, out = PdfWriter(), io.BytesIO()
        writer.add_blank_page(200, 200)
        writer.write(out)
        with self.assertRaisesRegex(ValueError, "No text was found in Scan.pdf. Run OCR"):
            pdfdoc.read_submission_pdf("Scan.pdf", out.getvalue())

    def test_evidence_fields_escape_document_text(self):
        with patch("ui.st.html") as html:
            ui.fields([("Section", '<img src="https://x.test/a.png">')], ("Source", "https://www.gov.uk/x"))
        shown = html.call_args.args[0]
        self.assertNotIn("<img", shown)
        self.assertIn("&lt;img", shown)
        self.assertIn('href="https://www.gov.uk/x"', shown)


if __name__ == "__main__":
    unittest.main()
