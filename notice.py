"""Read the buyer's stated requirements from a public Find a Tender notice (official API or the notice PDF)."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

import requests

SITE = "https://www.find-tender.service.gov.uk"
MAX_ITEMS = 12
FIELD_HEADINGS = (
    "Total value", "Contract dates", "Main category", "CPV classifications", "Commercial tool", "Lot ",
    "Options", "Contract locations", "Participation", "Submission", "Procedure", "Contracting authority",
)


@dataclass(frozen=True)
class Notice:
    notice_id: str
    title: str
    buyer: str
    stage: str
    requirements: dict[str, str]
    regime: str = "pa2023"  # "dspcr" for notices under the Defence and Security Public Contracts Regulations 2011

    @property
    def url(self) -> str:
        return f"{SITE}/Notice/{self.notice_id}"

    def reference(self, key: str) -> str:
        return f"Find a Tender notice {self.notice_id}, Description, item {key.lstrip('R')}"


def notice_id(source: str) -> str:
    match = re.search(r"\b(\d{6}-\d{4})\b", source)
    if not match:
        raise ValueError("Enter a Find a Tender notice link or ID such as 019426-2025.")
    return match.group(1)


def requirements_from_description(description: str, wrapped: bool = False) -> dict[str, str]:
    """Each numbered item of the notice description, in the notice's own words, prefixed by the list's lead-in."""
    lines = [line.strip() for line in description.splitlines() if line.strip()]
    items: dict[str, str] = {}
    lead = ""
    pending: list[str] = []
    for line in lines:
        match = re.match(r"(\d{1,2})[.)]\s+(\S.*)", line)
        if match and int(match.group(1)) == len(items) + 1:
            # Lines between two numbered items belong to the earlier item.
            if items and pending:
                items[last] = " ".join([items[last], *pending])
            pending = []
            last = f"R{match.group(1)}"
            items[last] = match.group(2)
        elif items and match and match.group(1) == "1":
            # A second numbered list starts here; only the first list is read.
            break
        elif items:
            pending.append(line)
        else:
            lead = line
    # After the last item, only the rest of a sentence that a PDF wrapped onto the next line is kept.
    for line in pending if wrapped else []:
        if items[last].endswith((".", ";", ":")):
            break
        items[last] = f"{items[last]} {line}"
    if not items:
        raise ValueError(
            "This notice has no numbered list of requirements in its description. "
            "This demo reads numbered scope items only."
        )
    if len(items) > MAX_ITEMS:
        raise ValueError(f"This notice lists {len(items)} items; the demo checks up to {MAX_ITEMS}.")
    lead = lead if lead.endswith(":") else ""
    return {key: f"{lead} {text}".strip() for key, text in items.items()}


def notice_from_release(package: dict) -> Notice:
    release = package["releases"][-1]
    tender = release["tender"]
    return Notice(
        release["id"], tender.get("title", ""), release.get("buyer", {}).get("name", ""),
        ", ".join(release.get("tag", [])), requirements_from_description(tender.get("description", "")),
        # Find a Tender gives DSPCR notices the legal basis of Directive 2009/81/EC.
        "dspcr" if tender.get("legalBasis", {}).get("id") == "32009L0081" else "pa2023",
    )


def fetch_notice(source: str) -> Notice:
    """Download one public notice from the Find a Tender API. No bid text is sent."""
    response = requests.get(f"{SITE}/api/1.0/ocdsReleasePackages/{notice_id(source)}", timeout=20)
    if response.status_code == 404:
        raise ValueError("Find a Tender has no notice with that ID.")
    response.raise_for_status()
    return notice_from_release(response.json())


def notice_from_pdf(data: bytes) -> Notice:
    from pypdf import PdfReader

    text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
    lines = [line.strip() for line in text.splitlines() if line.strip() and not re.fullmatch(r"\s*Page \d+ to \d+\s*", line)]
    text = "\n".join(lines)
    link = re.search(r"find-\s*tender\.service\.gov\.uk/Notice/\s*(\d{6}-\d{4})", text)
    if not link:
        raise ValueError("This PDF is not a notice downloaded from Find a Tender.")
    # After the link come the notice stage, its title and the buyer, then the notice type line.
    header = text[link.end():].split("\n")[1:4]
    stage, title, buyer = (header + ["", "", ""])[:3]
    body = text.partition("\nDescription\n")[2]
    end = min((i for i in (body.find(f"\n{heading}") for heading in FIELD_HEADINGS) if i >= 0), default=len(body))
    # The stage is used in headings, so only its letters are kept.
    stage = re.sub(r"[^a-z ]", "", stage.lower()).strip()
    # A Procurement Act notice names the Act in its notice type line, even if its text also cites the older regulations.
    cites_dspcr = re.search(r"Defence and Security Public Contracts Regulations|2009/81", text)
    regime = "dspcr" if cites_dspcr and "Procurement Act 2023" not in text else "pa2023"
    return Notice(link.group(1), title, buyer, stage, requirements_from_description(body[:end], wrapped=True), regime)
