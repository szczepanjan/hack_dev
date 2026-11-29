"""Let a prospective supplier check their own draft response against the buyer's mandatory requirements."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from config import OLLAMA_MODEL
from tender import OUTCOMES, Assessment, Passage, review_tender

STATUSES = {
    OUTCOMES["supports"]: "Met",
    OUTCOMES["conflicts"]: "Conflict",
    OUTCOMES["unclear"]: "Unclear",
    OUTCOMES["missing"]: "Missing",
}
DISCLAIMER = "A count of the rows below. It is not a prediction of the buyer's decision; check each quote yourself."
NO_REFERENCE = "No passage in your draft covers this."
NOT_CHECKED = "Not checked: the local model gave no usable answer."
ACTIONS = {
    "Conflict": "Change this passage so it meets the requirement, or ask the buyer for a clarification.",
    "Unclear": "Rewrite this passage as a plain commitment covering every part of the requirement.",
    "Missing": "Add a passage or attachment that addresses this requirement.",
    "Unverified": "The local model gave no usable answer. Check this requirement by hand.",
}


@dataclass(frozen=True)
class ReadinessRow:
    requirement_id: str
    requirement: str
    status: str
    evidence: Passage | None = None
    action: str = ""


def readiness_rows(assessments: list[Assessment]) -> list[ReadinessRow]:
    rows = []
    for item in assessments:
        status = STATUSES[item.outcome]
        action = ACTIONS.get("Unverified" if status == "Unclear" and not item.evidence else status, "")
        rows.append(ReadinessRow(item.requirement_id, item.requirement, status, item.evidence, action))
    return rows


def check_readiness(
    criteria: dict[str, str], passages: dict[str, Passage], model: str = OLLAMA_MODEL,
) -> list[ReadinessRow]:
    return readiness_rows(review_tender(criteria, passages, model))


def readiness_summary(rows: list[ReadinessRow]) -> str:
    counts = Counter(row.status for row in rows)
    noun = "requirement" if len(rows) == 1 else "requirements"
    parts = [f"{counts['Met']} of {len(rows)} mandatory {noun} evidenced"]
    for status, label in (("Conflict", "conflict"), ("Unclear", "unclear"), ("Missing", "missing")):
        if counts[status]:
            parts.append(f"{counts[status]} {label}{'s' if status == 'Conflict' and counts[status] > 1 else ''}")
    return "; ".join(parts)


def reference(row: ReadinessRow) -> str:
    """The section or attachment heading and paragraph of the quoted passage, as written in the draft."""
    if row.evidence:
        return row.evidence.location.partition(" · ")[2]
    return NO_REFERENCE if row.status == "Missing" else NOT_CHECKED


def readiness_markdown(rows: list[ReadinessRow], model: str) -> str:
    parts = ["# Bid readiness check", "", f"**{readiness_summary(rows)}**", "", DISCLAIMER, "", f"Local model `{model}`", ""]
    for row in rows:
        parts.extend([
            f"## {row.requirement_id} — {row.status}", "", row.requirement, "",
            f"**Document reference:** {reference(row)}", "",
        ])
        if row.evidence:
            parts.extend([*(f"> {line}" for line in row.evidence.text.splitlines()), ""])
        if row.action:
            parts.extend([f"**Fix:** {row.action}", ""])
    return "\n".join(parts)
