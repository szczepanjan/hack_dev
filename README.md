# hack_dev — Procurement Compliance Doc Generator

A local RAG tool for procurements governed by the **Defence and Security Public Contracts Regulations 2011** (DSPCR). Paste or upload a procurement document to retrieve DSPCR regulations, DEFCON clauses and MOD guidance from a local ChromaDB index. **Ollama** (`llama3.1:8b` by default) generates a review with:

- **(a)** applicable compliance clauses,
- **(b)** a gap analysis of missing items,
- **(c)** a compliance checklist you can download as Markdown.

Everything runs on your machine: sentence-transformers embeddings, ChromaDB, Ollama. No external LLM APIs, no auth, no fine-tuning.

The app has three workflows. The notice review uses the public corpus to review a single document; a document that names the DSPCR is checked against DSPCR material, any other against Procurement Act 2023 material. **Supplier Tender** compares a short register of mandatory buyer requirements with a separate supplier submission. Its assessment matrix quotes the supplier's text and gives its location for assessor sign-off. **Bid Readiness** runs the same check from the supplier's side, on their own draft, before submission.

## Setup

Requires Python 3.10+ and [Ollama](https://ollama.com/download). Start the Ollama desktop app or run `OLLAMA_NO_CLOUD=1 ollama serve` in a separate terminal if Ollama is not already running.

```bash
# 1. Local LLM
ollama pull llama3.1:8b
ollama pull llama3.2:3b          # optional: --quick on the CLI

# 2. Python deps
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 3. Build the default local model and vector index (the first ingest downloads the embedding model)
python scripts/build_model.py
python ingest.py

# 4. Run the app
streamlit run app.py              # http://localhost:8501
```

In **Notice review**, select **Load sample MOD notice**, then **Check document**. Review the flags and their regulation excerpts, or select **Download full report (.md)** for the checklist. For PDFs, use a text PDF or run OCR first.

For a quick development check, run `python -m unittest -v` after installing the dependencies. The tests use fixtures and run without Ollama or a built index.

### Supplier tender demo

Open **Supplier Tender** in the sidebar, select **Load sample tender and response**, then **Review supplier submission**. The synthetic office-paper tender should show evidence for M1, a potential conflict for M2 (14 business days against a 10-day requirement), no evidence for M3, and cited evidence from Attachment A for M4. Download the matrix under **Download assessment (.md)**.

This demo uses the Standard local model and can run before building the DSPCR index. It accepts up to eight mandatory criteria in `ID | requirement` format and a short pasted supplier response including attachment text, with a combined limit of 4,500 bytes. Use Markdown headings to identify pages or attachments. Scored criteria, full tender documents and institutional policy packs are outside this demo's scope.

### Bid readiness demo (for prospective suppliers)

Open **Bid Readiness** in the sidebar. The buyer's requirements come from the public notice itself, not from typed text:

- paste a Find a Tender link or notice ID (for example `https://www.find-tender.service.gov.uk/Notice/019426-2025`) and select **Get requirements**, which downloads that one notice from the official Find a Tender API; or
- upload the notice PDF downloaded from Find a Tender, which is read on this machine with no network call.

Each numbered item in the notice's Description becomes one requirement, in the buyer's own words. Then paste your draft and select **Check my draft**. The result is a table with one row per requirement: its status (Met, Conflict, Unclear, Missing) and where in your draft the evidence is. Select a row to see the requirement and both **document references**:

- **Buyer:** the notice ID, the Description field and the item number.
- **Yours:** the section or attachment heading and paragraph of your draft, with the exact quote. Label each section with a Markdown heading such as `## Annex A — After-sales support`; the headings become the references.
- if not met, a one-line fix.

The line at the top (for example "7 of 11 requirements existing in your draft; 4 missing") is a count of the rows. It is not a prediction of the buyer's decision. Each row is labelled Existing or Missing, with a short note on why a row is missing. The suggestions are fixed wording chosen by status, not model output. Select a row and open the buyer's notice or your draft to see the cited passage highlighted in the full document. The page reuses the Supplier Tender check (`tender.py`). Only the public notice is downloaded; the draft is never sent anywhere but the local model.

Under the notice, **Published rules that may apply** shows one passage for each of five supplier questions (what this notice type means, defence and security contracts, conditions of participation, exclusion grounds, how tenders are assessed). The passages come from the same local corpus as the notice review (Procurement Act 2023, its guidance, published MOD pages and historic public DEFCONs), each with its source title, section and web address, and they are included in the download. They are looked up by similarity and are not checked against the draft. This needs `python ingest.py` to have been run.

Limits: only notices whose Description contains a numbered list are read, up to 12 items; other notice fields and tender documents held on other portals (such as the Defence Sourcing Portal, which needs a supplier login) are not read. **Load sample notice and draft** uses the public pipeline notice 019426-2025 in `data/sample/bid_readiness/` with a synthetic draft from a fictional supplier. The submission can be several documents (one tab each). The `bidready-defence` model has 22 compliance rules built in, each linked to its published source; the page checks only those relevant to the notice and the submission and lists the rest with the reason they were left out. Click any finding to open the exact passage in the submission, the buyer's notice or the rule. Build the model once with `python scripts/build_model.py` after `ollama pull llama3.1:8b`. The sample is a four-document bid from a fictional supplier: requirements 8 existing / 3 missing (R3 single cab offered, dual cab required; R4 2 ambulances, 3 required; R11 water tanker not found) and compliance 11 of 14 relevant rules existing, 3 missing (C03 financial standing, C08 Cyber Security Model, C13 paying subcontractors in 30 days); 8 rules are not relevant. A pipeline notice states scope, not final tender criteria.

### CLI

```bash
# Retrieval only: check which passages a document pulls in without using the LLM
python compliance.py data/sample/mod_contract_notice_crarrv_brake_lights.md --retrieve-only

# Full run: writes the Markdown checklist
python compliance.py data/sample/mod_contract_notice_crarrv_brake_lights.md -o outputs/checklist.md
python compliance.py data/sample/mod_contract_notice_crarrv_brake_lights.md --quick -o outputs/quick-checklist.md
```

### Performance

On the CLI, `--retrieve-only` shows sources without a model call. `--quick` uses `llama3.2:3b`, fewer passages and a shorter report. By default the app and CLI use the local `bidready-defence` model, based on `llama3.1:8b`. CPU inference time varies by machine. The selected model stays warm for up to 30 minutes after generation.

## How it works

| Step | File | Details |
|---|---|---|
| Corpus | `scripts/fetch_corpus.py` → `data/` | Downloads and normalises the sources below to Markdown with front matter (title, url, edition, licence). The output is committed, so you only need to re-run this to refresh. |
| Ingest | `ingest.py` | Splits documents on headings, then into ~1200-char windows with 200-char overlap. Embeds with `BAAI/bge-small-en-v1.5` and stores in `chroma_db/`. `data/sample/` is excluded. |
| Retrieve | `compliance.py` | Hybrid retrieval: (1) exact lookup of regulations and DEFCONs the document cites by number, (2) reserved slots for DEFCON clauses, (3) multi-query semantic search (document pieces plus standard compliance topics) fused with reciprocal rank fusion. |
| Generate | `compliance.py` | One structured Ollama call. The model cites retrieved passage IDs; the app takes reference names from source metadata and builds the checklist directly from the gap actions and evidence. Citation presence does not prove that a finding is correct. |
| UI | `app.py` | Streamlit: paste or upload (.txt/.md/.pdf), view the sources, see results in tabs, download the Markdown checklist. |

Settings can be overridden with environment variables: `OLLAMA_URL` (loopback only), `OLLAMA_MODEL` (local models only), `EMBED_MODEL`, `CHROMA_DIR` (see `config.py`). Once models are downloaded and the corpus is indexed, processing can run offline.

## Corpus (`data/`)

| Folder | Content | Source |
|---|---|---|
| `dspcr/` | Defence and Security Public Contracts Regulations 2011, Parts 1–9A, version as at 23 Feb 2025 | [legislation.gov.uk SI 2011/1848](https://www.legislation.gov.uk/uksi/2011/1848) |
| `defcons/` | DEFCON 129, 513, 531, 532A, 532B, 609, 632, 659, 703, 705 | MOD Acquisition Operating Framework (aof.mod.uk), archived by the Internet Archive |
| `guidance/` | MOD DSPCR guidance chapters 8, 12, 13, 14; Cyber Security Model (DEFCON 658); UKDI/DASA terms (DEFCON 705); ISC contract terms with its DEFCON edition list | GOV.UK |
| `sample/` | Real MOD contract notice: *CRARRV Brake Light Kits* (DSPCR reg. 16 negotiated procedure without prior publication) | [Contracts Finder](https://www.contractsfinder.service.gov.uk/notice/987ae7f8-c258-4c84-97f2-667e9af086bc) |

All material is Crown copyright, used under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

**Caveats**

- The current MOD *Knowledge in Defence* (KiD) portal required a login. The bundled archive editions are historical (2002–2010) and include DEFCON 659, not 659A. Verify the terms incorporated in the actual contract.
- From 24 February 2025, the Procurement Act 2023 generally replaced the DSPCR. `data/current/` holds the Act, the Procurement Regulations 2024, the [transitional and saving regulations](https://www.legislation.gov.uk/uksi/2024/716/regulation/3) and the Cabinet Office guidance collection, as published on the fetch date. It does not include the MOD Commercial Toolkit, current DEFCONs or internal policy; load those from authorised files.
- Reports are decision support, not legal advice. For long documents, the model reviews only the beginning; split long documents and review the remaining sections separately.
