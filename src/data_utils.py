"""Data loading, OSHA schema normalization, and strict test-set isolation helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable
import pandas as pd

DEFAULT_TEST_IDS_PATH = Path("data/test_ids.csv")
DEFAULT_CLEAN_CSV_PATH = Path("data/osha_clean.csv")

# Flexible mapping from common Kaggle OSHA 2015-2017 column variants -> canonical names
COLUMN_ALIASES: dict[str, str] = {
    "summary nr": "record_id",
    "summary_nr": "record_id",
    "summary_number": "record_id",
    "record_id": "record_id",
    "id": "record_id",
    "event date": "event_date",
    "event_date": "event_date",
    "abstract text": "narrative",
    "abstract_text": "narrative",
    "abstract": "narrative",
    "narrative": "narrative",
    "event description": "event_description",
    "event_description": "event_description",
    "event keywords": "event_keywords",
    "event_keywords": "event_keywords",
    "degree of injury": "degree_of_injury",
    "degree_of_injury": "degree_of_injury",
    "nature of injury": "nature_of_injury",
    "nature_of_injury": "nature_of_injury",
    "part of body": "part_of_body",
    "part_of_body": "part_of_body",
    "source of injury": "source_of_injury",
    "source_of_injury": "source_of_injury",
    "event type": "event_type",
    "event_type": "event_type",
    "environmental factor": "environmental_factor",
    "environmental_factor": "environmental_factor",
    "human factor": "human_factor",
    "human_factor": "human_factor",
    "construction end use": "construction_end_use",
    "construction_end_use": "construction_end_use",
    "building stories": "building_stories",
    "build story": "building_stories",
    "building_stories": "building_stories",
    "project cost": "project_cost",
    "project_cost": "project_cost",
    "project type": "project_type",
    "project_type": "project_type",
}

CODED_EVAL_COLUMNS: tuple[str, ...] = (
    "degree_of_injury",
    "nature_of_injury",
    "part_of_body",
    "source_of_injury",
    "event_type",
    "environmental_factor",
    "human_factor",
    "construction_end_use",
)


def normalize_osha_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize Kaggle OSHA column names into canonical snake_case fields."""
    # Prefer human-readable Title/space-separated OSHA label columns over numeric code columns
    preferred_exact = {
        "Event type": "event_type",
        "Part of Body": "part_of_body",
        "Nature of Injury": "nature_of_injury",
        "Degree of Injury": "degree_of_injury",
        "Construction End Use": "construction_end_use",
    }
    renamed: dict[str, str] = {}
    seen_targets: set[str] = set()

    for col in df.columns:
        if str(col).strip() in preferred_exact:
            target = preferred_exact[str(col).strip()]
            renamed[col] = target
            seen_targets.add(target)

    for col in df.columns:
        if col in renamed:
            continue
        key = " ".join(str(col).strip().lower().replace("-", " ").split())
        target = COLUMN_ALIASES.get(key, key.replace(" ", "_"))
        if target in seen_targets:
            # Keep numeric code columns under a distinct *_code name instead of overwriting
            code_target = f"{target}_code"
            if code_target not in seen_targets:
                renamed[col] = code_target
                seen_targets.add(code_target)
            continue
        renamed[col] = target
        seen_targets.add(target)

    out = df.rename(columns=renamed).copy()

    if "record_id" not in out.columns:
        out["record_id"] = [f"OSHA-{i + 1:05d}" for i in range(len(out))]
    out["record_id"] = out["record_id"].astype(str).str.strip()

    if "narrative" not in out.columns:
        if "event_description" in out.columns:
            out["narrative"] = out["event_description"].fillna("").astype(str)
        else:
            raise ValueError(
                "Input CSV must contain 'Abstract Text' or 'narrative' column."
            )

    out["narrative"] = (
        out["narrative"]
        .fillna("")
        .astype(str)
        .str.replace(r"\s+", " ", regex=True)
        .str.strip()
    )
    out = out[out["narrative"].str.len() > 10].drop_duplicates(subset=["record_id"])

    for col in CODED_EVAL_COLUMNS:
        if col not in out.columns:
            out[col] = "Unknown"
        else:
            cleaned = out[col].fillna("").astype(str).str.strip()
            out[col] = cleaned.where(cleaned != "", "Unknown")

    if "event_date" not in out.columns:
        out["event_date"] = ""
    if "event_description" not in out.columns:
        out["event_description"] = ""

    return out.reset_index(drop=True)


def load_osha_csv(csv_path: str | Path) -> pd.DataFrame:
    """Load and normalize an OSHA CSV file."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"OSHA CSV not found at {path}")
    df = pd.read_csv(path, low_memory=False)
    return normalize_osha_columns(df)


def load_test_ids(test_ids_path: str | Path = DEFAULT_TEST_IDS_PATH) -> list[str]:
    """Load held-out test record IDs from CSV (expects 'record_id' or single column)."""
    path = Path(test_ids_path)
    if not path.exists():
        raise FileNotFoundError(f"Test IDs file not found at {path}")
    df = pd.read_csv(path)
    col = "record_id" if "record_id" in df.columns else df.columns[0]
    ids = [str(x).strip() for x in df[col].dropna().tolist() if str(x).strip()]
    return list(dict.fromkeys(ids))


def save_test_ids(record_ids: Iterable[str], path: str | Path = DEFAULT_TEST_IDS_PATH) -> Path:
    """Persist held-out test IDs deterministically."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"record_id": list(record_ids)}).to_csv(out_path, index=False)
    return out_path


def split_train_test(
    df: pd.DataFrame,
    test_ids: Iterable[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split DataFrame into strictly disjoint train/corpus and held-out test sets."""
    test_set = {str(x).strip() for x in test_ids}
    is_test = df["record_id"].astype(str).str.strip().isin(test_set)
    train_df = df[~is_test].copy().reset_index(drop=True)
    test_df = df[is_test].copy().reset_index(drop=True)
    return train_df, test_df


def strip_coded_fields(df: pd.DataFrame) -> pd.DataFrame:
    """Return ONLY narrative + record_id (+ event_date), hiding all OSHA coded fields.

    Enforces the strict rule that coded fields are never exposed during labeling,
    model training, prompt engineering, or retrieval tuning.
    """
    keep = [c for c in ("record_id", "event_date", "narrative") if c in df.columns]
    return df[keep].copy()


def assert_no_test_leakage(
    candidate_ids: Iterable[str],
    test_ids: Iterable[str],
    context: str = "pipeline",
) -> None:
    """Raise ValueError if any held-out test ID appears in training or retrieval corpus."""
    overlap = set(str(x).strip() for x in candidate_ids) & set(
        str(x).strip() for x in test_ids
    )
    if overlap:
        sample = sorted(overlap)[:5]
        raise ValueError(
            f"Test-set leakage detected in {context}: {len(overlap)} test IDs present "
            f"(e.g., {sample})."
        )
