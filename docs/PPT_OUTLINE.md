# Presentation Outline: Site Safety Intelligence from OSHA Accident Reports (2015–2017)

> **14-Slide Executive & Technical Deck** mapped directly to the case study rubric: **Problem Framing**, **Data Handling & Leakage Discipline**, **Honest Evaluation**, **Working Demo**, and **Practical Engineering Judgment**.

---

## Slide-by-Slide Blueprint

### Slide 1 — Title & Mission Statement
- **Title:** Turning Retrospective OSHA Accident Narratives into Strictly Grounded Pre-Task Site Warnings
- **Key Points:** Case 5 (OSHA 2015–2017 Construction Accidents); 100% local/open-weight privacy-preserving architecture (zero proprietary LLM APIs).

### Slide 2 — Problem Framing: Why Pre-Task Safety Intelligence? *(Rubric: Problem Framing)*
- **The Gap:** Construction crews hold daily Toolbox Talks, yet past OSHA investigation insights remain trapped in unstructured narrative paragraphs.
- **System Goal:** Two coupled capabilities:
  1. Convert raw narratives into a structured 4-field safety taxonomy (`cause`, `activity`, `equipment_involved`, `missing_control`) + verbatim `evidence_span`.
  2. Retrieve relevant historical accidents from a single planned-work sentence and emit **strictly grounded** preventive controls.

### Slide 3 — Privacy Constraint & End-to-End Local Architecture *(Rubric: Practical Judgment)*
- **Visual:** Mermaid architecture diagram (Ingest $\rightarrow$ Blind Split $\rightarrow$ Baseline / Ollama `qwen2.5:7b-instruct` $\rightarrow$ Hybrid BM25+FAISS+RRF+Cross-Encoder $\rightarrow$ Grounding Verifier $\rightarrow$ FastAPI UI).
- **Why Local Open-Weight Models:** Safety reports contain sensitive employer, medical, and liability details; local execution on Ollama + HuggingFace ensures zero external data egress.

### Slide 4 — Data Handling & Strict Test-Set Isolation *(Rubric: Data Handling)*
- **Deterministic Holdout:** 150-record test set (`data/test_ids.csv`, seed 42) separated before any modeling or indexing.
- **Anti-Leakage Guardrails:** `strip_coded_fields()` strips OSHA's `Degree of Injury`, `Part of Body`, `Nature of Injury`, and `Construction End Use` during annotation, baseline training, prompt engineering, and RAG indexing, enforced programmatically via `assert_no_test_leakage()`.

### Slide 5 — Cause Taxonomy & Labeling Guide *(Rubric: Problem Framing & Data Handling)*
- **4-Field Schema (`docs/LABELING_GUIDE.md`):**
  - 8 `cause` classes, 9 `activity` classes, normalized `equipment_involved` phrases, 8 hierarchy-of-controls `missing_control` classes.
  - Explicit inclusion/exclusion & tie-breaking rules (e.g., *Fall from height* vs. *Slip/trip*; *Scaffolding* vs. *Welding/cutting* on a scaffold).
- **Local CLI Annotation Tool (`scripts/label_tool.py`):** Incremental save, blind narrative-only display.

### Slide 6 — Inter-Annotator Agreement (IAA) on 50 Double-Labeled Records *(Rubric: Honest Evaluation)*
- **Metrics (`scripts/compute_iaa.py`):** Exact Match % and Cohen's $\kappa$ across all 4 fields.
- **Error Analysis:** Show top confusion pairs (e.g., `Fall protection/harness` vs. `Guardrails/edge protection`; `Inspection/supervision` vs. `None stated`) and how guide refinements resolve ambiguity.

### Slide 7 — Structured Extraction: Open-Weight LLM vs. Baseline *(Rubric: Practical Judgment & Evaluation)*
- **Open-Weight LLM (`src/extraction/llm_extractor.py`):** Ollama `qwen2.5:7b-instruct` with strict Pydantic JSON schema enforcement, retry loop, verbatim `evidence_span` check, and JSONL checkpoint/resume.
- **Simple Baseline (`src/extraction/baseline_extractor.py`):** TF-IDF (1–2 grams, balanced class weights) + Logistic Regression for closed-set fields + regex rules for equipment/controls.
- **Takeaway:** Compare accuracy vs. latency/compute trade-offs across both approaches.

### Slide 8 — Extraction Results & Post-Hoc Coded-Field Consistency Check *(Rubric: Honest Evaluation)*
- **Field-by-Field Table (`outputs/extraction_comparison.md`):** Precision, Recall, Macro-F1, Micro-F1, Exact Match on `labeled_150.csv`.
- **Post-Hoc Consistency Audit:** Compare extracted `(cause, activity)` against OSHA's `Degree of Injury`, `Nature of Injury`, and `Construction End Use` *only at evaluation time*, surfacing genuine annotation/narrative ambiguities (`outputs/consistency_check.csv`).

### Slide 9 — What the Data Can Say: Conditional Severity Analysis *(Rubric: Data Handling)*
- **Visuals (`outputs/charts/`):**
  - Heatmap of conditional fatality rate (%) by `(activity, cause)`.
  - Top 10 severe `(activity, cause)` pairs stacked bar chart (Fatal vs. Hospitalized).
- **Insight:** `Excavation × Trench/cave-in`, `Lifting/rigging × Electrocution`, and `Roofing/Formwork × Fall from height` exhibit the highest conditional lethality when incidents occur.

### Slide 10 — What the Data CANNOT Say: Exposure Denominator & Biases *(Rubric: Honest Evaluation & Practical Judgment)*
- **Core Epistemic Trap:** Accident counts $\neq$ Activity Risk because person-hours ($H_A$) are missing.
- **4 Structural Biases (`docs/DATA_LIMITATIONS.md`):** Missing exposure denominator, severe-outcome threshold truncation (no minor injuries/near-misses), subcontractor underreporting, and hindsight narrative completeness bias.
- **What's Needed:** Pair incident logs with digital gate attendance / trade-hours and daily near-miss counts.

### Slide 11 — Pre-Task Warning System: Hybrid RAG Architecture *(Rubric: Working Demo & Practical Judgment)*
- **2-Stage Retrieval (`src/rag/retriever.py`):**
  1. **Recall Stage:** BM25 (`rank_bm25`) + Dense (`all-MiniLM-L6-v2` + FAISS) fused via Reciprocal Rank Fusion (Top 20).
  2. **Precision Stage:** Cross-Encoder (`ms-marco-MiniLM-L-6-v2`) reranks Top 20 $\rightarrow$ **Top 3** precedents.
- **Why Hybrid:** Exact safety terms (*480V*, *skylight*, *trench box*) need BM25; paraphrased site queries (*"shuttering pier 8m"*) need dense semantic matching.

### Slide 12 — Strict Grounding Verification & 20-Query Evaluation *(Rubric: Honest Evaluation)*
- **Zero-Hallucination Guardrail (`src/rag/warning_generator.py`):**
  - Every warning & preventive control must cite an exact Record ID from Top 3 and contain a verbatim quote.
  - Programmatic `verify_grounding()` rejects fabricated IDs or paraphrased quotes and triggers retry/extractive fallback.
- **20-Query Benchmark (`data/test_queries_20.json` $\rightarrow$ `outputs/query_eval_results.json`):** Programmatic grounding pass rate + Relevance (1–5) & Faithfulness scoring rubric.

### Slide 13 — Live Demo Walkthrough (`app/main.py`) *(Rubric: Working Demo)*
- **UI Showcase:** Safety engineer enters *"Shuttering for a bridge pier at 8 m height with a crane working nearby"*.
- **Output:** Top 3 matching OSHA records with confidence scores, verbatim highlighted evidence spans, cited preventive controls, and live `Grounding Audit: PASS` badge.

### Slide 14 — Scaling to Indian Sites: Multilingual Near-Miss Design *(Rubric: Practical Judgment)*
- **Problem:** English + Hindi + Marathi code-mixed text (Devanagari & Romanized scripts), WhatsApp/voice notes, only 200–500 records (`docs/DESIGN_MULTILINGUAL.md`).
- **Design:** `IndicWhisper` ASR + construction slang glossary + `BGE-M3` cross-lingual hybrid search + `bge-reranker-v2-m3` + Dynamic Few-Shot (`Qwen2.5-7B`/`Sarvam`) $\rightarrow$ Phase-2 QLoRA + Active Learning loop.
