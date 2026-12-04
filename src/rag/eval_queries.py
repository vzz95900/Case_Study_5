"""Run 20 realistic construction pre-task queries and export evaluation results + scoring template."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.rag.retriever import DEFAULT_INDEX_DIR, HybridAccidentRetriever, build_and_save_index
from src.rag.warning_generator import GroundedWarningGenerator


def evaluate_queries(
    queries_path: Path,
    index_dir: Path,
    output_path: Path,
    rebuild_index: bool = False,
    offline_tfidf: bool = False,
) -> dict:
    queries = json.loads(queries_path.read_text(encoding="utf-8"))

    # Preserve existing human evaluation scores if re-running over the same query IDs
    prior_human: dict[str, dict] = {}
    if output_path.exists():
        try:
            old_data = json.loads(output_path.read_text(encoding="utf-8"))
            for r in old_data.get("results", []):
                tpl = r.get("human_evaluation_template", {})
                if tpl.get("relevance_score_1_to_5") is not None:
                    prior_human[r["query_id"]] = tpl
        except Exception:
            pass

    if rebuild_index or not (index_dir / "corpus.json").exists():
        retriever = build_and_save_index(
            index_dir=index_dir,
            use_neural_models=not offline_tfidf,
        )
    else:
        retriever = HybridAccidentRetriever.load(index_dir)

    generator = GroundedWarningGenerator()
    results = []
    n_grounding_pass = 0

    for item in queries:
        qid = item["query_id"]
        trade = item["trade"]
        activity_query = item["planned_activity"]

        top3 = retriever.retrieve(activity_query, top_k=3)
        gen_out = generator.generate(activity_query, top3)
        audit = gen_out["grounding_audit"]
        if audit["passed"]:
            n_grounding_pass += 1

        results.append(
            {
                "query_id": qid,
                "trade": trade,
                "planned_activity": activity_query,
                "retrieved_top_3": [asdict(r) for r in top3],
                "generated_briefing": gen_out["response"],
                "generation_backend": gen_out["generation_backend"],
                "programmatic_grounding_check": audit,
                "human_evaluation_template": prior_human.get(
                    qid,
                    {
                        "relevance_score_1_to_5": None,
                        "grounding_faithfulness_pass_fail": None,
                        "reviewer_notes": "",
                    },
                ),
            }
        )

    scored = [
        r for r in results if r["human_evaluation_template"]["relevance_score_1_to_5"] is not None
    ]
    summary_dict: dict = {
        "total_queries": len(results),
        "retriever_backend": retriever.backend_mode,
        "programmatic_grounding_passed": n_grounding_pass,
        "programmatic_grounding_pass_rate_pct": round(
            100.0 * n_grounding_pass / max(len(results), 1), 2
        ),
        "scoring_rubric": {
            "relevance_score_1_to_5": "1=Irrelevant, 3=Partially relevant trade/hazard, 5=Exact activity & hazard match",
            "grounding_faithfulness_pass_fail": "Pass iff every warning & control strictly matches cited Record IDs with no fabricated facts",
        },
    }
    if scored:
        summary_dict["human_scored_queries"] = len(scored)
        summary_dict["mean_relevance_1_to_5"] = round(
            sum(r["human_evaluation_template"]["relevance_score_1_to_5"] for r in scored) / len(scored),
            2,
        )
        n_hp = sum(
            1 for r in scored if r["human_evaluation_template"]["grounding_faithfulness_pass_fail"] == "Pass"
        )
        summary_dict["human_grounding_pass_rate_pct"] = round(100.0 * n_hp / len(scored), 2)

    payload = {
        "summary": summary_dict,
        "results": results,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"[eval_queries] Evaluated {len(results)} queries (retriever={retriever.backend_mode}, "
        f"programmatic grounding pass={n_grounding_pass}/{len(results)}) -> {output_path}"
    )
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate Pre-Task Warning RAG on 20 construction queries."
    )
    parser.add_argument(
        "--queries",
        type=Path,
        default=ROOT / "data" / "test_queries_20.json",
    )
    parser.add_argument("--index-dir", type=Path, default=DEFAULT_INDEX_DIR)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "outputs" / "query_eval_results.json",
    )
    parser.add_argument("--rebuild-index", action="store_true")
    parser.add_argument("--offline-tfidf", action="store_true")
    args = parser.parse_args()

    evaluate_queries(
        queries_path=args.queries,
        index_dir=args.index_dir,
        output_path=args.output,
        rebuild_index=args.rebuild_index,
        offline_tfidf=args.offline_tfidf,
    )


if __name__ == "__main__":
    main()
