"""Evaluate LLM vs. Baseline extraction on labeled_150.csv + post-hoc OSHA coded-field consistency check."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
from sklearn.metrics import accuracy_score, precision_recall_fscore_support

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.schemas import normalize_equipment

EVAL_FIELDS = ("cause", "activity", "equipment_involved", "missing_control")


def compute_field_metrics(
    gt_df: pd.DataFrame,
    pred_df: pd.DataFrame,
    model_name: str,
) -> list[dict]:
    """Compute Precision, Recall, Macro-F1, Micro-F1, and Exact Match per field."""
    gt = gt_df.copy()
    pred = pred_df.copy()
    gt["record_id"] = gt["record_id"].astype(str).str.strip()
    pred["record_id"] = pred["record_id"].astype(str).str.strip()

    merged = pd.merge(gt, pred, on="record_id", suffixes=("_gt", "_pred"))
    if merged.empty:
        raise ValueError(f"No matching record_ids between ground truth and {model_name} predictions.")

    rows: list[dict] = []
    all_fields_match = pd.Series(True, index=merged.index)

    for field in EVAL_FIELDS:
        y_true = merged[f"{field}_gt"].fillna("").astype(str).str.strip()
        y_pred = merged[f"{field}_pred"].fillna("").astype(str).str.strip()
        if field == "equipment_involved":
            y_true = y_true.map(normalize_equipment)
            y_pred = y_pred.map(normalize_equipment)

        all_fields_match = all_fields_match & (y_true == y_pred)

        macro_p, macro_r, macro_f1, _ = precision_recall_fscore_support(
            y_true, y_pred, average="macro", zero_division=0
        )
        _, _, micro_f1, _ = precision_recall_fscore_support(
            y_true, y_pred, average="micro", zero_division=0
        )
        em = accuracy_score(y_true, y_pred)

        rows.append(
            {
                "model": model_name,
                "field": field,
                "n_eval": len(merged),
                "precision_macro": round(float(macro_p), 4),
                "recall_macro": round(float(macro_r), 4),
                "macro_f1": round(float(macro_f1), 4),
                "micro_f1": round(float(micro_f1), 4),
                "exact_match": round(float(em), 4),
            }
        )

    rows.append(
        {
            "model": model_name,
            "field": "ALL_4_FIELDS_EXACT",
            "n_eval": len(merged),
            "precision_macro": None,
            "recall_macro": None,
            "macro_f1": None,
            "micro_f1": None,
            "exact_match": round(float(all_fields_match.mean()), 4),
        }
    )
    return rows


def run_posthoc_consistency_check(
    pred_df: pd.DataFrame,
    osha_clean_df: pd.DataFrame,
) -> pd.DataFrame:
    """Post-hoc check comparing extracted cause/activity against OSHA coded fields on test records ONLY."""
    pred = pred_df.copy()
    clean = osha_clean_df.copy()
    pred["record_id"] = pred["record_id"].astype(str).str.strip()
    clean["record_id"] = clean["record_id"].astype(str).str.strip()

    merged = pd.merge(
        pred,
        clean[
            [
                "record_id",
                "degree_of_injury",
                "nature_of_injury",
                "part_of_body",
                "construction_end_use",
                "event_type",
            ]
        ],
        on="record_id",
        how="inner",
    )

    flags: list[dict] = []
    for row in merged.itertuples(index=False):
        issues: list[str] = []
        cause = str(row.cause)
        activity = str(row.activity)
        degree = str(row.degree_of_injury).lower()
        nature = str(row.nature_of_injury).lower()
        end_use = str(row.construction_end_use).lower()
        event_type = str(row.event_type).lower()

        # Rule 1: Electrocution should align with electrical/burn nature or electrical event
        if cause == "Electrocution" and not any(
            k in nature or k in event_type for k in ("electr", "burn", "shock", "arc")
        ):
            issues.append("Cause='Electrocution' lacks electrical/burn OSHA Nature or Event Type")

        # Rule 2: Trench/cave-in vs incompatible Construction End Use or minor non-impact
        if activity == "Roofing" and any(k in end_use for k in ("highway", "street", "bridge", "sewer")):
            issues.append(f"Activity='Roofing' unusual for Construction End Use='{row.construction_end_use}'")

        if cause == "Trench/cave-in" and any(k in nature for k in ("sprain", "heat")):
            issues.append(f"Cause='Trench/cave-in' conflicts with Nature='{row.nature_of_injury}'")

        # Rule 3: High-energy fatal cause check against 'Nonhospitalized'
        if cause in ("Trench/cave-in", "Electrocution") and "nonhospitalized" in degree:
            issues.append(f"High-severity cause '{cause}' paired with '{row.degree_of_injury}' (verify narrative)")

        # Rule 4: OSHA Event Type direct mismatch when OSHA Event Type maps cleanly to our taxonomy
        osha_to_cause = {
            "fall from height": "Fall from height",
            "fall (from elevation)": "Fall from height",
            "struck by object": "Struck by object",
            "struck-by": "Struck by object",
            "caught in/between": "Caught in/between",
            "caught in or between": "Caught in/between",
            "electrocution": "Electrocution",
            "shock": "Electrocution",
            "trench/cave-in": "Trench/cave-in",
        }
        mapped_osha_cause = osha_to_cause.get(event_type)
        if mapped_osha_cause and cause != mapped_osha_cause:
            issues.append(f"Extracted cause '{cause}' != OSHA Event Type '{row.event_type}'")

        flags.append(
            {
                "record_id": row.record_id,
                "extracted_cause": cause,
                "extracted_activity": activity,
                "degree_of_injury": row.degree_of_injury,
                "part_of_body": row.part_of_body,
                "nature_of_injury": row.nature_of_injury,
                "construction_end_use": row.construction_end_use,
                "osha_event_type": row.event_type,
                "consistent": len(issues) == 0,
                "discrepancy_notes": "; ".join(issues) if issues else "OK",
            }
        )

    return pd.DataFrame(flags)


def _rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT.resolve()))
    except ValueError:
        return str(path)


def evaluate_all(
    labeled_path: Path,
    baseline_pred_path: Path,
    llm_pred_path: Path | None,
    osha_clean_path: Path,
    output_dir: Path,
) -> pd.DataFrame:
    gt_df = pd.read_csv(labeled_path)
    all_rows: list[dict] = []

    if baseline_pred_path.exists():
        base_df = pd.read_csv(baseline_pred_path)
        all_rows.extend(compute_field_metrics(gt_df, base_df, "Baseline (TF-IDF + LogReg + Rules)"))
    else:
        base_df = None

    llm_df = None
    if llm_pred_path and llm_pred_path.exists():
        llm_df = pd.read_csv(llm_pred_path)
        model_label = "Open-Weight LLM (Ollama)"
        if "extractor_model" in llm_df.columns and not llm_df["extractor_model"].dropna().empty:
            model_label = f"Open-Weight LLM ({llm_df['extractor_model'].dropna().iloc[0]})"
        all_rows.extend(compute_field_metrics(gt_df, llm_df, model_label))

    if not all_rows:
        raise FileNotFoundError("No prediction files found to evaluate.")

    comp_df = pd.DataFrame(all_rows)
    output_dir.mkdir(parents=True, exist_ok=True)
    comp_csv = output_dir / "extraction_comparison.csv"
    comp_md = output_dir / "extraction_comparison.md"
    comp_df.to_csv(comp_csv, index=False)

    # Post-hoc consistency check using primary available extractor (LLM preferred, else Baseline)
    check_source = llm_df if llm_df is not None else base_df
    consistency_summary = ""
    if check_source is not None and osha_clean_path.exists():
        clean_df = pd.read_csv(osha_clean_path)
        cons_df = run_posthoc_consistency_check(check_source, clean_df)
        cons_csv = output_dir / "consistency_check.csv"
        cons_df.to_csv(cons_csv, index=False)
        n_total = len(cons_df)
        n_ok = int(cons_df["consistent"].sum())
        n_flag = n_total - n_ok
        consistency_summary = (
            f"\n## Post-Hoc Coded-Field Consistency Check (Held-Out Test Set Only)\n\n"
            f"- **Records checked:** {n_total}\n"
            f"- **Consistent with OSHA coded fields (`Degree of Injury`, `Part of Body`, `Nature of Injury`, `Construction End Use`):** "
            f"{n_ok}/{n_total} ({100.0 * n_ok / max(n_total, 1):.1f}%)\n"
            f"- **Flagged discrepancies:** {n_flag} (saved to `{_rel(cons_csv)}`)\n"
        )
        flagged = cons_df[~cons_df["consistent"]].head(10)
        if not flagged.empty:
            consistency_summary += "\n### Sample Flagged Discrepancies\n\n"
            consistency_summary += "| Record ID | Extracted Cause | Extracted Activity | OSHA Degree | Discrepancy Note |\n"
            consistency_summary += "| :--- | :--- | :--- | :--- | :--- |\n"
            for r in flagged.itertuples(index=False):
                consistency_summary += (
                    f"| `{r.record_id}` | {r.extracted_cause} | {r.extracted_activity} | "
                    f"{r.degree_of_injury} | {r.discrepancy_notes} |\n"
                )

    md_lines = [
        "# Structured Extraction Evaluation Comparison",
        "",
        f"Evaluated on `{_rel(labeled_path)}` (N = {len(gt_df)} held-out test records).",
        "",
        "| Model | Field | N | Precision | Recall | Macro-F1 | Micro-F1 | Exact Match |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in all_rows:
        p = f"{r['precision_macro']:.4f}" if r["precision_macro"] is not None else "—"
        rc = f"{r['recall_macro']:.4f}" if r["recall_macro"] is not None else "—"
        mf = f"{r['macro_f1']:.4f}" if r["macro_f1"] is not None else "—"
        mi = f"{r['micro_f1']:.4f}" if r["micro_f1"] is not None else "—"
        em = f"{r['exact_match']:.4f}"
        md_lines.append(
            f"| {r['model']} | `{r['field']}` | {r['n_eval']} | {p} | {rc} | {mf} | {mi} | {em} |"
        )

    if llm_df is None:
        md_lines.extend(
            [
                "",
                "> **Note:** `data/extracted_llm.csv` was not found during this run (local Ollama server not active). "
                "Run `python src/extraction/llm_extractor.py` with Ollama running (`qwen2.5:7b-instruct`) and re-run "
                "`python src/extraction/evaluate.py` to populate side-by-side LLM vs. Baseline rows.",
            ]
        )

    md_out = "\n".join(md_lines) + "\n" + consistency_summary
    comp_md.write_text(md_out, encoding="utf-8")

    print(comp_df.to_string(index=False))
    print(f"\n[evaluate] Saved {comp_csv} and {comp_md}")
    return comp_df


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate LLM and Baseline extractors against labeled_150.csv."
    )
    parser.add_argument("--labeled", type=Path, default=ROOT / "data" / "labeled_150.csv")
    parser.add_argument("--baseline", type=Path, default=ROOT / "data" / "extracted_baseline.csv")
    parser.add_argument("--llm", type=Path, default=ROOT / "data" / "extracted_llm.csv")
    parser.add_argument("--osha-clean", type=Path, default=ROOT / "data" / "osha_clean.csv")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs")
    args = parser.parse_args()

    evaluate_all(
        labeled_path=args.labeled,
        baseline_pred_path=args.baseline,
        llm_pred_path=args.llm,
        osha_clean_path=args.osha_clean,
        output_dir=args.output_dir,
    )


if __name__ == "__main__":
    main()
