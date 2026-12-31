"""Unified LLM backends supporting Offline, Naive Baseline, Groq, and OpenAI.

- OfflineLLM : deterministic, multi-domain semantic-layer translator (zero API key, <5 ms).
- NaiveLLM   : same parser WITHOUT business definitions (used for evaluation baseline).
- GroqLLM    : Groq OpenAI-compatible API (llama-3.3-70b-versatile by default).
- OpenAILLM  : OpenAI API (gpt-4o-mini by default).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

from .config import GROQ_API_KEY, GROQ_MODEL, LLM_PROVIDER, OPENAI_API_KEY, OPENAI_MODEL
from .semantic_layer import SemanticLayer


class CannotAnswer(Exception):
    """Raised when a question cannot be mapped to known metrics or policies."""


class LLMUnavailable(RuntimeError):
    """Raised when a remote LLM provider is missing credentials or packages."""


@dataclass
class Spec:
    domain: str = "commerce"
    metrics: list[str] = field(default_factory=list)
    dims: list[str] = field(default_factory=list)
    filters: list[str] = field(default_factory=list)
    limit: int | None = None
    ascending: bool = False
    growth: bool = False


NAIVE_METRICS = {
    "revenue": "SUM(oi.unit_price)",
    "profit": "SUM(oi.unit_price - p.cost)",
    "profit_margin": "SUM(oi.unit_price - p.cost) * 100.0 / NULLIF(SUM(oi.unit_price), 0)",
    "orders": "COUNT(o.order_id)",
    "units_sold": "COUNT(oi.item_id)",
    "aov": "AVG(oi.unit_price)",
    "customers": "COUNT(o.customer_id)",
    "stock_quantity": "COUNT(i.inventory_id)",
    "inventory_value": "SUM(p.cost)",
    "deliveries": "COUNT(d.delivery_id)",
    "avg_delay_days": "AVG(d.quantity)",
    "late_deliveries": "COUNT(d.delivery_id)",
    "late_delivery_rate": "0",
    "delivered_units": "COUNT(d.delivery_id)",
}

SUPERLATIVE_DESC = r"top|best|best-selling|highest|most|biggest|largest|strongest|worst-delayed|longest"
SUPERLATIVE_ASC = r"bottom|worst|lowest|least|fewest|smallest|weakest|shortest|fastest"


def _phrase_hits(q: str, sem: SemanticLayer, metrics: set[str], dims: set[str]):
    hits = []
    for kind, table, allowed in (
        ("metric", sem.metrics, metrics),
        ("dim", sem.dimensions, dims),
    ):
        for name in allowed:
            for ph in [name.replace("_", " ")] + table[name].get("synonyms", []):
                pat = r"\b" + re.escape(ph.lower()) + r"(?:s|es)?\b"
                for m in re.finditer(pat, q):
                    hits.append((m.start(), m.end(), kind, name))
    hits.sort(key=lambda h: -(h[1] - h[0]))
    taken, chosen = [], []
    for s, e, kind, name in hits:
        if any(s < te and e > ts for ts, te in taken):
            continue
        taken.append((s, e))
        chosen.append((s, e, kind, name))
    return sorted(chosen)


def parse_question(
    question: str,
    sem: SemanticLayer,
    values: dict[str, list[str]],
    metrics: set[str] | None = None,
    dims: set[str] | None = None,
) -> Spec:
    q = question.lower()
    allowed_metrics = set(metrics) if metrics else set(sem.metrics)
    allowed_dims = set(dims) if dims else set(sem.dimensions)
    # Always allow full dictionary fallback if retrieval missed a short metric alias
    hits = _phrase_hits(q, sem, allowed_metrics, allowed_dims)
    if not any(k == "metric" for _, _, k, _ in hits) and metrics:
        hits = _phrase_hits(q, sem, set(sem.metrics), set(sem.dimensions))

    spec = Spec()
    for _, _, kind, name in hits:
        if kind == "metric" and name not in spec.metrics:
            spec.metrics.append(name)
        elif kind == "dim" and name not in spec.dims:
            spec.dims.append(name)

    if not spec.metrics:
        raise CannotAnswer(
            "I couldn't map that to a known metric. Try asking about revenue, profit, margin, "
            "orders, AOV, customers, stock quantity, inventory value, deliveries, average delay, "
            "or late delivery rate."
        )

    # Pick domain from primary metric and filter compatible metrics/dims
    primary_domain = sem.metrics[spec.metrics[0]].get("domain", "commerce")
    spec.domain = primary_domain
    spec.metrics = [
        m for m in spec.metrics if sem.metrics[m].get("domain", "commerce") == primary_domain
    ]
    spec.dims = [d for d in spec.dims if sem.supports_dim(d, primary_domain)][:2]

    spec.growth = (
        primary_domain == "commerce"
        and bool(re.search(r"growth|month[- ]over[- ]month|\bmom\b", q))
    )
    if spec.growth:
        spec.dims = ["month"]

    # Value filters (e.g. "Electronics", "South", "Warehouse North", "Supplier 03")
    for dim, vals in values.items():
        if not sem.supports_dim(dim, primary_domain):
            continue
        col_sql = sem.dim_sql(dim, primary_domain)
        for v in vals:
            if re.search(r"\b" + re.escape(v.lower()) + r"\b", q):
                spec.filters.append(f"{col_sql} = '{v}'")

    # Remove dimension from GROUP BY when phrasing is clearly a filter (e.g. "South region")
    for flt in list(spec.filters):
        val = flt.split("= '")[-1].rstrip("'").lower()
        for dim in list(spec.dims):
            phrases = "|".join(
                re.escape(p)
                for p in [dim.replace("_", " ")] + sem.dimensions[dim].get("synonyms", [])
            )
            col_sql = sem.dim_sql(dim, primary_domain)
            if flt.startswith(col_sql + " =") and re.search(
                re.escape(val) + rf"\s+(?:{phrases})\b", q
            ):
                spec.dims.remove(dim)

    # Time filters (only for domains with date dimension)
    if sem.supports_dim("year", primary_domain):
        year = re.search(r"\b(20\d{2})\b", q)
        qtr = re.search(r"\bq([1-4])\b", q)
        if year and qtr:
            spec.filters.append(
                f"{sem.dim_sql('quarter', primary_domain)} = '{year.group(1)}-Q{qtr.group(1)}'"
            )
        elif year:
            spec.filters.append(
                f"{sem.dim_sql('year', primary_domain)} = '{year.group(1)}'"
            )

    # Top/Bottom N & superlative handling
    n = re.search(rf"\b(?:{SUPERLATIVE_DESC}|{SUPERLATIVE_ASC})\s+(\d+)\b", q)
    n = n or re.search(rf"\b(\d+)\s+(?:{SUPERLATIVE_DESC}|{SUPERLATIVE_ASC})\b", q)
    spec.ascending = bool(re.search(rf"\b(?:{SUPERLATIVE_ASC})\b", q))
    if n:
        spec.limit = int(n.group(1))
    elif (
        spec.dims
        and re.search(r"\b(which|what)\b", q)
        and re.search(rf"\b(?:{SUPERLATIVE_DESC}|{SUPERLATIVE_ASC})\b", q)
        and sem.dimensions[spec.dims[0]]["kind"] == "categorical"
    ):
        spec.limit = 1

    return spec


def build_sql(spec: Spec, sem: SemanticLayer, naive: bool = False) -> str:
    base_from, base_filter = sem.domain_sql(spec.domain)
    if naive:
        base_filter = "1 = 1"

    msql = {
        m: (NAIVE_METRICS[m] if naive else sem.metrics[m]["sql"]) for m in spec.metrics
    }
    sel = [f"{sem.dim_sql(d, spec.domain)} AS {d}" for d in spec.dims] + [
        f"{msql[m]} AS {m}"
        if sem.metrics[m].get("integer")
        else f"ROUND({msql[m]}, 2) AS {m}"
        for m in spec.metrics
    ]
    where_clause = " AND ".join([base_filter] + spec.filters)
    sql = f"SELECT {', '.join(sel)}\n{base_from}\nWHERE {where_clause}"

    if spec.dims:
        sql += "\nGROUP BY " + ", ".join(str(i + 1) for i in range(len(spec.dims)))

    time_dims = [d for d in spec.dims if sem.is_time_dim(d)]
    first_metric = spec.metrics[0]

    if spec.growth:
        return (
            f"WITH monthly AS (\n{sql}\n)\n"
            f"SELECT month, {first_metric},\n"
            f"       ROUND(({first_metric} - LAG({first_metric}) OVER (ORDER BY month)) * 100.0 / "
            f"NULLIF(LAG({first_metric}) OVER (ORDER BY month), 0), 2) AS mom_growth_pct\n"
            f"FROM monthly\nORDER BY month"
        )

    if time_dims:
        sql += "\nORDER BY " + ", ".join(time_dims)
    elif spec.dims:
        sql += f"\nORDER BY {first_metric} {'ASC' if spec.ascending else 'DESC'}"

    if spec.limit:
        sql += f"\nLIMIT {spec.limit}"
    return sql


def _fmt(v, unit: str = "") -> str:
    if v is None or pd.isna(v):
        return "N/A"
    if not isinstance(v, (int, float)):
        return str(v)
    body = f"{int(v):,}" if float(v).is_integer() else f"{v:,.2f}"
    if unit == "%":
        return f"{body}%"
    if unit.startswith(" "):
        return f"{body}{unit}"
    return f"{unit}{body}"


def rule_based_story(question: str, df: pd.DataFrame, sem: SemanticLayer) -> str:
    """Deterministic, 100%-grounded narrative from result set numbers."""
    if df.empty:
        return "The query returned no rows."

    num = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    cat = [c for c in df.columns if c not in num]
    if not num:
        return f"The query returned {len(df)} rows."

    m = num[0]
    label = m.replace("_", " ")
    unit = sem.metrics.get(m, {}).get("unit", "")

    def f(v):
        return _fmt(v, unit)

    if df.shape[0] == 1 and not cat:
        parts = [
            f"{c.replace('_', ' ')} = {_fmt(df[c].iloc[0], sem.metrics.get(c, {}).get('unit', ''))}"
            for c in num
        ]
        return "**Answer:** " + "; ".join(parts) + "."

    d = cat[0]
    s = df.dropna(subset=[m])
    if s.empty:
        return "No numeric values were available for this query."

    if sem.is_time_dim(d) and len(s) > 1:
        first, last = s.iloc[0], s.iloc[-1]
        peak, low = s.loc[s[m].idxmax()], s.loc[s[m].idxmin()]
        pct = (
            (last[m] - first[m]) * 100.0 / first[m]
            if first[m] not in (0, None)
            else 0.0
        )
        return "\n\n".join(
            [
                f"**Trend:** {label} moved from {f(first[m])} in {first[d]} to {f(last[m])} in {last[d]} ({pct:+.1f}%).",
                f"**Peak:** {peak[d]} ({f(peak[m])}). **Low:** {low[d]} ({f(low[m])}).",
                "**Recommended action:** inspect drivers behind the peak period and align inventory replenishment and promotions ahead of seasonal demand.",
            ]
        )

    s = s.sort_values(m, ascending=False)
    top, bot = s.iloc[0], s.iloc[-1]

    def _label(row) -> str:
        return " / ".join(str(row[c]) for c in cat)

    if len(s) == 1:
        return f"**Answer:** {_label(top)} has {label} of {f(top[m])}."

    lines = [
        f"**Leader:** {_label(top)} ranks highest in {label} at {f(top[m])}.",
        f"**Lowest:** {_label(bot)} is lowest at {f(bot[m])}.",
    ]
    if sem.metrics.get(m, {}).get("additive") and len(s) > 1:
        tot = float(s[m].sum())
        if tot > 0:
            lines.append(
                f"**Concentration:** {_label(top)} represents {top[m] * 100.0 / tot:.1f}% of the {f(tot)} total shown."
            )
    if "delay" in m or "late" in m:
        lines.append(
            "**Recommended action:** review the highest-delay suppliers under the Supplier Performance Policy (>40% late triggers procurement escalation)."
        )
    else:
        lines.append(
            "**Recommended action:** protect and expand top performers while diagnosing pricing, inventory availability, or marketing gaps in lagging segments."
        )
    return "\n\n".join(lines)


class OfflineLLM:
    name = "offline-semantic"
    naive = False

    def __init__(self, sem: SemanticLayer, values: dict[str, list[str]]):
        self.sem = sem
        self.values = values
        self.usage = {"prompt_tokens": 0, "completion_tokens": 0}

    def generate_sql(
        self, question: str, context: list[dict], error=None, previous_sql=None
    ) -> str:
        names = {"metric": set(), "dimension": set()}
        for d in context:
            t = d.get("type")
            if t in names:
                names[t].add(d["name"])
        spec = parse_question(
            question,
            self.sem,
            self.values,
            metrics=None if self.naive else (names["metric"] or None),
            dims=None if self.naive else (names["dimension"] or None),
        )
        return build_sql(spec, self.sem, naive=self.naive)

    def narrate(self, question: str, df: pd.DataFrame, sql: str) -> str:
        return rule_based_story(question, df, self.sem)

    def synthesize_text(self, system: str, user: str) -> str:
        raise LLMUnavailable("Remote LLM not enabled in offline mode.")


class NaiveLLM(OfflineLLM):
    name = "offline-naive-baseline"
    naive = True


class _RemoteOpenAICompatLLM:
    """Shared base for OpenAI and Groq (OpenAI-compatible chat completions)."""

    SQL_SYSTEM = (
        "You are a senior analytics engineer. Write ONE SQLite SELECT query answering the question.\n"
        "Use ONLY the tables, columns, joins, and business definitions provided in the context.\n"
        "Exclude cancelled orders (o.status <> 'cancelled') for commercial metrics.\n"
        "Return ONLY raw SQL — no markdown fences, no commentary."
    )

    def __init__(
        self,
        sem: SemanticLayer,
        values: dict[str, list[str]],
        api_key: str,
        model: str,
        base_url: str | None = None,
        provider_label: str = "openai",
    ):
        if not api_key:
            raise LLMUnavailable(
                f"{provider_label.upper()} API key is not configured. Set it in .env or switch to 'offline' mode."
            )
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise LLMUnavailable(
                "Install optional AI packages: pip install -r requirements-ai.txt"
            ) from exc

        kwargs = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self.client = OpenAI(**kwargs)
        self.sem = sem
        self.values = values
        self.model = model
        self.name = f"{provider_label}:{model}"
        self.usage = {"prompt_tokens": 0, "completion_tokens": 0}

    def synthesize_text(self, system: str, user: str) -> str:
        r = self.client.chat.completions.create(
            model=self.model,
            temperature=0,
            timeout=45,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        if getattr(r, "usage", None):
            self.usage["prompt_tokens"] += r.usage.prompt_tokens or 0
            self.usage["completion_tokens"] += r.usage.completion_tokens or 0
        return (r.choices[0].message.content or "").strip()

    def generate_sql(
        self, question: str, context: list[dict], error=None, previous_sql=None
    ) -> str:
        ctx = "\n".join(f"- {d['text']}" for d in context)
        vals = "\n".join(f"{k}: {', '.join(v[:20])}" for k, v in self.values.items())
        domains_desc = "\n".join(
            f"[{dom}] {cfg['base_from'].strip()} WHERE {cfg['base_filter']}"
            for dom, cfg in self.sem.domains.items()
        )
        user = (
            f"Domains:\n{domains_desc}\n\n"
            f"Retrieved Context:\n{ctx}\n\n"
            f"Known Dimension Values:\n{vals}\n\n"
            f"Question: {question}"
        )
        if error:
            user += (
                f"\n\nYour previous SQL failed:\n{previous_sql}\n"
                f"SQLite error: {error}\nReturn a corrected single SELECT query."
            )
        raw = self.synthesize_text(self.SQL_SYSTEM, user)
        return re.sub(r"^```(?:sql)?\s*|\s*```$", "", raw.strip(), flags=re.I).strip()

    def narrate(self, question: str, df: pd.DataFrame, sql: str) -> str:
        sample = df.head(25).to_csv(index=False)
        return self.synthesize_text(
            "You are a senior business & supply-chain analyst. Using ONLY exact numbers from the data, "
            "write 3 concise bullets: Key Finding, Driver/Context, and Recommended Action. Never invent numbers.",
            f"Question: {question}\nData:\n{sample}",
        )


def get_llm(sem: SemanticLayer, values: dict[str, list[str]], provider: str | None = None):
    p = (provider or LLM_PROVIDER).strip().lower()
    if p == "groq":
        return _RemoteOpenAICompatLLM(
            sem,
            values,
            api_key=GROQ_API_KEY,
            model=GROQ_MODEL,
            base_url="https://api.groq.com/openai/v1",
            provider_label="groq",
        )
    if p == "openai":
        return _RemoteOpenAICompatLLM(
            sem,
            values,
            api_key=OPENAI_API_KEY,
            model=OPENAI_MODEL,
            provider_label="openai",
        )
    if p == "naive":
        return NaiveLLM(sem, values)
    return OfflineLLM(sem, values)
