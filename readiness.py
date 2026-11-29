"""Let a prospective supplier check their own submission against the buyer's requirements and the compliance
checklist built into the model."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from checklist import LIBRARY, Check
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
# What the supplier sees: two words only. The note says gently why a row is still missing.
LABELS = {"Met": "Existing", "Conflict": "Missing", "Unclear": "Missing", "Missing": "Missing"}
NOTES = {
    "Met": "Covered in your submission.",
    "Conflict": "Mentioned, but not as the buyer asks.",
    "Unclear": "Possibly covered; worth a second look.",
    "Missing": "Not found in your submission.",
    "Unverified": "Not checked automatically.",
}
RULES_NOTE = "Looked up in the local copy of published UK procurement law, guidance and DEFCONs. Not checked against your submission."
RULE_QUESTIONS = (
    "Rules for defence and security contracts awarded by the Ministry of Defence",
    "Conditions of participation suppliers must satisfy to tender",
    "Grounds on which a supplier is excluded from a procurement",
    "How tenders are assessed against award criteria",
)
NO_REFERENCE = "No passage in your submission covers this."
NOT_CHECKED = "Not checked: the local model gave no usable answer."
ACTIONS = {
    "Conflict": "Consider aligning this passage with the buyer's wording, or asking the buyer to clarify.",
    "Unclear": "Consider stating this as a plain commitment that covers every part of the requirement.",
    "Missing": "Consider adding a passage or attachment that addresses this requirement.",
    "Unverified": "Worth checking this requirement by hand.",
}
DOC_SEP = " › "  # joins a submission document's name to its section heading


@dataclass(frozen=True)
class ReadinessRow:
    requirement_id: str
    requirement: str
    status: str
    evidence: Passage | None = None
    action: str = ""

    @property
    def label(self) -> str:
        return LABELS[self.status]

    @property
    def kind(self) -> str:
        return "Compliance" if self.requirement_id in LIBRARY else "Requirement"

    @property
    def check(self) -> Check | None:
        return LIBRARY.get(self.requirement_id)

    @property
    def source(self) -> tuple[str, str] | None:
        """Title and web address of the published rule behind a compliance row."""
        return (self.check.source, self.check.url) if self.check else None

    @property
    def note(self) -> str:
        return NOTES["Unverified" if self.status == "Unclear" and not self.evidence else self.status]


def readiness_rows(assessments: list[Assessment]) -> list[ReadinessRow]:
    rows = []
    for item in assessments:
        status = STATUSES[item.outcome]
        action = ACTIONS.get("Unverified" if status == "Unclear" and not item.evidence else status, "")
        rows.append(ReadinessRow(item.requirement_id, item.requirement, status, item.evidence, action))
    return rows


def combine_documents(documents: list[dict]) -> str:
    """One text for the checker from several submission documents. Each section heading is prefixed with its
    document's name, so every quoted passage says which document it came from."""
    parts = []
    for doc in documents:
        name, text = doc["name"].strip() or "Document", doc["text"].strip()
        if not text:
            continue
        if not re.match(r"#{1,6}[ \t]", text):
            text = f"## {name}\n\n{text}"
        else:
            text = re.sub(r"(?m)^(#{1,6})[ \t]+(.+)$", lambda m: f"{m.group(1)} {name}{DOC_SEP}{m.group(2).strip()}", text)
        parts.append(text)
    return "\n\n".join(parts)


def split_location(passage: Passage) -> tuple[str, str, str]:
    """(document, section heading, paragraph number) of a passage from `combine_documents` text."""
    heading, _, number = passage.location.partition(" · ")[2].rpartition(", paragraph ")
    document, sep, section = heading.partition(DOC_SEP)
    return (document, section, number) if sep else ("Submission", heading, number)


def draft_passages(draft: str) -> dict[str, Passage]:
    """Split the submission into quotable passages, with the same rules and size limit as the tender check."""
    return parse_inputs("X | x", draft)[1]


def check_readiness(
    criteria: dict[str, str], passages: dict[str, Passage], model: str = OLLAMA_MODEL,
    checks: dict[str, Check] | None = None, on_progress=None,
) -> list[ReadinessRow]:
    """The notice's requirements, then the compliance checks that apply, each checked against the submission."""
    items = {**criteria, **{key: check.text for key, check in (checks or {}).items()}}
    return readiness_rows(review_tender(items, passages, model, on_progress=on_progress))


def _count(rows: list[ReadinessRow], noun: str) -> str:
    counts = Counter(row.label for row in rows)
    summary = f"{counts['Existing']} of {len(rows)} {noun}{'' if len(rows) == 1 else 's'} existing in your submission"
    return f"{summary}; {counts['Missing']} missing" if counts["Missing"] else summary


def readiness_summary(rows: list[ReadinessRow]) -> str:
    requirements = [row for row in rows if row.kind == "Requirement"]
    checks = [row for row in rows if row.kind == "Compliance"]
    parts = [_count(requirements, "requirement")] if requirements else []
    if checks:
        parts.append(_count(checks, "compliance check"))
    return " · ".join(parts)


def reference(row: ReadinessRow) -> str:
    """The document, section and paragraph of the quoted passage, as written in the submission."""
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
    # Only the regime the notice was published under is searched, plus documents that apply to both.
    found = retriever.col.query(query_embeddings=vectors, n_results=1, where={"regime": {"$in": [notice.regime, "both"]}})
    return [
        Chunk(question, texts[0], metas[0])
        for question, texts, metas in zip(questions, found["documents"], found["metadatas"]) if texts
    ]


def _row_markdown(parts: list[str], row: ReadinessRow, notice: Notice | None) -> None:
    title = f"{row.check.topic}: " if row.check else ""
    parts.extend([f"## {row.requirement_id} — {row.label}", "", f"{title}{row.requirement}", "", f"_{row.note}_", ""])
    if row.source:
        parts.extend([f"**Rule:** {row.source[0]}", row.source[1], ""])
    elif notice:
        parts.extend([f"**Buyer document:** {notice.reference(row.requirement_id)}", ""])
    parts.extend([f"**Your document:** {reference(row)}", ""])
    if row.evidence:
        parts.extend([*(f"> {line}" for line in row.evidence.text.splitlines()), ""])
    if row.action:
        parts.extend([f"**Suggestion:** {row.action}", ""])


def readiness_markdown(
    rows: list[ReadinessRow], model: str, notice: Notice | None = None, rules: list | None = None,
    skipped: dict[str, Check] | None = None,
) -> str:
    parts = ["# Bid readiness check", ""]
    if notice:
        parts.extend([f"Buyer document: {notice.title}, {notice.buyer}, Find a Tender notice {notice.notice_id}", notice.url, ""])
    parts.extend([f"**{readiness_summary(rows)}**", "", DISCLAIMER, "", f"Local model `{model}`", ""])
    for kind, heading in (("Requirement", "# Buyer's requirements"), ("Compliance", "# Compliance checks")):
        kind_rows = [row for row in rows if row.kind == kind]
        if kind_rows and any(row.kind == "Compliance" for row in rows):
            parts.extend([heading, ""])
        for row in kind_rows:
            _row_markdown(parts, row, notice)
    if skipped:
        parts.extend(["# Compliance checks not relevant to this case", "", "| ID | Rule | Reason |", "|---|---|---|"])
        parts.extend([f"| {key} | {check.topic} | {check.why_not} |" for key, check in skipped.items()] + [""])
    if rules:
        parts.extend(["## Published rules that may apply", "", RULES_NOTE, ""])
        for rule in rules:
            name, _, url = rule_reference(rule).partition("\n")
            parts.extend([f"### {rule.sid}", "", f"**Source:** {name}", url, "", *(f"> {line}" for line in rule.text.splitlines()), ""])
    return "\n".join(parts)
