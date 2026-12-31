"""Deterministic enterprise data generator uniting Commerce + Supply Chain.

Generates one reproducible, fully linked 8-table SQLite database:
  - 600 customers (5 regions, 15 cities, 3 segments)
  - 12 suppliers (with realistic lead times & reliability tiers)
  - 4 regional fulfillment warehouses
  - 40 products across 8 categories (linked to suppliers, with cost/price/reorder_level)
  - 160 inventory rows (product x warehouse, with intentional low-stock & overstock cases)
  - 8,000 orders across 2023-2024 (with seasonality, growth trend, returns, cancellations)
  - ~13,000+ order_items (net unit_price with realistic discounts)
  - 480 supplier deliveries (suppliers 03 and 08 intentionally unreliable for demo insights)
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .config import DB_PATH
from .database import SCHEMA_DDL, get_write_connection

SEED = 42

CITY_REGION = {
    "Chennai": "South",
    "Bengaluru": "South",
    "Hyderabad": "South",
    "Kochi": "South",
    "Mumbai": "West",
    "Pune": "West",
    "Ahmedabad": "West",
    "Delhi": "North",
    "Chandigarh": "North",
    "Jaipur": "North",
    "Kolkata": "East",
    "Bhubaneswar": "East",
    "Patna": "East",
    "Bhopal": "Central",
    "Nagpur": "Central",
}

REGION_WAREHOUSE = {
    "North": 1,
    "South": 2,
    "East": 3,
    "West": 4,
    "Central": 4,
}

CATALOGUE = {
    "Electronics": (
        (1500, 40000),
        ["Wireless Earbuds", "Smart Watch", "Bluetooth Speaker", "Power Bank", "Laptop Stand"],
    ),
    "Fashion": (
        (400, 4000),
        ["Running Shoes", "Denim Jacket", "Cotton T-Shirt", "Leather Wallet", "Sunglasses"],
    ),
    "Home & Kitchen": (
        (300, 9000),
        ["Air Fryer", "Mixer Grinder", "Bed Sheet Set", "Cookware Set", "Table Lamp"],
    ),
    "Beauty": (
        (150, 2500),
        ["Face Serum", "Sunscreen", "Hair Dryer", "Perfume", "Lip Balm"],
    ),
    "Sports": (
        (300, 6000),
        ["Yoga Mat", "Dumbbell Set", "Cricket Bat", "Football", "Gym Bag"],
    ),
    "Books": (
        (120, 900),
        ["Data Science Handbook", "Python Crash Course", "SQL Cookbook", "AI Fundamentals", "Business Strategy"],
    ),
    "Grocery": (
        (60, 1200),
        ["Basmati Rice", "Green Tea", "Almonds", "Olive Oil", "Protein Bars"],
    ),
    "Toys": (
        (200, 3000),
        ["Lego Set", "RC Car", "Board Game", "Puzzle", "Art Kit"],
    ),
}

CAT_POPULARITY = {
    "Electronics": 0.18,
    "Fashion": 0.22,
    "Home & Kitchen": 0.14,
    "Beauty": 0.12,
    "Sports": 0.08,
    "Books": 0.08,
    "Grocery": 0.12,
    "Toys": 0.06,
}


def generate_data(
    db_path: Path | str | None = None,
    seed: int = SEED,
    n_customers: int = 600,
    n_orders: int = 8000,
    n_deliveries: int = 480,
) -> dict[str, int]:
    """Generate the complete unified database and return row counts per table."""
    target = Path(db_path) if db_path is not None else DB_PATH
    rng = np.random.default_rng(seed)

    # 1. Customers
    cities = list(CITY_REGION)
    cust_city = rng.choice(cities, n_customers)
    cust_region = [CITY_REGION[c] for c in cust_city]
    customers = pd.DataFrame(
        {
            "customer_id": np.arange(1, n_customers + 1),
            "name": [f"Customer {i:04d}" for i in range(1, n_customers + 1)],
            "city": cust_city,
            "region": cust_region,
            "segment": rng.choice(
                ["Consumer", "Corporate", "Home Office"], n_customers, p=[0.6, 0.25, 0.15]
            ),
            "signup_date": (
                pd.Timestamp("2022-01-01")
                + pd.to_timedelta(rng.integers(0, 900, n_customers), "D")
            ).strftime("%Y-%m-%d"),
        }
    )

    # 2. Warehouses
    wh_regions = ["North", "South", "East", "West"]
    warehouses = pd.DataFrame(
        {
            "warehouse_id": [1, 2, 3, 4],
            "warehouse_name": [f"Warehouse {r}" for r in wh_regions],
            "region": wh_regions,
            "capacity_units": [1800, 2200, 1500, 2400],
        }
    )

    # 3. Suppliers (suppliers 3 & 8 deliberately exhibit lower reliability)
    supplier_rows = []
    for sid in range(1, 13):
        tier = "At Risk" if sid in (3, 8) else ("Strategic" if sid in (1, 2, 5, 10) else "Standard")
        supplier_rows.append(
            (sid, f"Supplier {sid:02d}", wh_regions[(sid - 1) % 4], int(rng.integers(3, 14)), tier)
        )
    suppliers = pd.DataFrame(
        supplier_rows,
        columns=["supplier_id", "supplier_name", "region", "lead_time_days", "reliability_tier"],
    )

    # 4. Products (linked to suppliers, with reorder thresholds)
    prod_rows = []
    pid = 1
    for cat, ((lo, hi), names) in CATALOGUE.items():
        for name in names:
            price = round(float(rng.uniform(lo, hi)), 2)
            cost = round(price * float(rng.uniform(0.55, 0.85)), 2)
            reorder = int(rng.integers(12, 40))
            supplier_id = int(((pid - 1) % 12) + 1)
            prod_rows.append((pid, name, cat, cost, price, reorder, supplier_id))
            pid += 1
    products = pd.DataFrame(
        prod_rows,
        columns=[
            "product_id",
            "product_name",
            "category",
            "cost",
            "price",
            "reorder_level",
            "supplier_id",
        ],
    )

    # 5. Orders (2023-2024 with growth trend & Nov/Dec festive seasonality)
    dates = pd.date_range("2023-01-01", "2024-12-31")
    t = np.arange(len(dates)) / len(dates)
    seasonal = np.where(dates.month.isin([11, 12]), 1.4, 1.0) * np.where(
        dates.month.isin([6, 7]), 0.85, 1.0
    )
    weights = seasonal * (1.0 + 0.5 * t)
    order_dates = rng.choice(dates, n_orders, p=weights / weights.sum())
    order_cust = rng.integers(1, n_customers + 1, n_orders)
    order_wh = np.array([REGION_WAREHOUSE[cust_region[cid - 1]] for cid in order_cust])
    status = rng.choice(["delivered", "returned", "cancelled"], n_orders, p=[0.88, 0.06, 0.06])
    delivery = np.clip(rng.normal(4.5, 1.8, n_orders).round(), 1, 12).astype(float)
    delivery[status == "cancelled"] = np.nan

    orders = (
        pd.DataFrame(
            {
                "order_id": np.arange(1, n_orders + 1),
                "customer_id": order_cust,
                "warehouse_id": order_wh,
                "order_date": pd.to_datetime(order_dates).strftime("%Y-%m-%d"),
                "status": status,
                "payment_method": rng.choice(
                    ["UPI", "Credit Card", "Debit Card", "Net Banking", "COD"],
                    n_orders,
                    p=[0.40, 0.20, 0.15, 0.10, 0.15],
                ),
                "delivery_days": delivery,
            }
        )
        .sort_values("order_date")
        .reset_index(drop=True)
    )
    orders["order_id"] = np.arange(1, n_orders + 1)

    # 6. Order Items
    n_items = rng.choice([1, 2, 3, 4], n_orders, p=[0.55, 0.28, 0.12, 0.05])
    item_order = np.repeat(orders["order_id"].to_numpy(), n_items)
    prod_w = np.array(
        [CAT_POPULARITY[c] / (products["category"] == c).sum() for c in products["category"]]
    )
    prod_ids = rng.choice(products["product_id"], len(item_order), p=prod_w / prod_w.sum())
    list_price = products.set_index("product_id").loc[prod_ids, "price"].to_numpy()
    order_items = pd.DataFrame(
        {
            "item_id": np.arange(1, len(item_order) + 1),
            "order_id": item_order,
            "product_id": prod_ids,
            "quantity": rng.choice([1, 2, 3], len(item_order), p=[0.70, 0.20, 0.10]),
            "unit_price": (list_price * rng.uniform(0.90, 1.00, len(item_order))).round(2),
        }
    )

    # 7. Inventory (product x warehouse snapshot as of max order_date)
    snapshot_date = str(orders["order_date"].max())
    inv_rows = []
    inv_id = 1
    for p in products.itertuples(index=False):
        for wid in warehouses["warehouse_id"]:
            base = int(rng.integers(15, 130))
            if (p.product_id + wid) % 11 == 0:
                base = int(rng.integers(0, max(5, p.reorder_level - 4)))
            elif (p.product_id + wid) % 13 == 0:
                base = int(rng.integers(p.reorder_level * 4 + 25, p.reorder_level * 6 + 60))
            inv_rows.append((inv_id, int(p.product_id), int(wid), base, snapshot_date))
            inv_id += 1
    inventory = pd.DataFrame(
        inv_rows,
        columns=["inventory_id", "product_id", "warehouse_id", "stock_quantity", "last_updated"],
    )

    # 8. Deliveries (covering 2023-2024 aligned with order dates)
    deliv_dates = pd.to_datetime(rng.choice(dates, n_deliveries))
    deliv_sup = rng.integers(1, 13, n_deliveries)
    deliv_wh = rng.integers(1, 5, n_deliveries)
    delays = rng.integers(-1, 5, n_deliveries)
    at_risk_mask = np.isin(deliv_sup, [3, 8])
    delays[at_risk_mask] += rng.integers(3, 9, int(at_risk_mask.sum()))
    actual_dates = deliv_dates + pd.to_timedelta(delays, "D")
    deliveries = pd.DataFrame(
        {
            "delivery_id": np.arange(1, n_deliveries + 1),
            "supplier_id": deliv_sup,
            "warehouse_id": deliv_wh,
            "expected_date": deliv_dates.strftime("%Y-%m-%d"),
            "actual_date": actual_dates.strftime("%Y-%m-%d"),
            "quantity": rng.integers(25, 260, n_deliveries),
        }
    )

    # Atomic replace inside WAL connection
    target.parent.mkdir(parents=True, exist_ok=True)
    with get_write_connection(target) as conn:
        conn.executescript(SCHEMA_DDL)
        conn.execute("PRAGMA foreign_keys = OFF")
        for tbl in (
            "deliveries",
            "order_items",
            "orders",
            "inventory",
            "products",
            "warehouses",
            "suppliers",
            "customers",
        ):
            conn.execute(f"DELETE FROM {tbl}")
        conn.execute("PRAGMA foreign_keys = ON")

        customers.to_sql("customers", conn, if_exists="append", index=False)
        suppliers.to_sql("suppliers", conn, if_exists="append", index=False)
        warehouses.to_sql("warehouses", conn, if_exists="append", index=False)
        products.to_sql("products", conn, if_exists="append", index=False)
        inventory.to_sql("inventory", conn, if_exists="append", index=False)
        orders.to_sql("orders", conn, if_exists="append", index=False)
        order_items.to_sql("order_items", conn, if_exists="append", index=False)
        deliveries.to_sql("deliveries", conn, if_exists="append", index=False)
        conn.execute("ANALYZE")
        conn.commit()

    return {
        "customers": len(customers),
        "suppliers": len(suppliers),
        "warehouses": len(warehouses),
        "products": len(products),
        "inventory": len(inventory),
        "orders": len(orders),
        "order_items": len(order_items),
        "deliveries": len(deliveries),
    }


if __name__ == "__main__":
    counts = generate_data()
    print(f"Unified database generated at {DB_PATH}:")
    for name, cnt in counts.items():
        print(f"  {name:14s}: {cnt:,} rows")
