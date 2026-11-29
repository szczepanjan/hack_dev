# Bid Readiness: on-device procurement compliance checks

A tool that checks UK defence procurement documents against published procurement rules, using a language model that runs on your own computer. Bid text is never sent to a hosted AI service.

![Bid readiness result for the sample notice](docs/bid_readiness.png)

## What it does

| Page | Who it is for | Input | Output |
|---|---|---|---|
| **Bid readiness** | A supplier preparing a bid | A Find a Tender notice (link, ID or PDF) and the draft submission PDFs | Each buyer requirement and each relevant compliance rule marked Existing or Missing, with the exact passage it relies on |
| **Tender review** | A buyer's assessor | Mandatory requirements and a supplier response | A matrix of quoted supplier evidence per requirement, for assessor sign-off |
| **Notice review** | A buyer's commercial officer | One procurement document | The published clauses that apply, a gap analysis and a checklist |

Every finding quotes its source, so a person can check it. The tool supports a decision; it does not make one, and the bid readiness figure is a count of rows, not a chance of winning.

## How it stays local

- The model is `llama3.1:8b` served by [Ollama](https://ollama.com) on the same machine. The app refuses a non-loopback Ollama address.
- Search uses a local ChromaDB index and a local embedding model (`BAAI/bge-small-en-v1.5`).
- The app makes one network call: looking up a public notice on the Find a Tender API when you paste a link or ID. Uploading the notice PDF avoids it.
- Your browser loads the interface fonts from Google Fonts. No document text is involved.
- No accounts, no fine-tuning, single user.

## Setup

Requires Python 3.10+ and [Ollama](https://ollama.com/download). Start the Ollama desktop app, or run `OLLAMA_NO_CLOUD=1 ollama serve` in a separate terminal.

```bash
git clone https://github.com/szczepanjan/hack_dev.git && cd hack_dev

# 1. Python dependencies
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Local model (about 5 GB), then the custom model with the compliance rules built in
ollama pull llama3.1:8b
python scripts/build_model.py

# 3. Search index over data/ (downloads the embedding model the first time)
python ingest.py

# 4. Run
streamlit run app.py              # http://localhost:8501
```

`ollama pull llama3.2:3b` is optional and enables **Quick mode** on the Notice review page.

## Try it

**Bid readiness.** Open **Bid readiness** in the sidebar, select **Load sample**, then **Run check**. The sample pairs a real public Ministry of Defence pipeline notice (*British Gurkhas Nepal White Fleet Vehicle Replacement*, 019426-2025) with a synthetic four-document bid from a fictional supplier. The expected result is 8 of 11 requirements existing (R3 single cab offered where dual cab is required, R4 two ambulances where three are required, R11 water tanker not offered) and 11 of 14 relevant compliance rules existing (C03 financial standing, C08 Cyber Security Model and C13 paying subcontractors within 30 days are missing). Select a finding to open the passage it relies on. **Export report (.md)** downloads the result. [DEMO.md](DEMO.md) has a three-minute walkthrough.

**Tender review.** Open **Tender review**, select **Load sample**, then **Run review**. The synthetic office-paper tender should show evidence for M1, a potential conflict for M2 (14 business days against a 10-day requirement), no evidence for M3 and evidence from Attachment A for M4.

**Notice review.** On the first page, select **Load sample** to load a real MOD contract notice (*CRARRV Brake Light Kits*), then **Run analysis**. **Preview sources** shows the retrieved passages without running the model.

Speed depends on the machine: the bid readiness sample (25 checks) took about 80 seconds on an Apple-silicon Mac and about 3.5 minutes on an 8-core Linux machine with no GPU. The first run after starting Ollama is slower.

### Command line

```bash
# Retrieval only: which passages a document pulls in, without the model
python compliance.py data/sample/mod_contract_notice_crarrv_brake_lights.md --retrieve-only

# Full notice review, written as Markdown
python compliance.py data/sample/mod_contract_notice_crarrv_brake_lights.md -o outputs/checklist.md
```

### Tests

```bash
python -m unittest
```

The tests stub the model and the index, so they need neither Ollama nor `ingest.py`.

## Limits

- The local model can cite a similar passage for the wrong requirement. Check the quoted passage before relying on a finding.
- Bid readiness reads one numbered list from the notice Description, up to 12 items. Tender documents on portals that need a login, such as the Defence Sourcing Portal, are not read.
- Tender review takes pasted text: up to 8 requirements and 4,500 bytes across both inputs.
- PDFs must contain text; run OCR on scans first.
- The rule library is public material only. It does not include the MOD Commercial Toolkit, current DEFCONs or internal policy, and the tool is not connected to any MOD system.
- All sample bids and suppliers are fictional. The notices are real and public.

## How it works

| Step | File | Details |
|---|---|---|
| Corpus | `scripts/fetch_corpus.py` → `data/` | Downloads and normalises the sources below to Markdown with front matter (title, url, edition, licence). The output is committed, so you only need to re-run this to refresh. |
| Ingest | `ingest.py` | Splits documents on headings, then into ~1200-char windows with 200-char overlap. Embeds with `BAAI/bge-small-en-v1.5` and stores in `chroma_db/`. `data/sample/` is excluded. |
| Retrieve | `compliance.py` | Hybrid retrieval: (1) exact lookup of regulations and DEFCONs the document cites by number, (2) reserved slots for DEFCON clauses, (3) multi-query semantic search (document pieces plus standard compliance topics) fused with reciprocal rank fusion. |
| Generate | `compliance.py` | One structured Ollama call. The model cites retrieved passage IDs; the app takes reference names from source metadata and builds the checklist directly from the gap actions and evidence. Citation presence does not prove that a finding is correct. |
| UI | `app.py`, `pages/`, `ui.py` | Streamlit: three pages sharing one look (`ui.py`). |
| Tender check | `tender.py` | One local model call per requirement. The answer must cite a passage ID from the submission; the app quotes that passage itself, and an answer with no valid passage is shown as needing review. |
| Bid readiness | `notice.py`, `readiness.py`, `checklist.py`, `pdfdoc.py` | Reads requirements from a Find a Tender notice, picks the compliance rules that apply, reads the submission PDFs and runs the tender check from the supplier's side. |
| Model | `scripts/build_model.py` → `model/Modelfile` | Builds `bidready-defence`: `llama3.1:8b` with the checker instructions and the 22 compliance rules in its system prompt. It is not fine-tuned. |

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
