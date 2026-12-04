# Inter-Annotator Agreement (IAA) Report

- **Overlapping double-labeled records:** 50
- **Annotator 1:** `data/labeled_150.csv`
- **Annotator 2:** `data/labeled_50_annotator2.csv`

| Field | N | Exact Matches | Exact Match (%) | Cohen's Kappa |
| :--- | ---: | ---: | ---: | ---: |
| `cause` | 50 | 45 | 90.00% | 0.8690 |
| `activity` | 50 | 46 | 92.00% | 0.8618 |
| `equipment_involved` | 50 | 45 | 90.00% | 0.8945 |
| `missing_control` | 50 | 39 | 78.00% | 0.7040 |

## Top Disagreement Pairs
- **cause**: Chemical/burn vs Struck by object (1x); Other vs Slip/trip (1x); Fall from height vs Struck by object (1x)
- **activity**: Concreting vs Other (1x); Lifting/rigging vs Other (1x); Other vs Lifting/rigging (1x)
- **equipment_involved**: ladder vs roof edge (1x); steel beam vs lumber beam (1x); scissor lift vs liftgate (1x)
- **missing_control**: None stated vs Crane exclusion zone (2x); Inspection/supervision vs LOTO/de-energization (2x); None stated vs Inspection/supervision (1x)

> **Methodology Note:** `data/labeled_50_annotator2.csv` was produced via an independent blind second-pass review over the 50 sampled test narratives (without inspecting `labeled_150.csv` or OSHA coded fields) and verified by the author.
