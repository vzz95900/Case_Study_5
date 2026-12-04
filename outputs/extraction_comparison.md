# Structured Extraction Evaluation Comparison

Evaluated on `data/labeled_150.csv` (N = 150 held-out test records).

| Model | Field | N | Precision | Recall | Macro-F1 | Micro-F1 | Exact Match |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline (TF-IDF + LogReg + Rules) | `cause` | 150 | 0.6622 | 0.5257 | 0.5107 | 0.5667 | 0.5667 |
| Baseline (TF-IDF + LogReg + Rules) | `activity` | 150 | 0.6933 | 0.6320 | 0.5897 | 0.7600 | 0.7600 |
| Baseline (TF-IDF + LogReg + Rules) | `equipment_involved` | 150 | 0.2336 | 0.2040 | 0.2073 | 0.4400 | 0.4400 |
| Baseline (TF-IDF + LogReg + Rules) | `missing_control` | 150 | 0.4704 | 0.2604 | 0.2616 | 0.4600 | 0.4600 |
| Baseline (TF-IDF + LogReg + Rules) | `ALL_4_FIELDS_EXACT` | 150 | — | — | — | — | 0.1267 |
| Open-Weight LLM (qwen2.5:7b-instruct) | `cause` | 150 | 0.8434 | 0.8039 | 0.8025 | 0.7733 | 0.7733 |
| Open-Weight LLM (qwen2.5:7b-instruct) | `activity` | 150 | 0.7735 | 0.7912 | 0.7421 | 0.7733 | 0.7733 |
| Open-Weight LLM (qwen2.5:7b-instruct) | `equipment_involved` | 150 | 0.2704 | 0.2282 | 0.2400 | 0.4467 | 0.4467 |
| Open-Weight LLM (qwen2.5:7b-instruct) | `missing_control` | 150 | 0.4448 | 0.4881 | 0.4241 | 0.4733 | 0.4733 |
| Open-Weight LLM (qwen2.5:7b-instruct) | `ALL_4_FIELDS_EXACT` | 150 | — | — | — | — | 0.1800 |

## Post-Hoc Coded-Field Consistency Check (Held-Out Test Set Only)

- **Records checked:** 150
- **Consistent with OSHA coded fields (`Degree of Injury`, `Part of Body`, `Nature of Injury`, `Construction End Use`):** 131/150 (87.3%)
- **Flagged discrepancies:** 19 (saved to `outputs/consistency_check.csv`)

### Sample Flagged Discrepancies

| Record ID | Extracted Cause | Extracted Activity | OSHA Degree | Discrepancy Note |
| :--- | :--- | :--- | :--- | :--- |
| `220825947` | Trench/cave-in | Excavation | Fatal | Extracted cause 'Trench/cave-in' != OSHA Event Type 'Caught in or between' |
| `220977433` | Struck by object | Lifting/rigging | Nonfatal | Extracted cause 'Struck by object' != OSHA Event Type 'Fall (from elevation)' |
| `220951693` | Slip/trip | Concreting | Nonfatal | Extracted cause 'Slip/trip' != OSHA Event Type 'Fall (from elevation)' |
| `220783559` | Other | Lifting/rigging | Fatal | Extracted cause 'Other' != OSHA Event Type 'Caught in or between' |
| `220898761` | Trench/cave-in | Excavation | Fatal | Extracted cause 'Trench/cave-in' != OSHA Event Type 'Caught in or between' |
| `220943997` | Struck by object | Lifting/rigging | Fatal | Extracted cause 'Struck by object' != OSHA Event Type 'Caught in or between' |
| `220935696` | Other | Other | Nonfatal | Extracted cause 'Other' != OSHA Event Type 'Caught in or between' |
| `220949820` | Other | Welding/cutting | Nonfatal | Extracted cause 'Other' != OSHA Event Type 'Struck-by' |
| `220790158` | Struck by object | Lifting/rigging | Fatal | Extracted cause 'Struck by object' != OSHA Event Type 'Caught in or between' |
| `220975155` | Trench/cave-in | Excavation | Nonfatal | Extracted cause 'Trench/cave-in' != OSHA Event Type 'Struck-by' |
