"""Local buyer criteria and supplier evidence review."""

import streamlit as st

import ui

from compliance import ollama_status
from config import OLLAMA_MODEL, SAMPLE_DIR
from tender import assessment_markdown, parse_inputs, review_tender

ui.setup("Tender Review", ":material/rule:")
ok, message = ollama_status()
ui.navbar(["Buyer workspace", "Tender review"], ok, OLLAMA_MODEL)
ui.header(
    "Buyer workspace / Tender review", "Tender review",
    "Compares mandatory requirements with quoted supplier evidence. The output is a draft for assessor sign-off.",
    [("Requirements", "Up to 8 per review"), ("Evidence", "Quoted verbatim"), ("Model", OLLAMA_MODEL),
     ("Inference", "This machine")],
)

demo = SAMPLE_DIR / "tender_demo"


def keep(name: str) -> None:
    st.session_state[name] = st.session_state[f"{name}_input"]


# Streamlit drops widget state when another page is shown, so the drafts live under their own keys.
for name in ("tender_requirements", "tender_submission"):
    st.session_state.setdefault(name, "")
if st.button("Load sample"):
    st.session_state.tender_requirements = (demo / "buyer.txt").read_text(encoding="utf-8")
    st.session_state.tender_submission = (demo / "supplier.md").read_text(encoding="utf-8")
for name in ("tender_requirements", "tender_submission"):
    st.session_state[f"{name}_input"] = st.session_state[name]

ui.step(1, "Requirements and submission", "One requirement per line: ID | Requirement")
buyer, supplier = st.columns(2)
with buyer:
    requirements = st.text_area(
        "Buyer requirements", key="tender_requirements_input", height=235,
        on_change=keep, args=("tender_requirements",),
        placeholder="M1 | Mandatory requirement",
        help="One mandatory criterion per line, written as ID | Requirement.",
    )
with supplier:
    submission = st.text_area(
        "Supplier submission and attachments", key="tender_submission_input", height=235,
        on_change=keep, args=("tender_submission",),
        placeholder="## Supplier response, page 1\n\nPaste the supplier text.",
        help="The response and relevant attachment text. Markdown headings label sections or pages.",
    )

criteria, passages = {}, {}
if requirements.strip() and submission.strip():
    try:
        criteria, passages = parse_inputs(requirements, submission)
    except ValueError as error:
        st.error(str(error))

basis = (requirements, submission, OLLAMA_MODEL)
if st.session_state.get("tender_review_basis") != basis:
    st.session_state.pop("tender_review_rows", None)

ui.sidebar(ok, OLLAMA_MODEL)
if not ok:
    st.sidebar.error(message)

status = st.empty()
run = st.button("Run review", type="primary", disabled=not (criteria and ok))
if criteria:
    with st.expander(f"Supplier evidence passages ({len(passages)})", expanded=False):
        for passage in passages.values():
            st.text(passage.location)
            st.text(passage.text)

if run:
    st.session_state.pop("tender_review_rows", None)
    try:
        with status.status("Matching evidence to buyer requirements…"):
            rows = review_tender(criteria, passages)
        status.empty()
        st.session_state.tender_review_basis = basis
        st.session_state.tender_review_rows = rows
    except Exception as error:
        status.error(f"The review stopped: {error} Confirm that Ollama is running, then run the review again.")

if rows := st.session_state.get("tender_review_rows"):
    ui.step(2, "Assessment matrix", f"Checked locally with {OLLAMA_MODEL}")
    st.dataframe([
        {
            "ID": row.requirement_id,
            "Buyer requirement": row.requirement,
            "Preliminary finding": row.outcome,
            "Supplier location": row.evidence.location if row.evidence else "",
            "Quoted evidence": row.evidence.text if row.evidence else row.note,
        }
        for row in rows
    ], hide_index=True, width="stretch")
    with st.expander("Cited passages"):
        for row in rows:
            if row.evidence:
                st.text(f"{row.requirement_id} · {row.evidence.location}")
                st.text(row.evidence.text)
    st.download_button(
        "Export assessment (.md)", assessment_markdown(rows, OLLAMA_MODEL),
        file_name="supplier_tender_assessment.md", mime="text/markdown", on_click="ignore",
    )
