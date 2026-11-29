"""Build the sample submission PDFs (a fictional supplier) from the Markdown sources.

Usage: python scripts/make_sample_pdfs.py
Reads data/sample/bid_readiness/submission_src/*.md and writes submission/<same name>.pdf: A4 pages with a running
header, a title block, headings, wrapped paragraphs, a page footer and, where the source says [[flowchart]], a
drawn delivery flowchart. Text is real PDF text, so it can be extracted and located on the page.
"""

from __future__ import annotations

import re
from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject

ROOT = Path(__file__).resolve().parent.parent / "data" / "sample" / "bid_readiness"
SUPPLIER = "Annapurna Fleet Services"
W, H = 595.28, 841.89
LEFT, RIGHT, TOP, BOTTOM = 64, 64, 92, 72
WIDTH = W - LEFT - RIGHT
FLOW = [("Contract", "award"), ("Build and", "fit-out"), ("Ship to", "Kathmandu"), ("Escort", "to site"), ("Inspection,", "acceptance")]


def width(text: str, size: float) -> float:
    """Approximate Helvetica advance widths (enough for wrapping)."""
    total = 0.0
    for ch in text:
        if ch in "il.,;:'|!()[]ftjI ":
            total += 0.28
        elif ch in "mwMW@":
            total += 0.85
        elif ch.isupper():
            total += 0.67
        elif ch.isdigit():
            total += 0.556
        else:
            total += 0.53
    return total * size


def wrap(text: str, size: float, limit: float) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and width(trial, size) > limit:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + ([line] if line else [])


def pdf_text(text: str) -> str:
    raw = text.encode("cp1252", errors="replace").decode("latin-1")
    return raw.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class Page:
    def __init__(self):
        self.ops: list[str] = []
        self.y = H - TOP

    def text(self, x: float, y: float, s: str, size: float, bold: bool = False, grey: bool = False) -> None:
        colour = "0.42 0.45 0.49 rg" if grey else "0.12 0.13 0.14 rg"
        self.ops.append(f"BT {colour} /{'F2' if bold else 'F1'} {size} Tf {x:.2f} {y:.2f} Td ({pdf_text(s)}) Tj ET")

    def line(self, x1, y1, x2, y2, grey: float = 0.75, w: float = 0.6) -> None:
        self.ops.append(f"{grey} G {w} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S")


def flowchart(page: Page) -> None:
    """Five boxes with arrows: the delivery route. Labels are text inside the boxes."""
    box_w, gap, box_h = 82, (WIDTH - 5 * 82) / 4, 38
    top = page.y - 6
    for i, (a, b) in enumerate(FLOW):
        x = LEFT + i * (box_w + gap)
        page.ops.append(f"0.12 0.13 0.14 RG 0.8 w {x:.2f} {top - box_h:.2f} {box_w} {box_h} re S")
        page.text(x + 8, top - 15, a, 8.5, bold=True)
        page.text(x + 8, top - 27, b, 8.5)
        if i < len(FLOW) - 1:
            ax, ay = x + box_w + 3, top - box_h / 2
            page.line(ax, ay, ax + gap - 8, ay, grey=0.12, w=0.8)
            page.ops.append(f"0.12 0.13 0.14 rg {ax + gap - 8:.2f} {ay + 3:.2f} m {ax + gap - 3:.2f} {ay:.2f} l {ax + gap - 8:.2f} {ay - 3:.2f} l f")
    page.y = top - box_h - 18


def build(source: Path, out: Path) -> None:
    title = source.stem.split("_", 1)[-1]
    blocks = [b.strip() for b in re.split(r"\n\s*\n", source.read_text(encoding="utf-8")) if b.strip()]
    pages: list[Page] = [Page()]
    page = pages[0]
    page.text(LEFT, page.y, title, 20)
    page.text(LEFT, page.y - 18, f"{SUPPLIER} (fictional supplier) / Response to Find a Tender notice 019426-2025", 9, grey=True)
    page.line(LEFT, page.y - 30, W - RIGHT, page.y - 30)
    page.y -= 58

    def room(need: float) -> Page:
        nonlocal page
        if page.y - need < BOTTOM:
            page = Page()
            pages.append(page)
        return page

    for block in blocks:
        if block == "[[flowchart]]":
            room(70)
            flowchart(page)
        elif block.startswith("#"):
            room(40)
            page.y -= 6
            page.text(LEFT, page.y, block.lstrip("#").strip(), 12, bold=True)
            page.y -= 20
        else:
            lines = wrap(" ".join(block.split()), 10, WIDTH)
            room(14 * len(lines) + 10)
            for text in lines:
                page.text(LEFT, page.y, text, 10)
                page.y -= 14
            page.y -= 10

    writer = PdfWriter()
    fonts = DictionaryObject({
        NameObject(f"/F{i}"): DictionaryObject({
            NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject(base), NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
        }) for i, base in ((1, "/Helvetica"), (2, "/Helvetica-Bold"))
    })
    for number, p in enumerate(pages, 1):
        p.text(LEFT, H - 52, f"{SUPPLIER.upper()} / {title.upper()}", 7.5, grey=True)
        p.line(LEFT, 58, W - RIGHT, 58)
        p.text(LEFT, 44, "Fictional supplier, prepared for a product demonstration", 7.5, grey=True)
        p.text(W - RIGHT - 52, 44, f"Page {number} of {len(pages)}", 7.5, grey=True)
        pdf_page = writer.add_blank_page(W, H)
        pdf_page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): fonts,
                                                               NameObject("/ProcSet"): ArrayObject([NameObject("/PDF"), NameObject("/Text")])})
        stream = DecodedStreamObject()
        stream.set_data("\n".join(p.ops).encode("latin-1"))
        pdf_page.replace_contents(stream.flate_encode())
    writer.add_metadata({"/Title": f"{title} - {SUPPLIER}", "/Author": f"{SUPPLIER} (fictional)"})
    with out.open("wb") as handle:
        writer.write(handle)


if __name__ == "__main__":
    (ROOT / "submission").mkdir(exist_ok=True)
    for src in sorted((ROOT / "submission_src").glob("*.md")):
        target = ROOT / "submission" / f"{src.stem}.pdf"
        build(src, target)
        print(target.relative_to(ROOT.parent.parent.parent))
