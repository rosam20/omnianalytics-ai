"""Vectorized unified Commerce + Supply Chain analytics engine.

Key fix over original supply_chain_intelligence:
- The rolling 30-day demand window is anchored to MAX(order_date) in the database
  instead of date('now', '-30 day'), ensuring inventory risk & days-of-cover remain
  accurate regardless of the system clock date.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .database import run_query


def inventory_risk(db_path: Path | str | None = None) -> pd.DataFrame:
    """Compute product x warehouse stock status, days-of-cover, and risk score."""
    inventory = run_query(
        """
        SELECT i.product_id,
               p.product_name,
               p.category,
               p.cost AS unit_cost,
               p.price AS unit_price,
               p.reorder_level,
               i.warehouse_id,
               w.warehouse_name,
               w.region AS warehouse_region,
               i.stock_quantity,
               i.last_updated,
               p.supplier_id,
               s.supplier_name,
               s.lead_time_days,
               s.reliability_tier
        FROM inventory i
        JOIN products p ON p.product_id = i.product_id
        JOIN warehouses w ON w.warehouse_id = i.warehouse_id
        JOIN suppliers s ON s.supplier_id = p.supplier_id
        """,
        db_path=db_path,
    )
    demand = run_query(
        """
        WITH anchor AS (
            SELECT MAX(order_date) AS max_date FROM orders
        )
        SELECT o.warehouse_id,
               oi.product_id,
               SUM(oi.quantity) AS units_sold_30d,
               COUNT(DISTINCT o.order_date) AS active_days
        FROM orders o
        JOIN order_items oi ON oi.order_id = o.order_id
        CROSS JOIN anchor a
        WHERE o.status <> 'cancelled'
          AND o.order_date >= date(a.max_date, '-30 day')
        GROUP BY o.warehouse_id, oi.product_id
        """,
        db_path=db_path,
    )

    df = inventory.merge(demand, on=["warehouse_id", "product_id"], how="left")
    df["units_sold_30d"] = df["units_sold_30d"].fillna(0).astype(int)
    df["active_days"] = df["active_days"].fillna(0).astype(int)
    df["daily_demand"] = (df["units_sold_30d"] / 30.0).round(3)

    # Clean finite days_of_cover (use 999.0 cap when zero recent demand for charting/sorting)
    raw_cover = np.where(
        df["daily_demand"] > 0, df["stock_quantity"] / df["daily_demand"], np.nan
    )
    df["days_of_cover"] = np.round(raw_cover, 1)

    df["stock_status"] = np.select(
        [
            df["stock_quantity"] <= df["reorder_level"],
            (df["days_of_cover"].notna()) & (df["days_of_cover"] <= df["lead_time_days"]),
            df["stock_quantity"] > df["reorder_level"] * 4,
        ],
        ["Reorder Now", "High Stockout Risk", "Overstock"],
        default="Healthy",
    )
    df["risk_score"] = np.select(
        [
            df["stock_status"] == "Reorder Now",
            df["stock_status"] == "High Stockout Risk",
            df["stock_status"] == "Overstock",
        ],
        [95, 75, 35],
        default=10,
    ).astype(int)
    df["estimated_stock_value"] = (df["stock_quantity"] * df["unit_cost"]).round(2)

    return df.sort_values(
        ["risk_score", "days_of_cover", "stock_quantity"],
        ascending=[False, True, True],
        na_position="last",
    ).reset_index(drop=True)


def sales_summary(db_path: Path | str | None = None) -> pd.DataFrame:
    """Monthly revenue, profit, margin, orders, and units sold."""
    return run_query(
        """
        SELECT strftime('%Y-%m', o.order_date) AS month,
               ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue,
               ROUND(SUM(oi.quantity * (oi.unit_price - p.cost)), 2) AS profit,
               ROUND(SUM(oi.quantity * (oi.unit_price - p.cost)) * 100.0
                     / NULLIF(SUM(oi.quantity * oi.unit_price), 0), 2) AS profit_margin,
               COUNT(DISTINCT o.order_id) AS orders,
               SUM(oi.quantity) AS units_sold
        FROM orders o
        JOIN order_items oi ON oi.order_id = o.order_id
        JOIN products p ON p.product_id = oi.product_id
        WHERE o.status <> 'cancelled'
        GROUP BY 1
        ORDER BY 1
        """,
        db_path=db_path,
    )


def category_performance(db_path: Path | str | None = None) -> pd.DataFrame:
    """Revenue, profit, margin, and units sold by product category."""
    return run_query(
        """
        SELECT p.category,
               ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue,
               ROUND(SUM(oi.quantity * (oi.unit_price - p.cost)), 2) AS profit,
               ROUND(SUM(oi.quantity * (oi.unit_price - p.cost)) * 100.0
                     / NULLIF(SUM(oi.quantity * oi.unit_price), 0), 2) AS profit_margin,
               SUM(oi.quantity) AS units_sold,
               COUNT(DISTINCT o.order_id) AS orders
        FROM orders o
        JOIN order_items oi ON oi.order_id = o.order_id
        JOIN products p ON p.product_id = oi.product_id
        WHERE o.status <> 'cancelled'
        GROUP BY p.category
        ORDER BY revenue DESC
        """,
        db_path=db_path,
    )


def supplier_performance(db_path: Path | str | None = None) -> pd.DataFrame:
    """Supplier delivery reliability joined with product revenue contribution."""
    deliv = run_query(
        """
        SELECT s.supplier_id,
               s.supplier_name,
               s.region,
               s.lead_time_days,
               s.reliability_tier,
               COUNT(d.delivery_id) AS deliveries,
               ROUND(AVG(julianday(d.actual_date) - julianday(d.expected_date)), 2) AS avg_delay_days,
               SUM(CASE WHEN julianday(d.actual_date) > julianday(d.expected_date) THEN 1 ELSE 0 END) AS late_deliveries,
               COALESCE(SUM(d.quantity), 0) AS delivered_units
        FROM suppliers s
        LEFT JOIN deliveries d ON d.supplier_id = s.supplier_id
        GROUP BY s.supplier_id, s.supplier_name, s.region, s.lead_time_days, s.reliability_tier
        """,
        db_path=db_path,
    )
    rev = run_query(
        """
        SELECT p.supplier_id,
               ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue_supplied,
               COUNT(DISTINCT p.product_id) AS sku_count
        FROM products p
        LEFT JOIN order_items oi ON oi.product_id = p.product_id
        LEFT JOIN orders o ON o.order_id = oi.order_id AND o.status <> 'cancelled'
        GROUP BY p.supplier_id
        """,
        db_path=db_path,
    )
    df = deliv.merge(rev, on="supplier_id", how="left")
    df["revenue_supplied"] = df["revenue_supplied"].fillna(0.0)
    df["sku_count"] = df["sku_count"].fillna(0).astype(int)
    df["avg_delay_days"] = df["avg_delay_days"].fillna(0.0)
    df["late_deliveries"] = df["late_deliveries"].fillna(0).astype(int)
    df["late_delivery_rate"] = np.where(
        df["deliveries"] > 0,
        np.round(df["late_deliveries"] * 100.0 / df["deliveries"], 1),
        0.0,
    )
    return df.sort_values("avg_delay_days", ascending=False).reset_index(drop=True)


def warehouse_summary(db_path: Path | str | None = None) -> pd.DataFrame:
    """Warehouse stock utilization, valuation, and fulfilled revenue."""
    stock = run_query(
        """
        SELECT w.warehouse_id,
               w.warehouse_name,
               w.region,
               w.capacity_units,
               COALESCE(SUM(i.stock_quantity), 0) AS stock_units,
               ROUND(COALESCE(SUM(i.stock_quantity * p.cost), 0), 2) AS stock_value
        FROM warehouses w
        LEFT JOIN inventory i ON i.warehouse_id = w.warehouse_id
        LEFT JOIN products p ON p.product_id = i.product_id
        GROUP BY w.warehouse_id, w.warehouse_name, w.region, w.capacity_units
        """,
        db_path=db_path,
    )
    sales = run_query(
        """
        SELECT o.warehouse_id,
               ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue,
               COUNT(DISTINCT o.order_id) AS orders
        FROM orders o
        JOIN order_items oi ON oi.order_id = o.order_id
        WHERE o.status <> 'cancelled'
        GROUP BY o.warehouse_id
        """,
        db_path=db_path,
    )
    df = stock.merge(sales, on="warehouse_id", how="left")
    df["revenue"] = df["revenue"].fillna(0.0)
    df["orders"] = df["orders"].fillna(0).astype(int)
    df["utilization_pct"] = np.round(df["stock_units"] * 100.0 / df["capacity_units"], 1)
    return df.sort_values("revenue", ascending=False).reset_index(drop=True)


def kpi_summary(db_path: Path | str | None = None) -> dict:
    """Unified executive KPI snapshot spanning commerce and supply chain."""
    comm = run_query(
        """
        SELECT COALESCE(SUM(oi.quantity * oi.unit_price), 0) AS revenue,
               COALESCE(SUM(oi.quantity * (oi.unit_price - p.cost)), 0) AS profit,
               COUNT(DISTINCT o.order_id) AS orders,
               COUNT(DISTINCT o.customer_id) AS active_customers,
               COALESCE(SUM(oi.quantity), 0) AS units_sold
        FROM orders o
        JOIN order_items oi ON oi.order_id = o.order_id
        JOIN products p ON p.product_id = oi.product_id
        WHERE o.status <> 'cancelled'
        """,
        db_path=db_path,
    ).iloc[0]

    risks = inventory_risk(db_path)
    suppliers = supplier_performance(db_path)

    rev = float(comm["revenue"])
    profit = float(comm["profit"])
    orders = int(comm["orders"])
    return {
        "revenue": round(rev, 2),
        "profit": round(profit, 2),
        "profit_margin": round((profit * 100.0 / rev), 2) if rev > 0 else 0.0,
        "orders": orders,
        "aov": round((rev / orders), 2) if orders > 0 else 0.0,
        "active_customers": int(comm["active_customers"]),
        "units_sold": int(comm["units_sold"]),
        "inventory_units": int(risks["stock_quantity"].sum()),
        "inventory_value": round(float(risks["estimated_stock_value"].sum()), 2),
        "stockout_risk_items": int(
            risks["stock_status"].isin(["Reorder Now", "High Stockout Risk"]).sum()
        ),
        "overstock_items": int((risks["stock_status"] == "Overstock").sum()),
        "late_supplier_rate": round(float(suppliers["late_delivery_rate"].mean()), 1)
        if len(suppliers)
        else 0.0,
        "at_risk_suppliers": int((suppliers["late_delivery_rate"] > 40.0).sum()),
    }
