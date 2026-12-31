-- Reconciliation queries matching semantic_layer/semantic_layer.yaml

-- 1. Monthly Commerce KPIs
SELECT strftime('%Y-%m', o.order_date) AS month,
       ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue,
       ROUND(SUM(oi.quantity * (oi.unit_price - p.cost)), 2) AS profit,
       COUNT(DISTINCT o.order_id) AS orders,
       ROUND(SUM(oi.quantity * oi.unit_price) * 1.0 / COUNT(DISTINCT o.order_id), 2) AS aov
FROM orders o
JOIN order_items oi ON oi.order_id = o.order_id
JOIN products p ON p.product_id = oi.product_id
WHERE o.status <> 'cancelled'
GROUP BY 1
ORDER BY 1;

-- 2. Supplier Delivery Reliability
SELECT s.supplier_name,
       s.region,
       COUNT(d.delivery_id) AS deliveries,
       ROUND(AVG(julianday(d.actual_date) - julianday(d.expected_date)), 2) AS avg_delay_days,
       ROUND(SUM(CASE WHEN julianday(d.actual_date) > julianday(d.expected_date) THEN 1 ELSE 0 END) * 100.0 / COUNT(d.delivery_id), 1) AS late_delivery_rate
FROM suppliers s
LEFT JOIN deliveries d ON d.supplier_id = s.supplier_id
GROUP BY 1, 2
ORDER BY avg_delay_days DESC;

-- 3. Cross-Domain: Revenue by Warehouse & Category
SELECT w.warehouse_name,
       p.category,
       ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue
FROM orders o
JOIN order_items oi ON oi.order_id = o.order_id
JOIN products p ON p.product_id = oi.product_id
JOIN warehouses w ON w.warehouse_id = o.warehouse_id
WHERE o.status <> 'cancelled'
GROUP BY 1, 2
ORDER BY revenue DESC;
