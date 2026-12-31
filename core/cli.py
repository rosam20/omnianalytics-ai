"""Command-line interface.

Usage:
    python -m core.cli "Top 5 products by revenue in 2024"
    python -m core.cli "Which supplier has the highest average delivery delay?"
    python -m core.cli "What is the inventory policy for reorder points?"
"""

from __future__ import annotations

import sys

from .pipeline import CopilotPipeline


def main() -> None:
    question = " ".join(sys.argv[1:]).strip() or input("Question: ").strip()
    pipe = CopilotPipeline()
    res = pipe.ask(question)

    print("\nAgent Trace:")
    for step in res.trace:
        print(f"  • {step}")
    if res.sql:
        print(f"\nSQL:\n{res.sql}")
    if not res.df.empty:
        print("\n" + res.df.head(15).to_string(index=False))
    print(f"\n{res.answer}")
    print(
        f"\n[route={res.route} | status={res.status} | confidence={res.confidence:.0%} | latency={res.latency_ms}ms]"
    )


if __name__ == "__main__":
    main()
