"""Run the LedgerFlow evaluation harness over the golden dataset.

Examples:
    python scripts/run_evals.py                          # print a summary
    python scripts/run_evals.py --label mock-baseline --persist
    python scripts/run_evals.py --provider openai --model gpt-5-mini --label gpt5mini
    python scripts/run_evals.py --json report.json

`--persist` writes the run + per-case results to Postgres so the /evals
dashboard can compare runs. Everything else runs fully offline (mock providers).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _print_summary(report) -> None:
    m = report.metrics

    def pct(v):
        return "n/a" if v is None else f"{v * 100:.1f}%"

    print("\n" + "=" * 60)
    print(f"Eval run: {report.label}")
    print(f"  provider={report.provider} model={report.model}")
    print(f"  prompts: {report.extraction_prompt_version} / {report.classification_prompt_version}")
    print(f"  cases:   {report.n_cases}")
    print("-" * 60)
    print(f"  field accuracy (overall)   {pct(m['field_accuracy'])}")
    for fname, acc in m["per_field_accuracy"].items():
        print(f"      {fname:<16} {pct(acc)}")
    print(f"  category accuracy          {pct(m['category_accuracy'])}")
    print(f"  cost-type accuracy         {pct(m['cost_type_accuracy'])}")
    print(f"  retrieval relevance        {pct(m['retrieval_relevance'])}")
    print(f"  hallucination rate         {pct(m['hallucination_rate'])}")
    print(f"  needs-review precision     {pct(m['needs_review_precision'])}")
    print(f"  needs-review recall        {pct(m['needs_review_recall'])}")
    print(f"  needs-review f1            {pct(m['needs_review_f1'])}")
    print(f"  avg cost / doc             ${m['avg_cost_usd']:.6f}")
    print(f"  avg latency / doc          {m['avg_latency_ms']:.1f} ms")
    print("=" * 60 + "\n")


def _persist(settings, report) -> None:
    from ledgerflow_worker.db import connect, insert_eval_result, insert_eval_run

    conn = connect(settings.database_url)
    try:
        run_id = insert_eval_run(
            conn,
            {
                "label": report.label,
                "provider": report.provider,
                "model": report.model,
                "extraction_prompt_version": report.extraction_prompt_version,
                "classification_prompt_version": report.classification_prompt_version,
                "dataset_size": report.n_cases,
                "metrics": report.metrics,
            },
        )
        for case in report.cases:
            insert_eval_result(conn, {"run_id": run_id, **case.to_row()})
        print(f"persisted eval run {run_id} ({report.n_cases} cases)")
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the LedgerFlow eval harness")
    parser.add_argument("--label", default="baseline")
    parser.add_argument("--provider", help="override LLM_PROVIDER (mock|openai)")
    parser.add_argument("--model", help="override LLM_MODEL")
    parser.add_argument("--persist", action="store_true", help="write results to Postgres")
    parser.add_argument("--json", dest="json_path", help="write the full report to a JSON file")
    parser.add_argument("--min-field-accuracy", type=float, help="fail if below this [0-1]")
    parser.add_argument("--min-category-accuracy", type=float, help="fail if below this [0-1]")
    parser.add_argument("--min-retrieval-relevance", type=float, help="fail if below this [0-1]")
    parser.add_argument("--max-hallucination-rate", type=float, help="fail if above this [0-1]")
    args = parser.parse_args()

    if args.provider:
        os.environ["LLM_PROVIDER"] = args.provider
    if args.model:
        os.environ["LLM_MODEL"] = args.model

    from ledgerflow_worker.config import Settings
    from ledgerflow_worker.evals import load_dataset, run_eval

    settings = Settings()  # fresh (uncached) so CLI overrides take effect
    cases = load_dataset()
    report = run_eval(cases, settings=settings, label=args.label)

    _print_summary(report)

    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as fh:
            json.dump(
                {
                    "label": report.label,
                    "provider": report.provider,
                    "model": report.model,
                    "metrics": report.metrics,
                    "cases": [c.to_row() for c in report.cases],
                },
                fh,
                indent=2,
            )
        print(f"wrote report to {args.json_path}")

    if args.persist:
        _persist(settings, report)

    failures = _check_thresholds(report, args)
    if failures:
        print("EVAL GATE FAILED:")
        for f in failures:
            print(f"  - {f}")
        sys.exit(1)


def _check_thresholds(report, args) -> list[str]:
    m = report.metrics
    failures: list[str] = []

    def below(metric_key: str, minimum: Optional[float]) -> None:
        if minimum is None:
            return
        value = m.get(metric_key)
        if value is None or value < minimum:
            failures.append(f"{metric_key}={value} < min {minimum}")

    below("field_accuracy", args.min_field_accuracy)
    below("category_accuracy", args.min_category_accuracy)
    below("retrieval_relevance", args.min_retrieval_relevance)

    if args.max_hallucination_rate is not None:
        value = m.get("hallucination_rate")
        if value is not None and value > args.max_hallucination_rate:
            failures.append(f"hallucination_rate={value} > max {args.max_hallucination_rate}")

    return failures


if __name__ == "__main__":
    main()
