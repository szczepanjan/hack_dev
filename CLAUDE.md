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
ollama pull llama3.1:8b                 # base model; start Ollama with OLLAMA_NO_CLOUD=1 ollama serve
python scripts/build_model.py           # builds bidready-defence (default OLLAMA_MODEL) with the compliance checklist built in
python ingest.py                        # builds chroma_db/ from data/ (not in git; rerun after changing data/)
streamlit run app.py                    # http://localhost:8501
python -m unittest                      # whole suite; needs neither Ollama nor the index
python -m unittest test_readiness       # one module
```

## Rules that must hold

- Inference is local only. Do not add calls to hosted LLM APIs (including Anthropic's) to the application.
- The only network call the app makes is the public Find a Tender API lookup in `notice.fetch_notice`. Draft text never leaves the machine.
- Data is public or synthetic. Do not add, or claim access to, internal or restricted MOD material. The Defence Sourcing Portal (contracts.mod.uk) needs a login and is not read.
- Single user, no authentication. The default model `bidready-defence` is `llama3.1:8b` with the checker instructions and compliance library (`checklist.LIBRARY`, 22 rules, each with a published source) built into its Modelfile; it is not fine-tuned. Fine-tuning (LoRA) is on the roadmap, not in the app. Do not send a system message to the built-in model: Ollama would replace the built-in one (`tender.review_tender` sends none for it).
- The readiness figure is a count of rows, never a probability of winning. Keep the disclaimer in `readiness.DISCLAIMER`.
- Text from notices, PDFs and drafts is shown with `st.text`, `st.code` or `st.dataframe`, never `st.markdown`, so pasted Markdown cannot load remote images. The exceptions are `ui.document_html`, which HTML-escapes every string, and `ui.workbench_html`, which only inserts text with `textContent`.
- Model checks run one at a time; the code assumes no GPU.
- The UI follows the Operator design system with a restrained product layer (`ui.py`): monochrome grounds, one blue for actions and selection, square or 2px corners, no icons, gradients, accent bars, decorative pills or shadows on static surfaces (only popovers and dialogs keep `elevation-3`). Status and object type are a 6px square plus a mono uppercase word (`op-pill`, `op-type`); category colours mean type only (gold documents and requirements, blue compliance rules, violet buyers). No bullet lists in the interface: use tables, labelled fields (`op-kv`) or short paragraphs. Copy is plain and declarative; buttons start with a verb; errors say what happened and what to do next. Colours come only from the `LIGHT`/`DARK` token dicts in `ui.py` (and `.streamlit/config.toml` for Streamlit widgets); keep every text pair at 4.5:1 in both themes.

## How Bid Readiness works

1. `notice.py` turns a Find a Tender link, ID or notice PDF into a `Notice`. Each item of the first numbered list in the Description becomes `R1`, `R2`, … (at most 12). `Notice.regime` is `pa2023` or `dspcr`.
2. `readiness.applicable_rules` looks up one published passage for each of five fixed questions in the Chroma index, filtered by the notice's regime. These are shown with their source and are not judged against the draft.
3. `checklist.relevant` picks the compliance rules that apply to this case from the notice (buyer, regime, what is bought) and the submission (subcontractors, prices, personal data, IP), with a stated reason for each rule kept or left out. The submission is several named documents joined by `readiness.combine_documents` (headings become `Document › Section`). `readiness.check_readiness` calls `tender.review_tender` on the notice requirements plus the relevant rules: one model call per item, returning a status and an exact quoted passage with its heading and paragraph.
4. The page shows a count line, a table with one row per requirement, and the detail for the selected row. Users see only two labels, Existing and Missing (`readiness.LABELS`); `readiness.NOTES` says gently why a row is missing, and fixes are worded as suggestions. The findings view (`ui.workbench_html`, data from `readiness.workbench_data`) is one clickable panel: selecting a finding opens the submission document, the buyer's notice or the rule source at the cited passage. It inserts all text with `textContent`, and its JSON goes through `readiness.safe_json`. `readiness_markdown` builds the download.

## Tests

Tests stub the model (`tender.stream_structured_ollama`), the API (`notice.requests.get`) and the retriever, and drive pages with `streamlit.testing.v1.AppTest`. Add a stubbed test with every behaviour change. Real-model runs are manual: load the sample on the Bid Readiness page (about 80 s for 11 requirements and 14 relevant compliance rules on an Apple-silicon Mac; expect requirements 8 existing / 3 missing (R3, R4, R11) and compliance 11 existing / 3 missing (C03, C08, C13), 8 rules not relevant).

## Known limits

- The notice reader understands one flat numbered list; nested or second lists are not read.
- The local model sometimes reports a missing item as a conflict by citing a similar passage.
- One cited passage per requirement.
- Suggestion wording is fixed text per status, not model output.
- A pipeline notice states scope, not final tender criteria; the page says so.
