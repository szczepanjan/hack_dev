"""Local self-check of a supplier's draft response against the buyer's mandatory requirements."""

import streamlit as st

from compliance import ollama_status
from config import OLLAMA_MODEL, SAMPLE_DIR
from readiness import DISCLAIMER, check_readiness, readiness_markdown, readiness_summary, reference
from tender import parse_inputs

st.set_page_config(page_title="Bid Readiness Check", layout="wide")
st.title("Bid Readiness Check")
st.caption("Check your draft against the buyer's mandatory requirements before you submit.")

demo = SAMPLE_DIR / "bid_readiness"


def keep(name: str) -> None:
    st.session_state[name] = st.session_state[f"{name}_input"]


# Streamlit drops widget state when another page is shown, so the drafts live under their own keys.
for name in ("bid_requirements", "bid_draft"):
    st.session_state.setdefault(name, "")
if st.button("Load sample requirements and draft"):
    st.session_state.bid_requirements = (demo / "buyer.txt").read_text(encoding="utf-8")
    st.session_state.bid_draft = (demo / "draft.md").read_text(encoding="utf-8")
for name in ("bid_requirements", "bid_draft"):
    st.session_state[f"{name}_input"] = st.session_state[name]

buyer, supplier = st.columns(2)
with buyer:
    requirements = st.text_area(
        "Buyer's mandatory requirements", key="bid_requirements_input", height=235,
        on_change=keep, args=("bid_requirements",),
        placeholder="M1 | State the mandatory requirement here.",
        help="Enter one mandatory requirement per line using ID | Requirement.",
    )
with supplier:
    draft = st.text_area(
        "Your draft response and attachments", key="bid_draft_input", height=235,
        on_change=keep, args=("bid_draft",),
        placeholder="## Draft response, section 1\n\nPaste your draft text here.",
        help="Paste your draft and relevant attachment text. Use Markdown headings to label sections or pages.",
    )

criteria, passages = {}, {}
if requirements.strip() and draft.strip():
    try:
        criteria, passages = parse_inputs(requirements, draft)
    except ValueError as error:
        st.error(str(error))

basis = (requirements, draft, OLLAMA_MODEL)
if st.session_state.get("bid_readiness_basis") != basis:
    st.session_state.pop("bid_readiness_rows", None)

with st.sidebar:
    ok, message = ollama_status()
    (st.success if ok else st.error)(message)
    st.caption("Runs on this machine only.")

status = st.empty()
run = st.button("Check my draft", type="primary", disabled=not (criteria and ok))

if run:
    st.session_state.pop("bid_readiness_rows", None)
    try:
        with status.status("Checking your draft against each requirement…"):
            rows = check_readiness(criteria, passages)
        status.empty()
        st.session_state.bid_readiness_basis = basis
        st.session_state.bid_readiness_rows = rows
    except Exception as error:
        status.error(f"The readiness check could not finish. {error}")

COLOURS = {"Met": "green", "Conflict": "red", "Unclear": "orange", "Missing": "red"}
if rows := st.session_state.get("bid_readiness_rows"):
    st.subheader(readiness_summary(rows))
    st.caption(DISCLAIMER)
    for row in rows:
        with st.container(border=True):
            st.markdown(f"**{row.requirement_id}** · :{COLOURS[row.status]}[**{row.status}**]")
            # Pasted text is shown as plain text so Markdown in it cannot load remote images.
            st.text(row.requirement)
            st.markdown("**Document reference**")
            st.code(
                f"{reference(row)}\n\n{row.evidence.text}" if row.evidence else reference(row),
                language=None, wrap_lines=True,
            )
            if row.action:
                st.markdown(f"**Fix:** {row.action}")
    st.download_button(
        "Download readiness check (.md)", readiness_markdown(rows, OLLAMA_MODEL),
        file_name="bid_readiness_check.md", mime="text/markdown", on_click="ignore",
    )
