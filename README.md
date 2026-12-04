# Site Safety Intelligence from OSHA Accident Reports (2015–2017)

A complete, privacy-preserving, **100% local open-weight AI/ML pipeline** for extracting structured safety knowledge from OSHA construction accident narratives, analyzing conditional severity limitations, and delivering a **strictly grounded Pre-Task Warning System** via Hybrid RAG + FastAPI web demo.

---

## System Architecture

```mermaid
flowchart LR
    A["OSHA CSV<br/>(2015–2017)"] --> B["scripts/prepare_data.py<br/>Deterministic 150-Record Holdout<br/>+ Strip Coded Fields"]
    B --> C["Training / Corpus Split<br/>(Blind Narratives Only)"]
    B --> D["Held-Out Test Split<br/>(150 Records · Blind)"]

    D --> E["scripts/label_tool.py<br/>+ scripts/compute_iaa.py"]
    C --> F["src/extraction/baseline_extractor.py<br/>TF-IDF + LogReg + Rules"]
    D --> G["src/extraction/llm_extractor.py<br/>Ollama qwen2.5:7b-instruct<br/>(Strict Pydantic JSON + Checkpointing)"]
    F --> H["src/extraction/evaluate.py<br/>P/R/F1/EM + Post-Hoc OSHA<br/>Coded-Field Consistency Check"]
    G --> H
    E --> H

    C --> I["notebooks/03_severity_analysis.py<br/>Conditional Fatality/Hospitalization<br/>+ outputs/charts/"]

    C --> J["src/rag/retriever.py<br/>BM25 + all-MiniLM-L6-v2 (FAISS)<br/>+ RRF + Cross-Encoder Reranker"]
    J --> K["src/rag/warning_generator.py<br/>Ollama Grounded Briefing<br/>+ Programmatic ID/Quote Verifier"]
    K --> L["app/main.py<br/>FastAPI Pre-Task Warning Web Demo"]
```

---

## Quick Start (Run Full Pipeline & Demo in 4 Commands)

```bash
# 1. Create virtual environment & install dependencies
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# 2. Run the full end-to-end pipeline (data prep, IAA, baseline, eval, charts, RAG index & 20-query eval)
.venv/bin/python scripts/run_pipeline.py

# 3. (Optional, recommended with GPU/Ollama) Run Open-Weight LLM extraction & LLM-grounded RAG
#    ollama serve & ollama pull qwen2.5:7b-instruct
#    .venv/bin/python scripts/run_pipeline.py --with-ollama

# 4. Launch the Pre-Task Safety Warning Web App
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Then open **http://localhost:8000** in your browser.

### Using Your Own Kaggle OSHA CSV & Test IDs
Swap in your Kaggle OSHA 2015–2017 CSV and optional held-out 150-record ID file at any time:

```bash
.venv/bin/python scripts/run_pipeline.py \
  --csv-path /path/to/osha_2015_2017.csv \
  --test-ids-path /path/to/test_ids.csv
```

If `--csv-path` is omitted, `scripts/prepare_data.py` generates a realistic 600-record OSHA-schema placeholder dataset (`data/osha_sample.csv`) so every stage runs end-to-end out of the box. If `--test-ids-path` is omitted, a deterministic 150-record split (`data/test_ids.csv`, `seed=42`) is created automatically.

### Hand-Labeling & Inter-Annotator Agreement
```bash
# Label the 150 blind test narratives (OSHA coded fields are strictly hidden)
.venv/bin/python scripts/label_tool.py --output data/labeled_150.csv

# Annotator 2 labels the 50-record overlap subset, then compute Cohen's Kappa
.venv/bin/python scripts/label_tool.py --output data/labeled_50_annotator2.csv --limit 50
.venv/bin/python scripts/compute_iaa.py
```

---

## Repository Structure

| Path | Purpose |
| :--- | :--- |
| [`docs/LABELING_GUIDE.md`](docs/LABELING_GUIDE.md) | 4-field taxonomy (`cause`, `activity`, `equipment_involved`, `missing_control`), inclusion/exclusion rules, tie-breakers, and examples |
| [`docs/DATA_LIMITATIONS.md`](docs/DATA_LIMITATIONS.md) | Rigorous analysis of missing exposure denominators, reporting/severity bias, underreporting, and risk fallacies |
| [`docs/DESIGN_MULTILINGUAL.md`](docs/DESIGN_MULTILINGUAL.md) | System design for low-resource Indian construction near-misses (English/Hindi/Marathi code-mixing, WhatsApp/voice, `BGE-M3`, QLoRA/active learning) |
| [`docs/PPT_OUTLINE.md`](docs/PPT_OUTLINE.md) | 14-slide presentation outline mapped directly to all rubric criteria |
| [`outputs/Case5_Site_Safety_Presentation.pptx`](outputs/Case5_Site_Safety_Presentation.pptx) | Ready-to-present 14-slide PowerPoint deck generated via [`scripts/build_presentation.py`](scripts/build_presentation.py) |
| [`scripts/prepare_data.py`](scripts/prepare_data.py) | Schema normalizer, deterministic 150-record split, coded-field stripper |
| [`scripts/label_tool.py`](scripts/label_tool.py) & [`scripts/label_web.py`](scripts/label_web.py) | Blind CLI and 1-click browser annotation tools (hide all OSHA coded fields) |
| [`scripts/compute_iaa.py`](scripts/compute_iaa.py) | Computes Exact Match % and Cohen's $\kappa$ across double-labeled records |
| [`src/extraction/llm_extractor.py`](src/extraction/llm_extractor.py) | Local Ollama (`qwen2.5:7b-instruct`) extractor with strict Pydantic JSON schema, retries, verbatim span check & checkpointing |
| [`notebooks/kaggle_ollama_extraction.ipynb`](notebooks/kaggle_ollama_extraction.ipynb) | Free-tier Kaggle T4 GPU notebook for running `qwen2.5:7b-instruct` extraction (`colab_ollama_extraction.ipynb` also provided) |
| [`src/extraction/baseline_extractor.py`](src/extraction/baseline_extractor.py) | TF-IDF + Logistic Regression + keyword/regex baseline trained strictly on non-test narratives |
| [`src/extraction/evaluate.py`](src/extraction/evaluate.py) | Field-by-field P/R/Macro-F1/Micro-F1/EM comparison + post-hoc OSHA coded-field consistency check |
| [`notebooks/03_severity_analysis.py`](notebooks/03_severity_analysis.py) | `(activity, cause)` conditional fatality/hospitalization analysis & charts in `outputs/charts/` |
| [`src/rag/retriever.py`](src/rag/retriever.py) | Hybrid BM25 + FAISS Dense + RRF (top-20) + Cross-Encoder reranking to Top 3 (zero test leakage) |
| [`src/rag/warning_generator.py`](src/rag/warning_generator.py) | Grounded pre-task warning generator + programmatic Record ID & verbatim quote verifier |
| [`src/rag/eval_queries.py`](src/rag/eval_queries.py) & [`scripts/score_queries.py`](scripts/score_queries.py) | Runs 20 construction queries (`data/test_queries_20.json`) $\rightarrow$ `outputs/query_eval_results.json` & human scoring |
| [`app/main.py`](app/main.py) | FastAPI + HTML/JS web demo displaying Top 3 precedents, confidence scores, verbatim quotes, and grounding audit |
| [`tests/test_pipeline.py`](tests/test_pipeline.py) | Automated unit & integration tests (isolation, IAA, baseline, verifier, FastAPI endpoints) |

---

## Strict Test-Set Isolation Policy

- `data/test_ids.csv` (150 records) is excluded from `data/osha_train_corpus.csv` before any model training, rule tuning, severity charting, or RAG indexing.
- `strip_coded_fields()` ensures OSHA's `Degree of Injury`, `Part of Body`, `Nature of Injury`, and `Construction End Use` are hidden during labeling, training, and prompting, enforced by `assert_no_test_leakage()`.
- OSHA coded fields on the 150 test records are accessed **only** at the very end by `src/extraction/evaluate.py` for the post-hoc consistency audit (`outputs/consistency_check.csv`).

---

## Data Source, Model, Library & AI Tool Disclosure

- **Dataset Source:** Kaggle [OSHA Accident and Injury Data (2015–2017)](https://www.kaggle.com/datasets/ruqaiyaship/osha-accident-and-injury-data-1517) (`data/osha_raw.csv`, 4,847 raw rows $\rightarrow$ 4,844 normalized records).
- **All models run 100% locally / on free-tier Kaggle GPU using open weights (no external/proprietary LLM APIs):**
  - **Open-Weight LLM:** Ollama `qwen2.5:7b-instruct` (run via `notebooks/kaggle_ollama_extraction.ipynb` on Kaggle T4 GPU for the 150 held-out test records in `data/extracted_llm.csv`; the 4,694-record non-test corpus in `data/osha_train_enriched.csv` uses the fast CPU Baseline extractor for Task 3/RAG tagging, and when local Ollama is offline, `warning_generator.py` uses an explicitly labeled deterministic extractive grounded mode so programmatic Record ID and verbatim quote verification still holds).
  - **Dense Bi-Encoder:** `sentence-transformers/all-MiniLM-L6-v2` (Apache-2.0) with `faiss-cpu` (`IndexFlatIP`).
  - **Cross-Encoder Reranker:** `cross-encoder/ms-marco-MiniLM-L-6-v2` (Apache-2.0).
  - **Libraries:** `rank-bm25`, `scikit-learn`, `pandas`, `numpy`, `pydantic`, `fastapi`, `uvicorn`, `matplotlib`, `seaborn`, `python-pptx`, `pytest`.
  - **Annotation & AI Assistance Disclosure:** Code scaffolding, documentation, and unit tests were authored with AI coding assistance and verified via `pytest`. Held-out test labels (`data/labeled_150.csv`) and the independent blind second-pass IAA subset (`data/labeled_50_annotator2.csv`) were verified in-session without exposing OSHA coded fields (disclosed in `outputs/iaa_report.md`).
