"""Submission PDFs: read them into checkable passages that keep their page number, find a passage's exact
position on its page, and render that page with the passage marked.

Reading uses pypdf's layout extraction, which keeps paragraph breaks as blank lines. Running headers and
footers ("Page 2 of 5", lines repeated on every page or set in capitals) are dropped, and so are lines laid
out in widely spaced columns (figure labels, tables). A single short line without closing punctuation is a
heading. The output is the Markdown the checker already reads, one section per page and heading:
"## p.2 › Section 3 — Delivery".
"""

from __future__ import annotations

import io
import re
from collections import Counter

import pypdfium2 as pdfium
from pypdf import PdfReader

PAGE_TAG = re.compile(r"^p\.(\d+)(?: › (.*))?$")
COLUMNS = re.compile(r"\S {3,}\S")             # figure labels and table cells, not prose
FOLIO = re.compile(r"\bpage \d+ (of|/) \d+\b", re.I)
HIGHLIGHT_FILL = (45, 114, 210, 46)              # accent #2d72d2 at 18%
HIGHLIGHT_LINE = (45, 114, 210, 255)


def _blocks(text: str) -> list[list[str]]:
    blocks, current = [], []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            if current:
                blocks.append(current)
            current = []
        else:
            current.append(line)
    return blocks + ([current] if current else [])


def _heading(block: list[str]) -> bool:
    line = block[0]
    return len(block) == 1 and len(line) <= 120 and not line.endswith((".", ",", ";", ":")) and not line[0].islower()


def pdf_to_markdown(data: bytes) -> tuple[str, int]:
    """(Markdown with one '## p.N › heading' section per page and heading, page count)."""
    reader = PdfReader(io.BytesIO(data))
    pages = [page.extract_text(extraction_mode="layout") or "" for page in reader.pages]
    repeated = Counter(line.strip() for text in pages for line in set(text.splitlines()) if line.strip())
    parts, heading = [], ""
    for number, text in enumerate(pages, 1):
        current = None
        for block in _blocks(text):
            lines = [line for line in block if not COLUMNS.search(line) and not FOLIO.search(line)
                     and not (len(pages) > 1 and repeated[line] == len(pages))]
            if not lines:
                continue
            letters = "".join(ch for ch in " ".join(lines) if ch.isalpha())
            if letters and letters.isupper():
                continue                                  # running header set in capitals
            if _heading(lines):
                heading = lines[0]
                current = None
                continue
            section = f"p.{number}" + (f" › {heading}" if heading else "")
            if section != current:
                parts.append(f"## {section}")
                current = section
            parts.append(" ".join(lines))
    return "\n\n".join(parts), len(pages)


def read_submission_pdf(name: str, data: bytes) -> dict:
    """A submission document: its name, the PDF bytes, the page count and the checkable Markdown text."""
    try:
        text, pages = pdf_to_markdown(data)
    except Exception as error:
        raise ValueError(f"{name} could not be read as a PDF ({error}). Export it again as a PDF and upload it.") from error
    if not re.search(r"^[^#\n].{20,}", text, re.M):
        raise ValueError(f"No text was found in {name}. Run OCR on the PDF, then upload it again.")
    return {"name": name, "pdf": data, "pages": pages, "text": text}


def page_of(section: str) -> tuple[int | None, str]:
    """(1-based page, heading) from a section label written by pdf_to_markdown."""
    match = PAGE_TAG.match(section)
    return (int(match.group(1)), match.group(2) or "") if match else (None, section)


def locate(data: bytes, text: str, page_hint: int | None = None) -> tuple[int, list[tuple[float, float, float, float]]] | None:
    """(0-based page index, rectangles in PDF points) of the passage on its page, or None.

    Searches for the opening words (shortening if a line break interrupts them), then extends the match to
    the passage's closing words, so a paragraph that wraps over several lines is marked whole."""
    words = text.split()
    if not words:
        return None
    pdf = pdfium.PdfDocument(data)
    try:
        order = list(range(len(pdf)))
        if page_hint and 1 <= page_hint <= len(pdf):
            order.remove(page_hint - 1)
            order.insert(0, page_hint - 1)
        for index in order:
            textpage = pdf[index].get_textpage()
            for n in (8, 6, 4, 3, 2):
                if n > len(words) and n != 2:
                    continue
                found = _find(textpage, " ".join(words[:n]))
                if not found:
                    continue
                start, end = found
                tail = " ".join(words[-4:])
                for hit in _all(textpage, tail):
                    if hit[0] >= start and hit[0] - start < len(text) * 2:
                        end = max(end, hit[1])
                        break
                rects = [textpage.get_rect(i) for i in range(textpage.count_rects(start, end - start))]
                return index, rects
        return None
    finally:
        pdf.close()


def _find(textpage, query: str) -> tuple[int, int] | None:
    searcher = textpage.search(query, match_case=False)
    try:
        hit = searcher.get_next()
        return (hit[0], hit[0] + hit[1]) if hit else None
    finally:
        searcher.close()


def _all(textpage, query: str):
    searcher = textpage.search(query, match_case=False)
    try:
        while hit := searcher.get_next():
            yield hit[0], hit[0] + hit[1]
    finally:
        searcher.close()


def page_count(data: bytes) -> int:
    pdf = pdfium.PdfDocument(data)
    try:
        return len(pdf)
    finally:
        pdf.close()


def render(data: bytes, page_index: int, rects=(), scale: float = 1.6) -> bytes:
    """PNG of one page; the passage's lines are boxed in the selection blue."""
    from PIL import Image, ImageDraw

    pdf = pdfium.PdfDocument(data)
    try:
        page = pdf[page_index]
        height = page.get_height()
        image = page.render(scale=scale).to_pil().convert("RGBA")
    finally:
        pdf.close()
    if rects:
        overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        for left, bottom, right, top in rects:
            box = ((left - 2) * scale, (height - top - 2) * scale, (right + 2) * scale, (height - bottom + 2) * scale)
            draw.rectangle(box, fill=HIGHLIGHT_FILL)
        lefts, tops = [r[0] for r in rects], [r[3] for r in rects]
        rights, bottoms = [r[2] for r in rects], [r[1] for r in rects]
        outline = ((min(lefts) - 5) * scale, (height - max(tops) - 5) * scale,
                   (max(rights) + 5) * scale, (height - min(bottoms) + 5) * scale)
        draw.rectangle(outline, outline=HIGHLIGHT_LINE, width=max(2, int(scale)))
        image = Image.alpha_composite(image, overlay)
    out = io.BytesIO()
    image.convert("RGB").save(out, format="PNG", optimize=True)
    return out.getvalue()
