# Unified Execution Accuracy Benchmark

| System                                                     |   Correct |   Total |   Accuracy % |   Avg Latency (ms) |
|:-----------------------------------------------------------|----------:|--------:|-------------:|-------------------:|
| Baseline (no semantic layer, no RAG)                       |         9 |      60 |           15 |               42.3 |
| Unified Copilot (semantic layer + hybrid RAG + guardrails) |        60 |      60 |          100 |               43.9 |

## Per-Question Breakdown

|   id | type          | question                                                               | baseline_correct   | copilot_correct   |   latency_ms | route         |
|-----:|:--------------|:-----------------------------------------------------------------------|:-------------------|:------------------|-------------:|:--------------|
|    1 | sql           | What is the total revenue?                                             | False              | True              |         24.2 | sql           |
|    2 | sql           | Total profit in 2024                                                   | False              | True              |         24.4 | sql           |
|    3 | sql           | How many orders were placed in 2023?                                   | False              | True              |         17.5 | sql           |
|    4 | sql           | What is the average order value?                                       | False              | True              |         32.6 | sql           |
|    5 | sql           | How many active customers do we have?                                  | False              | True              |         24.5 | sql           |
|    6 | sql           | Total units sold in 2024                                               | False              | True              |         23.5 | sql           |
|    7 | sql           | Revenue by category                                                    | False              | True              |         42.9 | sql           |
|    8 | sql           | Profit by category in 2023                                             | False              | True              |         43.6 | sql           |
|    9 | sql           | Revenue by region                                                      | False              | True              |         54.1 | sql           |
|   10 | sql           | Orders by payment method                                               | False              | True              |         55.3 | sql           |
|   11 | sql           | Top 5 products by revenue                                              | False              | True              |         51.1 | sql           |
|   12 | sql           | Top 3 cities by revenue in 2024                                        | False              | True              |         52   | sql           |
|   13 | sql           | Bottom 5 products by units sold                                        | False              | True              |         49.8 | sql           |
|   14 | sql           | Which category has the highest profit margin?                          | False              | True              |         45.7 | sql           |
|   15 | sql           | Which region has the lowest AOV?                                       | False              | True              |         61.1 | sql           |
|   16 | sql           | Monthly revenue trend                                                  | False              | True              |         58.9 | sql           |
|   17 | sql           | Monthly orders in 2024                                                 | False              | True              |         55.4 | sql           |
|   18 | sql           | Quarterly revenue                                                      | False              | True              |         69.7 | sql           |
|   19 | sql           | Yearly profit                                                          | False              | True              |         56.2 | sql           |
|   20 | sql           | Revenue for Electronics                                                | False              | True              |         11.3 | sql           |
|   21 | sql           | Revenue by month for Fashion                                           | False              | True              |         32.4 | sql           |
|   22 | sql           | Orders by segment in 2024                                              | False              | True              |         54.3 | sql           |
|   23 | sql           | Average order value by payment method                                  | False              | True              |         56   | sql           |
|   24 | sql           | Revenue in Q4 2024                                                     | False              | True              |         23.9 | sql           |
|   25 | sql           | Profit margin by region                                                | False              | True              |         56.8 | sql           |
|   26 | sql           | Number of customers by city                                            | False              | True              |         52.4 | sql           |
|   27 | sql           | Revenue for South region by category                                   | False              | True              |         33.6 | sql           |
|   28 | sql           | Top 3 categories by units sold in 2023                                 | False              | True              |         44.2 | sql           |
|   29 | sql           | Month over month revenue growth in 2024                                | False              | True              |         59   | sql           |
|   30 | sql           | Revenue and profit by category                                         | False              | True              |         48.3 | sql           |
|   31 | sql           | Revenue by region and category in 2024                                 | False              | True              |         55.3 | sql           |
|   32 | sql           | Which payment method has the most orders?                              | False              | True              |         56.1 | sql           |
|   33 | sql           | Top 5 customer segments by profit                                      | False              | True              |         52.2 | sql           |
|   34 | doc           | How is AOV calculated?                                                 | True               | True              |          1.6 | definition    |
|   35 | doc           | Define active customers                                                | True               | True              |          1.2 | definition    |
|   36 | sql           | Show me sales split by product category                                | False              | True              |         42.4 | sql           |
|   37 | sql           | What were our earnings per category during 2023?                       | False              | True              |         47.8 | sql           |
|   38 | sql           | Give me turnover across regions                                        | False              | True              |         50.9 | sql           |
|   39 | sql           | List the 5 best-selling items by sales value                           | False              | True              |         48.7 | sql           |
|   40 | sql           | Which areas have the weakest basket size?                              | False              | True              |         54.7 | sql           |
|   41 | sql           | How has revenue trended over time?                                     | False              | True              |         55.9 | sql           |
|   42 | sql           | Sales per quarter                                                      | False              | True              |         66.1 | sql           |
|   43 | sql           | What's our margin by area?                                             | False              | True              |         53.9 | sql           |
|   44 | sql           | Which payment type is used most often for orders?                      | False              | True              |         52   | sql           |
|   45 | sql           | Show sales by area and product category for 2024                       | False              | True              |         54.3 | sql           |
|   46 | sql           | Stock quantity by warehouse                                            | False              | True              |         26.5 | sql           |
|   47 | sql           | Inventory value by category                                            | False              | True              |         25.4 | sql           |
|   48 | sql           | Total inventory value                                                  | False              | True              |          7.3 | sql           |
|   49 | sql           | Which supplier has the highest average delivery delay?                 | False              | True              |         25.3 | sql           |
|   50 | sql           | Late delivery rate by supplier                                         | False              | True              |         25.6 | sql           |
|   51 | sql           | Total deliveries by warehouse                                          | True               | True              |         25.1 | sql           |
|   52 | sql           | Revenue by warehouse and category in 2024                              | False              | True              |         54.7 | sql           |
|   53 | sql           | Revenue by supplier                                                    | False              | True              |         54.5 | sql           |
|   54 | sql           | Top 5 suppliers by late deliveries                                     | False              | True              |         26   | sql           |
|   55 | doc           | How is late delivery rate calculated?                                  | True               | True              |          1.6 | definition    |
|   56 | policy        | What is the inventory policy for reorder points?                       | True               | True              |          1.3 | policy        |
|   57 | policy        | When should procurement escalate late suppliers under supplier policy? | True               | True              |          1.2 | policy        |
|   58 | policy        | What does the analytics governance policy say about read-only safety?  | True               | True              |          1.2 | policy        |
|   59 | investigation | Investigate why stockout risks are high and which suppliers to review  | True               | True              |        173.1 | investigation |
|   60 | investigation | Run an executive summary health check on inventory and suppliers       | True               | True              |        176.9 | investigation |
