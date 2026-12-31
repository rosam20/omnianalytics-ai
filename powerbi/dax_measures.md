# Unified Power BI Data Model & DAX Measures

1. Export all 8 tables:
   ```bash
   python -m core.export_powerbi
   ```
2. Import CSVs from `powerbi/exports/` into Power BI Desktop.
3. Configure single-direction one-to-many relationships:
   - `customers[customer_id]` → `orders[customer_id]`
   - `warehouses[warehouse_id]` → `orders[warehouse_id]`
   - `warehouses[warehouse_id]` → `inventory[warehouse_id]`
   - `warehouses[warehouse_id]` → `deliveries[warehouse_id]`
   - `orders[order_id]` → `order_items[order_id]`
   - `products[product_id]` → `order_items[product_id]`
   - `products[product_id]` → `inventory[product_id]`
   - `suppliers[supplier_id]` → `products[supplier_id]`
   - `suppliers[supplier_id]` → `deliveries[supplier_id]`
4. Create a Date table and relate it to `orders[order_date]`.

## Core DAX Measures (matching `semantic_layer/semantic_layer.yaml`)

```dax
Line Revenue = SUMX ( order_items, order_items[quantity] * order_items[unit_price] )

Revenue = CALCULATE ( [Line Revenue], orders[status] <> "cancelled" )

Profit =
CALCULATE (
    SUMX (
        order_items,
        order_items[quantity] * ( order_items[unit_price] - RELATED ( products[cost] ) )
    ),
    orders[status] <> "cancelled"
)

Profit Margin % = DIVIDE ( [Profit], [Revenue] ) * 100

Orders = CALCULATE ( DISTINCTCOUNT ( orders[order_id] ), orders[status] <> "cancelled" )

AOV = DIVIDE ( [Revenue], [Orders] )

Active Customers = CALCULATE ( DISTINCTCOUNT ( orders[customer_id] ), orders[status] <> "cancelled" )

Revenue MoM % =
VAR prev = CALCULATE ( [Revenue], DATEADD ( 'Date'[Date], -1, MONTH ) )
RETURN DIVIDE ( [Revenue] - prev, prev ) * 100

-- Supply Chain Measures
Inventory Units = SUM ( inventory[stock_quantity] )

Inventory Value = SUMX ( inventory, inventory[stock_quantity] * RELATED ( products[cost] ) )

Total Deliveries = COUNTROWS ( deliveries )

Late Deliveries =
CALCULATE (
    COUNTROWS ( deliveries ),
    FILTER ( deliveries, deliveries[actual_date] > deliveries[expected_date] )
)

Late Delivery Rate % = DIVIDE ( [Late Deliveries], [Total Deliveries] ) * 100
```
