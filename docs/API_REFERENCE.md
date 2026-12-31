# API & Module Reference

## `core.config`
Central environment-driven configuration constants: `DB_PATH`, `LOG_DB_PATH`, `SEMANTIC_PATH`, `KNOWLEDGE_DIR`, `REPORTS_DIR`, `POWERBI_EXPORT_DIR`, `ROW_LIMIT`, `MAX_RETRIES`, `RETRIEVAL_K`, `LLM_PROVIDER`, `GROQ_API_KEY`, `GROQ_MODEL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `USE_CHROMA`.

## `core.database`
- `ensure_database(db_path=None) -> Path` — Creates & populates the DB if missing or empty.
- `initialize_database(db_path=None) -> None` — Runs schema DDL and creates all 12 indexes.
- `connect_readonly(db_path=None) -> sqlite3.Connection` — Strict `mode=ro` URI + `PRAGMA query_only=ON`.
- `run_query(sql, params=None, db_path=None) -> pd.DataFrame` — Safe read-only query executor.
- `table_counts(db_path=None) -> dict[str, int]` — Row counts for all 8 tables.
- `distinct_values(table, column, db_path=None) -> list[str]` — Allow-listed distinct values helper.

## `core.data_generator`
- `generate_data(db_path=None, seed=42, n_customers=600, n_orders=8000, n_deliveries=480) -> dict[str, int]` — Deterministically populates all 8 tables inside a WAL transaction and runs `ANALYZE`.

## `core.semantic_layer`
- `SemanticLayer(path=SEMANTIC_PATH)` — Loads `semantic_layer.yaml`, exposing `.domains`, `.metrics`, `.dimensions`, `.tables`, `.domain_sql()`, `.dim_sql()`, `.supports_dim()`, `.is_time_dim()`, and `.documents()`.

## `core.vector_store`
- `load_policy_documents(knowledge_dir=KNOWLEDGE_DIR) -> list[dict]` — Chunks markdown policies by paragraph.
- `VectorStore(use_chroma=USE_CHROMA)` — `.add(docs)` builds TF-IDF (and optional ChromaDB) index once; `.search(query, k=5, doc_types=None)` returns ranked hits with cosine similarity scores.

## `core.sql_guard`
- `UnsafeSQLError(ValueError)` — Raised on any read-only safety violation.
- `validate_sql(sql, row_limit=ROW_LIMIT) -> str` — Validates and enforces hard row cap.

## `core.analytics`
- `inventory_risk(db_path=None) -> pd.DataFrame` — Anchored 30-day demand, days of cover, status & risk score.
- `sales_summary(db_path=None) -> pd.DataFrame` — Monthly revenue, profit, margin, orders & units.
- `category_performance(db_path=None) -> pd.DataFrame` — Category-level revenue, profit, margin & units.
- `supplier_performance(db_path=None) -> pd.DataFrame` — Delay stats, late rate & revenue supplied.
- `warehouse_summary(db_path=None) -> pd.DataFrame` — Stock units, capacity utilization %, value & fulfilled revenue.
- `kpi_summary(db_path=None) -> dict` — Unified executive KPI snapshot.

## `core.insights`
- `weekly_insights(z_threshold=1.5, db_path=None) -> list[str]` — Proactive z-score revenue anomalies + margin spread + order quality + stockout alerts + supplier threshold alerts.

## `core.agents`
- `RouterAgent.route(question) -> str` (`definition` | `policy` | `investigation` | `sql`)
- `SchemaRAGAgent(sem, k)` — `.retrieve()`, `.answer_definition()`, `.answer_policy()`
- `SQLAgent(llm, max_retries, row_limit)` — `.run(question, context)`
- `InvestigationAgent(rag, llm)` — `.run(question)` (LangGraph or sequential fallback)
- `AnalystAgent(sem)` — `.chart(df, title)` (returns interactive Altair chart)
- `StorytellerAgent(llm)` — `.tell(question, df, sql)`
- `CriticAgent()` — `.review(df, narrative, retries)` (returns `(confidence, flags)`)

## `core.pipeline`
- `CopilotPipeline(llm=None, provider=None, use_rag=True, log=True)` — `.ask(question) -> CopilotResult`

## `core.reporting` & `core.export_powerbi`
- `create_pdf_report(output_path=None, db_path=None) -> Path` — Generates 3-page executive PDF report.
- `export_all_csv(out_dir=POWERBI_EXPORT_DIR) -> dict[str, int]` — Exports all 8 CSV tables for Power BI.
