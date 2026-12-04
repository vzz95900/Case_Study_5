"""Comprehensive unit and integration tests for the OSHA Site Safety pipeline."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.compute_iaa import compute_iaa
from scripts.prepare_data import create_demo_iaa_split, generate_sample_osha_dataset
from src.data_utils import (
    assert_no_test_leakage,
    normalize_osha_columns,
    split_train_test,
    strip_coded_fields,
)
from src.extraction.baseline_extractor import BaselineExtractor
from src.extraction.evaluate import compute_field_metrics, run_posthoc_consistency_check
from src.extraction.llm_extractor import is_verbatim_substring
from src.rag.retriever import HybridAccidentRetriever, RetrievedAccident
from src.rag.warning_generator import (
    build_extractive_grounded_response,
    verify_grounding,
)
from src.schemas import (
    AccidentExtraction,
    GroundedWarningItem,
    PreTaskWarningResponse,
    normalize_equipment,
)


def test_schema_and_equipment_normalization() -> None:
    assert normalize_equipment("24-ft aluminum extension ladder") == "extension ladder"
    assert normalize_equipment("Tubular Scaffold") == "scaffold"
    assert normalize_equipment("") == "none / not specified"

    ex = AccidentExtraction(
        cause="Fall from height",
        activity="Roofing",
        equipment_involved="Rolling Scaffold",
        missing_control="Guardrails/edge protection",
        evidence_span="stepped backward off the unguarded platform",
    )
    assert ex.equipment_involved == "scaffold"
    assert is_verbatim_substring(
        "unguarded platform",
        "Worker stepped backward off the unguarded platform.",
    )


def test_strict_test_set_isolation() -> None:
    raw, _ = generate_sample_osha_dataset(n_records=40, seed=7)
    clean = normalize_osha_columns(raw)
    test_ids = clean["record_id"].head(10).tolist()
    train_df, test_df = split_train_test(clean, test_ids)

    assert len(test_df) == 10
    assert len(train_df) == 30
    assert_no_test_leakage(train_df["record_id"].tolist(), test_ids, context="unit_test")

    blind = strip_coded_fields(test_df)
    assert set(blind.columns) == {"record_id", "event_date", "narrative"}

    with pytest.raises(ValueError, match="Test-set leakage"):
        assert_no_test_leakage(
            train_df["record_id"].tolist() + [test_ids[0]],
            test_ids,
            context="leakage_check",
        )


def test_iaa_computation(tmp_path: Path) -> None:
    _, gt = generate_sample_osha_dataset(n_records=60, seed=11)
    a1 = gt.head(50).copy()
    a2 = create_demo_iaa_split(a1, seed=11)
    p1 = tmp_path / "a1.csv"
    p2 = tmp_path / "a2.csv"
    a1.to_csv(p1, index=False)
    a2.to_csv(p2, index=False)

    report = compute_iaa(p1, p2, tmp_path / "out")
    assert set(report["field"]) == {"cause", "activity", "equipment_involved", "missing_control"}
    assert (report["exact_match_pct"] > 70.0).all()
    assert (tmp_path / "out" / "iaa_report.md").exists()


def test_baseline_and_posthoc_consistency() -> None:
    raw, gt = generate_sample_osha_dataset(n_records=120, seed=42)
    clean = normalize_osha_columns(raw)
    test_ids = clean["record_id"].head(30).tolist()
    train_df, test_df = split_train_test(clean, test_ids)

    blind_train = strip_coded_fields(train_df)
    blind_test = strip_coded_fields(test_df)

    extractor = BaselineExtractor().fit(blind_train, test_ids=test_ids)
    preds = extractor.predict_df(blind_test)
    assert len(preds) == 30

    gt_test = gt[gt["record_id"].isin(set(test_ids))].copy()
    metrics = compute_field_metrics(gt_test, preds, "baseline_test")
    cause_row = [r for r in metrics if r["field"] == "cause"][0]
    assert cause_row["exact_match"] >= 0.70

    cons = run_posthoc_consistency_check(preds, clean)
    assert len(cons) == 30
    assert "consistent" in cons.columns


def test_retriever_and_strict_grounding_verifier() -> None:
    raw, gt = generate_sample_osha_dataset(n_records=80, seed=99)
    clean = normalize_osha_columns(raw)
    test_ids = clean["record_id"].head(15).tolist()

    corpus = gt[~gt["record_id"].isin(set(test_ids))].copy()
    # Inject a test record into corpus input to verify build_index defensively filters it out
    leaked_corpus = pd.concat([corpus, gt.head(3)], ignore_index=True)

    retriever = HybridAccidentRetriever(use_neural_models=False)
    retriever.build_index(leaked_corpus, test_ids=test_ids)
    indexed_ids = {r["record_id"] for r in retriever.records}
    assert not (indexed_ids & set(test_ids))

    hits = retriever.retrieve("bridge pier shuttering formwork fall harness", top_k=3)
    assert len(hits) == 3

    # Valid extractive grounded response must pass
    valid_resp = build_extractive_grounded_response("Bridge pier shuttering", hits)
    audit_ok = verify_grounding(valid_resp, hits)
    assert audit_ok.passed is True
    assert audit_ok.n_verified == 3

    # Hallucinated Record ID must FAIL verification
    bad_id_resp = PreTaskWarningResponse(
        planned_activity="Bridge pier shuttering",
        overall_risk_note="Test overall risk note for grounding check.",
        warnings=[
            GroundedWarningItem(
                hazard_summary="Fall hazard from formwork.",
                preventive_control="Tie off harness.",
                cited_record_ids=["FAKE-999999"],
                verbatim_quote=valid_resp.warnings[0].verbatim_quote,
            )
        ],
    )
    audit_bad_id = verify_grounding(bad_id_resp, hits)
    assert audit_bad_id.passed is False
    assert any("unknown Record ID" in f for f in audit_bad_id.failures)

    # Non-verbatim / paraphrased quote must FAIL verification
    bad_quote_resp = PreTaskWarningResponse(
        planned_activity="Bridge pier shuttering",
        overall_risk_note="Test overall risk note for grounding check.",
        warnings=[
            GroundedWarningItem(
                hazard_summary="Fall hazard from formwork.",
                preventive_control="Tie off harness.",
                cited_record_ids=[hits[0].record_id],
                verbatim_quote="This completely fabricated quote never appeared anywhere in the narrative text.",
            )
        ],
    )
    audit_bad_quote = verify_grounding(bad_quote_resp, hits)
    assert audit_bad_quote.passed is False
    assert any("not found word-for-word" in f for f in audit_bad_quote.failures)


def test_fastapi_endpoints_with_mocked_offline_retriever(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.main as app_main

    _, gt = generate_sample_osha_dataset(n_records=40, seed=5)
    retriever = HybridAccidentRetriever(use_neural_models=False)
    retriever.build_index(gt)

    monkeypatch.setattr(app_main, "get_retriever", lambda: retriever)
    client = TestClient(app_main.app)

    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["indexed_records"] == 40

    r = client.post(
        "/api/warn",
        json={"planned_activity": "Shuttering for a bridge pier at 8 m height", "top_k": 3},
    )
    assert r.status_code == 200
    body = r.json()
    assert len(body["retrieved_accidents"]) == 3
    assert body["grounding_audit"]["passed"] is True

    home = client.get("/")
    assert home.status_code == 200
    assert "Pre-Task Construction Safety Warning System" in home.text
