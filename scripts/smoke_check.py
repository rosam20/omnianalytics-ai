"""Fast end-to-end smoke check verifying DB, analytics, guardrails, RAG, and pipeline."""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.analytics import inventory_risk, kpi_summary, supplier_performance, warehouse_summary
from core.database import ensure_database, table_counts
from core.insights import weekly_insights
from core.pipeline import CopilotPipeline
from core.reporting import create_pdf_report
from core.sql_guard import UnsafeSQLError, validate_sql


def main() -> None:
    t0 = time.perf_counter()
    ensure_database()
    counts = table_counts()
    assert len(counts) == 8 and all(v > 0 for v in counts.values()), counts

    kpis = kpi_summary()
    assert kpis["revenue"] > 0 and kpis["inventory_units"] > 0
    assert len(inventory_risk()) == counts["inventory"]
    assert len(supplier_performance()) == counts["suppliers"]
    assert len(warehouse_summary()) == counts["warehouses"]
    assert len(weekly_insights()) >= 4

    for bad in ("DELETE FROM orders", "SELECT 1; DROP TABLE orders", "PRAGMA table_info(orders)", "SELECT * FROM sqlite_master"):
        try:
            validate_sql(bad)
            raise AssertionError(f"Guardrail missed: {bad}")
        except UnsafeSQLError:
            pass

    pipe = CopilotPipeline(log=False)
    for q, expected_route in [
        ("What is the total revenue?", "sql"),
        ("Which supplier has the highest average delivery delay?", "sql"),
        ("Revenue by warehouse and category in 2024", "sql"),
        ("How is AOV calculated?", "definition"),
        ("What is the inventory policy for reorder points?", "policy"),
        ("Investigate why stockout risks are high and which suppliers to review", "investigation"),
    ]:
        r = pipe.ask(q)
        assert r.status == "ok" and r.route == expected_route, (q, r.route, r.status, r.answer)

    pdf = create_pdf_report()
    assert pdf.exists() and pdf.stat().st_size > 10_000

    elapsed = (time.perf_counter() - t0) * 1000
    print(f"ALL SMOKE CHECKS PASSED in {elapsed:.0f} ms!")
    print(f"Tables: {counts}")
    print(f"PDF Report: {pdf} ({pdf.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
