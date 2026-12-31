"""Persistent SQLite query audit log and observability summaries."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

import pandas as pd

from .config import LOG_DB_PATH

_DDL = """
CREATE TABLE IF NOT EXISTS query_log (
    ts TEXT,
    question TEXT,
    route TEXT,
    provider TEXT,
    sql TEXT,
    rows INTEGER,
    latency_ms REAL,
    retries INTEGER,
    confidence REAL,
    status TEXT,
    prompt_tokens INTEGER,
    completion_tokens INTEGER
)
"""


def log_query(**kw) -> None:
    LOG_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(LOG_DB_PATH) as conn:
        conn.execute(_DDL)
        conn.execute(
            "INSERT INTO query_log VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                kw["question"],
                kw.get("route", ""),
                kw.get("provider", ""),
                kw.get("sql", ""),
                int(kw.get("rows", 0)),
                float(kw.get("latency_ms", 0.0)),
                int(kw.get("retries", 0)),
                float(kw.get("confidence", 0.0)),
                kw.get("status", "ok"),
                int(kw.get("prompt_tokens", 0)),
                int(kw.get("completion_tokens", 0)),
            ),
        )


def read_log(limit: int = 100) -> pd.DataFrame:
    if not LOG_DB_PATH.exists():
        return pd.DataFrame()
    with sqlite3.connect(LOG_DB_PATH) as conn:
        conn.execute(_DDL)
        return pd.read_sql_query(
            f"SELECT * FROM query_log ORDER BY ts DESC LIMIT {int(limit)}", conn
        )


def log_stats() -> dict:
    df = read_log(500)
    if df.empty:
        return {
            "total_queries": 0,
            "avg_latency_ms": 0.0,
            "avg_confidence": 0.0,
            "blocked_count": 0,
        }
    ok_df = df[df["status"] == "ok"]
    return {
        "total_queries": int(len(df)),
        "avg_latency_ms": round(float(df["latency_ms"].mean()), 1),
        "avg_confidence": round(float(ok_df["confidence"].mean()), 2)
        if not ok_df.empty
        else 0.0,
        "blocked_count": int((df["status"] == "blocked").sum()),
    }
