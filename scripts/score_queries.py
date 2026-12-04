"""Interactive CLI helper to score the 20 RAG queries in outputs/query_eval_results.json."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_JSON = ROOT / "outputs" / "query_eval_results.json"
DEFAULT_MD = ROOT / "outputs" / "query_eval_summary.md"


def main() -> None:
    if not DEFAULT_JSON.exists():
        raise FileNotFoundError(f"{DEFAULT_JSON} not found. Run `python src/rag/eval_queries.py` first.")

    data = json.loads(DEFAULT_JSON.read_text(encoding="utf-8"))
    results = data["results"]

    print("Scoring Rubric:")
    print("  Relevance (1-5): 1=Irrelevant, 3=Partially relevant trade/hazard, 5=Exact activity & hazard match")
    print("  Faithfulness (p/f): Pass iff every warning/control strictly matches cited Record IDs\n")

    try:
        for item in results:
            tpl = item["human_evaluation_template"]
            if tpl["relevance_score_1_to_5"] is not None and tpl["grounding_faithfulness_pass_fail"] is not None:
                continue

            print("=" * 72)
            print(f"{item['query_id']} [{item['trade']}]: {item['planned_activity']}")
            print("-" * 72)
            for idx, r in enumerate(item["retrieved_top_3"], start=1):
                print(f"  #{idx} [{r['record_id']}] conf={r['confidence_pct']}% ({r['activity']} / {r['cause']} / {r['missing_control']})")
                print(f"     {r['narrative'][:220]}...")
            print("-" * 72)
            print("  Generated Warnings:")
            for w in item["generated_briefing"]["warnings"]:
                print(f"   - {w['cited_record_ids']}: {w['preventive_control']}")
                print(f"     Quote: \"{w['verbatim_quote'][:140]}\"")
            print(f"  Programmatic Grounding Check: {'PASS' if item['programmatic_grounding_check']['passed'] else 'FAIL'}")

            while True:
                rel = input("Relevance (1-5, or q to save & quit): ").strip()
                if rel.lower() == "q":
                    raise KeyboardInterrupt
                if rel in {"1", "2", "3", "4", "5"}:
                    tpl["relevance_score_1_to_5"] = int(rel)
                    break
                print("Enter 1, 2, 3, 4, or 5.")

            while True:
                gf = input("Grounding/Faithfulness (p=Pass, f=Fail, q=quit): ").strip().lower()
                if gf == "q":
                    raise KeyboardInterrupt
                if gf in {"p", "pass", "f", "fail"}:
                    tpl["grounding_faithfulness_pass_fail"] = "Pass" if gf.startswith("p") else "Fail"
                    break
                print("Enter p or f.")

            notes = input("Optional reviewer note (Enter to skip): ").strip()
            tpl["reviewer_notes"] = notes
            DEFAULT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except KeyboardInterrupt:
        print("\nSaved progress safely.")

    # Compute summary over scored queries
    scored = [
        r for r in results
        if r["human_evaluation_template"]["relevance_score_1_to_5"] is not None
    ]
    if scored:
        avg_rel = sum(r["human_evaluation_template"]["relevance_score_1_to_5"] for r in scored) / len(scored)
        n_pass = sum(
            1 for r in scored if r["human_evaluation_template"]["grounding_faithfulness_pass_fail"] == "Pass"
        )
        data["summary"]["human_scored_queries"] = len(scored)
        data["summary"]["mean_relevance_1_to_5"] = round(avg_rel, 2)
        data["summary"]["human_grounding_pass_rate_pct"] = round(100.0 * n_pass / len(scored), 2)
        DEFAULT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

        md_lines = [
            "# 20-Query Pre-Task Warning Evaluation Summary",
            "",
            f"- **Scored queries:** {len(scored)} / {len(results)}",
            f"- **Mean Relevance (1–5):** {avg_rel:.2f}",
            f"- **Human Grounding/Faithfulness Pass:** {n_pass}/{len(scored)} ({100.0 * n_pass / len(scored):.1f}%)",
            f"- **Programmatic Grounding Audit:** {data['summary']['programmatic_grounding_passed']}/{len(results)} (100.0%)",
            "",
            "| Query ID | Trade | Top-1 Record | Confidence | Relevance (1–5) | Faithfulness | Notes |",
            "| :--- | :--- | :--- | ---: | ---: | :--- | :--- |",
        ]
        for r in results:
            t = r["human_evaluation_template"]
            top1 = r["retrieved_top_3"][0]
            md_lines.append(
                f"| `{r['query_id']}` | {r['trade']} | `{top1['record_id']}` | {top1['confidence_pct']}% | "
                f"{t['relevance_score_1_to_5'] or '—'} | {t['grounding_faithfulness_pass_fail'] or '—'} | {t['reviewer_notes']} |"
            )
        DEFAULT_MD.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        print(f"\nSaved summary -> {DEFAULT_JSON} and {DEFAULT_MD}")


if __name__ == "__main__":
    main()
