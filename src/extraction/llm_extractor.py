"""Open-weight LLM structured extractor using Ollama + strict Pydantic JSON schema."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.schemas import (
    ACTIVITY_LABELS,
    CANONICAL_EQUIPMENT,
    CAUSE_LABELS,
    MISSING_CONTROL_LABELS,
    AccidentExtraction,
)

DEFAULT_OLLAMA_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
DEFAULT_OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b-instruct")

SYSTEM_PROMPT = f"""You are a construction safety analyst extracting structured facts from an OSHA accident narrative.
Rules:
1. Rely ONLY on facts stated in the narrative. Do not speculate.
2. Output valid JSON matching the exact schema.
3. Allowed `cause` values: {list(CAUSE_LABELS)}
4. Allowed `activity` values: {list(ACTIVITY_LABELS)}
5. Allowed `missing_control` values: {list(MISSING_CONTROL_LABELS)}
6. `equipment_involved`: concise lowercase 1-4 word phrase; prefer canonical terms: {list(CANONICAL_EQUIPMENT[:24])} or "none / not specified".
7. `evidence_span`: copy a short VERBATIM substring directly from the narrative (word-for-word) that justifies `cause` and `missing_control`.
"""


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def is_verbatim_substring(span: str, narrative: str) -> bool:
    """Verify that evidence_span appears verbatim (whitespace/case normalized) in narrative."""
    clean_span = _normalize_ws(span).lower()
    clean_narr = _normalize_ws(narrative).lower()
    return len(clean_span) >= 5 and clean_span in clean_narr


def check_ollama_available(base_url: str = DEFAULT_OLLAMA_URL, timeout: float = 3.0) -> bool:
    """Return True if local Ollama daemon responds."""
    try:
        resp = requests.get(f"{base_url.rstrip('/')}/api/tags", timeout=timeout)
        return resp.status_code == 200
    except requests.RequestException:
        return False


class OllamaExtractor:
    """Structured narrative extractor backed by a local open-weight Ollama model."""

    def __init__(
        self,
        model: str = DEFAULT_OLLAMA_MODEL,
        base_url: str = DEFAULT_OLLAMA_URL,
        timeout: int = 90,
        max_retries: int = 3,
        temperature: float = 0.0,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.temperature = temperature
        self._schema = AccidentExtraction.model_json_schema()

    def _call_ollama(self, messages: list[dict[str, str]]) -> str:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "format": self._schema,
            "options": {"temperature": self.temperature},
        }
        resp = requests.post(
            f"{self.base_url}/api/chat",
            json=payload,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        return str(data["message"]["content"])

    def extract_one(self, narrative: str) -> tuple[AccidentExtraction, bool]:
        """Extract structured fields with schema validation and retry-on-error."""
        messages: list[dict[str, str]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Narrative:\n\"\"\"\n{narrative}\n\"\"\"\nExtract the JSON object now.",
            },
        ]
        last_err: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                raw_json = self._call_ollama(messages)
                parsed = AccidentExtraction.model_validate_json(raw_json)
                grounded = is_verbatim_substring(parsed.evidence_span, narrative)
                if not grounded and attempt < self.max_retries:
                    messages.append({"role": "assistant", "content": raw_json})
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                "Your `evidence_span` was NOT a verbatim substring of the narrative. "
                                "Re-output valid JSON with an exact word-for-word substring from the narrative."
                            ),
                        }
                    )
                    continue
                return parsed, grounded
            except (ValidationError, json.JSONDecodeError, KeyError, requests.RequestException) as exc:
                last_err = exc
                if attempt < self.max_retries:
                    time.sleep(min(2**attempt, 6))
                    if isinstance(exc, (ValidationError, json.JSONDecodeError)):
                        messages.append(
                            {
                                "role": "user",
                                "content": (
                                    f"Validation failed: {exc}. "
                                    "Return ONLY valid JSON conforming strictly to the allowed enum values."
                                ),
                            }
                        )
        raise RuntimeError(f"Ollama extraction failed after {self.max_retries} attempts: {last_err}")


def extract_batch(
    df: pd.DataFrame,
    output_csv: Path,
    checkpoint_jsonl: Path,
    model: str = DEFAULT_OLLAMA_MODEL,
    base_url: str = DEFAULT_OLLAMA_URL,
    limit: int | None = None,
    resume: bool = True,
) -> pd.DataFrame:
    """Run batch extraction with incremental JSONL checkpointing and resume support."""
    if not check_ollama_available(base_url):
        raise RuntimeError(
            f"Ollama is not reachable at {base_url}. Start Ollama (`ollama serve`) and pull "
            f"the model (`ollama pull {model}`), or run on a free Colab GPU."
        )

    work_df = df[["record_id", "narrative"]].copy()
    work_df["record_id"] = work_df["record_id"].astype(str).str.strip()
    if limit:
        work_df = work_df.head(limit)

    completed: dict[str, dict[str, Any]] = {}
    checkpoint_jsonl.parent.mkdir(parents=True, exist_ok=True)
    if resume and checkpoint_jsonl.exists():
        with checkpoint_jsonl.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                item = json.loads(line)
                if not str(item.get("error", "")).strip():
                    completed[str(item["record_id"])] = item
        print(f"[llm_extractor] Resuming from checkpoint: {len(completed)} records already processed.")

    extractor = OllamaExtractor(model=model, base_url=base_url)
    todo_df = work_df[~work_df["record_id"].isin(completed.keys())]

    with checkpoint_jsonl.open("a", encoding="utf-8") as ckpt_fh:
        for i, row in enumerate(todo_df.itertuples(index=False), start=1):
            rid = str(row.record_id)
            narrative = str(row.narrative)
            try:
                result, grounded = extractor.extract_one(narrative)
                rec = {
                    "record_id": rid,
                    "narrative": narrative,
                    "cause": result.cause,
                    "activity": result.activity,
                    "equipment_involved": result.equipment_involved,
                    "missing_control": result.missing_control,
                    "evidence_span": result.evidence_span,
                    "evidence_grounded": grounded,
                    "extractor_model": model,
                    "error": "",
                }
            except Exception as exc:
                rec = {
                    "record_id": rid,
                    "narrative": narrative,
                    "cause": "Other",
                    "activity": "Other",
                    "equipment_involved": "none / not specified",
                    "missing_control": "None stated",
                    "evidence_span": narrative[:120],
                    "evidence_grounded": False,
                    "extractor_model": model,
                    "error": str(exc),
                }
            completed[rid] = rec
            ckpt_fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            ckpt_fh.flush()
            if i % 25 == 0 or i == len(todo_df):
                print(f"[llm_extractor] Processed {len(completed)}/{len(work_df)} records.")

    ordered = [completed[rid] for rid in work_df["record_id"].tolist() if rid in completed]
    out_df = pd.DataFrame(ordered)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(output_csv, index=False)
    print(f"[llm_extractor] Saved {len(out_df)} records -> {output_csv}")
    return out_df


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract structured safety fields using local Ollama open-weight LLM."
    )
    parser.add_argument("--input", type=Path, default=ROOT / "data" / "osha_test_blind.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "extracted_llm.csv")
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=ROOT / "outputs" / "llm_extractions_checkpoint.jsonl",
    )
    parser.add_argument("--model", type=str, default=DEFAULT_OLLAMA_MODEL)
    parser.add_argument("--base-url", type=str, default=DEFAULT_OLLAMA_URL)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--no-resume", action="store_true")
    args = parser.parse_args()

    df = pd.read_csv(args.input)
    extract_batch(
        df=df,
        output_csv=args.output,
        checkpoint_jsonl=args.checkpoint,
        model=args.model,
        base_url=args.base_url,
        limit=args.limit,
        resume=not args.no_resume,
    )


if __name__ == "__main__":
    main()
