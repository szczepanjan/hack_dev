"""Streamlit UI: paste/upload a procurement document -> RAG over DSPCR/DEFCON corpus -> local Ollama LLM."""

from __future__ import annotations

import hashlib
import io
import re
import time

import streamlit as st

import ui

from compliance import Chunk, Retriever, analyse, ollama_status, to_markdown
from config import OLLAMA_MODEL, OLLAMA_URL, QUICK_MODEL, SAMPLE_DIR

ui.setup("Notice Review", ":material/gavel:")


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

ui.brand()
with st.sidebar:
    st.html('<div class="side"><div class="op-eyebrow">Settings</div></div>')
    quick = st.toggle("Quick mode", help="Use a smaller model and generate fewer findings.")
    model = QUICK_MODEL if quick else OLLAMA_MODEL
    k = st.slider("Context passages", 4, 10, 5 if quick else 8, key=f"context_{quick}")
    ok, msg = ollama_status(OLLAMA_URL, model)
    if not ok:
        st.error(msg)
ui.engine(ok, model)
ui.navbar(["Compliance workspace", "Notice review"], ok, model)

ui.header(
    "Compliance workspace / Notice review", "Notice review",
    "Retrieves the DSPCR 2011 clauses, DEFCONs and MOD guidance that apply to a procurement document, then drafts "
    "a gap analysis and a checklist.",
    [("Corpus", "DSPCR, DEFCONs, MOD guidance"), ("Regimes", "DSPCR 2011 / Procurement Act 2023"), ("Model", model),
     ("Inference", "This machine")],
)
st.caption("Decision support for procurements governed by the DSPCR. Archived DEFCONs may not match the contract.")
ui.step(1, "Procurement document", "Upload, paste or load a sample")

if "doc" not in st.session_state:
    st.session_state.doc = ""
if "upload_error" not in st.session_state:
    st.session_state.upload_error = None

c1, c2 = st.columns([1, 1])
with c1:
    up = st.file_uploader("Document file (TXT, MD or PDF)", type=["txt", "md", "pdf"])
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
                st.session_state.upload_error = f"The file could not be read: {e}"
with c2:
    if samples:
        choice = st.selectbox("Sample MOD contract notice", [p.name for p in samples])
        if st.button("Load sample"):
            st.session_state.doc = strip_front_matter((SAMPLE_DIR / choice).read_text(encoding="utf-8"))
            st.session_state.upload_error = None

upload_error = st.session_state.upload_error
if upload_error:
    st.error(f"{upload_error} The editor text is unchanged. Remove or replace the file to continue.")

# The widget has its own key so the draft survives a visit to another page.
st.session_state.doc_input = st.session_state.doc
document = st.text_area(
    "Procurement document", key="doc_input", height=300, placeholder="Paste the document text.",
    on_change=lambda: st.session_state.update(doc=st.session_state.doc_input),
)

def show_sources(chunks: list[Chunk]) -> None:
    for c in chunks:
        with st.expander(f"{c.sid}: {c.meta.get('section')}"):
            if c.meta.get("url"):
                st.markdown(f"[Open source →]({c.meta['url']})")
            st.text(c.text)


basis = (document, k, model, quick)
if upload_error or st.session_state.get("report_basis") != basis:
    for key in ("result", "markdown", "report_basis"):
        st.session_state.pop(key, None)

b1, b2 = st.columns([1, 1])
can_review = bool(document.strip()) and not upload_error
run = b1.button("Run analysis", type="primary", disabled=not (ok and can_review))
preview = b2.button("Preview sources", disabled=not can_review)
if preview:
    try:
        ui.step(2, "Retrieved passages", f"{k} passages")
        show_sources(Retriever().retrieve(document, k=k))
    except Exception as e:
        st.error(f"Passages could not be retrieved: {e} Run python ingest.py to build the index, then try again.")

if run:
    status = st.status("Retrieving sources", expanded=True)
    live_sources = st.container()
    progress = status.empty()
    t0 = time.monotonic()

    def on_chunks(chunks: list[Chunk]) -> None:
        with live_sources:
            ui.step(2, "Retrieved passages", f"{len(chunks)} passages")
            show_sources(chunks)

    def on_progress(stage: str, n: int) -> None:
        if stage == "retrieved":
            status.update(label=f"Drafting report from {n} passages")
        else:
            progress.write(f"{time.monotonic() - t0:.0f} s elapsed")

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
        status.update(label=f"Completed in {time.monotonic() - t0:.0f} s", state="complete", expanded=False)
    except Exception as e:
        status.update(label="Stopped", state="error")
        st.error(f"The report was not generated: {e} Confirm that Ollama is running, then run the analysis again.")

result = st.session_state.get("result")
if result:
    a = result.analysis
    ui.step(2, "Compliance report", f"{model} / {result.seconds:.0f} s")
    st.write(a.get("summary", ""))
    if result.warnings:
        with st.expander(f"Report limitations ({len(result.warnings)})"):
            st.dataframe([{"Limitation": w} for w in result.warnings], hide_index=True, width="stretch")

    tab1, tab2, tab3, tab4 = st.tabs(["Applicable clauses", "Gap analysis", "Checklist", "Sources"])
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
        st.dataframe(
            [
                {
                    "Action": item.get("item"),
                    "Reference": item.get("reference"),
                    "Evidence required": item.get("evidence_required"),
                    "Sources": ", ".join(item.get("sources", [])),
                }
                for item in a["checklist"]
            ],
            width="stretch",
            hide_index=True,
        )
    with tab4:
        show_sources(result.chunks)

    st.download_button(
        "Export checklist (.md)",
        st.session_state.markdown,
        file_name="compliance_checklist.md",
        mime="text/markdown",
        type="primary",
        on_click="ignore",
    )
