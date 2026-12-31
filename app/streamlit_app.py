"""Unified Streamlit Dashboard & Multi-Agent Copilot.

Run:  streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import altair as alt
import pandas as pd
import streamlit as st

from core.analytics import (
    category_performance,
    inventory_risk,
    kpi_summary,
    sales_summary,
    supplier_performance,
    warehouse_summary,
)
from core.config import DB_PATH, KNOWLEDGE_DIR, POWERBI_EXPORT_DIR
from core.data_generator import generate_data
from core.database import ensure_database, table_counts
from core.export_powerbi import export_all_csv
from core.insights import weekly_insights
from core.observability import log_stats, read_log
from core.pipeline import CopilotPipeline
from core.reporting import create_pdf_report
from core.semantic_layer import SemanticLayer
from core.vector_store import load_policy_documents

st.set_page_config(
    page_title="OmniAnalytics AI · Commerce & Supply Chain",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Subtle clean styling
st.markdown(
    """
    <style>
    div[data-testid="stMetric"] {
        background: rgba(37, 99, 235, 0.04);
        border: 1px solid rgba(148, 163, 184, 0.25);
        border-radius: 10px;
        padding: 12px 14px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

EXAMPLES = [
    "What is the total revenue?",
    "Top 5 products by revenue in 2024",
    "Month over month revenue growth in 2024",
    "Which category has the highest profit margin?",
    "Revenue by warehouse and category in 2024",
    "Which supplier has the highest average delivery delay?",
    "Late delivery rate by supplier",
    "Stock quantity by warehouse",
    "How is AOV calculated?",
    "What is the inventory policy for reorder points?",
    "Investigate why stockout risks are high and which suppliers to review",
]

# ── Cached Resources & Data Views (zero lag tab switching) ──────────────────
ensure_database()


@st.cache_resource
def get_pipeline(provider: str) -> CopilotPipeline:
    return CopilotPipeline(provider=provider)


@st.cache_resource
def get_semantic_layer() -> SemanticLayer:
    return SemanticLayer()


@st.cache_data(ttl=120)
def cached_counts() -> dict[str, int]:
    return table_counts()


@st.cache_data(ttl=120)
def cached_kpis() -> dict:
    return kpi_summary()


@st.cache_data(ttl=120)
def cached_sales() -> pd.DataFrame:
    return sales_summary()


@st.cache_data(ttl=120)
def cached_categories() -> pd.DataFrame:
    return category_performance()


@st.cache_data(ttl=120)
def cached_risks() -> pd.DataFrame:
    return inventory_risk()


@st.cache_data(ttl=120)
def cached_suppliers() -> pd.DataFrame:
    return supplier_performance()


@st.cache_data(ttl=120)
def cached_warehouses() -> pd.DataFrame:
    return warehouse_summary()


@st.cache_data(ttl=120)
def cached_insights() -> list[str]:
    return weekly_insights()


# ── Sidebar Controls ────────────────────────────────────────────────────────
with st.sidebar:
    st.title("📊 OmniAnalytics AI")
    st.caption("Unified Commerce & Supply Chain Copilot")

    provider = st.selectbox(
        "AI Backend",
        ["offline", "groq", "openai"],
        help="Offline runs instantly with zero API key. Groq/OpenAI require keys in .env.",
    )

    st.divider()
    st.markdown("**Database Snapshot**")
    st.caption(f"`{DB_PATH.name}` (read-only query mode)")
    counts = cached_counts()
    st.caption(
        " · ".join(f"{k.replace('_', ' ').title()}: {v:,}" for k, v in counts.items())
    )

    c_ref, c_gen = st.columns(2)
    if c_ref.button("Refresh", width="stretch"):
        st.cache_data.clear()
        st.rerun()
    if c_gen.button("Regenerate DB", width="stretch"):
        with st.spinner("Rebuilding unified 8-table database..."):
            generate_data()
        st.cache_data.clear()
        get_pipeline.clear()
        st.success("Database regenerated!")
        st.rerun()

    st.divider()
    st.markdown("**Quick Ask Examples**")
    for ex in EXAMPLES[:6]:
        if st.button(ex, width="stretch", key=f"sb_{ex}"):
            st.session_state["pending_question"] = ex

    st.divider()
    st.caption(
        "7 Agents: Router → Schema/Policy RAG → SQL → Investigation → Analyst → Storyteller → Critic"
    )

# ── Header ──────────────────────────────────────────────────────────────────
st.title("OmniAnalytics AI — Enterprise Analytics & Supply Chain Copilot")
st.caption(
    "One unified end-to-end platform combining Semantic Layer, Hybrid RAG, Read-Only Text-to-SQL, "
    "Inventory & Supplier Intelligence, Multi-Agent Investigations, Observability & Executive PDF Reporting."
)

tabs = st.tabs(
    [
        "Executive Overview",
        "AI Copilot (Ask Data)",
        "Inventory Risk",
        "Suppliers & Warehouses",
        "Policy & Semantic Hub",
        "Reports & Observability",
    ]
)

# ── TAB 1: Executive Overview ───────────────────────────────────────────────
with tabs[0]:
    k = cached_kpis()
    r1 = st.columns(4)
    r1[0].metric("Revenue", f"₹{k['revenue']:,.0f}")
    r1[1].metric("Gross Profit", f"₹{k['profit']:,.0f}", f"{k['profit_margin']:.1f}% margin")
    r1[2].metric("Orders", f"{k['orders']:,}", f"AOV ₹{k['aov']:,.0f}")
    r1[3].metric("Active Customers", f"{k['active_customers']:,}")

    r2 = st.columns(4)
    r2[0].metric("Inventory Units", f"{k['inventory_units']:,}", f"₹{k['inventory_value']:,.0f} value")
    r2[1].metric("Stockout Risk Rows", f"{k['stockout_risk_items']:,}")
    r2[2].metric("Overstock Rows", f"{k['overstock_items']:,}")
    r2[3].metric(
        "Avg Late Supplier %",
        f"{k['late_supplier_rate']:.1f}%",
        f"{k['at_risk_suppliers']} >40% policy",
    )

    with st.expander("🔎 Proactive Weekly Anomaly Insights", expanded=True):
        for bullet in cached_insights():
            st.markdown(f"- {bullet}")

    c1, c2 = st.columns([3, 2])
    sales = cached_sales()
    if not sales.empty:
        melted = sales.melt(
            id_vars=["month"],
            value_vars=["revenue", "profit"],
            var_name="Metric",
            value_name="Amount",
        )
        trend_chart = (
            alt.Chart(melted)
            .mark_line(point=True, strokeWidth=2.4)
            .encode(
                x=alt.X("month:N", sort=None, title="Month"),
                y=alt.Y("Amount:Q", title="Amount (₹)"),
                color=alt.Color(
                    "Metric:N",
                    scale=alt.Scale(domain=["revenue", "profit"], range=["#2563eb", "#10b981"]),
                ),
                tooltip=["month", "Metric", "Amount"],
            )
            .properties(title="Monthly Revenue & Gross Profit", height=320)
            .interactive()
        )
        c1.altair_chart(trend_chart, width="stretch")

    cats = cached_categories()
    if not cats.empty:
        cat_chart = (
            alt.Chart(cats)
            .mark_bar(cornerRadiusEnd=4, color="#2563eb")
            .encode(
                y=alt.Y("category:N", sort="-x", title="Category"),
                x=alt.X("profit:Q", title="Gross Profit (₹)"),
                tooltip=["category", "revenue", "profit", "profit_margin", "units_sold"],
            )
            .properties(title="Gross Profit by Category", height=320)
            .interactive()
        )
        c2.altair_chart(cat_chart, width="stretch")

    risks = cached_risks()
    status_df = risks["stock_status"].value_counts().reset_index()
    status_df.columns = ["status", "records"]
    donut = (
        alt.Chart(status_df)
        .mark_arc(innerRadius=60)
        .encode(
            theta=alt.Theta("records:Q"),
            color=alt.Color(
                "status:N",
                scale=alt.Scale(
                    domain=["Healthy", "Overstock", "High Stockout Risk", "Reorder Now"],
                    range=["#10b981", "#3b82f6", "#f59e0b", "#ef4444"],
                ),
            ),
            tooltip=["status", "records"],
        )
        .properties(title="Inventory Health Status Distribution", height=280)
    )
    st.altair_chart(donut, width="stretch")

# ── TAB 2: AI Analytics Copilot ─────────────────────────────────────────────
with tabs[1]:
    st.subheader("Ask Your Data, Policies, or Launch a Multi-Agent Investigation")
    try:
        pipe = get_pipeline(provider)
    except Exception as exc:
        st.warning(f"Falling back to offline backend ({exc})")
        pipe = get_pipeline("offline")

    st.caption(
        f"Active backend: `{pipe.llm.name}` · Click any pill below or type a natural-language question:"
    )
    pill_cols = st.columns(3)
    for i, ex in enumerate(EXAMPLES[6:]):
        if pill_cols[i % 3].button(ex, width="stretch", key=f"pill_{i}"):
            st.session_state["pending_question"] = ex

    st.session_state.setdefault("chat_history", [])
    prompt = st.chat_input(
        "Ask e.g. 'Revenue by warehouse and category in 2024' or 'Investigate stockout risks'"
    ) or st.session_state.pop("pending_question", None)

    if prompt:
        with st.spinner("Agents collaborating..."):
            result = pipe.ask(prompt)
        st.session_state["chat_history"].append((prompt, result))

    if st.session_state["chat_history"]:
        if st.button("Clear chat history", type="secondary"):
            st.session_state["chat_history"] = []
            st.rerun()

    for q, r in reversed(st.session_state["chat_history"]):
        with st.chat_message("user"):
            st.write(q)
        with st.chat_message("assistant"):
            if r.status != "ok":
                st.warning(r.answer)
            else:
                st.markdown(r.answer)
                if r.sql:
                    col_l, col_r = st.columns([1.15, 1])
                    with col_l:
                        if r.chart is not None:
                            st.altair_chart(r.chart, width="stretch")
                        else:
                            st.info("Single KPI value returned (no chart needed).")
                    with col_r:
                        st.dataframe(r.df, width="stretch", hide_index=True)
                    with st.expander("Generated Safe SQL (read-only)"):
                        st.code(r.sql, language="sql")
                if r.evidence:
                    with st.expander("Investigation Evidence Payload"):
                        st.json(r.evidence, expanded=False)
                if r.sources and r.route in ("policy", "investigation"):
                    with st.expander("Cited Policy Sources"):
                        for s in r.sources:
                            st.markdown(
                                f"**{s.get('source', 'policy')}** (score {s.get('score', 0):.2f}): {s['text']}"
                            )
                label = f"Critic Confidence: {r.confidence:.0%}" + (
                    f" — {'; '.join(r.flags)}" if r.flags else ""
                )
                st.progress(min(max(r.confidence, 0.0), 1.0), text=label)

            with st.expander(
                f"Agent Trace · route=`{r.route}` · {r.latency_ms:.1f} ms · retries={r.retries}"
            ):
                for line in r.trace:
                    st.text(line)

# ── TAB 3: Inventory Risk ───────────────────────────────────────────────────
with tabs[2]:
    st.subheader("Inventory Risk & Replenishment Monitoring")
    risks = cached_risks()
    f1, f2, f3, f4 = st.columns(4)
    sel_cat = f1.multiselect("Category", sorted(risks["category"].unique()))
    sel_wh = f2.multiselect("Warehouse", sorted(risks["warehouse_name"].unique()))
    sel_stat = f3.multiselect("Risk Status", sorted(risks["stock_status"].unique()))
    search_txt = f4.text_input("Search product", placeholder="e.g. Earbuds")

    view = risks
    if sel_cat:
        view = view[view["category"].isin(sel_cat)]
    if sel_wh:
        view = view[view["warehouse_name"].isin(sel_wh)]
    if sel_stat:
        view = view[view["stock_status"].isin(sel_stat)]
    if search_txt.strip():
        view = view[view["product_name"].str.contains(search_txt.strip(), case=False, na=False)]

    show_cols = [
        "product_name",
        "category",
        "warehouse_name",
        "supplier_name",
        "stock_quantity",
        "reorder_level",
        "daily_demand",
        "days_of_cover",
        "lead_time_days",
        "stock_status",
        "risk_score",
        "estimated_stock_value",
    ]
    st.caption(f"Showing {len(view):,} of {len(risks):,} SKU-warehouse records.")
    st.dataframe(view[show_cols], width="stretch", hide_index=True)
    st.download_button(
        "Download filtered Inventory Risk CSV",
        view.to_csv(index=False),
        "inventory_risk.csv",
        "text/csv",
    )

# ── TAB 4: Suppliers & Warehouses ───────────────────────────────────────────
with tabs[3]:
    st.subheader("Supplier Reliability & Warehouse Utilization")
    sups = cached_suppliers()
    whs = cached_warehouses()

    sc1, sc2 = st.columns([3, 2])
    sup_chart = (
        alt.Chart(sups)
        .mark_bar(cornerRadiusEnd=4)
        .encode(
            x=alt.X("supplier_name:N", sort="-y", title="Supplier"),
            y=alt.Y("avg_delay_days:Q", title="Avg Delay (Days)"),
            color=alt.Color(
                "late_delivery_rate:Q",
                scale=alt.Scale(scheme="orangered"),
                title="Late %",
            ),
            tooltip=[
                "supplier_name",
                "region",
                "deliveries",
                "avg_delay_days",
                "late_delivery_rate",
                "revenue_supplied",
            ],
        )
        .properties(title="Average Delivery Delay by Supplier", height=320)
        .interactive()
    )
    sc1.altair_chart(sup_chart, width="stretch")

    wh_chart = (
        alt.Chart(whs)
        .mark_bar(cornerRadiusEnd=4, color="#0d9488")
        .encode(
            x=alt.X("warehouse_name:N", sort="-y", title="Warehouse"),
            y=alt.Y("utilization_pct:Q", title="Capacity Utilization %"),
            tooltip=["warehouse_name", "region", "stock_units", "capacity_units", "stock_value", "revenue"],
        )
        .properties(title="Warehouse Capacity Utilization (%)", height=320)
        .interactive()
    )
    sc2.altair_chart(wh_chart, width="stretch")

    st.markdown("**Supplier Scorecard**")
    st.dataframe(sups, width="stretch", hide_index=True)
    st.download_button(
        "Download Supplier Performance CSV",
        sups.to_csv(index=False),
        "supplier_performance.csv",
        "text/csv",
    )

    st.markdown("**Warehouse Summary**")
    st.dataframe(whs, width="stretch", hide_index=True)

# ── TAB 5: Policy & Semantic Hub ────────────────────────────────────────────
with tabs[4]:
    st.subheader("Unified Semantic Layer & Business Policy Knowledge Base")
    sem = get_semantic_layer()

    st.markdown("### Governed KPI Definitions (`semantic_layer.yaml`)")
    metrics_rows = [
        {
            "Metric": name,
            "Domain": m.get("domain", "commerce"),
            "Description": m["description"],
            "Synonyms": ", ".join(m.get("synonyms", [])),
            "SQL": m["sql"],
        }
        for name, m in sem.metrics.items()
    ]
    st.dataframe(pd.DataFrame(metrics_rows), width="stretch", hide_index=True)

    st.markdown("### Business Policy Documents (`knowledge_base/*.md`)")
    for md_path in sorted(KNOWLEDGE_DIR.glob("*.md")):
        with st.expander(f"📄 {md_path.name}", expanded=False):
            st.markdown(md_path.read_text(encoding="utf-8"))

# ── TAB 6: Reports, Exports & Observability ─────────────────────────────────
with tabs[5]:
    st.subheader("Executive PDF Report, Power BI Exports & Query Observability")
    rc1, rc2 = st.columns(2)

    with rc1:
        st.markdown("#### Executive PDF Snapshot")
        st.write(
            "Generates a 3-page boardroom-ready PDF with KPI cards, monthly trends, category profit, "
            "top 12 inventory risks, and supplier reliability scorecard."
        )
        if st.button("Generate Executive PDF Report", type="primary"):
            with st.spinner("Rendering executive PDF..."):
                pdf_path = create_pdf_report()
            st.session_state["last_pdf"] = str(pdf_path)
            st.success(f"Created `{pdf_path.name}`")
        if st.session_state.get("last_pdf") and Path(st.session_state["last_pdf"]).exists():
            p = Path(st.session_state["last_pdf"])
            st.download_button(
                f"Download {p.name}",
                p.read_bytes(),
                p.name,
                "application/pdf",
            )

    with rc2:
        st.markdown("#### Power BI Star-Schema CSV Export")
        st.write(
            "Exports all 8 linked relational tables to `powerbi/exports/` ready for Power BI Desktop "
            "using the DAX measures in `powerbi/dax_measures.md`."
        )
        if st.button("Export All 8 CSV Tables for Power BI"):
            with st.spinner("Exporting CSVs..."):
                exp = export_all_csv()
            st.success(f"Exported {len(exp)} tables to `{POWERBI_EXPORT_DIR}`")
            st.json(exp)

    st.divider()
    st.markdown("#### Query Observability Log")
    stats = log_stats()
    oc = st.columns(4)
    oc[0].metric("Logged Queries", f"{stats['total_queries']:,}")
    oc[1].metric("Avg Latency", f"{stats['avg_latency_ms']:.1f} ms")
    oc[2].metric("Avg Confidence", f"{stats['avg_confidence']:.0%}")
    oc[3].metric("Blocked Requests", f"{stats['blocked_count']:,}")
    st.dataframe(read_log(50), width="stretch", hide_index=True)

    eval_md = ROOT / "evaluation" / "RESULTS.md"
    if eval_md.exists():
        with st.expander("📊 Latest Execution Accuracy Benchmark (`evaluation/RESULTS.md`)"):
            st.markdown(eval_md.read_text(encoding="utf-8"))

st.divider()
st.caption(
    "OmniAnalytics AI v2.0 · Unified Portfolio Project (Commerce + Supply Chain + Gen AI + Agentic AI) · "
    "Synthetic demo dataset · Read-only SQL execution · Human review required before operational actions."
)
