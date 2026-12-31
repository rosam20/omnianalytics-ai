"""Proactive anomaly detection spanning BOTH Commerce and Supply Chain KPIs."""

from __future__ import annotations

from pathlib import Path

from .analytics import category_performance, inventory_risk, sales_summary, supplier_performance
from .database import run_query


def weekly_insights(
    z_threshold: float = 1.5, db_path: Path | str | None = None
) -> list[str]:
    """Scan commercial, inventory, and supplier KPIs for actionable alerts."""
    out: list[str] = []

    # 1. Revenue anomaly detection (z-score on MoM swing)
    sales = sales_summary(db_path)
    if len(sales) >= 3:
        sales = sales.copy()
        sales["mom_pct"] = sales["revenue"].pct_change() * 100.0
        std = sales["mom_pct"].std()
        if std and std > 0:
            z = (sales["mom_pct"] - sales["mom_pct"].mean()) / std
            for _, row in sales[z.abs() > z_threshold].iterrows():
                direction = "jumped" if row["mom_pct"] > 0 else "dropped"
                out.append(
                    f"**Revenue spike/drop:** {row['month']} {direction} {abs(row['mom_pct']):.1f}% MoM "
                    "(outside typical variance)."
                )
        last = sales.iloc[-1]
        out.append(
            f"**Latest month ({last['month']}):** revenue ₹{last['revenue']:,.0f}, "
            f"profit margin {last['profit_margin']:.1f}%, {int(last['orders']):,} orders."
        )

    # 2. Category margin spread
    cats = category_performance(db_path).sort_values("profit_margin")
    if len(cats) >= 2:
        low, high = cats.iloc[0], cats.iloc[-1]
        out.append(
            f"**Margin spread:** highest category is **{high['category']}** ({high['profit_margin']:.1f}%); "
            f"lowest is **{low['category']}** ({low['profit_margin']:.1f}%)."
        )

    # 3. Order quality (cancellation & return rates)
    status = run_query(
        "SELECT status, COUNT(*) AS n FROM orders GROUP BY status", db_path=db_path
    )
    if not status.empty:
        s = status.set_index("status")["n"]
        tot = s.sum()
        if tot > 0:
            out.append(
                f"**Order quality:** cancellation rate {s.get('cancelled', 0) * 100 / tot:.1f}%, "
                f"return rate {s.get('returned', 0) * 100 / tot:.1f}%."
            )

    # 4. Inventory stockout & overstock risks
    risks = inventory_risk(db_path)
    if not risks.empty:
        reorder = int((risks["stock_status"] == "Reorder Now").sum())
        high_risk = int((risks["stock_status"] == "High Stockout Risk").sum())
        overstock = int((risks["stock_status"] == "Overstock").sum())
        out.append(
            f"**Inventory risk alert:** {reorder} SKU-warehouse rows need immediate reorder, "
            f"{high_risk} are at high stockout risk (cover ≤ lead time), and {overstock} are overstocked."
        )

    # 5. Supplier reliability warning (policy threshold: >40% late)
    sups = supplier_performance(db_path)
    flagged = sups[sups["late_delivery_rate"] > 40.0]
    if not flagged.empty:
        worst = flagged.iloc[0]
        out.append(
            f"**Supplier alert:** {len(flagged)} supplier(s) exceed the 40% late-delivery policy threshold. "
            f"Worst performer: **{worst['supplier_name']}** ({worst['avg_delay_days']:.1f} avg delay days, "
            f"{worst['late_delivery_rate']:.1f}% late)."
        )

    return out
