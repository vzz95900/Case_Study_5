# System Design: Multilingual Low-Resource Near-Miss Intelligence for Indian Construction Sites

> **Problem Context:** Adapt the OSHA English accident extraction & pre-task warning architecture to Indian construction sites (metros, highways, high-rises) where site engineers, supervisors, and mukaddams log **daily near-misses and unsafe conditions** in **English, Hindi, and Marathi**—frequently **code-mixed** (Hinglish / Marathinglish) in **both Devanagari and Latin/Roman scripts**—starting with only **200–500 labeled records**.

---

## 1. Key Domain & Linguistic Challenges

1. **Tri-lingual Code-Mixing & Dual-Script Input:**
   - A single site note often mixes English technical nouns with Hindi/Marathi grammar and verbs:
     - *Romanized Hinglish:* `"2nd floor pe shuttering ka prop loose hai aur worker bina harness ke khada tha"`
     - *Romanized Marathinglish:* `"Tower crane chya khali bar bender ubha hota, exclusion zone bandh navhta"`
     - *Devanagari:* `"खड्डा ६ फूट खोल आहे पण शोरिंग लावलेली नाही"`
2. **Orthographic Variance & Noisy Inputs:**
   - Non-standardized Roman spellings (*shuttering / satring / sutring*, *harness / harnes*, *scaffold / scafold*, *khadda / khada*).
   - WhatsApp voice-note transcripts (ASR errors), abbreviations (`wt`, `chk`, `ptw`, `ppe`), and missing punctuation.
3. **Extreme Low-Data Regime (200–500 records):**
   - Insufficient data to train supervised classifiers or full LLM fine-tunes from scratch without severe overfitting on rare classes (`Trench/cave-in`, `Electrocution`).
4. **Shift from Severe Accidents to Near-Misses:**
   - Unlike OSHA abstracts (retrospective severe injuries), Indian site logs are **prospective unsafe conditions / near-misses** requiring an explicit `severity_potential` / `imminent_danger` triage flag alongside the 4 core fields.

---

## 2. End-to-End Architecture

```mermaid
flowchart LR
    A["Site Input<br/>(WhatsApp Text / Voice / Form)"] --> B["Audio ASR<br/>(IndicWhisper / Whisper-large-v3)"]
    A --> C["Script & Noise Normalizer<br/>(Unicode NFC + Construction Lexicon + IndicXlit)"]
    B --> C
    C --> D["Cross-Lingual Hybrid Index<br/>(Char-n-gram BM25 + BGE-M3 Dense)"]
    C --> E["Structured Extractor<br/>(Qwen2.5-7B / Sarvam-2B / Gemma-2-9B<br/>Few-Shot + Constrained JSON)"]
    D --> F["Multilingual Reranker<br/>(bge-reranker-v2-m3)"]
    F --> G["Grounded Pre-Task Briefing<br/>(EN / HI / MR Output + Verbatim Quote Check)"]
    E --> H["Active Learning Queue<br/>(Uncertainty + Rare-Class Sampling)"]
    H --> I["Safety Officer Review<br/>(20 labels/week -> LoRA / Few-Shot Bank)"]
```

---

## 3. Component Design Decisions

### A. Input Normalization & Transliteration Pipeline
Instead of brittle machine translation (which destroys domain terms like *chali*, *jhula*, *centerings*, *kassi*), use a **non-destructive dual-representation normalizer**:
1. **Voice-to-Text (ASR) for Voice Notes:**
   - Run local **Whisper-large-v3-turbo** or **AI4Bharat IndicWhisper** (fine-tuned on Indian English, Hindi, Marathi acoustics + ambient construction noise augmentation).
   - Inject a **custom vocabulary prompt / hotwords list** (*shuttering, scaffolding, JCB, hydra, rebar, PTW, harness, LOTO, bar bending*).
2. **Unicode & WhatsApp Cleanup:**
   - Normalize Devanagari Unicode (NFC), strip zero-width joiners, expand common WhatsApp shorthands (`chk -> check`, `bina -> without`, `nr -> near`, `w/o -> without`).
3. **Construction Domain Lexicon & Transliteration:**
   - Maintain a lightweight curated **~300-term site glossary** mapping Romanized/Devanagari vernacular to canonical English safety concepts *as metadata tags appended to the text* (preserving original verbatim text for quote grounding!):
     - *jhula / झोपाळा* $\rightarrow$ `[suspended scaffold]`
     - *khadda / गड्ढा / चर* $\rightarrow$ `[excavation/trench]`
     - *belt / पट्टा / सेफ्टी बेल्ट* $\rightarrow$ `[safety harness]`
     - *satring / शटरिंग* $\rightarrow$ `[shuttering/formwork]`
   - For out-of-vocabulary Romanized tokens, optionally generate normalized Devanagari candidates via **AI4Bharat IndicXlit** during BM25 indexing so *"khadda"* matches *"खड्डा"*.

### B. Multilingual Retrieval (`BGE-M3` + Character-Aware BM25 + `bge-reranker-v2-m3`)
Replace English-only `all-MiniLM-L6-v2` and `ms-marco-MiniLM`:
1. **Dense + Sparse Unified Encoder: `BAAI/bge-m3`**
   - Supports 100+ languages including English, Hindi, and Marathi in **both** Devanagari and cross-lingual Latin alignments, up to 8,192 tokens.
   - Generates **dense embeddings** (cross-lingual semantic match: query in English *"excavation without shoring"* retrieves Marathi *"खड्डा शोरिंगशिवाय"*) AND **learned sparse lexical weights** (SPLADE-like).
2. **Lexical BM25 Fallback with Character $n$-grams (3–5 chars):**
   - Romanized Hindi/Marathi has inconsistent vowels (*shoring / shooring / soring*, *khadde / khadda*). Combining word tokens with character 3–5 grams makes BM25 resilient to spelling drift.
3. **Multilingual Cross-Encoder Reranker: `BAAI/bge-reranker-v2-m3`**
   - Reranks top-20 fused candidates down to Top 3 across mixed-script query-document pairs.
4. **Strict Verbatim Quote Verification:**
   - Grounding checks match against the **original raw narrative** (before lexicon tag appending), ensuring cited Record IDs and quotes remain authentic in whichever script the supervisor wrote.

### C. Model Adaptation Strategy: Zero-Shot vs. Few-Shot vs. LoRA (200–500 Records)

| Approach | Data Needed | Suitability at 200–500 Records | Recommendation |
| :--- | :--- | :--- | :--- |
| **Zero-Shot Prompting** (`Qwen2.5-7B-Instruct` / `Gemma-2-9B-it`) | 0 | Strong on English & standard Hindi; drops ~10–15 F1 on Romanized Marathi & site slang. | **Day-1 Baseline** |
| **Dynamic Few-Shot Retrieval (RAG-ICL)** | 50–150 | Retrieves 4–6 labeled examples closest in language/script/task (via `BGE-M3`) into the prompt. +8–12 F1 gain with zero training risk. | **Primary Strategy (Months 1–2)** |
| **Indic-Native Model** (`Sarvam-2B` / `Airavata-7B` + `Qwen2.5-7B`) | 100–300 | `Sarvam-2B` excels at Hinglish/Marathi morphology; `Qwen2.5-7B` excels at strict Pydantic JSON schema adherence. | **Use `Qwen2.5-7B` for JSON extraction, `Sarvam` for vernacular normalization/briefing** |
| **QLoRA Fine-Tuning** (rank $r=16$, 4-bit NF4 on single 16GB GPU) | 350–500+ | High risk of overfitting if $<300$ records or skewed classes; valuable once 400+ verified records accumulate across all 8 causes. | **Phase 2 (at $\ge 400$ clean labels)** |

**Practical Low-Data Training Recipe (Phase 2):**
- Reserve **100 stratified records** as a permanent locked validation/test set (never used in few-shot bank or LoRA).
- Use the remaining ~300–400 records for **QLoRA** with **schema-constrained synthetic paraphrase augmentation** (back-translating/transliterating English $\leftrightarrow$ Hinglish $\leftrightarrow$ Marathi while keeping `cause` and `missing_control` labels fixed, verified by human spot-checks).
- Keep a **TF-IDF (char 3–5 gram + word 1–2 gram) + Logistic Regression** classifier as a fast CPU sanity baseline and ensemble disagreement detector.

### D. Human-in-the-Loop Active Learning Loop
With limited safety officer bandwidth (e.g., 20–30 labels/week), maximize label efficiency:
1. **Confidence & Disagreement Sampling:**
   - Flag records where: (a) LLM log-probability / self-consistency across 2 temperatures disagrees, (b) LLM disagrees with the lightweight TF-IDF baseline, or (c) `missing_control == "None stated"` on high-severity keywords (*fall, trench, live wire, crane*).
2. **Rare-Class Stratified Quota:**
   - Near-misses are heavily skewed toward `Slip/trip` and `PPE`. Reserve 40% of weekly annotation slots for predicted `Electrocution`, `Trench/cave-in`, and `Lifting/rigging` candidates to balance the minority classes.
3. **Weekly Continuous Cycle:**
   - Safety officer reviews pre-filled predictions in a 1-click mobile/web queue (correcting ~20% of fields rather than labeling from scratch $\rightarrow$ $3\times$ faster throughput).
   - Approved labels immediately enter the **Dynamic Few-Shot Example Bank** (instant improvement without retraining) and trigger monthly **QLoRA** checkpoints once validation F1 improves.

---

## 4. Handling Noisy WhatsApp & Voice-to-Text Inputs in Production

1. **Multimodal Thread Grouping:** Supervisors frequently send a photo of an unguarded slab edge followed 10 seconds later by a 6-second Marathi voice note (*"3rd floor slab edge open aahe"*). Group messages by `(sender_id, 2-minute window)` into one incident record.
2. **Abbreviation & Unit Standardization:** Normalize Indian construction units (`ft`, `mtr`, `m`, `'`, `kv`) and roles (`helper`, `fitter`, `masoon`, `rigger`, `mukaddam`) via regex pre-processors before dense embedding.
3. **Bilingual Pre-Task Output:** When a site engineer queries in English (*"Excavation 3m deep near live cable"*), retrieve matching English/Hindi/Marathi near-misses and render the **pre-task warning card** in the crew's preferred language (English for engineer, Hindi/Marathi bullet points for Toolbox Talk), while always displaying the **original untranslated quote + Record ID** for auditability.
4. **Privacy & On-Premise Deployment:** Strip worker names/phone numbers/contractor IDs using regex + local NER (`Presidio` + custom Indian phone/Aadhaar patterns) before storing or indexing logs. All inference runs on an on-premise single-GPU server (RTX 3060 12GB / L4) with zero external cloud calls.
