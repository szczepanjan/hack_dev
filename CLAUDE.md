# CLAUDE.md

Guidance for Claude Code when working in this repository.

## What this is

A fully local Streamlit tool for UK defence procurement compliance. Three pages share one Ollama model and one ChromaDB index:

- `app.py` — notice review: retrieves published rules for one procurement document and generates a cited compliance review (`compliance.py`).
- `pages/1_Supplier_Tender.py` — buyer side: mandatory requirements against a supplier submission (`tender.py`).
- `pages/2_Bid_Readiness.py` — supplier side: requirements read from a Find a Tender notice (`notice.py`) against the supplier's own draft (`readiness.py`, which reuses `tender.review_tender`).

## Commands

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
ollama pull llama3.1:8b                 # local model; start Ollama with OLLAMA_NO_CLOUD=1 ollama serve
python ingest.py                        # builds chroma_db/ from data/ (not in git; rerun after changing data/)
streamlit run app.py                    # http://localhost:8501
python -m unittest                      # whole suite; needs neither Ollama nor the index
python -m unittest test_readiness       # one module
```

## Rules that must hold

- Inference is local only. Do not add calls to hosted LLM APIs (including Anthropic's) to the application.
- The only network call the app makes is the public Find a Tender API lookup in `notice.fetch_notice`. Draft text never leaves the machine.
- Data is public or synthetic. Do not add, or claim access to, internal or restricted MOD material. The Defence Sourcing Portal (contracts.mod.uk) needs a login and is not read.
- Single user, no authentication, RAG only, no fine-tuning.
- The readiness figure is a count of rows, never a probability of winning. Keep the disclaimer in `readiness.DISCLAIMER`.
- Text from notices, PDFs and drafts is shown with `st.text`, `st.code` or `st.dataframe`, never `st.markdown`, so pasted Markdown cannot load remote images.
- Model checks run one at a time; the code assumes no GPU.

## How Bid Readiness works

1. `notice.py` turns a Find a Tender link, ID or notice PDF into a `Notice`. Each item of the first numbered list in the Description becomes `R1`, `R2`, … (at most 12). `Notice.regime` is `pa2023` or `dspcr`.
2. `readiness.applicable_rules` looks up one published passage for each of five fixed questions in the Chroma index, filtered by the notice's regime. These are shown with their source and are not judged against the draft.
3. `readiness.check_readiness` calls `tender.review_tender`: one model call per requirement, returning a status and an exact quoted passage with its heading and paragraph.
4. The page shows a count line, a table with one row per requirement, and the detail for the selected row. `readiness_markdown` builds the download.

## Tests

Tests stub the model (`tender.stream_structured_ollama`), the API (`notice.requests.get`) and the retriever, and drive pages with `streamlit.testing.v1.AppTest`. Add a stubbed test with every behaviour change. Real-model runs are manual: load the sample on the Bid Readiness page (about 75 s for 11 requirements on CPU).

## Known limits

- The notice reader understands one flat numbered list; nested or second lists are not read.
- The local model sometimes reports a missing item as a conflict by citing a similar passage.
- One cited passage per requirement.
- Fix wording is fixed text per status, not model output.
- A pipeline notice states scope, not final tender criteria; the page says so.
