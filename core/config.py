"""Central environment-driven configuration for the unified platform."""

from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT_DIR / ".env")
except ImportError:
    pass

DATA_DIR = ROOT_DIR / "data"
REPORTS_DIR = ROOT_DIR / "reports"
KNOWLEDGE_DIR = ROOT_DIR / "knowledge_base"
SEMANTIC_PATH = ROOT_DIR / "semantic_layer" / "semantic_layer.yaml"
POWERBI_EXPORT_DIR = ROOT_DIR / "powerbi" / "exports"

DB_PATH = Path(os.getenv("DB_PATH", str(DATA_DIR / "enterprise_analytics.db")))
LOG_DB_PATH = Path(os.getenv("LOG_DB_PATH", str(DATA_DIR / "query_log.db")))

ROW_LIMIT = int(os.getenv("ROW_LIMIT", "1000"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "2"))
RETRIEVAL_K = int(os.getenv("RETRIEVAL_K", "8"))

# Provider: "offline" | "groq" | "openai" | "naive"
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "offline").strip().lower()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()

USE_CHROMA = os.getenv("USE_CHROMA", "false").strip().lower() in ("1", "true", "yes")
RAG_PERSIST_DIR = Path(os.getenv("RAG_PERSIST_DIR", str(DATA_DIR / "chroma_db")))
RAG_EMBEDDING_MODEL = os.getenv(
    "RAG_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
).strip()

# Ensure runtime directories exist once at import time
for _d in (DATA_DIR, REPORTS_DIR, KNOWLEDGE_DIR):
    _d.mkdir(parents=True, exist_ok=True)
