"""Lightweight local CLI annotation tool for labeling OSHA test narratives.

Reads ONLY blind narratives (record_id + narrative) so annotators never see
OSHA coded fields during labeling. Saves progress incrementally after every record.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.schemas import (
    ACTIVITY_LABELS,
    CANONICAL_EQUIPMENT,
    CAUSE_LABELS,
    MISSING_CONTROL_LABELS,
    normalize_equipment,
)

LABEL_COLUMNS = [
    "record_id",
    "narrative",
    "cause",
    "activity",
    "equipment_involved",
    "missing_control",
    "evidence_span",
]


def _pick_from_menu(field_name: str, options: tuple[str, ...]) -> str:
    print(f"\n--- Select {field_name} ---")
    for i, opt in enumerate(options, start=1):
        print(f"  [{i}] {opt}")
    while True:
        raw = input(f"{field_name} (1-{len(options)} or q to quit): ").strip()
        if raw.lower() == "q":
            raise KeyboardInterrupt
        if raw.isdigit():
            idx = int(raw)
            if 1 <= idx <= len(options):
                return options[idx - 1]
        print(f"Invalid choice '{raw}'. Enter a number between 1 and {len(options)}.")


def _pick_equipment() -> str:
    print("\n--- Equipment Involved (canonical examples) ---")
    preview = ", ".join(CANONICAL_EQUIPMENT[:15])
    print(f"  Examples: {preview}, ...")
    print("  Enter normalized phrase (leave blank for 'none / not specified', or q to quit):")
    raw = input("equipment_involved: ").strip()
    if raw.lower() == "q":
        raise KeyboardInterrupt
    return normalize_equipment(raw)


def _pick_evidence_span(narrative: str) -> str:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", narrative) if s.strip()]
    if sentences:
        print("\n--- Pick Evidence Span (sentence # or paste verbatim quote) ---")
        for i, sent in enumerate(sentences, start=1):
            print(f"  [{i}] {sent}")
    raw = input("evidence_span (sentence # or verbatim text, q to quit): ").strip()
    if raw.lower() == "q":
        raise KeyboardInterrupt
    if raw.isdigit():
        idx = int(raw)
        if 1 <= idx <= len(sentences):
            return sentences[idx - 1]
    return raw if raw else (sentences[0] if sentences else narrative[:120])


def run_cli_annotator(
    input_path: Path,
    output_path: Path,
    limit: int | None = None,
    seed: int = 42,
) -> None:
    if not input_path.exists():
        raise FileNotFoundError(
            f"Blind test CSV not found at {input_path}. Run `python scripts/prepare_data.py` first."
        )

    source_df = pd.read_csv(input_path)
    # Strictly enforce blind view
    source_df = source_df[["record_id", "narrative"]].copy()
    source_df["record_id"] = source_df["record_id"].astype(str).str.strip()

    if limit and limit < len(source_df):
        source_df = source_df.sample(n=limit, random_state=seed).reset_index(drop=True)

    if output_path.exists():
        existing_df = pd.read_csv(output_path)
        existing_df["record_id"] = existing_df["record_id"].astype(str).str.strip()
        done_ids = set(existing_df["record_id"].tolist())
        records = existing_df.to_dict(orient="records")
        print(f"Resuming annotation: {len(done_ids)}/{len(source_df)} records already labeled.")
    else:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        done_ids = set()
        records = []

    todo_df = source_df[~source_df["record_id"].isin(done_ids)].reset_index(drop=True)
    if todo_df.empty:
        print(f"All {len(source_df)} records are already labeled in {output_path}.")
        return

    print(
        f"\nStarting annotation for {len(todo_df)} remaining records -> {output_path}\n"
        "Refer to docs/LABELING_GUIDE.md for tie-breaking rules. Press 'q' anytime to save & exit.\n"
    )

    try:
        for idx, row in todo_df.iterrows():
            rid = str(row["record_id"])
            narrative = str(row["narrative"])
            print("=" * 72)
            print(f"Record {len(done_ids) + idx + 1}/{len(source_df)} | ID: {rid}")
            print("-" * 72)
            print(narrative)
            print("-" * 72)

            cause = _pick_from_menu("cause", CAUSE_LABELS)
            activity = _pick_from_menu("activity", ACTIVITY_LABELS)
            equipment = _pick_equipment()
            missing_control = _pick_from_menu("missing_control", MISSING_CONTROL_LABELS)
            evidence_span = _pick_evidence_span(narrative)

            records.append(
                {
                    "record_id": rid,
                    "narrative": narrative,
                    "cause": cause,
                    "activity": activity,
                    "equipment_involved": equipment,
                    "missing_control": missing_control,
                    "evidence_span": evidence_span,
                }
            )
            pd.DataFrame(records, columns=LABEL_COLUMNS).to_csv(output_path, index=False)
            print(f"[Saved {rid}]")
    except KeyboardInterrupt:
        print(f"\nPaused safely. {len(records)} labeled records saved to {output_path}.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Lightweight local CLI tool to hand-label OSHA accident narratives."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=ROOT / "data" / "osha_test_blind.csv",
        help="Blind test CSV (record_id + narrative only).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "data" / "labeled_150.csv",
        help="Output labeled CSV path.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional sample limit (e.g., 50 for annotator 2 IAA subset).",
    )
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    run_cli_annotator(
        input_path=args.input,
        output_path=args.output,
        limit=args.limit,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
