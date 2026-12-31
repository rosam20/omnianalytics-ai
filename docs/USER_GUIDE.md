# User Guide

## 1. Running in Offline Mode (Default — Zero Setup)
No API keys or internet access are required. By default, `LLM_PROVIDER=offline` runs the deterministic multi-domain semantic-layer parser with sub-5 ms query latency.

1. Run `python scripts/init_db.py` (or just start Streamlit — the DB auto-generates on first run).
2. Run `streamlit run app/streamlit_app.py`.
3. Open the local URL shown in your terminal (usually `http://localhost:8501`).

## 2. Enabling Live LLMs (Groq or OpenAI)
1. Install optional extras: `pip install -r requirements-ai.txt`.
2. Copy `.env.example` to `.env`.
3. For **Groq**:
   ```env
   LLM_PROVIDER=groq
   GROQ_API_KEY=your_groq_key_here
   GROQ_MODEL=llama-3.3-70b-versatile
   ```
4. For **OpenAI**:
   ```env
   LLM_PROVIDER=openai
   OPENAI_API_KEY=your_openai_key_here
   OPENAI_MODEL=gpt-4o-mini
   ```
5. Select `groq` or `openai` in the Streamlit sidebar dropdown.

> Never commit your `.env` file to Git (it is already listed in `.gitignore`).

## 3. Enabling Dense Vector Search (Optional)
By default, hybrid RAG uses a fast cached TF-IDF index. To enable dense embeddings with ChromaDB + sentence-transformers:
1. Install `pip install -r requirements-ai.txt`.
2. Set `USE_CHROMA=true` in `.env`.

## 4. Exploring the 6 Dashboard Tabs
1. **Executive Overview** — 8 unified KPI cards, proactive weekly anomaly insights, monthly revenue & profit trend, category profitability, and inventory health donut.
2. **AI Copilot (Ask Data)** — Conversational multi-agent interface supporting commerce SQL, supply chain SQL, cross-domain joins, metric definitions, policy Q&A, and root-cause investigations.
3. **Inventory Risk** — Filter SKU-warehouse rows by category, warehouse, risk status, or keyword; download filtered CSV.
4. **Suppliers & Warehouses** — Supplier delay vs late-rate chart, warehouse capacity utilization, scorecards, and CSV download.
5. **Policy & Semantic Hub** — Inspect the governed KPI SQL definitions and read all 3 policy markdown documents.
6. **Reports & Observability** — Generate a 3-page Executive PDF report, export all 8 CSV tables for Power BI, inspect live query audit logs, and view benchmark results.

## 5. Connecting to Power BI Desktop
1. Run `python -m core.export_powerbi` (or click the button in Tab 6).
2. Open Power BI Desktop → Get Data → Text/CSV → load all 8 files from `powerbi/exports/`.
3. Follow the relationship diagram and DAX formulas in `powerbi/dax_measures.md`.
4. Verify numbers match the Copilot using `powerbi/kpi_queries.sql`.

## 6. Example Questions to Try
- *"What is the total revenue?"*
- *"Top 5 products by revenue in 2024"*
- *"Month over month revenue growth in 2024"*
- *"Revenue by warehouse and category in 2024"*
- *"Which supplier has the highest average delivery delay?"*
- *"Late delivery rate by supplier"*
- *"Stock quantity by warehouse"*
- *"Inventory value by category"*
- *"How is AOV calculated?"*
- *"How is late delivery rate calculated?"*
- *"What is the inventory policy for reorder points?"*
- *"Investigate why stockout risks are high and which suppliers to review"*
