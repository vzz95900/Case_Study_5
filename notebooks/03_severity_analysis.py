# %% [markdown]
# # Task 3: Conditional Severity Analysis — What OSHA Data Can and Cannot Say
#
# Analyzes `(activity, cause)` pairs in the non-test OSHA corpus (`osha_train_enriched.csv`
# joined with `degree_of_injury` from `osha_clean.csv`, strictly excluding the 150 held-out
# test IDs) to quantify conditional fatality & hospitalization frequency and save
# publication-ready charts to `outputs/charts/`.

# %%
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data_utils import assert_no_test_leakage, load_test_ids

sns.set_theme(style="whitegrid", context="paper", font_scale=1.1)


def _classify_severity(degree: str) -> str:
    low = str(degree or "").lower()
    if "nonfatal" in low or "non-fatal" in low:
        return "Nonfatal / Other"
    if "fatal" in low or "death" in low or "killed" in low:
        return "Fatal"
    if "nonhospital" in low or "non-hospital" in low or "no injury" in low:
        return "Nonfatal / Other"
    if "hospital" in low or "amputat" in low or "eye" in low:
        return "Hospitalized / Severe"
    return "Nonfatal / Other"


def run_severity_analysis(
    enriched_train_csv: Path,
    osha_clean_csv: Path,
    test_ids_csv: Path,
    charts_dir: Path,
    outputs_dir: Path,
) -> pd.DataFrame:
    if not enriched_train_csv.exists():
        raise FileNotFoundError(
            f"Enriched corpus CSV not found at {enriched_train_csv}. Run baseline_extractor.py first."
        )
    if not osha_clean_csv.exists():
        raise FileNotFoundError(f"Clean OSHA CSV not found at {osha_clean_csv}.")

    enriched = pd.read_csv(enriched_train_csv)
    clean = pd.read_csv(osha_clean_csv)
    test_ids = load_test_ids(test_ids_csv) if test_ids_csv.exists() else []

    enriched["record_id"] = enriched["record_id"].astype(str).str.strip()
    clean["record_id"] = clean["record_id"].astype(str).str.strip()

    if test_ids:
        assert_no_test_leakage(
            enriched["record_id"].tolist(),
            test_ids,
            context="03_severity_analysis",
        )

    df = pd.merge(
        enriched,
        clean[["record_id", "degree_of_injury", "construction_end_use"]],
        on="record_id",
        how="inner",
    )
    df["severity_bucket"] = df["degree_of_injury"].map(_classify_severity)
    df["is_fatal"] = (df["severity_bucket"] == "Fatal").astype(int)
    df["is_fatal_or_hosp"] = (
        df["severity_bucket"].isin(["Fatal", "Hospitalized / Severe"])
    ).astype(int)

    # Aggregate by (activity, cause)
    grouped = (
        df.groupby(["activity", "cause"], as_index=False)
        .agg(
            total_incidents=("record_id", "count"),
            fatal_count=("is_fatal", "sum"),
            severe_count=("is_fatal_or_hosp", "sum"),
        )
    )
    grouped["hosp_only_count"] = grouped["severe_count"] - grouped["fatal_count"]
    grouped["non_hosp_count"] = grouped["total_incidents"] - grouped["severe_count"]
    grouped["fatality_rate_pct"] = (
        100.0 * grouped["fatal_count"] / grouped["total_incidents"]
    ).round(1)
    grouped["fatal_or_hosp_rate_pct"] = (
        100.0 * grouped["severe_count"] / grouped["total_incidents"]
    ).round(1)
    grouped = grouped.sort_values(
        by=["severe_count", "fatal_count", "total_incidents"],
        ascending=[False, False, False],
    ).reset_index(drop=True)

    outputs_dir.mkdir(parents=True, exist_ok=True)
    charts_dir.mkdir(parents=True, exist_ok=True)

    summary_csv = outputs_dir / "severity_summary.csv"
    grouped.to_csv(summary_csv, index=False)

    # Chart 1: Heatmap of Conditional Fatality Rate (%) across Activity x Cause (annotated with counts)
    pivot_rate = grouped.pivot(index="activity", columns="cause", values="fatality_rate_pct")
    pivot_cnt = grouped.pivot(index="activity", columns="cause", values="total_incidents").fillna(0).astype(int)

    annot_labels = pivot_rate.copy().astype(object)
    for r in pivot_rate.index:
        for c in pivot_rate.columns:
            cnt = int(pivot_cnt.loc[r, c])
            val = pivot_rate.loc[r, c]
            if cnt == 0 or pd.isna(val):
                annot_labels.loc[r, c] = ""
            else:
                annot_labels.loc[r, c] = f"{val:.0f}%\n(n={cnt})"

    fig, ax = plt.subplots(figsize=(12, 6.5))
    mask = pivot_cnt == 0
    sns.heatmap(
        pivot_rate.fillna(0),
        annot=annot_labels,
        fmt="",
        cmap="YlOrRd",
        mask=mask,
        linewidths=0.5,
        linecolor="#e5e7eb",
        cbar_kws={"label": "Conditional Fatality Rate (% | Incident Occurred)"},
        ax=ax,
    )
    ax.set_title(
        "Conditional Fatality Rate (%) by Construction Activity × Cause\n"
        "(Numerator-only OSHA corpus; excludes exposure hours — see DATA_LIMITATIONS.md)",
        fontsize=12.5,
        fontweight="bold",
        pad=14,
    )
    ax.set_xlabel("Extracted Primary Cause", fontsize=11)
    ax.set_ylabel("Standardized Activity", fontsize=11)
    plt.xticks(rotation=30, ha="right")
    plt.tight_layout()
    heatmap_path = charts_dir / "activity_cause_severity_heatmap.png"
    fig.savefig(heatmap_path, dpi=220)
    plt.close(fig)

    # Chart 2: Top 10 Severe (Activity, Cause) Pairs Stacked Bar Chart
    top10 = grouped.head(10).copy()
    top10["pair"] = top10["activity"] + " × " + top10["cause"]
    top10 = top10.iloc[::-1]  # reverse for horizontal bar top-down

    fig, ax = plt.subplots(figsize=(11, 6))
    y_pos = np.arange(len(top10))
    ax.barh(y_pos, top10["fatal_count"], color="#b91c1c", label="Fatal")
    ax.barh(
        y_pos,
        top10["hosp_only_count"],
        left=top10["fatal_count"],
        color="#f59e0b",
        label="Hospitalized / Severe",
    )
    ax.barh(
        y_pos,
        top10["non_hosp_count"],
        left=top10["fatal_count"] + top10["hosp_only_count"],
        color="#94a3b8",
        label="Nonfatal / Other",
    )

    for idx, row in enumerate(top10.itertuples(index=False)):
        ax.text(
            row.total_incidents + 0.6,
            idx,
            f"n={row.total_incidents} ({row.fatal_or_hosp_rate_pct:.0f}% fatal/hosp)",
            va="center",
            fontsize=9.5,
            color="#1e293b",
        )

    ax.set_yticks(y_pos)
    ax.set_yticklabels(top10["pair"], fontsize=10)
    ax.set_xlabel("Reported Incident Count (Training Corpus, Non-Test)", fontsize=11)
    ax.set_title(
        "Top 10 (Activity, Cause) Pairs Resulting in Fatality or Hospitalization\n"
        "Caveat: Raw counts reflect frequency in severe reports, NOT per-hour activity risk",
        fontsize=12,
        fontweight="bold",
        pad=12,
    )
    ax.set_xlim(0, max(top10["total_incidents"].max() * 1.28, 10))
    ax.legend(loc="lower right", frameon=True)
    plt.tight_layout()
    bar_path = charts_dir / "top_severe_pairs_bar.png"
    fig.savefig(bar_path, dpi=220)
    plt.close(fig)

    # Chart 3: Conditional Severity Breakdown by Missing Control
    ctrl_grp = (
        df.groupby("missing_control", as_index=False)
        .agg(
            total=("record_id", "count"),
            fatal=("is_fatal", "sum"),
            severe=("is_fatal_or_hosp", "sum"),
        )
        .sort_values("severe", ascending=True)
    )
    ctrl_grp["hosp_only"] = ctrl_grp["severe"] - ctrl_grp["fatal"]
    fig, ax = plt.subplots(figsize=(10, 5.2))
    y_c = np.arange(len(ctrl_grp))
    ax.barh(y_c, ctrl_grp["fatal"], color="#dc2626", label="Fatal")
    ax.barh(y_c, ctrl_grp["hosp_only"], left=ctrl_grp["fatal"], color="#fb923c", label="Hospitalized / Severe")
    ax.set_yticks(y_c)
    ax.set_yticklabels(ctrl_grp["missing_control"], fontsize=10)
    for idx, row in enumerate(ctrl_grp.itertuples(index=False)):
        rate = 100.0 * row.fatal / max(row.total, 1)
        ax.text(
            row.severe + 0.6,
            idx,
            f"{row.severe}/{row.total} severe ({rate:.0f}% fatal)",
            va="center",
            fontsize=9.2,
        )
    ax.set_xlabel("Fatal + Hospitalized Incident Count", fontsize=11)
    ax.set_title(
        "Severe Outcomes by Extracted Missing Safety Control",
        fontsize=12,
        fontweight="bold",
    )
    ax.set_xlim(0, max(ctrl_grp["severe"].max() * 1.32, 10))
    ax.legend(loc="lower right", frameon=True)
    plt.tight_layout()
    ctrl_path = charts_dir / "severity_by_missing_control.png"
    fig.savefig(ctrl_path, dpi=220)
    plt.close(fig)

    print(f"[severity_analysis] Top 10 (activity, cause) pairs by severe outcomes (N={len(df)}):")
    print(grouped.head(10).to_string(index=False))
    print(f"\n[severity_analysis] Saved summary -> {summary_csv}")
    print(f"[severity_analysis] Saved charts -> {heatmap_path}, {bar_path}, {ctrl_path}")
    return grouped


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compute conditional fatality/hospitalization rates per (activity, cause) pair."
    )
    parser.add_argument(
        "--enriched-train",
        type=Path,
        default=ROOT / "data" / "osha_train_enriched.csv",
    )
    parser.add_argument(
        "--osha-clean",
        type=Path,
        default=ROOT / "data" / "osha_clean.csv",
    )
    parser.add_argument(
        "--test-ids",
        type=Path,
        default=ROOT / "data" / "test_ids.csv",
    )
    parser.add_argument(
        "--charts-dir",
        type=Path,
        default=ROOT / "outputs" / "charts",
    )
    parser.add_argument(
        "--outputs-dir",
        type=Path,
        default=ROOT / "outputs",
    )
    args = parser.parse_args()
    run_severity_analysis(
        enriched_train_csv=args.enriched_train,
        osha_clean_csv=args.osha_clean,
        test_ids_csv=args.test_ids,
        charts_dir=args.charts_dir,
        outputs_dir=args.outputs_dir,
    )


if __name__ == "__main__":
    main()
