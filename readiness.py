"""Let a prospective supplier check their own draft response against the buyer's mandatory requirements."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from compliance import Chunk
from config import OLLAMA_MODEL, QUERY_PREFIX
from notice import Notice
from tender import OUTCOMES, Assessment, Passage, parse_inputs, review_tender

STATUSES = {
    OUTCOMES["supports"]: "Met",
    OUTCOMES["conflicts"]: "Conflict",
    OUTCOMES["unclear"]: "Unclear",
    OUTCOMES["missing"]: "Missing",
}
DISCLAIMER = "A count of the rows below. It is not a prediction of the buyer's decision; check each quote yourself."
RULES_NOTE = "Looked up in the local copy of published UK procurement law, guidance and DEFCONs. Not checked against your draft."
RULE_QUESTIONS = (
    "Rules for defence and security contracts awarded by the Ministry of Defence",
    "Conditions of participation suppliers must satisfy to tender",
    "Grounds on which a supplier is excluded from a procurement",
    "How tenders are assessed against award criteria",
)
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


def draft_passages(draft: str) -> dict[str, Passage]:
    """Split the supplier's draft into quotable passages, with the same rules and size limit as the tender check."""
    return parse_inputs("X | x", draft)[1]


def check_readiness(
    criteria: dict[str, str], passages: dict[str, Passage], model: str = OLLAMA_MODEL,
) -> list[ReadinessRow]:
    return readiness_rows(review_tender(criteria, passages, model))


def readiness_summary(rows: list[ReadinessRow]) -> str:
    counts = Counter(row.status for row in rows)
    noun = "requirement" if len(rows) == 1 else "requirements"
    parts = [f"{counts['Met']} of {len(rows)} {noun} evidenced"]
    for status, label in (("Conflict", "conflict"), ("Unclear", "unclear"), ("Missing", "missing")):
        if counts[status]:
            parts.append(f"{counts[status]} {label}{'s' if status == 'Conflict' and counts[status] > 1 else ''}")
    return "; ".join(parts)


def reference(row: ReadinessRow) -> str:
    """The section or attachment heading and paragraph of the quoted passage, as written in the draft."""
    if row.evidence:
        return row.evidence.location.partition(" · ")[2]
    return NO_REFERENCE if row.status == "Missing" else NOT_CHECKED


def rule_reference(rule) -> str:
    """Title, section and web address of a passage from the local corpus of published procurement documents."""
    meta = rule.meta
    title, section = meta.get("title", ""), meta.get("section", "")
    name = section if section.startswith(title) else f"{title} — {section}"
    return f"{name}\n{meta.get('url', '')}".strip()


def applicable_rules(notice: Notice, retriever) -> list[Chunk]:
    """The closest published passage for each supplier question. Passages are looked up, not judged against the draft."""
    questions = [f"What a {notice.stage} notice means for suppliers", *RULE_QUESTIONS]
    vectors = retriever.model.encode([QUERY_PREFIX + q for q in questions], normalize_embeddings=True).tolist()
    # Find a Tender notices are published under the Procurement Act 2023, so DSPCR 2011 text is left out.
    found = retriever.col.query(query_embeddings=vectors, n_results=1, where={"regime": {"$in": ["pa2023", "both"]}})
    return [
        Chunk(question, texts[0], metas[0])
        for question, texts, metas in zip(questions, found["documents"], found["metadatas"]) if texts
    ]


def readiness_markdown(
    rows: list[ReadinessRow], model: str, notice: Notice | None = None, rules: list | None = None,
) -> str:
    parts = ["# Bid readiness check", ""]
    if notice:
        parts.extend([f"Buyer document: {notice.title}, {notice.buyer}, Find a Tender notice {notice.notice_id}", notice.url, ""])
    parts.extend([f"**{readiness_summary(rows)}**", "", DISCLAIMER, "", f"Local model `{model}`", ""])
    for row in rows:
        parts.extend([f"## {row.requirement_id} — {row.status}", "", row.requirement, ""])
        if notice:
            parts.extend([f"**Buyer document:** {notice.reference(row.requirement_id)}", ""])
        parts.extend([f"**Your document:** {reference(row)}", ""])
        if row.evidence:
            parts.extend([*(f"> {line}" for line in row.evidence.text.splitlines()), ""])
        if row.action:
            parts.extend([f"**Fix:** {row.action}", ""])
    if rules:
        parts.extend(["## Published rules that may apply", "", RULES_NOTE, ""])
        for rule in rules:
            name, _, url = rule_reference(rule).partition("\n")
            parts.extend([f"### {rule.sid}", "", f"**Source:** {name}", url, "", *(f"> {line}" for line in rule.text.splitlines()), ""])
    return "\n".join(parts)
