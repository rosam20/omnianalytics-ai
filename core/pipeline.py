"""Unified End-to-End Orchestrator for Commerce & Supply Chain Copilot.

Routes every request through the right team of agents:
  - definition    -> SchemaRAGAgent (semantic layer YAML)
  - policy        -> SchemaRAGAgent (business policy markdown KB)
  - investigation -> InvestigationAgent (LangGraph or sequential fallback + analytics + policy RAG)
  - sql           -> SchemaRAGAgent -> SQLAgent -> AnalystAgent -> StorytellerAgent -> CriticAgent
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

import pandas as pd

from .agents import (
    AnalystAgent,
    CriticAgent,
    InvestigationAgent,
    RouterAgent,
    SchemaRAGAgent,
    SQLAgent,
    StorytellerAgent,
)
from .database import distinct_values
from .llm import CannotAnswer, LLMUnavailable, get_llm
from .observability import log_query
from .semantic_layer import SemanticLayer
from .sql_guard import UnsafeSQLError

VALUE_COLUMNS = {
    "category": ("products", "category"),
    "region": ("customers", "region"),
    "segment": ("customers", "segment"),
    "payment_method": ("orders", "payment_method"),
    "city": ("customers", "city"),
    "warehouse": ("warehouses", "warehouse_name"),
    "supplier": ("suppliers", "supplier_name"),
}


@dataclass
class CopilotResult:
    question: str
    route: str = ""
    status: str = "ok"  # ok | blocked | cannot_answer | error
    answer: str = ""
    sql: str = ""
    df: pd.DataFrame = field(default_factory=pd.DataFrame)
    chart: object = None
    sources: list[dict] = field(default_factory=list)
    evidence: dict = field(default_factory=dict)
    confidence: float = 0.0
    flags: list[str] = field(default_factory=list)
    retries: int = 0
    latency_ms: float = 0.0
    trace: list[str] = field(default_factory=list)
    orchestration: str = "multi-agent"


class CopilotPipeline:
    INJECTION = re.compile(
        r"\b(drop|delete|truncate|alter|insert|update)\b\s+(table|from|into|database|\w+\s+set)",
        re.I,
    )

    def __init__(
        self,
        llm=None,
        provider: str | None = None,
        use_rag: bool = True,
        log: bool = True,
    ):
        self.sem = SemanticLayer()
        values = {
            dim: distinct_values(tbl, col)
            for dim, (tbl, col) in VALUE_COLUMNS.items()
        }
        self.llm = llm or get_llm(self.sem, values, provider=provider)
        self.router = RouterAgent()
        self.rag = SchemaRAGAgent(self.sem)
        self.sql_agent = SQLAgent(self.llm)
        self.investigator = InvestigationAgent(self.rag, self.llm)
        self.analyst = AnalystAgent(self.sem)
        self.storyteller = StorytellerAgent(self.llm)
        self.critic = CriticAgent()
        self.use_rag = use_rag
        self.log = log

    def ask(self, question: str) -> CopilotResult:
        t0 = time.perf_counter()
        res = CopilotResult(question=question)
        try:
            if not question or not question.strip():
                raise CannotAnswer("Please enter a question to analyze.")
            if self.INJECTION.search(question):
                raise UnsafeSQLError(
                    "Write/DDL requests are not allowed; this platform is strictly read-only."
                )

            res.route = self.router.route(question)
            res.trace.append(f"Router -> {res.route}")

            if res.route == "definition":
                res.answer, res.sources = self.rag.answer_definition(question)
                res.confidence = 0.95 if res.sources else 0.4
                res.trace.append(
                    f"Schema/RAG -> retrieved {len(res.sources)} semantic definition(s)"
                )
            elif res.route == "policy":
                res.answer, res.sources = self.rag.answer_policy(
                    question, llm=self.llm if self.llm.name != "offline-semantic" else None
                )
                res.confidence = 0.9 if res.sources else 0.35
                res.trace.append(
                    f"Policy/RAG -> retrieved {len(res.sources)} policy chunk(s)"
                )
            elif res.route == "investigation":
                res.answer, res.evidence, res.sources, mode = self.investigator.run(
                    question
                )
                res.orchestration = mode
                res.confidence = 0.92
                res.trace.append(
                    f"InvestigationAgent ({mode}) -> collected KPI, risk/supplier evidence & {len(res.sources)} policy citation(s)"
                )
            else:
                self._sql_path(res)

        except UnsafeSQLError as exc:
            res.status = "blocked"
            res.answer = f"Blocked by SQL guardrail: {exc}"
            res.confidence = 0.0
            res.trace.append(f"Guardrail -> blocked: {exc}")
        except (CannotAnswer, LLMUnavailable) as exc:
            res.status = "cannot_answer"
            res.answer = str(exc)
            res.confidence = 0.0
            res.trace.append(f"Agent -> {exc}")
        except Exception as exc:
            res.status = "error"
            res.answer = f"Something went wrong safely: {exc}"
            res.confidence = 0.0
            res.trace.append(f"Error -> {type(exc).__name__}: {exc}")

        res.latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)

        if self.log:
            try:
                log_query(
                    question=question,
                    route=res.route,
                    provider=getattr(self.llm, "name", "unknown"),
                    sql=res.sql,
                    rows=len(res.df),
                    latency_ms=res.latency_ms,
                    retries=res.retries,
                    confidence=res.confidence,
                    status=res.status,
                    prompt_tokens=self.llm.usage.get("prompt_tokens", 0),
                    completion_tokens=self.llm.usage.get("completion_tokens", 0),
                )
            except Exception:
                pass
        return res

    def _sql_path(self, res: CopilotResult) -> None:
        context = (
            self.rag.retrieve(
                res.question, doc_types={"table", "metric", "dimension"}
            )
            if self.use_rag
            else []
        )
        res.sources = context
        res.trace.append(
            f"Schema/RAG -> {len(context)} doc(s): "
            + ", ".join(d["id"] for d in context[:6])
        )

        res.sql, res.df, res.retries, sql_trace = self.sql_agent.run(
            res.question, context
        )
        res.trace += [f"SQLAgent -> {t}" for t in sql_trace]

        res.chart = self.analyst.chart(res.df, res.question)
        res.trace.append(
            "AnalystAgent -> " + ("Altair chart built" if res.chart else "KPI / no chart")
        )

        res.answer = self.storyteller.tell(res.question, res.df, res.sql)
        res.trace.append("StorytellerAgent -> narrative generated")

        res.confidence, res.flags = self.critic.review(
            res.df, res.answer, retries=res.retries
        )
        res.trace.append(
            f"CriticAgent -> confidence {res.confidence:.0%}"
            + (f" ({'; '.join(res.flags)})" if res.flags else "")
        )
