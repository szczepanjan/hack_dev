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
DISCLAIMER = (
    "This is a count of the rows below, produced by a local model reading your draft. It is not a prediction "
    "of the buyer's decision and not a probability of winning. The buyer assesses the bid under their own "
    "published method. Check every row against the quoted passage before relying on it."
)
ACTIONS = {
    "Conflict": (
        "The quoted passage appears to fall short of or contradict this requirement. Change the offer so that "
        "it satisfies the requirement, then say so in the draft. If you cannot meet it, ask the buyer through "
        "their clarification route whether the requirement can be varied before you submit."
    ),
    "Unclear": (
        "The quoted passage is ambiguous or covers only part of this requirement. Rewrite it as a plain "
        "commitment that addresses every part of the requirement, including any number or deadline."
    ),
    "Missing": (
        "No passage in the draft addresses this requirement. Add a statement that commits to it, attach any "
        "document it asks for, and put it under a heading the buyer can find."
    ),
    "Unverified": (
        "The local model did not return a usable answer for this requirement. Check the draft against it by "
        "hand, or run the check again."
    ),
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


def readiness_markdown(rows: list[ReadinessRow], model: str) -> str:
    parts = [
        "# Bid readiness check", "", f"Self-check of a draft response · local model `{model}`", "",
        f"**{readiness_summary(rows)}**", "", DISCLAIMER, "",
    ]
    for row in rows:
        parts.extend([f"## {row.requirement_id} — {row.status}", "", f"The buyer asks: {row.requirement}", ""])
        if row.evidence:
            parts.extend([
                f"Your draft, {row.evidence.location}:", "",
                *(f"> {line}" for line in row.evidence.text.splitlines()), "",
            ])
        if row.action:
            parts.extend([f"**Before submitting:** {row.action}", ""])
    return "\n".join(parts)
