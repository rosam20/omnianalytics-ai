"""Unified 60-question execution-accuracy benchmark.

Compares:
  - Baseline : NaiveLLM (no semantic layer / no RAG)
  - Copilot  : OfflineLLM + Unified Semantic Layer + Hybrid RAG + SQL Guardrails

Covers:
  - 43 Commerce SQL questions (including paraphrases, YoY/QoQ, window LAG growth)
  - 9 Supply Chain & Cross-Domain SQL questions (inventory, warehouses, suppliers, delays)
  - 3 Semantic definition RAG questions
  - 3 Business policy RAG questions
  - 2 Multi-agent investigation workflow questions

Run:  python -m evaluation.run_eval
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from core.database import run_query
from core.pipeline import CopilotPipeline

HERE = Path(__file__).parent


def _norm(df: pd.DataFrame):
    rows = []
    for row in df.itertuples(index=False):
        norm_row = []
        for v in row:
            if v is None or v != v:
                norm_row.append("")
            elif isinstance(v, (int, float)):
                norm_row.append(round(float(v), 2))
            else:
                norm_row.append(str(v))
        rows.append(tuple(norm_row))
    return sorted(rows, key=repr)


def evaluate(provider: str, use_rag: bool, bench: list[dict]) -> pd.DataFrame:
    pipe = CopilotPipeline(provider=provider, use_rag=use_rag, log=False)
    out = []
    for item in bench:
        r = pipe.ask(item["question"])
        qtype = item["type"]
        if qtype == "doc":
            ok = r.route == "definition" and r.status == "ok" and bool(r.answer)
        elif qtype == "policy":
            ok = r.route == "policy" and r.status == "ok" and bool(r.sources)
        elif qtype == "investigation":
            ok = r.route == "investigation" and r.status == "ok" and bool(r.evidence)
        else:
            gold = run_query(item["gold_sql"])
            ok = r.status == "ok" and r.route == "sql" and _norm(r.df) == _norm(gold)
        out.append(
            {
                "id": item["id"],
                "type": qtype,
                "question": item["question"],
                "correct": bool(ok),
                "latency_ms": r.latency_ms,
                "route": r.route,
            }
        )
    return pd.DataFrame(out)


def main() -> None:
    bench = json.loads((HERE / "benchmark.json").read_text(encoding="utf-8"))
    base = evaluate("naive", False, bench)
    full = evaluate("offline", True, bench)
    n = len(bench)

    summary = pd.DataFrame(
        {
            "System": [
                "Baseline (no semantic layer, no RAG)",
                "Unified Copilot (semantic layer + hybrid RAG + guardrails)",
            ],
            "Correct": [int(base.correct.sum()), int(full.correct.sum())],
            "Total": [n, n],
            "Accuracy %": [
                round(base.correct.mean() * 100, 1),
                round(full.correct.mean() * 100, 1),
            ],
            "Avg Latency (ms)": [
                round(base.latency_ms.mean(), 1),
                round(full.latency_ms.mean(), 1),
            ],
        }
    )

    detail = base[["id", "type", "question", "correct"]].rename(
        columns={"correct": "baseline_correct"}
    ).merge(
        full[["id", "correct", "latency_ms", "route"]].rename(
            columns={"correct": "copilot_correct"}
        ),
        on="id",
    )

    detail.to_csv(HERE / "results_detail.csv", index=False)
    summary.to_csv(HERE / "results_summary.csv", index=False)

    md = (
        "# Unified Execution Accuracy Benchmark\n\n"
        + summary.to_markdown(index=False)
        + "\n\n## Per-Question Breakdown\n\n"
        + detail.to_markdown(index=False)
        + "\n"
    )
    (HERE / "RESULTS.md").write_text(md, encoding="utf-8")

    print(summary.to_string(index=False))
    fails = detail[~detail.copilot_correct]
    if not fails.empty:
        print("\nCopilot failures:")
        print(fails[["id", "type", "question"]].to_string(index=False))
    else:
        print(f"\nAll {n}/{n} benchmark questions PASSED!")


if __name__ == "__main__":
    main()
