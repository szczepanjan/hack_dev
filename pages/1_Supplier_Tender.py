"""Local buyer criteria and supplier evidence review."""

import streamlit as st

from compliance import ollama_status
from config import OLLAMA_MODEL, SAMPLE_DIR
from tender import assessment_markdown, parse_inputs, review_tender

st.set_page_config(page_title="Supplier Tender Review", layout="wide")
st.title("Supplier Tender Review")
st.caption("Compare the buyer’s mandatory requirements with quoted supplier evidence. Draft for assessor sign-off.")

demo = SAMPLE_DIR / "tender_demo"


def keep(name: str) -> None:
    st.session_state[name] = st.session_state[f"{name}_input"]


# Streamlit drops widget state when another page is shown, so the drafts live under their own keys.
for name in ("tender_requirements", "tender_submission"):
    st.session_state.setdefault(name, "")
if st.button("Load sample tender and response"):
    st.session_state.tender_requirements = (demo / "buyer.txt").read_text(encoding="utf-8")
    st.session_state.tender_submission = (demo / "supplier.md").read_text(encoding="utf-8")
for name in ("tender_requirements", "tender_submission"):
    st.session_state[f"{name}_input"] = st.session_state[name]

buyer, supplier = st.columns(2)
with buyer:
    requirements = st.text_area(
        "Buyer requirements", key="tender_requirements_input", height=235,
        on_change=keep, args=("tender_requirements",),
        placeholder="M1 | State the mandatory requirement here.",
        help="Enter one mandatory criterion per line using ID | Requirement.",
    )
with supplier:
    submission = st.text_area(
        "Supplier submission and attachments", key="tender_submission_input", height=235,
        on_change=keep, args=("tender_submission",),
        placeholder="## Supplier response, page 1\n\nPaste the supplier text here.",
        help="Paste the response and relevant attachment text. Use Markdown headings to label sections or pages.",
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

with st.sidebar:
    ok, message = ollama_status()
    (st.success if ok else st.error)(message)
    st.caption("Inference stays in local Ollama.")

status = st.empty()
run = st.button("Review supplier submission", type="primary", disabled=not (criteria and ok))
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
        status.error(f"The supplier review could not finish. {error}")

if rows := st.session_state.get("tender_review_rows"):
    st.subheader("Assessment matrix")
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
    with st.expander("Read the full cited passages"):
        for row in rows:
            if row.evidence:
                st.text(f"{row.requirement_id} · {row.evidence.location}")
                st.text(row.evidence.text)
    st.download_button(
        "Download assessment (.md)", assessment_markdown(rows, OLLAMA_MODEL),
        file_name="supplier_tender_assessment.md", mime="text/markdown", on_click="ignore",
    )
