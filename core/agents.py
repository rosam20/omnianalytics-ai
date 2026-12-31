"""The 7 specialized agents in our unified multi-agent copilot.

1. RouterAgent        -> classifies: 'definition' | 'policy' | 'investigation' | 'sql'
2. SchemaRAGAgent     -> unified cached RAG over semantic layer + policy markdown docs
3. SQLAgent           -> generates, validates (SQLGuard), runs (mode=ro), self-corrects
4. InvestigationAgent -> LangGraph (or sequential fallback) multi-domain root-cause analysis
5. AnalystAgent       -> builds fast interactive Altair charts automatically
6. StorytellerAgent   -> grounded narrative generation (offline or Groq/OpenAI)
7. CriticAgent        -> verifies numeric grounding, flags caveats, scores confidence
"""

from __future__ import annotations

import re
import sqlite3
from typing import Any, TypedDict

import altair as alt
import pandas as pd

from .analytics import inventory_risk, kpi_summary, supplier_performance
from .config import MAX_RETRIES, RETRIEVAL_K, ROW_LIMIT
from .database import run_query
from .llm import LLMUnavailable
from .semantic_layer import SemanticLayer
from .sql_guard import validate_sql
from .vector_store import VectorStore, load_policy_documents


class RouterAgent:
    """Classifies each question into the right agent pathway."""

    DEFINITION = re.compile(
        r"\b(define|definition|meaning|mean by|what does .* mean|"
        r"how is .* (calculated|defined|computed)|how are .* (calculated|defined)|formula for)\b",
        re.I,
    )
    POLICY = re.compile(
        r"\b(policy|policies|guideline|guidelines|rule|rules|escalation|escalate|"
        r"governance|approval|threshold|when should .* (replenish|reorder|review|escalate))\b",
        re.I,
    )
    INVESTIGATION = re.compile(
        r"\b(investigat\w*|why are|root cause|diagnos\w*|overview|health check|"
        r"stockout risk.*supplier|supplier.*stockout|risk.*review|executive summary|"
        r"supply chain report|should we review)\b",
        re.I,
    )

    def route(self, question: str) -> str:
        if self.DEFINITION.search(question):
            return "definition"
        if self.POLICY.search(question) and not re.search(
            r"\b(top|bottom|how many|total|sum|average|list|show)\b", question, re.I
        ):
            return "policy"
        if self.INVESTIGATION.search(question):
            return "investigation"
        return "sql"


class SchemaRAGAgent:
    """Cached unified retrieval across semantic definitions AND business policies."""

    def __init__(self, sem: SemanticLayer, k: int = RETRIEVAL_K):
        self.sem = sem
        self.k = k
        all_docs = sem.documents() + load_policy_documents()
        self.store = VectorStore().add(all_docs)

    def retrieve(
        self, question: str, k: int | None = None, doc_types: set[str] | None = None
    ) -> list[dict]:
        return self.store.search(question, k=k or self.k, doc_types=doc_types)

    def answer_definition(self, question: str) -> tuple[str, list[dict]]:
        hits = self.retrieve(question, k=3, doc_types={"metric", "dimension"})
        if not hits:
            return "I couldn't find a matching metric or dimension definition.", []
        h = hits[0]
        item = (self.sem.metrics if h["type"] == "metric" else self.sem.dimensions)[
            h["name"]
        ]
        title = (
            h["name"].replace("_", " ").upper()
            if len(h["name"]) <= 3
            else h["name"].replace("_", " ").title()
        )
        parts = [
            f"**{title}**: {item['description'].rstrip('.')}.",
            f"SQL definition: `{item['sql']}`",
        ]
        if h["type"] == "metric":
            dom = item.get("domain", "commerce")
            _, bflt = self.sem.domain_sql(dom)
            parts.append(f"Domain: `{dom}` · Base filter applied: `{bflt}`")
            if item.get("synonyms"):
                parts.append(f"Also known as: {', '.join(item['synonyms'])}")
        return "\n\n".join(parts), hits

    def answer_policy(self, question: str, llm=None) -> tuple[str, list[dict]]:
        hits = self.retrieve(question, k=3, doc_types={"policy"})
        if not hits:
            return "I couldn't find relevant sections in the policy knowledge base.", []
        context = "\n\n".join(
            f"**Source: `{m['source']}`**\n{m['text']}" for m in hits
        )
        if llm is not None:
            try:
                ans = llm.synthesize_text(
                    "Answer strictly from the supplied company policy excerpts. Cite source filenames.",
                    f"Question: {question}\n\nPolicy Excerpts:\n{context}",
                )
                return ans, hits
            except LLMUnavailable:
                pass
        return f"Relevant company policy guidance:\n\n{context}", hits


class SQLAgent:
    """Generates SQL, validates it with SQLGuard, executes read-only, and self-corrects."""

    def __init__(self, llm, max_retries: int = MAX_RETRIES, row_limit: int = ROW_LIMIT):
        self.llm = llm
        self.max_retries = max_retries
        self.row_limit = row_limit

    def run(self, question: str, context: list[dict]):
        error = prev = None
        trace: list[str] = []
        for attempt in range(self.max_retries + 1):
            sql = self.llm.generate_sql(
                question, context, error=error, previous_sql=prev
            )
            safe_sql = validate_sql(sql, self.row_limit)  # UnsafeSQLError never retried
            try:
                df = run_query(safe_sql)
                trace.append(f"attempt {attempt + 1}: ok ({len(df)} rows)")
                return safe_sql, df, attempt, trace
            except (sqlite3.Error, pd.errors.DatabaseError) as exc:
                error, prev = str(exc), sql
                trace.append(f"attempt {attempt + 1}: SQL error -> {error}")
                if attempt == self.max_retries:
                    raise
        raise RuntimeError("Unreachable SQLAgent state")


class _InvestigationState(TypedDict, total=False):
    question: str
    evidence: dict[str, Any]
    sources: list[dict]
    narrative: str


class InvestigationAgent:
    """Multi-domain root-cause investigation (LangGraph with fast sequential fallback)."""

    def __init__(self, rag: SchemaRAGAgent, llm=None):
        self.rag = rag
        self.llm = llm

    def _collect_analytics(self, state: _InvestigationState) -> _InvestigationState:
        q = state.get("question", "").lower()
        ev: dict[str, Any] = {"kpis": kpi_summary()}
        risks = inventory_risk()
        sups = supplier_performance()

        want_inv = any(
            w in q for w in ("stock", "inventory", "warehouse", "reorder", "shortage", "overstock")
        )
        want_sup = any(w in q for w in ("supplier", "delivery", "late", "delay", "vendor"))
        if not want_inv and not want_sup:
            want_inv = want_sup = True

        if want_inv:
            ev["risk_counts"] = risks["stock_status"].value_counts().to_dict()
            ev["top_inventory_risks"] = (
                risks[risks["stock_status"].isin(["Reorder Now", "High Stockout Risk"])]
                .head(10)[
                    [
                        "product_name",
                        "warehouse_name",
                        "stock_quantity",
                        "reorder_level",
                        "days_of_cover",
                        "lead_time_days",
                        "stock_status",
                    ]
                ]
                .to_dict(orient="records")
            )
        if want_sup:
            ev["at_risk_suppliers"] = (
                sups.head(5)[
                    [
                        "supplier_name",
                        "region",
                        "deliveries",
                        "avg_delay_days",
                        "late_delivery_rate",
                        "revenue_supplied",
                    ]
                ]
                .to_dict(orient="records")
            )
        return {**state, "evidence": ev}

    def _collect_policies(self, state: _InvestigationState) -> _InvestigationState:
        hits = self.rag.retrieve(state.get("question", ""), k=3, doc_types={"policy"})
        ev = dict(state.get("evidence", {}))
        ev["policy_sources"] = [h["source"] for h in hits]
        return {**state, "evidence": ev, "sources": hits}

    def _synthesize(self, state: _InvestigationState) -> _InvestigationState:
        ev = state.get("evidence", {})
        sources = state.get("sources", [])
        if self.llm is not None:
            try:
                narrative = self.llm.synthesize_text(
                    "You are a principal supply-chain & analytics advisor. Separate observed facts from recommendations. "
                    "Use ONLY the numbers provided. Cite policy filenames where applicable.",
                    f"Question: {state.get('question')}\n\nEvidence:\n{ev}\n\n"
                    f"Policy passages:\n{[s['text'] for s in sources]}",
                )
                return {**state, "narrative": narrative}
            except LLMUnavailable:
                pass

        k = ev.get("kpis", {})
        rc = ev.get("risk_counts", {})
        sups = ev.get("at_risk_suppliers", [])
        lines = [
            "### Executive Investigation Summary",
            (
                f"**Commercial & Operations Snapshot:** Revenue is ₹{k.get('revenue', 0):,.2f} "
                f"(profit margin {k.get('profit_margin', 0):.2f}%), with "
                f"{k.get('stockout_risk_items', 0)} stockout-risk rows and "
                f"{k.get('overstock_items', 0)} overstock rows."
            ),
        ]
        if rc:
            rc_str = ", ".join(f"{name}: {cnt}" for name, cnt in rc.items())
            lines.append(f"**Inventory Breakdown:** {rc_str}.")
        if sups:
            top = sups[0]
            flagged = sum(1 for s in sups if s["late_delivery_rate"] > 40)
            lines.append(
                f"**Supplier Reliability:** {top['supplier_name']} has the highest average delay "
                f"({top['avg_delay_days']:.2f} days, {top['late_delivery_rate']:.1f}% late). "
                f"{flagged} of the top 5 shown exceed the 40% late-delivery threshold."
            )
        if sources:
            cite = ", ".join(sorted({s["source"] for s in sources}))
            lines.append(f"**Applicable Policy Guidance:** Cited from `{cite}`.")
        lines.append(
            "**Recommended Next Steps:** (1) Review immediate *Reorder Now* SKUs with procurement; "
            "(2) Audit high-delay suppliers' delivery dates and lead times before escalation; "
            "(3) Obtain human approval before issuing purchase orders or transfers."
        )
        return {**state, "narrative": "\n\n".join(lines)}

    def run(self, question: str) -> tuple[str, dict, list[dict], str]:
        initial: _InvestigationState = {"question": question, "evidence": {}, "sources": []}
        try:
            from langgraph.graph import END, START, StateGraph

            graph = StateGraph(_InvestigationState)
            graph.add_node("analytics_agent", self._collect_analytics)
            graph.add_node("knowledge_agent", self._collect_policies)
            graph.add_node("reporting_agent", self._synthesize)
            graph.add_edge(START, "analytics_agent")
            graph.add_edge("analytics_agent", "knowledge_agent")
            graph.add_edge("knowledge_agent", "reporting_agent")
            graph.add_edge("reporting_agent", END)
            out = graph.compile().invoke(initial)
            mode = "LangGraph"
        except ImportError:
            out = self._collect_analytics(initial)
            out = self._collect_policies(out)
            out = self._synthesize(out)
            mode = "sequential"

        return out["narrative"], out["evidence"], out.get("sources", []), mode


class AnalystAgent:
    """Automatically selects and constructs fast interactive Altair charts."""

    def __init__(self, sem: SemanticLayer):
        self.sem = sem

    def chart(self, df: pd.DataFrame, title: str = ""):
        if df.empty:
            return None
        num = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
        cat = [c for c in df.columns if c not in num]
        if not num or (not cat and len(df) == 1):
            return None

        metric = num[0]
        clean_title = (title[:80] if title else metric.replace("_", " ").title())

        if len(cat) >= 2:
            x_col, color_col = cat[0], cat[1]
            is_time = self.sem.is_time_dim(x_col)
            mark = alt.Chart(df).mark_line(point=True) if is_time else alt.Chart(df).mark_bar()
            return (
                mark.encode(
                    x=alt.X(f"{x_col}:N", sort=None if is_time else "-y", title=x_col.replace("_", " ").title()),
                    y=alt.Y(f"{metric}:Q", title=metric.replace("_", " ").title()),
                    color=alt.Color(f"{color_col}:N", title=color_col.replace("_", " ").title()),
                    tooltip=list(df.columns),
                )
                .properties(title=clean_title, height=340)
                .interactive()
            )

        if cat and self.sem.is_time_dim(cat[0]):
            return (
                alt.Chart(df)
                .mark_line(point=True, strokeWidth=2.5, color="#2563eb")
                .encode(
                    x=alt.X(f"{cat[0]}:N", sort=None, title=cat[0].replace("_", " ").title()),
                    y=alt.Y(f"{metric}:Q", title=metric.replace("_", " ").title()),
                    tooltip=list(df.columns),
                )
                .properties(title=clean_title, height=340)
                .interactive()
            )

        if cat:
            return (
                alt.Chart(df)
                .mark_bar(cornerRadiusEnd=4, color="#2563eb")
                .encode(
                    y=alt.Y(f"{cat[0]}:N", sort="-x", title=cat[0].replace("_", " ").title()),
                    x=alt.X(f"{metric}:Q", title=metric.replace("_", " ").title()),
                    tooltip=list(df.columns),
                )
                .properties(title=clean_title, height=max(260, min(460, len(df) * 28)))
                .interactive()
            )

        # Multiple numeric columns without category
        melted = df[num].melt(var_name="metric", value_name="value")
        return (
            alt.Chart(melted)
            .mark_bar(cornerRadiusEnd=4, color="#2563eb")
            .encode(
                x=alt.X("metric:N", title="Metric"),
                y=alt.Y("value:Q", title="Value"),
                tooltip=["metric", "value"],
            )
            .properties(title=clean_title, height=300)
        )


class StorytellerAgent:
    def __init__(self, llm):
        self.llm = llm

    def tell(self, question: str, df: pd.DataFrame, sql: str) -> str:
        return self.llm.narrate(question, df, sql)


class CriticAgent:
    """Verifies numeric grounding and computes an honest confidence score."""

    NUM = re.compile(
        r"(?<![\d.,])\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\d%]|\.\d*%)|(?<![\d.,])\d+\.\d+(?!\d|%)"
    )

    def review(
        self, df: pd.DataFrame, narrative: str, retries: int = 0
    ) -> tuple[float, list[str]]:
        score, flags = 1.0, []
        if df.empty:
            return 0.2, ["Query returned no rows."]
        if len(df) >= ROW_LIMIT:
            score -= 0.2
            flags.append(f"Result truncated at {ROW_LIMIT:,} rows.")
        num_df = df.select_dtypes("number")
        if not num_df.empty and num_df.isna().all().all():
            score -= 0.4
            flags.append("All metric values are NULL.")
        if retries:
            score -= 0.15 * retries
            flags.append(
                f"SQL needed {retries} self-correction retr{'y' if retries == 1 else 'ies'}."
            )
        if not self._grounded(df, narrative):
            score -= 0.3
            flags.append("Narrative contains numbers not found in the result data.")
        return round(max(score, 0.0), 2), flags

    def _grounded(self, df: pd.DataFrame, narrative: str) -> bool:
        allowed: set[str] = set()
        for col in df.select_dtypes("number").columns:
            vals = df[col].dropna()
            extras = [vals.sum()] if len(vals) > 1 else []
            for v in list(vals) + extras:
                fv = float(v)
                allowed.add(f"{fv:,.2f}")
                allowed.add(f"{fv:,.2f}".rstrip("0").rstrip("."))
                allowed.add(f"{fv:.2f}")
                allowed.add(f"{fv:.2f}".rstrip("0").rstrip("."))
        allowed_plain = {a.replace(",", "") for a in allowed}
        for match in self.NUM.findall(narrative):
            if match not in allowed and match.replace(",", "") not in allowed_plain:
                return False
        return True
