"""Streamlit UI: paste/upload a procurement document -> RAG over DSPCR/DEFCON corpus -> local Ollama LLM."""

from __future__ import annotations

import hashlib
import io
import re
import time

import streamlit as st

from compliance import Chunk, Retriever, analyse, ollama_status, to_markdown
from config import OLLAMA_MODEL, OLLAMA_URL, QUICK_MODEL, SAMPLE_DIR

st.set_page_config(page_title="Procurement Compliance Doc Generator", page_icon="📋", layout="wide")


def read_upload(f) -> str:
    data = f.getvalue()
    if f.name.lower().endswith(".pdf"):
        from pypdf import PdfReader

        pages, unreadable = [], []
        for i, page in enumerate(PdfReader(io.BytesIO(data)).pages, 1):
            text = page.extract_text() or ""
            if text.strip():
                pages.append(text)
                continue
            contents = page.get_contents()
            if page.get("/Annots") or (contents is not None and contents.operations):
                unreadable.append(str(i))
        if unreadable:
            raise ValueError(f"No extractable text on page(s) {', '.join(unreadable)}. Run OCR or upload the complete text.")
        return "\n".join(pages)
    return data.decode("utf-8", errors="replace")


def strip_front_matter(text: str) -> str:
    return re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)


samples = sorted(SAMPLE_DIR.glob("*.md"))

with st.sidebar:
    st.header("Settings")
    quick = st.toggle("Quick mode", help="Use a smaller model and generate fewer findings.")
    model = QUICK_MODEL if quick else OLLAMA_MODEL
    k = st.slider("Context passages", 4, 10, 5 if quick else 8, key=f"context_{quick}")
    ok, msg = ollama_status(OLLAMA_URL, model)
    (st.success if ok else st.error)(msg)
    st.caption("All inference runs locally. No external LLM APIs are called.")

st.title("📋 Procurement Compliance Doc Generator")
st.page_link("pages/1_Supplier_Tender.py", label="Review a supplier submission")
st.write(
    "Paste or upload a UK defence procurement document (contract notice, ITT, SoR). The app retrieves relevant "
    "**DSPCR 2011** regulations, **DEFCONs** and MOD guidance, then a local LLM produces applicable clauses, "
    "a gap analysis and a downloadable compliance checklist."
)
st.caption("Decision support for procurements governed by the DSPCR. Archived DEFCONs may not match the contract.")

if "doc" not in st.session_state:
    st.session_state.doc = ""
if "upload_error" not in st.session_state:
    st.session_state.upload_error = None

c1, c2 = st.columns([1, 1])
with c1:
    up = st.file_uploader("Upload document (.txt, .md, .pdf)", type=["txt", "md", "pdf"])
    uploaded = (up.name, hashlib.sha256(up.getvalue()).hexdigest()) if up is not None else None
    if uploaded != st.session_state.get("uploaded"):
        st.session_state.uploaded = uploaded
        st.session_state.upload_error = None
        if up is not None:
            try:
                text = strip_front_matter(read_upload(up))
                if not text.strip():
                    raise ValueError("No text found. Scanned PDFs need OCR first.")
                st.session_state.doc = text
            except Exception as e:
                st.session_state.upload_error = f"Could not read the upload: {e}"
with c2:
    if samples:
        choice = st.selectbox("...or load a sample MOD contract notice", [p.name for p in samples])
        if st.button("Load sample"):
            st.session_state.doc = strip_front_matter((SAMPLE_DIR / choice).read_text(encoding="utf-8"))
            st.session_state.upload_error = None

upload_error = st.session_state.upload_error
if upload_error:
    st.error(f"{upload_error} Your draft is still in the editor. Remove or replace the upload to continue.")

# The widget has its own key so the draft survives a visit to another page.
st.session_state.doc_input = st.session_state.doc
document = st.text_area(
    "Procurement document", key="doc_input", height=300, placeholder="Paste document text here...",
    on_change=lambda: st.session_state.update(doc=st.session_state.doc_input),
)

def show_sources(chunks: list[Chunk]) -> None:
    for c in chunks:
        with st.expander(f"{c.sid}: {c.meta.get('section')}"):
            if c.meta.get("url"):
                st.markdown(f"[View source]({c.meta['url']})")
            st.text(c.text)


basis = (document, k, model, quick)
if upload_error or st.session_state.get("report_basis") != basis:
    for key in ("result", "markdown", "report_basis"):
        st.session_state.pop(key, None)

b1, b2 = st.columns([1, 1])
can_review = bool(document.strip()) and not upload_error
run = b1.button("Generate compliance analysis", type="primary", disabled=not (ok and can_review))
preview = b2.button("Preview sources without generation", disabled=not can_review)
if preview:
    try:
        st.markdown("**Retrieved passages**")
        show_sources(Retriever().retrieve(document, k=k))
    except Exception as e:
        st.error(f"Could not retrieve passages. Run `python ingest.py` if the index is missing. {e}")

if run:
    status = st.status("Retrieving sources...", expanded=True)
    live_sources = st.container()
    progress = status.empty()
    t0 = time.monotonic()

    def on_chunks(chunks: list[Chunk]) -> None:
        with live_sources:
            st.markdown("**Retrieved passages**")
            show_sources(chunks)

    def on_progress(stage: str, n: int) -> None:
        if stage == "retrieved":
            status.update(label=f"Generating report from {n} passages...")
        else:
            progress.write(f"{time.monotonic() - t0:.0f}s elapsed")

    try:
        result = analyse(
            document,
            Retriever(),
            k=k,
            model=model,
            on_progress=on_progress,
            on_chunks=on_chunks,
            quick=quick,
        )
        live_sources.empty()
        st.session_state.result = result
        st.session_state.markdown = to_markdown(result)
        st.session_state.report_basis = basis
        status.update(label=f"Done in {time.monotonic() - t0:.0f}s", state="complete", expanded=False)
    except Exception as e:
        status.update(label="Failed", state="error")
        st.error(f"Could not generate the report. {e}")

result = st.session_state.get("result")
if result:
    a = result.analysis
    st.subheader("Summary")
    st.write(a.get("summary", ""))
    if result.warnings:
        with st.expander(f"Report limitations ({len(result.warnings)})"):
            for w in result.warnings:
                st.write(f"- {w}")

    tab1, tab2, tab3, tab4 = st.tabs(["(a) Applicable clauses", "(b) Gap analysis", "(c) Checklist", "Sources"])
    with tab1:
        st.dataframe(
            [
                {
                    "Reference": c.get("reference"),
                    "Title": c.get("title"),
                    "Why it applies": c.get("why_applicable"),
                    "Sources": ", ".join(c.get("sources", [])),
                }
                for c in a["applicable_clauses"]
            ],
            width="stretch",
            hide_index=True,
        )
    with tab2:
        st.dataframe(
            [
                {
                    "Severity": g.get("severity"),
                    "Gap": g.get("gap"),
                    "Requirement": g.get("requirement"),
                    "Recommendation": g.get("recommendation"),
                    "Sources": ", ".join(g.get("sources", [])),
                }
                for g in a["gaps"]
            ],
            width="stretch",
            hide_index=True,
        )
    with tab3:
        st.markdown(st.session_state.markdown)
    with tab4:
        show_sources(result.chunks)

    st.download_button(
        "⬇️ Download compliance checklist (.md)",
        st.session_state.markdown,
        file_name="compliance_checklist.md",
        mime="text/markdown",
        type="primary",
        on_click="ignore",
    )
