"""Local check of a supplier's submission PDFs against a public Find a Tender notice and the compliance rules
built into the model. Each finding opens the PDF page it relies on, with the passage marked."""

import re
import time
from collections import Counter
from pathlib import Path

import pandas as pd
import streamlit as st

import checklist
import pdfdoc
import ui
from compliance import Retriever, ollama_status
from config import OLLAMA_MODEL, SAMPLE_DIR
from notice import fetch_notice, notice_from_pdf
from readiness import (
    DISCLAIMER, RULES_NOTE, applicable_rules, check_readiness, combine_documents, draft_passages, readiness_markdown,
    readiness_summary, reference, rule_reference, split_location,
)

ui.setup("Bid Readiness", ":material/fact_check:")
ok, message = ollama_status()
notice = st.session_state.get("bid_notice")
ui.navbar(["Supplier workspace", "Bid readiness", *([notice.notice_id] if notice else [])], ok, OLLAMA_MODEL)
ui.header(
    "Supplier workspace / Bid readiness", "Bid readiness",
    "Checks submission PDFs against the requirements in a Find a Tender notice and the compliance rules built "
    "into the local model. Each finding opens the page it relies on.",
    [("Source", "Find a Tender"), ("Rules", f"{len(checklist.LIBRARY)} in library"), ("Model", OLLAMA_MODEL),
     ("Inference", "This machine")],
)

demo = SAMPLE_DIR / "bid_readiness"
st.session_state.setdefault("bid_docs", [])


def plain(text: str) -> str:
    """Text safe to use as a widget label or option (labels render a little Markdown)."""
    return re.sub(r"[\[\]()!*_`#<>|~\\$]", "", text).strip()


def load(read, pdf: bytes | None = None, from_upload: bool = False) -> None:
    st.session_state.bid_from_upload = from_upload
    try:
        st.session_state.bid_notice = read()
        st.session_state.bid_notice_pdf = pdf
    except Exception as error:
        st.session_state.pop("bid_notice", None)
        st.error(f"The notice could not be read: {error} Check the link or notice ID, or upload the notice PDF.")


def uploaded_notice() -> None:
    """Runs only when the supplier adds or removes the notice PDF, not when the page is reopened."""
    if upload := st.session_state.bid_upload:
        load(lambda: notice_from_pdf(upload.getvalue()), upload.getvalue(), from_upload=True)
    elif st.session_state.get("bid_from_upload"):
        st.session_state.pop("bid_notice", None)


def read_pdfs(files: list[tuple[str, bytes]]) -> None:
    docs, errors = [], []
    for file, data in files:
        try:
            doc = pdfdoc.read_submission_pdf(plain(Path(file).stem.split("_", 1)[-1]) or "Document", data)
            docs.append({**doc, "file": file.split("_", 1)[-1] if file[:1].isdigit() else file})
        except ValueError as error:
            errors.append(str(error))
    st.session_state.bid_docs, st.session_state.bid_doc_errors = docs, errors


def uploaded_submission() -> None:
    if files := st.session_state.bid_pdfs:
        read_pdfs([(f.name, f.getvalue()) for f in files])
    else:
        st.session_state.bid_docs, st.session_state.bid_doc_errors = [], []


ui.step(1, "Buyer's notice", "Notice link, notice ID or PDF")
link, fetch = st.columns([4, 1], vertical_alignment="bottom")
source = link.text_input("Find a Tender notice link or ID", placeholder="https://www.find-tender.service.gov.uk/Notice/019426-2025")
if fetch.button("Fetch notice", disabled=not source.strip()):
    load(lambda: fetch_notice(source))
st.file_uploader("Notice PDF from Find a Tender", type="pdf", key="bid_upload", on_change=uploaded_notice)
if st.button("Load sample"):
    notice_pdf = (demo / "find_a_tender_019426-2025.pdf").read_bytes()
    load(lambda: notice_from_pdf(notice_pdf), notice_pdf)
    read_pdfs([(path.name, path.read_bytes()) for path in sorted((demo / "submission").glob("*.pdf"))])

notice = st.session_state.get("bid_notice")
if notice:
    with st.container(key="card_notice"):
        # Notice text is escaped in the panel and plain text below, so Markdown in it cannot load remote images.
        ui.notice_panel(
            f"Buyer's notice / Find a Tender {notice.notice_id}", notice.title,
            [("Buyer", notice.buyer), ("Stage", f"{notice.stage.capitalize()} notice"),
             ("Regime", "Procurement Act 2023" if notice.regime == "pa2023" else "DSPCR 2011"),
             ("Requirements", f"{len(notice.requirements)} items")],
            notice.url,
        )
        st.code("\n".join(f"{key}  {text}" for key, text in notice.requirements.items()), language=None, wrap_lines=True)
        if notice.stage in ("pipeline", "planning"):
            ui.callout("info", "Pipeline notice.",
                       "The items are the buyer's stated scope, not final tender criteria. Run the check again when the tender is published.")

ui.step(2, "Submission", "PDF files. Text is read on this machine.")
st.file_uploader("Submission PDFs", type="pdf", accept_multiple_files=True, key="bid_pdfs", on_change=uploaded_submission)
docs = st.session_state.bid_docs
for error in st.session_state.get("bid_doc_errors", []):
    st.error(error)
if docs:
    ui.documents_table(docs)

submission = combine_documents(docs)
passages = {}
if notice and submission.strip():
    try:
        passages = draft_passages(submission)
    except ValueError as error:
        st.error(str(error))

checks, skipped = ({}, {})
rules = []
if notice:
    checks, skipped = checklist.relevant(checklist.case(notice, submission))
    ui.step(3, "Compliance rules", f"{len(checks)} of {len(checklist.LIBRARY)} apply to this notice and submission")
    ui.checklist_panel(
        [(k, c.topic, c.why, c.source, c.url) for k, c in checks.items()],
        [(k, c.topic, c.why_not) for k, c in skipped.items()],
    )
    with st.expander(f"Rules that do not apply ({len(skipped)})"):
        ui.skipped_table([(k, c.topic, c.why_not) for k, c in skipped.items()])
    if st.session_state.get("bid_rules_for") != notice:
        st.session_state.bid_rules = []
        try:
            st.session_state.bid_rules = applicable_rules(notice, Retriever())
            st.session_state.bid_rules_for = notice
        except Exception:
            pass  # not indexed yet; looked up again on the next run
    rules = st.session_state.bid_rules
    with st.expander(f"Retrieved guidance ({len(rules)} passages)"):
        if rules:
            st.caption(RULES_NOTE)
        else:
            ui.callout("warning", "The local rules library is not indexed.", "Run python ingest.py, then reload the page.")
        for rule in rules:
            name, _, url = rule_reference(rule).partition("\n")
            st.markdown(f"**{rule.sid}: {name}**")
            st.code(f"{url}\n\n{rule.text}", language=None, wrap_lines=True)

basis = (notice, submission, OLLAMA_MODEL)
if st.session_state.get("bid_readiness_basis") != basis:
    st.session_state.pop("bid_readiness_rows", None)

ui.sidebar(ok, OLLAMA_MODEL)
if not ok:
    st.sidebar.error(message)
st.caption("The submission is processed on this machine. Only the public notice is fetched from Find a Tender.")

status = st.empty()
if st.button("Run check", type="primary", disabled=not (passages and ok)):
    st.session_state.pop("bid_readiness_rows", None)
    started = time.monotonic()
    try:
        with status.status(f"Running {len(notice.requirements) + len(checks)} checks", expanded=True):
            bar = st.progress(0.0)
            rows = check_readiness(
                notice.requirements, passages, checks=checks,
                on_progress=lambda i, n, key: bar.progress(i / n, text=f"{key} / {i} of {n}"),
            )
        status.empty()
        st.session_state.bid_readiness_basis = basis
        st.session_state.bid_readiness_rows = rows
        st.session_state.bid_readiness_seconds = round(time.monotonic() - started)
    except Exception as error:
        status.error(f"The check stopped: {error} Confirm that Ollama is running, then run the check again.")


@st.cache_data(show_spinner=False, max_entries=64)
def page_image(pdf: bytes, text: str, page_hint: int | None) -> tuple[int, int, bytes] | None:
    """(1-based page, page count, PNG with the passage marked), or None when the text is not found."""
    hit = pdfdoc.locate(pdf, text, page_hint)
    if not hit:
        return None
    return hit[0] + 1, pdfdoc.page_count(pdf), pdfdoc.render(pdf, hit[0], hit[1])


if rows := st.session_state.get("bid_readiness_rows"):
    seconds = st.session_state.get("bid_readiness_seconds")
    ui.step(4, "Results", f"{OLLAMA_MODEL}{f' / {seconds} s' if seconds else ''}")
    missing = [row for row in rows if row.label == "Missing"]
    by_kind = Counter(row.kind for row in missing)
    if missing:
        ui.callout("warning", f"{len(missing)} items are missing from the submission.",
                   f"{by_kind['Requirement']} buyer requirements and {by_kind['Compliance']} compliance rules. "
                   "Open each one under Evidence to see the page it relies on.")
    else:
        ui.callout("success", "All checked items are present in the submission.", "Review each cited page before you submit.")

    def group(kind, label, source, not_relevant=None):
        kind_rows = [row for row in rows if row.kind == kind]
        reasons = Counter(row.note.rstrip(".") for row in kind_rows if row.label == "Missing")
        return {"kind": kind, "label": label, "source": source, "checked": len(kind_rows),
                "existing": sum(1 for row in kind_rows if row.label == "Existing"),
                "missing": sum(1 for row in kind_rows if row.label == "Missing"), "not_relevant": not_relevant,
                "reasons": "; ".join(f"{n} {reason.lower()}" for reason, n in reasons.items())}

    ui.summary_table([
        group("Requirement", "Buyer's requirements", f"Find a Tender notice {notice.notice_id}"),
        group("Compliance", "Compliance rules", "Built into the model", len(skipped)),
    ])
    st.caption(f"{readiness_summary(rows)}. {DISCLAIMER}")

    ui.step(5, "Evidence", "Select a finding to open the page it relies on")
    pick, view = st.columns([2, 5], gap="large")
    lead = next(iter({t.rpartition(": ")[0] for t in notice.requirements.values()}), "")

    def title(row) -> str:
        return row.check.topic if row.check else row.requirement.removeprefix(f"{lead}: ")

    with pick:
        show = st.segmented_control("Show", ["Missing", "All"], default="Missing", key="evidence_filter",
                                    label_visibility="collapsed") or "Missing"
        listed = [row for row in rows if show == "All" or row.label == "Missing"] or rows
        by_id = {row.requirement_id: row for row in rows}
        with st.container(key="evidence_list"):
            picked = st.radio(
                "Finding", [row.requirement_id for row in listed], key=f"evidence_pick_{show}", label_visibility="collapsed",
                format_func=lambda k: plain(f"{k}  {title(by_id[k])}" + ("" if show == "Missing" else f"  /  {by_id[k].label}")),
            )
    row = by_id[picked]
    with view:
        ui.evidence_header(f"{row.requirement_id} / {'Requirement' if row.kind == 'Requirement' else 'Compliance rule'}",
                           title(row), row.label, row.note)
        options = ["Submission", "Buyer's notice" if row.kind == "Requirement" else "Rule"]
        default = options[0] if row.evidence else options[1]
        shown = st.segmented_control("Document", options, default=default, key=f"evidence_view_{picked}",
                                     label_visibility="collapsed") or default
        docs_by_name = {doc["name"]: doc for doc in docs}
        if shown == "Submission" and row.evidence:
            name, section, number = split_location(row.evidence)
            page, heading = pdfdoc.page_of(section)
            doc = docs_by_name.get(name)
            found = page_image(doc["pdf"], row.evidence.text, page) if doc else None
            ui.fields([("Document", doc["file"] if doc else name),
                       ("Page", f"{found[0]} of {found[1]}" if found else (str(page) if page else "")),
                       ("Section", heading), ("Paragraph", number), ("Suggested action", row.action)])
            if found:
                with st.container(key="evidence_page"):
                    st.image(found[2], width=760)
            else:
                st.code(row.evidence.text, language=None, wrap_lines=True)
        elif shown == "Submission":
            ui.callout("warning", "Not in the submission.",
                       "No passage of the submission PDFs covers this. " + (row.action or ""))
        elif shown == "Buyer's notice":
            item = row.requirement.removeprefix(f"{lead}: ")
            pdf = st.session_state.get("bid_notice_pdf")
            found = page_image(pdf, item, None) if pdf else None
            ui.fields([("Document", f"Find a Tender notice {notice.notice_id}"),
                       ("Page", f"{found[0]} of {found[1]}" if found else ""),
                       ("Reference", notice.reference(row.requirement_id)), ("Suggested action", row.action)],
                      ("Open the official notice", notice.url))
            if found:
                with st.container(key="evidence_page"):
                    st.image(found[2], width=760)
            else:
                st.code(row.requirement, language=None, wrap_lines=True)
        else:
            check = row.check
            ui.fields([("Rule", check.text), ("Applies because", check.why), ("Background", check.background),
                       ("Suggested action", row.action)], (check.source, check.url))

    with st.expander("Findings table"):
        st.dataframe(
            pd.DataFrame([{"ID": r.requirement_id, "Type": r.kind, "Status": r.label, "Note": r.note,
                           "Your document": reference(r)} for r in rows]),
            hide_index=True, width="stretch", row_height=32, height=32 * (len(rows) + 1) + 3,
        )
    st.download_button(
        "Export report (.md)", readiness_markdown(rows, OLLAMA_MODEL, notice, rules, skipped),
        file_name="bid_readiness_check.md", mime="text/markdown", on_click="ignore",
    )
