"""Local self-check of a supplier's draft response against a public Find a Tender notice."""

import streamlit as st

from compliance import Retriever, ollama_status
from config import OLLAMA_MODEL, SAMPLE_DIR
from notice import fetch_notice, notice_from_pdf
from readiness import (
    DISCLAIMER, RULES_NOTE, applicable_rules, check_readiness, draft_passages, readiness_markdown, readiness_summary,
    reference, rule_reference,
)

st.set_page_config(page_title="Bid Readiness Check", layout="wide")
st.title("Bid Readiness Check")
st.caption("Check your draft against the requirements in the buyer's Find a Tender notice before you submit.")

demo = SAMPLE_DIR / "bid_readiness"
st.session_state.setdefault("bid_draft", "")


def load(read, from_upload: bool = False) -> None:
    st.session_state.bid_from_upload = from_upload
    try:
        st.session_state.bid_notice = read()
    except Exception as error:
        st.session_state.pop("bid_notice", None)
        st.error(f"The notice could not be read. {error}")


def uploaded() -> None:
    """Runs only when the supplier adds or removes a PDF, not when the page is reopened."""
    if upload := st.session_state.bid_upload:
        load(lambda: notice_from_pdf(upload.getvalue()), from_upload=True)
    elif st.session_state.get("bid_from_upload"):
        st.session_state.pop("bid_notice", None)


st.subheader("1. Buyer's notice")
link, fetch = st.columns([4, 1], vertical_alignment="bottom")
source = link.text_input("Find a Tender notice link or ID", placeholder="https://www.find-tender.service.gov.uk/Notice/019426-2025")
if fetch.button("Get requirements", disabled=not source.strip()):
    load(lambda: fetch_notice(source))
st.file_uploader(
    "or upload the notice PDF downloaded from Find a Tender", type="pdf", key="bid_upload", on_change=uploaded,
)
if st.button("Load sample notice and draft"):
    load(lambda: notice_from_pdf((demo / "find_a_tender_019426-2025.pdf").read_bytes()))
    st.session_state.bid_draft = (demo / "draft.md").read_text(encoding="utf-8")

notice = st.session_state.get("bid_notice")
if notice:
    with st.container(border=True):
        # Notice and draft text is shown as plain text so Markdown in it cannot load remote images.
        st.text(f"{notice.title} · {notice.buyer}\nFind a Tender notice {notice.notice_id} ({notice.stage}) · {notice.url}")
        st.code("\n".join(f"{key}  {text}" for key, text in notice.requirements.items()), language=None, wrap_lines=True)
        if notice.stage in ("pipeline", "planning"):
            st.caption("This is a pipeline notice: the items are the buyer's stated scope, not the final tender criteria.")

rules = []
if notice:
    if st.session_state.get("bid_rules_for") != notice:
        st.session_state.bid_rules = []
        try:
            st.session_state.bid_rules = applicable_rules(notice, Retriever())
            st.session_state.bid_rules_for = notice
        except Exception:
            pass  # not indexed yet; looked up again on the next run
    rules = st.session_state.bid_rules
    st.markdown("**Published rules that may apply**")
    st.caption(RULES_NOTE if rules else "The local corpus is not indexed. Run `python ingest.py` to see the published rules.")
    for rule in rules:
        name, _, url = rule_reference(rule).partition("\n")
        with st.expander(f"{rule.sid}: **{name}**"):
            st.code(f"{url}\n\n{rule.text}", language=None, wrap_lines=True)

st.subheader("2. Your draft")
# Streamlit drops widget state when another page is shown, so the draft lives under its own key.
st.session_state.bid_draft_input = st.session_state.bid_draft
draft = st.text_area(
    "Your draft response and attachments", key="bid_draft_input", height=200,
    on_change=lambda: st.session_state.update(bid_draft=st.session_state.bid_draft_input),
    placeholder="## Draft response, section 1\n\nPaste your draft text here.",
    help="Label each section or attachment with a Markdown heading. The headings become your document references.",
)

passages = {}
if notice and draft.strip():
    try:
        passages = draft_passages(draft)
    except ValueError as error:
        st.error(str(error))

basis = (notice, draft, OLLAMA_MODEL)
if st.session_state.get("bid_readiness_basis") != basis:
    st.session_state.pop("bid_readiness_rows", None)

with st.sidebar:
    ok, message = ollama_status()
    (st.success if ok else st.error)(message)
    st.caption("Your draft is checked on this machine only. Only the public notice is downloaded.")

status = st.empty()
if st.button("Check my draft", type="primary", disabled=not (passages and ok)):
    st.session_state.pop("bid_readiness_rows", None)
    try:
        with status.status(f"Checking your draft against {len(notice.requirements)} requirements…"):
            rows = check_readiness(notice.requirements, passages)
        status.empty()
        st.session_state.bid_readiness_basis = basis
        st.session_state.bid_readiness_rows = rows
    except Exception as error:
        status.error(f"The readiness check could not finish. {error}")

COLOURS = {"Met": "green", "Conflict": "red", "Unclear": "orange", "Missing": "red"}
if rows := st.session_state.get("bid_readiness_rows"):
    st.subheader(readiness_summary(rows))
    st.caption(DISCLAIMER)
    table = st.dataframe(
        [{"": row.requirement_id, "Status": row.status, "Your document": reference(row)} for row in rows],
        hide_index=True, on_select="rerun", selection_mode="single-row", key="bid_readiness_table",
        height=35 * (len(rows) + 1) + 3,  # tall enough to show every row without scrolling
    )
    if table.selection.rows:
        row = rows[table.selection.rows[0]]
        with st.container(border=True):
            st.markdown(f"**{row.requirement_id}** · :{COLOURS[row.status]}[**{row.status}**]")
            st.text(row.requirement)
            st.markdown("**Document references**")
            st.code(
                f"Buyer: {notice.reference(row.requirement_id)}\nYours: {reference(row)}"
                + (f"\n\n{row.evidence.text}" if row.evidence else ""),
                language=None, wrap_lines=True,
            )
            if row.action:
                st.markdown(f"**Fix:** {row.action}")
    else:
        st.caption("Select a row to see the requirement, the exact quote and the fix.")
    st.download_button(
        "Download readiness check (.md)", readiness_markdown(rows, OLLAMA_MODEL, notice, rules),
        file_name="bid_readiness_check.md", mime="text/markdown", on_click="ignore",
    )
