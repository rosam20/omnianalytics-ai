# Analytics & AI Governance Policy

## Single Source of Truth
All KPI definitions (revenue, profit, profit margin, orders, AOV, active customers, stock value, late-delivery rate) are governed by `semantic_layer/semantic_layer.yaml`. Cancelled orders (`status <> 'cancelled'`) are always excluded from commercial KPIs so dashboard visuals, SQL copilot answers, and Power BI reports reconcile identically.

## Safety & Read-Only Execution
Natural-language queries are validated by the SQL guardrail before execution (single SELECT/WITH statement, table allow-list, blocked mutation keywords/functions, row limit cap of 1,000) and executed over a database-level read-only SQLite URI connection (`mode=ro` + `PRAGMA query_only=ON`).

## Grounding & Confidence Scoring
Every AI response passes through the Critic Agent, which verifies that numeric values cited in the narrative match the underlying query result or collected evidence. Results with empty rows, row truncation, NULL metrics, SQL self-correction retries, or ungrounded numbers receive reduced confidence scores and explicit warning flags.
