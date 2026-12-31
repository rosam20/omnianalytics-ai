# System Architecture

## High-Level Flow

```mermaid
flowchart TD
    U["User Question (Streamlit / CLI)"] --> INJ["Prompt-Level Safety Check"]
    INJ -->|Blocked| BLK["Guardrail Block + Audit Log"]
    INJ -->|Safe| R["RouterAgent"]

    R -->|definition| DEF["SchemaRAGAgent (semantic_layer.yaml)"]
    R -->|policy| POL["SchemaRAGAgent (knowledge_base/*.md)"]
    R -->|investigation| INV["InvestigationAgent (LangGraph / Sequential)"]
    R -->|sql| RAG["SchemaRAGAgent (tables, metrics, dims)"]

    RAG --> SQL["SQLAgent (generate -> SQLGuard -> read-only execute -> self-correct)"]
    SQL --> ANA["AnalystAgent (Interactive Altair Chart)"]
    ANA --> STY["StorytellerAgent (Grounded Narrative)"]
    STY --> CRT["CriticAgent (Number Grounding + Confidence Score)"]

    INV --> EV["KPIs + Inventory Risk + Supplier Reliability + Policy Citations"]
    EV --> SYN["Executive Investigation Summary"]

    DEF --> OUT["Unified Result + Agent Trace + Query Audit Log"]
    POL --> OUT
    SYN --> OUT
    CRT --> OUT
```

## Unified 8-Table Schema (`data/enterprise_analytics.db`)

Both original databases (`ecommerce.db` and `supply_chain.db`) are merged into one normalized, foreign-key-enforced schema:

```mermaid
erDiagram
    customers ||--o{ orders : places
    warehouses ||--o{ orders : fulfills
    orders ||--o{ order_items : contains
    products ||--o{ order_items : ordered_in
    suppliers ||--o{ products : supplies
    products ||--o{ inventory : stocked_as
    warehouses ||--o{ inventory : stores
    suppliers ||--o{ deliveries : ships
    warehouses ||--o{ deliveries : receives
```

This unified schema enables true **cross-domain analytical queries** that were impossible when the two projects were separate:
- *"Revenue by warehouse and category in 2024"*
- *"Revenue supplied by each supplier vs. their late-delivery rate"*
- *"Which low-stock SKUs belong to suppliers exceeding the 40% late-delivery threshold?"*

## Defense-in-Depth Security Layers

1. **Prompt-Level Guard**: Rejects obvious write/DDL intents before reaching the LLM.
2. **Comment Stripping & Single Statement**: Removes `/* */` and `--` comments and rejects `;`.
3. **Statement Whitelist**: Requires query to begin with `SELECT` or `WITH`.
4. **Function & Keyword Denylist**: Blocks DDL/DML/PRAGMA keywords outside string literals and blocks `load_extension`, `readfile`, `writefile`.
5. **Table Allow-List**: Only the 8 domain tables (and defined CTE aliases) may appear in `FROM`/`JOIN`.
6. **Hard Row Cap**: Appends or caps trailing `LIMIT` at `ROW_LIMIT` (default `1000`).
7. **Database Engine Lock**: Opens SQLite with `?mode=ro` URI AND `PRAGMA query_only = ON`.
8. **No Retry on Security Failure**: `UnsafeSQLError` immediately halts; self-correction only retries SQL syntax/schema errors.

## Performance Architecture

- **Startup Indexing**: Semantic layer YAML and policy markdown files are parsed, chunked, and vectorized **once** inside `@st.cache_resource`.
- **Read Query Caching**: Streamlit dashboard views (`kpis`, `sales`, `categories`, `risks`, `suppliers`, `warehouses`, `insights`) use `@st.cache_data(ttl=120)` so switching tabs is instantaneous.
- **SQLite Optimization**: WAL journal mode, 16 MB page cache (`PRAGMA cache_size=-16000`), in-memory temp store, 12 targeted indexes, and `ANALYZE`.
- **Interactive Vega/Altair Rendering**: Lightweight JSON chart specs render natively in the browser without Matplotlib figure serialization overhead.
