"""Streamlit UI: paste/upload a procurement document -> RAG over DSPCR/DEFCON corpus -> local Ollama LLM."""

from __future__ import annotations

import hashlib
import io
import re
import time

import streamlit as st

import ui
from compliance import Retriever, analyse, ollama_status, to_markdown
from config import OLLAMA_MODEL, OLLAMA_URL, SAMPLE_DIR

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

quick, model, k = False, OLLAMA_MODEL, 8
ok, msg = ollama_status(OLLAMA_URL, model)

ui.sidebar(ok, model)
ui.navbar(["Compliance workspace", "Notice review"], ok, model)
ui.header(
    "Compliance workspace / Notice review", "Notice review",
    "Check a procurement document against the UK regulations held on this machine. This is decision support; "
    "the document is not sent to an external service.",
)
if not ok:
    st.error(msg)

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
    if samples and st.button("Load sample MOD notice"):
        st.session_state.doc = strip_front_matter(samples[0].read_text(encoding="utf-8"))
        st.session_state.upload_error = None

upload_error = st.session_state.upload_error
if upload_error:
    st.error(f"{upload_error} Your draft is still in the editor. Remove or replace the upload to continue.")

# The widget has its own key so the draft survives a visit to another page.
st.session_state.doc_input = st.session_state.doc
document = st.text_area(
    "Document", key="doc_input", height=260, placeholder="Paste document text here...",
    on_change=lambda: st.session_state.update(doc=st.session_state.doc_input),
)

basis = (document, k, model, quick)
if upload_error or st.session_state.get("report_basis") != basis:
    for key in ("result", "markdown", "report_basis"):
        st.session_state.pop(key, None)

can_review = bool(document.strip()) and not upload_error
run = st.button("Check document", type="primary", disabled=not (ok and can_review))

if run:
    status = st.status("Finding the relevant regulations...", expanded=False)
    progress = status.empty()
    t0 = time.monotonic()

    def on_progress(stage: str, n: int) -> None:
        if stage == "retrieved":
            status.update(label=f"Checking the document against {n} passages")
        else:
            progress.write(f"{time.monotonic() - t0:.0f}s elapsed")

    try:
        result = analyse(
            document,
            Retriever(),
            k=k,
            model=model,
            on_progress=on_progress,
            quick=quick,
        )
        st.session_state.result = result
        st.session_state.markdown = to_markdown(result)
        st.session_state.report_basis = basis
        status.update(label=f"Done in {time.monotonic() - t0:.0f}s", state="complete", expanded=False)
    except Exception as e:
        status.update(label="Failed", state="error")
        st.error(f"Could not generate the report. {e}")

result = st.session_state.get("result")
if result:
    levels = {"High": (0, "fail"), "Medium": (1, "warn"), "Low": (2, "idle")}
    flags = sorted(result.analysis["gaps"], key=lambda g: levels.get(g.get("severity"), (3, "idle"))[0])
    by_id = {c.sid: c for c in result.chunks}
    st.subheader(f"{len(flags)} flag{'' if len(flags) == 1 else 's'}")
    if not flags:
        st.write("No issues were flagged. This is not confirmation that the document is compliant.")
    for g in flags:
        with st.container(border=True):
            severity = g["severity"]
            st.html(ui.pill(severity, levels.get(severity, (3, "idle"))[1]))
            ui.fields([("Issue", g["gap"]), ("Regulation", g["requirement"]), ("To do", g["recommendation"])])
            for sid in g.get("sources", []):
                c = by_id[sid]
                with st.expander("Regulation text"):
                    ui.fields([("Section", c.meta.get("section", ""))],
                              link=("Open source", c.meta.get("url", "")))
                    st.text(c.text)
    if result.warnings:
        with st.expander(f"Notes on this check ({len(result.warnings)})"):
            st.dataframe([{"Limitation": w} for w in result.warnings], hide_index=True, width="stretch")

    st.download_button(
        "Download full report (.md)",
        st.session_state.markdown,
        file_name="compliance_checklist.md",
        mime="text/markdown",
        on_click="ignore",
    )
