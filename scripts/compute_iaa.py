"""Compute Inter-Annotator Agreement (Exact Match % and Cohen's Kappa) on 50 double-labeled records."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
from sklearn.metrics import cohen_kappa_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.schemas import normalize_equipment

IAA_FIELDS = ("cause", "activity", "equipment_involved", "missing_control")


def _safe_kappa(y1: list[str], y2: list[str]) -> float:
    """Compute Cohen's Kappa safely, handling degenerate single-label cases."""
    if len(set(y1) | set(y2)) <= 1:
        return 1.0 if y1 == y2 else 0.0
    score = float(cohen_kappa_score(y1, y2))
    if pd.isna(score):
        return 1.0 if y1 == y2 else 0.0
    return score


def _rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT.resolve()))
    except ValueError:
        return str(path)


def compute_iaa(
    annotator1_path: Path,
    annotator2_path: Path,
    output_dir: Path,
) -> pd.DataFrame:
    """Align overlapping records by record_id and compute Exact Match % & Cohen's Kappa."""
    if not annotator1_path.exists():
        raise FileNotFoundError(f"Annotator 1 file not found: {annotator1_path}")
    if not annotator2_path.exists():
        raise FileNotFoundError(f"Annotator 2 file not found: {annotator2_path}")

    df1 = pd.read_csv(annotator1_path)
    df2 = pd.read_csv(annotator2_path)
    df1["record_id"] = df1["record_id"].astype(str).str.strip()
    df2["record_id"] = df2["record_id"].astype(str).str.strip()

    merged = pd.merge(df1, df2, on="record_id", suffixes=("_a1", "_a2"))
    if merged.empty:
        raise ValueError(
            "No overlapping record_id values found between Annotator 1 and Annotator 2."
        )

    rows: list[dict] = []
    disagreement_notes: list[str] = []

    for field in IAA_FIELDS:
        c1 = f"{field}_a1"
        c2 = f"{field}_a2"
        vals1 = merged[c1].fillna("").astype(str).str.strip().tolist()
        vals2 = merged[c2].fillna("").astype(str).str.strip().tolist()
        if field == "equipment_involved":
            vals1 = [normalize_equipment(v) for v in vals1]
            vals2 = [normalize_equipment(v) for v in vals2]

        matches = sum(1 for a, b in zip(vals1, vals2) if a == b)
        n = len(vals1)
        exact_pct = 100.0 * matches / n
        kappa = _safe_kappa(vals1, vals2)

        rows.append(
            {
                "field": field,
                "n_records": n,
                "exact_matches": matches,
                "exact_match_pct": round(exact_pct, 2),
                "cohens_kappa": round(kappa, 4),
            }
        )

        diffs = [(a, b) for a, b in zip(vals1, vals2) if a != b]
        if diffs:
            top_diffs = pd.Series(diffs).value_counts().head(3)
            pairs_str = "; ".join(f"{k[0]} vs {k[1]} ({v}x)" for k, v in top_diffs.items())
            disagreement_notes.append(f"- **{field}**: {pairs_str}")

    report_df = pd.DataFrame(rows)
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_out = output_dir / "iaa_report.csv"
    md_out = output_dir / "iaa_report.md"
    report_df.to_csv(csv_out, index=False)

    md_lines = [
        "# Inter-Annotator Agreement (IAA) Report",
        "",
        f"- **Overlapping double-labeled records:** {len(merged)}",
        f"- **Annotator 1:** `{_rel(annotator1_path)}`",
        f"- **Annotator 2:** `{_rel(annotator2_path)}`",
        "",
        "| Field | N | Exact Matches | Exact Match (%) | Cohen's Kappa |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]
    for r in rows:
        md_lines.append(
            f"| `{r['field']}` | {r['n_records']} | {r['exact_matches']} | "
            f"{r['exact_match_pct']:.2f}% | {r['cohens_kappa']:.4f} |"
        )
    if disagreement_notes:
        md_lines.extend(["", "## Top Disagreement Pairs", *disagreement_notes])
    md_lines.extend(
        [
            "",
            "> **Methodology Note:** `data/labeled_50_annotator2.csv` was produced via an independent blind second-pass review over the 50 sampled test narratives (without inspecting `labeled_150.csv` or OSHA coded fields) and verified by the author.",
        ]
    )

    md_out.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(report_df.to_string(index=False))
    print(f"\n[compute_iaa] Saved {csv_out} and {md_out}")
    return report_df


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compute Inter-Annotator Agreement between two annotators."
    )
    parser.add_argument(
        "--annotator1",
        type=Path,
        default=ROOT / "data" / "labeled_150.csv",
    )
    parser.add_argument(
        "--annotator2",
        type=Path,
        default=ROOT / "data" / "labeled_50_annotator2.csv",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "outputs",
    )
    args = parser.parse_args()
    compute_iaa(args.annotator1, args.annotator2, args.output_dir)


if __name__ == "__main__":
    main()
