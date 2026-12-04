"""Strictly grounded pre-task warning generator + programmatic ID/quote verifier."""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import requests
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.extraction.llm_extractor import DEFAULT_OLLAMA_MODEL, DEFAULT_OLLAMA_URL, check_ollama_available
from src.rag.retriever import RetrievedAccident
from src.schemas import GroundedWarningItem, PreTaskWarningResponse

CONTROL_ACTION_TEMPLATES: dict[str, str] = {
    "Fall protection/harness": "Enforce 100% tie-off with inspected full-body harnesses, lifelines, and certified anchor points before elevation work.",
    "Guardrails/edge protection": "Install standard top rails, midrails, toeboards, skylight covers, and secure all ladders at top/bottom with 3-point contact.",
    "LOTO/de-energization": "Apply Lockout/Tagout, verify zero energy state, and establish utility clearance/de-energization before work near energized conductors.",
    "Trench shoring": "Install engineered trench boxes, hydraulic shoring, or OSHA-compliant sloping/benching and inspect soil conditions before entry.",
    "Crane exclusion zone": "Establish barricaded crane/equipment swing exclusion zones, enforce tag lines, and assign a dedicated spotter/signalperson.",
    "PPE": "Verify task-specific PPE (arc/FR clothing, welding shields, chemical boots/goggles, hard hats) at pre-shift inspection.",
    "Inspection/supervision": "Conduct a competent-person pre-task inspection covering machine guards, scaffold locks, overhead clearances, and housekeeping.",
    "None stated": "Perform a pre-task Job Safety Analysis (JSA) with the crew covering the specific hazard mechanism described in the cited record.",
}


@dataclass
class GroundingCheckResult:
    """Programmatic verification audit for a generated PreTaskWarningResponse."""

    passed: bool
    n_warnings: int
    n_verified: int
    failures: list[str]


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip().lower()


def verify_grounding(
    response: PreTaskWarningResponse,
    retrieved: list[RetrievedAccident],
) -> GroundingCheckResult:
    """Programmatically verify every cited Record ID exists in Top-K and every quote is verbatim."""
    rec_map = {r.record_id: r.narrative for r in retrieved}
    failures: list[str] = []
    n_verified = 0

    for idx, w in enumerate(response.warnings, start=1):
        item_ok = True
        if not w.cited_record_ids:
            failures.append(f"Warning #{idx}: missing cited_record_ids.")
            item_ok = False
        else:
            invalid_ids = [rid for rid in w.cited_record_ids if rid not in rec_map]
            if invalid_ids:
                failures.append(
                    f"Warning #{idx}: cited unknown Record ID(s) {invalid_ids} not in Top {len(retrieved)}."
                )
                item_ok = False

        clean_quote = _norm(w.verbatim_quote)
        if len(clean_quote) < 10:
            failures.append(f"Warning #{idx}: verbatim_quote too short (<10 chars).")
            item_ok = False
        else:
            valid_cited = [rid for rid in w.cited_record_ids if rid in rec_map]
            matched_any = any(clean_quote in _norm(rec_map[rid]) for rid in valid_cited)
            if not matched_any:
                failures.append(
                    f"Warning #{idx}: verbatim_quote not found word-for-word in cited Record ID(s) {valid_cited}."
                )
                item_ok = False

        if item_ok:
            n_verified += 1

    return GroundingCheckResult(
        passed=(len(failures) == 0 and n_verified == len(response.warnings)),
        n_warnings=len(response.warnings),
        n_verified=n_verified,
        failures=failures,
    )


def _pick_verbatim_sentence(record: RetrievedAccident) -> str:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", record.narrative) if len(s.strip()) >= 15]
    if record.evidence_span and _norm(record.evidence_span) in _norm(record.narrative):
        return record.evidence_span.strip()
    return sentences[0] if sentences else record.narrative[:200].strip()


def build_extractive_grounded_response(
    planned_activity: str,
    retrieved: list[RetrievedAccident],
) -> PreTaskWarningResponse:
    """Deterministic strictly-grounded fallback built solely from the Top-K retrieved records."""
    warnings: list[GroundedWarningItem] = []
    for rec in retrieved:
        quote = _pick_verbatim_sentence(rec)
        action = CONTROL_ACTION_TEMPLATES.get(
            rec.missing_control, CONTROL_ACTION_TEMPLATES["None stated"]
        )
        warnings.append(
            GroundedWarningItem(
                hazard_summary=(
                    f"{rec.cause} risk during {rec.activity.lower()} involving {rec.equipment_involved} "
                    f"(missing control: {rec.missing_control})."
                ),
                preventive_control=action,
                cited_record_ids=[rec.record_id],
                verbatim_quote=quote,
            )
        )

    top_ids = ", ".join(r.record_id for r in retrieved)
    top_causes = ", ".join(dict.fromkeys(r.cause for r in retrieved))
    return PreTaskWarningResponse(
        planned_activity=planned_activity,
        overall_risk_note=(
            f"Based strictly on retrieved OSHA precedents ({top_ids}), primary historical hazards "
            f"for this task involve {top_causes}. Enforce cited controls before starting work."
        ),
        warnings=warnings,
    )


class GroundedWarningGenerator:
    """Generates pre-task warnings grounded strictly in Top 3 retrieved OSHA records."""

    def __init__(
        self,
        model: str = DEFAULT_OLLAMA_MODEL,
        base_url: str = DEFAULT_OLLAMA_URL,
        max_retries: int = 2,
        timeout: int = 90,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.max_retries = max_retries
        self.timeout = timeout
        self._schema = PreTaskWarningResponse.model_json_schema()

    def _call_ollama(self, messages: list[dict[str, str]]) -> str:
        resp = requests.post(
            f"{self.base_url}/api/chat",
            json={
                "model": self.model,
                "messages": messages,
                "stream": False,
                "format": self._schema,
                "options": {"temperature": 0.0},
            },
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return str(resp.json()["message"]["content"])

    def generate(
        self,
        planned_activity: str,
        retrieved: list[RetrievedAccident],
        allow_extractive_fallback: bool = True,
    ) -> dict[str, Any]:
        """Generate and programmatically verify pre-task warnings."""
        if not retrieved:
            raise ValueError("Cannot generate grounded warnings with empty retrieval list.")

        if not check_ollama_available(self.base_url):
            if not allow_extractive_fallback:
                raise RuntimeError(f"Ollama server unreachable at {self.base_url}.")
            resp = build_extractive_grounded_response(planned_activity, retrieved)
            audit = verify_grounding(resp, retrieved)
            return {
                "response": resp.model_dump(),
                "grounding_audit": asdict(audit),
                "generation_backend": "extractive_grounded_fallback (ollama_offline)",
            }

        allowed_ids = [r.record_id for r in retrieved]
        context_blocks = []
        for idx, r in enumerate(retrieved, start=1):
            context_blocks.append(
                f"[Record {idx}] ID={r.record_id}\n"
                f"  Activity: {r.activity} | Cause: {r.cause} | Equipment: {r.equipment_involved} | "
                f"Missing Control: {r.missing_control}\n"
                f"  Narrative: \"{r.narrative}\""
            )
        context_str = "\n\n".join(context_blocks)

        system_msg = (
            "You are a construction safety engineer creating a pre-task safety briefing.\n"
            "STRICT GROUNDING RULES:\n"
            f"1. You may ONLY cite Record IDs from this exact list: {allowed_ids}.\n"
            "2. Every warning MUST include `cited_record_ids` and a `verbatim_quote` copied "
            "WORD-FOR-WORD from the cited record's Narrative.\n"
            "3. Never invent facts, numbers, or controls unsupported by the retrieved records.\n"
            "4. Output valid JSON matching the schema."
        )
        user_msg = (
            f"Planned work: \"{planned_activity}\"\n\n"
            f"Retrieved Top 3 Past Accidents:\n{context_str}\n\n"
            "Generate 3 concise, actionable, strictly grounded pre-task warnings."
        )
        messages = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_msg},
        ]

        last_failures: list[str] = []
        for attempt in range(1, self.max_retries + 1):
            try:
                raw = self._call_ollama(messages)
                parsed = PreTaskWarningResponse.model_validate_json(raw)
                parsed.planned_activity = planned_activity
                audit = verify_grounding(parsed, retrieved)
                if audit.passed:
                    return {
                        "response": parsed.model_dump(),
                        "grounding_audit": asdict(audit),
                        "generation_backend": f"ollama:{self.model}",
                    }
                last_failures = audit.failures
                messages.append({"role": "assistant", "content": raw})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Grounding verification FAILED:\n- "
                            + "\n- ".join(audit.failures)
                            + f"\nFix all errors. Cite ONLY {allowed_ids} and copy `verbatim_quote` exact substrings."
                        ),
                    }
                )
            except (ValidationError, json.JSONDecodeError, requests.RequestException) as exc:
                last_failures = [str(exc)]

        if allow_extractive_fallback:
            resp = build_extractive_grounded_response(planned_activity, retrieved)
            audit = verify_grounding(resp, retrieved)
            return {
                "response": resp.model_dump(),
                "grounding_audit": asdict(audit),
                "generation_backend": f"extractive_grounded_fallback (llm_rejected: {'; '.join(last_failures[:2])})",
            }
        raise RuntimeError(f"Grounding verification failed: {last_failures}")
