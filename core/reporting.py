"""Multi-page Executive PDF Report generator (zero extra dependencies).

Uses Matplotlib's built-in PdfPages to render clean executive KPI cards,
visual charts, inventory risk tables, and supplier reliability scorecards.
Works reliably even without ReportLab installed.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

from .analytics import (
    category_performance,
    inventory_risk,
    kpi_summary,
    sales_summary,
    supplier_performance,
)
from .config import REPORTS_DIR


def create_pdf_report(
    output_path: Path | None = None, db_path: Path | str | None = None
) -> Path:
    """Generate a polished 3-page Executive PDF Report and return its path."""
    target = (
        Path(output_path)
        if output_path is not None
        else REPORTS_DIR / f"executive_report_{datetime.now():%Y%m%d_%H%M%S}.pdf"
    )
    target.parent.mkdir(parents=True, exist_ok=True)

    kpis = kpi_summary(db_path)
    sales = sales_summary(db_path)
    cats = category_performance(db_path)
    risks = inventory_risk(db_path)
    sups = supplier_performance(db_path)

    with PdfPages(str(target)) as pdf:
        # ── Page 1: Executive KPI Summary & Monthly Trend ────────────────────
        fig = plt.figure(figsize=(11, 8.5), facecolor="white")
        fig.text(
            0.05,
            0.94,
            "Unified Commerce & Supply Chain Executive Report",
            fontsize=20,
            fontweight="bold",
            color="#0f172a",
        )
        fig.text(
            0.05,
            0.905,
            f"Generated: {datetime.now():%d %b %Y %H:%M}  |  Single Source of Truth: semantic_layer.yaml  |  Read-Only Analytics",
            fontsize=9.5,
            color="#475569",
        )

        # KPI Cards grid (2 rows x 4 cols)
        cards = [
            ("Total Revenue", f"₹{kpis['revenue']:,.0f}", "#1d4ed8"),
            ("Gross Profit", f"₹{kpis['profit']:,.0f}", "#059669"),
            ("Profit Margin", f"{kpis['profit_margin']:.1f}%", "#0d9488"),
            ("Orders / AOV", f"{kpis['orders']:,}  (₹{kpis['aov']:,.0f})", "#4f46e5"),
            ("Active Customers", f"{kpis['active_customers']:,}", "#2563eb"),
            ("Inventory Units", f"{kpis['inventory_units']:,}", "#475569"),
            ("Stockout Risk Rows", f"{kpis['stockout_risk_items']:,}", "#dc2626"),
            ("Avg Supplier Late %", f"{kpis['late_supplier_rate']:.1f}%", "#d97706"),
        ]
        for idx, (label, val, accent) in enumerate(cards):
            row, col = divmod(idx, 4)
            x0 = 0.05 + col * 0.232
            y0 = 0.77 - row * 0.115
            ax_card = fig.add_axes([x0, y0, 0.212, 0.095])
            ax_card.set_facecolor("#f8fafc")
            for spine in ax_card.spines.values():
                spine.set_edgecolor("#cbd5e1")
                spine.set_linewidth(0.8)
            ax_card.set_xticks([])
            ax_card.set_yticks([])
            ax_card.plot([0, 0], [0, 1], transform=ax_card.transAxes, color=accent, linewidth=6)
            ax_card.text(0.08, 0.65, label, fontsize=8.5, color="#475569", transform=ax_card.transAxes)
            ax_card.text(0.08, 0.25, val, fontsize=12.5, fontweight="bold", color="#0f172a", transform=ax_card.transAxes)

        # Monthly Revenue & Profit chart
        ax_trend = fig.add_axes([0.07, 0.10, 0.88, 0.45])
        if not sales.empty:
            ax_trend.plot(sales["month"], sales["revenue"], marker="o", linewidth=2.2, color="#2563eb", label="Revenue")
            ax_trend.plot(sales["month"], sales["profit"], marker="s", linewidth=2.0, color="#10b981", label="Gross Profit")
            step = max(1, len(sales) // 12)
            ax_trend.set_xticks(range(0, len(sales), step))
            ax_trend.set_xticklabels(sales["month"].iloc[::step], rotation=35, ha="right", fontsize=8.5)
            ax_trend.legend(loc="upper left", frameon=False)
        ax_trend.set_title("Monthly Revenue & Gross Profit Trend", fontsize=12, fontweight="bold", color="#0f172a", pad=10)
        ax_trend.set_ylabel("Amount (₹)")
        ax_trend.grid(axis="y", alpha=0.3)
        ax_trend.spines["top"].set_visible(False)
        ax_trend.spines["right"].set_visible(False)
        pdf.savefig(fig)
        plt.close(fig)

        # ── Page 2: Category Profitability & Inventory Health ────────────────
        fig = plt.figure(figsize=(11, 8.5), facecolor="white")
        fig.text(0.05, 0.94, "Category Performance & Inventory Risk", fontsize=18, fontweight="bold", color="#0f172a")

        ax_cat = fig.add_axes([0.07, 0.54, 0.52, 0.34])
        if not cats.empty:
            d = cats.sort_values("profit", ascending=True)
            ax_cat.barh(d["category"], d["profit"], color="#2563eb")
            ax_cat.set_title("Gross Profit by Category (₹)", fontsize=11, fontweight="bold")
            ax_cat.grid(axis="x", alpha=0.3)
            ax_cat.spines["top"].set_visible(False)
            ax_cat.spines["right"].set_visible(False)

        ax_pie = fig.add_axes([0.63, 0.54, 0.32, 0.34])
        status_counts = risks["stock_status"].value_counts()
        palette = {
            "Healthy": "#10b981",
            "Overstock": "#3b82f6",
            "High Stockout Risk": "#f59e0b",
            "Reorder Now": "#ef4444",
        }
        ax_pie.pie(
            status_counts.values,
            labels=status_counts.index,
            autopct="%1.0f%%",
            colors=[palette.get(s, "#94a3b8") for s in status_counts.index],
            wedgeprops={"width": 0.45, "edgecolor": "white"},
            textprops={"fontsize": 8.5},
        )
        ax_pie.set_title("Inventory Health Distribution", fontsize=11, fontweight="bold")

        ax_tbl = fig.add_axes([0.05, 0.06, 0.90, 0.41])
        ax_tbl.axis("off")
        ax_tbl.set_title("Top 12 Priority Inventory Risks (Reorder / High Stockout Risk)", fontsize=11, fontweight="bold", loc="left", pad=8)
        top_risks = risks.head(12)[
            ["product_name", "category", "warehouse_name", "stock_quantity", "reorder_level", "days_of_cover", "stock_status"]
        ].copy()
        top_risks["days_of_cover"] = top_risks["days_of_cover"].apply(
            lambda v: f"{v:.1f}d" if v == v else "No 30d demand"
        )
        tbl = ax_tbl.table(
            cellText=top_risks.values,
            colLabels=["Product", "Category", "Warehouse", "Stock", "Reorder", "Cover", "Status"],
            loc="center",
            cellLoc="left",
        )
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(8.3)
        tbl.scale(1, 1.45)
        for (r, c), cell in tbl.get_celld().items():
            if r == 0:
                cell.set_facecolor("#1e3a8a")
                cell.set_text_props(color="white", fontweight="bold")
            elif r % 2 == 0:
                cell.set_facecolor("#f8fafc")
            cell.set_edgecolor("#e2e8f0")
        pdf.savefig(fig)
        plt.close(fig)

        # ── Page 3: Supplier Reliability Scorecard ───────────────────────────
        fig = plt.figure(figsize=(11, 8.5), facecolor="white")
        fig.text(0.05, 0.94, "Supplier Reliability Scorecard", fontsize=18, fontweight="bold", color="#0f172a")
        fig.text(
            0.05,
            0.905,
            "Policy threshold: Suppliers exceeding 40% late-delivery rate are flagged for procurement review.",
            fontsize=9.5,
            color="#475569",
        )

        ax_sup = fig.add_axes([0.10, 0.50, 0.84, 0.36])
        if not sups.empty:
            ds = sups.sort_values("avg_delay_days", ascending=False)
            colors = ["#ef4444" if r > 40 else "#2563eb" for r in ds["late_delivery_rate"]]
            ax_sup.bar(ds["supplier_name"], ds["avg_delay_days"], color=colors)
            ax_sup.set_title("Average Delivery Delay by Supplier (Red = >40% Late Rate)", fontsize=11, fontweight="bold")
            ax_sup.set_ylabel("Avg Delay (Days)")
            ax_sup.tick_params(axis="x", rotation=30, labelsize=8.5)
            ax_sup.grid(axis="y", alpha=0.3)
            ax_sup.spines["top"].set_visible(False)
            ax_sup.spines["right"].set_visible(False)

        ax_stbl = fig.add_axes([0.05, 0.06, 0.90, 0.38])
        ax_stbl.axis("off")
        s_show = sups[
            ["supplier_name", "region", "lead_time_days", "deliveries", "avg_delay_days", "late_delivery_rate", "revenue_supplied"]
        ].copy()
        s_show["late_delivery_rate"] = s_show["late_delivery_rate"].apply(lambda v: f"{v:.1f}%")
        s_show["revenue_supplied"] = s_show["revenue_supplied"].apply(lambda v: f"₹{v:,.0f}")
        stbl = ax_stbl.table(
            cellText=s_show.values,
            colLabels=["Supplier", "Region", "Lead Time", "Deliveries", "Avg Delay", "Late Rate", "Revenue Supplied"],
            loc="center",
            cellLoc="left",
        )
        stbl.auto_set_font_size(False)
        stbl.set_fontsize(8.3)
        stbl.scale(1, 1.38)
        for (r, c), cell in stbl.get_celld().items():
            if r == 0:
                cell.set_facecolor("#1e3a8a")
                cell.set_text_props(color="white", fontweight="bold")
            elif r % 2 == 0:
                cell.set_facecolor("#f8fafc")
            cell.set_edgecolor("#e2e8f0")
        pdf.savefig(fig)
        plt.close(fig)

    return target
