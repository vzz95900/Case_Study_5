"""End-to-end pipeline runner for OSHA Site Safety Case Study."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(cmd: list[str]) -> None:
    print(f"\n>>> Running: {' '.join(cmd)}")
    subprocess.run(cmd, cwd=ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the full OSHA Site Safety pipeline in one command."
    )
    parser.add_argument("--csv-path", type=str, default="", help="Optional Kaggle OSHA CSV path.")
    parser.add_argument("--test-ids-path", type=str, default="", help="Optional 150 test IDs CSV path.")
    parser.add_argument(
        "--with-ollama",
        action="store_true",
        help="Also run local Ollama LLM extraction (requires `ollama serve` + `qwen2.5:7b-instruct`).",
    )
    parser.add_argument("--ollama-model", type=str, default="qwen2.5:7b-instruct")
    parser.add_argument(
        "--offline-tfidf",
        action="store_true",
        help="Use TF-IDF offline mode for RAG instead of downloading HuggingFace models.",
    )
    args = parser.parse_args()

    py = sys.executable

    # Step 1: Data prep + deterministic 150-record split (no coded fields exposed to training/RAG)
    prep_cmd = [py, "scripts/prepare_data.py"]
    if args.csv_path:
        prep_cmd.extend(["--csv-path", args.csv_path])
    elif not (ROOT / "data" / "osha_raw.csv").exists():
        prep_cmd.append("--bootstrap-demo-labels")
    if args.test_ids_path:
        prep_cmd.extend(["--test-ids-path", args.test_ids_path])
    _run(prep_cmd)

    # Step 2: Inter-Annotator Agreement (if labeled files exist)
    l1 = ROOT / "data" / "labeled_150.csv"
    l2 = ROOT / "data" / "labeled_50_annotator2.csv"
    if l1.exists() and l2.exists():
        _run([py, "scripts/compute_iaa.py"])

    # Step 3: Baseline Extractor (trained strictly on non-test corpus)
    _run([py, "src/extraction/baseline_extractor.py"])

    # Step 4: Optional Open-Weight LLM Extractor (Ollama)
    if args.with_ollama:
        _run(
            [
                py,
                "src/extraction/llm_extractor.py",
                "--model",
                args.ollama_model,
            ]
        )

    # Step 5: Extraction Evaluation & Post-Hoc Coded-Field Consistency Check
    if l1.exists():
        _run([py, "src/extraction/evaluate.py"])

    # Step 6: Severity Analysis & Publication Charts
    _run([py, "notebooks/03_severity_analysis.py"])

    # Step 7: Build Hybrid RAG Index + Evaluate 20 Pre-Task Queries
    eval_cmd = [py, "src/rag/eval_queries.py", "--rebuild-index"]
    if args.offline_tfidf:
        eval_cmd.append("--offline-tfidf")
    _run(eval_cmd)

    print("\n[run_pipeline] Pipeline completed successfully! Launch demo with:")
    print("  uvicorn app.main:app --host 0.0.0.0 --port 8000")


if __name__ == "__main__":
    main()
