"""Tests for unified database generation and deterministic analytics engine."""

import sqlite3
import tempfile
from pathlib import Path

import pytest

from core.analytics import (
    category_performance,
    inventory_risk,
    kpi_summary,
    sales_summary,
    supplier_performance,
    warehouse_summary,
)
from core.data_generator import generate_data
from core.database import connect_readonly, table_counts
from core.insights import weekly_insights
from core.reporting import create_pdf_report


@pytest.fixture(scope="module")
def sample_db():
    tmp = Path(tempfile.mkdtemp()) / "test_enterprise.db"
    generate_data(db_path=tmp, seed=7, n_customers=100, n_orders=600, n_deliveries=120)
    return tmp


def test_unified_table_counts(sample_db):
    counts = table_counts(sample_db)
    assert counts["customers"] == 100
    assert counts["suppliers"] == 12
    assert counts["warehouses"] == 4
    assert counts["products"] == 40
    assert counts["inventory"] == 160
    assert counts["orders"] == 600
    assert counts["order_items"] >= 600
    assert counts["deliveries"] == 120


def test_connection_is_strictly_readonly(sample_db):
    conn = connect_readonly(sample_db)
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("DELETE FROM orders")
    finally:
        conn.close()


def test_analytics_outputs(sample_db):
    risks = inventory_risk(sample_db)
    assert len(risks) == 160
    assert risks["risk_score"].isin([10, 35, 75, 95]).all()
    assert set(risks["stock_status"]).issubset(
        {"Healthy", "Overstock", "High Stockout Risk", "Reorder Now"}
    )

    sups = supplier_performance(sample_db)
    assert len(sups) == 12
    assert sups["late_delivery_rate"].between(0, 100).all()

    whs = warehouse_summary(sample_db)
    assert len(whs) == 4
    assert (whs["capacity_units"] > 0).all()

    sales = sales_summary(sample_db)
    assert not sales.empty and (sales["revenue"] > 0).all()

    cats = category_performance(sample_db)
    assert len(cats) == 8

    kpis = kpi_summary(sample_db)
    assert kpis["revenue"] > 0 and kpis["profit"] > 0 and kpis["inventory_units"] > 0


def test_proactive_insights(sample_db):
    notes = weekly_insights(db_path=sample_db)
    assert len(notes) >= 4


def test_pdf_report_generation(sample_db):
    out_pdf = sample_db.parent / "test_report.pdf"
    result = create_pdf_report(output_path=out_pdf, db_path=sample_db)
    assert result.exists() and result.stat().st_size > 10_000
