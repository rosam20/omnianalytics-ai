# OmniAnalytics AI — Unified Commerce & Supply Chain Copilot

> **One complete end-to-end Data Analytics + Gen AI + Agentic AI platform** uniting **`ask-your-data`** (Semantic Layer, Multi-Agent Text-to-SQL, Critic Grounding, Observability, Benchmark) and **`supply_chain_intelligence`** (Inventory Risk, Supplier Reliability, Warehouse Analytics, Policy RAG, LangGraph Investigations, Executive PDF Reports) into a single, fast, optimized application.

---

## Key Features

| Area | What's Included |
|---|---|
| **Unified 8-Table Database** | `customers`, `suppliers`, `warehouses`, `products`, `inventory`, `orders`, `order_items`, `deliveries` in SQLite (WAL mode + 12 analytical indexes + `ANALYZE`) |
| **Single Source of Truth** | `semantic_layer/semantic_layer.yaml` governs **14 KPIs** & **11 dimensions** across Commerce, Inventory, and Deliveries |
| **7-Agent Copilot Pipeline** | `Router` → `Schema/Policy RAG` → `SQL (self-correcting)` → `Investigation (LangGraph or sequential)` → `Analyst (Altair)` → `Storyteller` → `Critic (grounding)` |
| **Hybrid Cached RAG** | TF-IDF index built **once** at startup (sub-millisecond search) + optional ChromaDB / sentence-transformers backend |
| **Defense-in-Depth SQL Safety** | Prompt injection block + comment strip + single SELECT/WITH + keyword/function block + 8-table allow-list + row cap (`LIMIT 1000`) + read-only SQLite URI (`mode=ro`) + `PRAGMA query_only=ON` |
| **Multi-Backend LLM Support** | Works **100% offline** (<5 ms, zero API key) OR with **Groq** (`GROQ_API_KEY`) OR **OpenAI** (`OPENAI_API_KEY`) |
| **Interactive BI Dashboard** | 6 fast cached tabs: Executive Overview, AI Copilot, Inventory Risk, Suppliers & Warehouses, Policy & Semantic Hub, Reports & Observability |
| **Executive PDF & Power BI** | Zero-extra-dependency 3-page PDF report (`matplotlib.PdfPages`) + 8-table CSV export + DAX measures & reconciliation SQL |
| **Evaluation & Observability** | 60-question execution accuracy benchmark (`evaluation/run_eval.py`) + persistent SQLite query audit log (`data/query_log.db`) |

---

## Quick Start (5 Minutes)

```powershell
# 1. Navigate to the unified project
cd "C:\Users\rosha\OneDrive\Documents\Projects\unified_analytics_copilot"

# 2. (Recommended) Create & activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install core dependencies (zero heavy ML downloads required)
pip install -r requirements.txt

# 4. (Optional) Install Groq/OpenAI + LangGraph + ChromaDB extras
# pip install -r requirements-ai.txt

# 5. Initialize the unified 8-table database
python scripts/init_db.py

# 6. Launch the Streamlit application
streamlit run app/streamlit_app.py
```

### Other Useful Commands

```powershell
# Ask a question from the terminal
python -m core.cli "Revenue by warehouse and category in 2024"
python -m core.cli "Which supplier has the highest average delivery delay?"
python -m core.cli "What is the inventory policy for reorder points?"

# Export all 8 CSV tables for Power BI
python -m core.export_powerbi

# Run the full test suite
pytest -q

# Run fast end-to-end smoke check (includes PDF generation)
python scripts/smoke_check.py

# Run the 60-question execution accuracy benchmark
python -m evaluation.run_eval
```

---

## Project Structure

```text
unified_analytics_copilot/
├── app/
│   └── streamlit_app.py            # Unified 6-tab Streamlit dashboard & chat copilot
├── core/
│   ├── config.py                   # Central env-driven config
│   ├── database.py                 # WAL mode, indexes, strict read-only URI connections
│   ├── data_generator.py           # Reproducible 8-table enterprise data generator
│   ├── semantic_layer.py           # YAML semantic layer loader & RAG doc converter
│   ├── vector_store.py             # Cached TF-IDF (+ optional ChromaDB) hybrid vector store
│   ├── sql_guard.py                # Defense-in-depth read-only SQL validator
│   ├── llm.py                      # Offline, Naive Baseline, Groq & OpenAI backends
│   ├── analytics.py                # Vectorized inventory, supplier, warehouse & KPI engine
│   ├── insights.py                 # Proactive anomaly detection (revenue + inventory + supplier)
│   ├── agents.py                   # 7 specialized single-responsibility agents
│   ├── pipeline.py                 # End-to-end orchestrator + trace logging
│   ├── observability.py            # Persistent SQLite query audit log & stats
│   ├── reporting.py                # 3-page Executive PDF report (built-in PdfPages)
│   ├── export_powerbi.py           # Star-schema CSV exporter for Power BI
│   └── cli.py                      # Terminal interface
├── semantic_layer/
│   └── semantic_layer.yaml         # Single source of truth (14 KPIs, 11 dimensions, 8 tables)
├── knowledge_base/
│   ├── inventory_policy.md         # Reorder, lead-time coverage & overstock rules
│   ├── supplier_policy.md          # Late-delivery & escalation rules
│   └── analytics_governance.md     # KPI governance, safety & critic scoring policy
├── powerbi/
│   ├── dax_measures.md             # Unified Power BI relationships & DAX measures
│   └── kpi_queries.sql             # SQL reconciliation queries
├── evaluation/
│   ├── benchmark.json              # 60-question benchmark (commerce + supply chain + RAG + agentic)
│   ├── run_eval.py                 # Accuracy & latency benchmark runner
│   └── RESULTS.md                  # Generated benchmark report
├── scripts/
│   ├── init_db.py                  # DB initialization CLI
│   └── smoke_check.py              # End-to-end smoke check CLI
├── tests/                          # Pytest suite (SQL guard, analytics, RAG, pipeline)
├── docs/
│   ├── ARCHITECTURE.md             # Deep dive into data, agents & safety architecture
│   ├── USER_GUIDE.md               # Step-by-step usage, LLM setup & Power BI guide
│   └── API_REFERENCE.md            # Module & class reference
├── requirements.txt
├── requirements-ai.txt
├── .env.example
└── .gitignore
```

---

## Key Optimizations & Fixes Over Both Original Projects

1. **Fixed aging rolling-window bug**: `supply_chain_intelligence` used `date('now', '-30 day')`, which returns zero demand once demo data ages. Now anchored to `(SELECT MAX(order_date) FROM orders)`.
2. **Eliminated repeated TF-IDF refitting**: `supply_chain_intelligence/src/rag.py` re-read markdown files and re-fit `TfidfVectorizer` on every query. Now indexed **once** and cached inside `SchemaRAGAgent` (`@st.cache_resource`).
3. **Closed SQL guardrail gaps**: Merged table allow-list (from `ask-your-data`) + dangerous function blocking (`readfile`, `writefile`, `load_extension` from `supply_chain_intelligence`) + string-literal-aware keyword checking + strict `mode=ro` URI & `PRAGMA query_only=ON`.
4. **Faster interactive charting**: Replaced heavyweight Matplotlib chart generation inside the chat UI with cached, interactive **Altair** charts (native Streamlit rendering with hover tooltips & zero lag).
5. **Zero-extra-dependency Executive PDF**: Built a polished 3-page PDF report using Matplotlib's built-in `PdfPages` (KPI cards + charts + tables) so PDF exports work immediately without needing ReportLab installed.
6. **Database tuning**: Added WAL journaling, `PRAGMA synchronous=NORMAL`, 16 MB read page cache, 12 targeted indexes, and post-load `ANALYZE` statistics.
7. **Unified multi-domain benchmark**: Expanded the original 45-question benchmark to **60 questions** covering commerce, supply chain, cross-domain joins, metric definitions, policy RAG, and multi-agent investigations.

> **Note:** The included dataset is synthetic and generated deterministically (`seed=42`). All recommendations are advisory decision support and require human approval before operational action.
