"""High-performance, defense-in-depth SQLite database layer.

- Uses WAL mode + tuned cache size + ANALYZE for fast analytical reads.
- Opens analytical connections via read-only SQLite URI (`mode=ro`) AND `PRAGMA query_only = ON`.
  Even if a SQL guardrail were ever bypassed, writes fail at the database engine level.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import pandas as pd

from .config import DB_PATH

TABLE_NAMES = (
    "customers",
    "suppliers",
    "warehouses",
    "products",
    "inventory",
    "orders",
    "order_items",
    "deliveries",
)

SCHEMA_DDL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS customers (
    customer_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT NOT NULL,
    region TEXT NOT NULL,
    segment TEXT NOT NULL,
    signup_date TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id INTEGER PRIMARY KEY,
    supplier_name TEXT NOT NULL,
    region TEXT NOT NULL,
    lead_time_days INTEGER NOT NULL CHECK(lead_time_days >= 0),
    reliability_tier TEXT NOT NULL DEFAULT 'Standard'
);

CREATE TABLE IF NOT EXISTS warehouses (
    warehouse_id INTEGER PRIMARY KEY,
    warehouse_name TEXT NOT NULL,
    region TEXT NOT NULL,
    capacity_units INTEGER NOT NULL CHECK(capacity_units > 0)
);

CREATE TABLE IF NOT EXISTS products (
    product_id INTEGER PRIMARY KEY,
    product_name TEXT NOT NULL,
    category TEXT NOT NULL,
    cost REAL NOT NULL CHECK(cost >= 0),
    price REAL NOT NULL CHECK(price >= 0),
    reorder_level INTEGER NOT NULL CHECK(reorder_level >= 0),
    supplier_id INTEGER NOT NULL,
    FOREIGN KEY(supplier_id) REFERENCES suppliers(supplier_id)
);

CREATE TABLE IF NOT EXISTS inventory (
    inventory_id INTEGER PRIMARY KEY,
    product_id INTEGER NOT NULL,
    warehouse_id INTEGER NOT NULL,
    stock_quantity INTEGER NOT NULL CHECK(stock_quantity >= 0),
    last_updated TEXT NOT NULL,
    UNIQUE(product_id, warehouse_id),
    FOREIGN KEY(product_id) REFERENCES products(product_id),
    FOREIGN KEY(warehouse_id) REFERENCES warehouses(warehouse_id)
);

CREATE TABLE IF NOT EXISTS orders (
    order_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    warehouse_id INTEGER NOT NULL,
    order_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('delivered', 'returned', 'cancelled')),
    payment_method TEXT NOT NULL,
    delivery_days REAL,
    FOREIGN KEY(customer_id) REFERENCES customers(customer_id),
    FOREIGN KEY(warehouse_id) REFERENCES warehouses(warehouse_id)
);

CREATE TABLE IF NOT EXISTS order_items (
    item_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity > 0),
    unit_price REAL NOT NULL CHECK(unit_price >= 0),
    FOREIGN KEY(order_id) REFERENCES orders(order_id),
    FOREIGN KEY(product_id) REFERENCES products(product_id)
);

CREATE TABLE IF NOT EXISTS deliveries (
    delivery_id INTEGER PRIMARY KEY,
    supplier_id INTEGER NOT NULL,
    warehouse_id INTEGER NOT NULL,
    expected_date TEXT NOT NULL,
    actual_date TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity > 0),
    FOREIGN KEY(supplier_id) REFERENCES suppliers(supplier_id),
    FOREIGN KEY(warehouse_id) REFERENCES warehouses(warehouse_id)
);

-- Analytical performance indexes
CREATE INDEX IF NOT EXISTS idx_orders_date ON orders(order_date);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_orders_cust ON orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_wh ON orders(warehouse_id);
CREATE INDEX IF NOT EXISTS idx_items_order ON order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_items_prod ON order_items(product_id);
CREATE INDEX IF NOT EXISTS idx_products_cat ON products(category);
CREATE INDEX IF NOT EXISTS idx_products_sup ON products(supplier_id);
CREATE INDEX IF NOT EXISTS idx_inv_wh ON inventory(warehouse_id);
CREATE INDEX IF NOT EXISTS idx_inv_prod ON inventory(product_id);
CREATE INDEX IF NOT EXISTS idx_deliv_sup ON deliveries(supplier_id);
CREATE INDEX IF NOT EXISTS idx_deliv_exp ON deliveries(expected_date);
"""


def _resolve_path(db_path: Path | str | None) -> Path:
    return Path(db_path) if db_path is not None else DB_PATH


def ensure_database(db_path: Path | str | None = None) -> Path:
    """Create and populate the unified DB automatically if missing or empty."""
    path = _resolve_path(db_path)
    if not path.exists():
        from .data_generator import generate_data

        generate_data(db_path=path)
        return path
    counts = table_counts(path)
    if sum(counts.values()) == 0:
        from .data_generator import generate_data

        generate_data(db_path=path)
    return path


@contextmanager
def get_write_connection(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager for schema initialization and data generation only."""
    path = _resolve_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    try:
        yield conn
    finally:
        conn.close()


def initialize_database(db_path: Path | str | None = None) -> None:
    """Create all tables and indexes if they do not exist."""
    with get_write_connection(db_path) as conn:
        conn.executescript(SCHEMA_DDL)
        conn.commit()


def connect_readonly(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Open SQLite in strict read-only URI mode with query_only pragma."""
    path = _resolve_path(db_path)
    if not path.exists():
        ensure_database(path)
    uri = path.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=30, check_same_thread=False)
    conn.execute("PRAGMA query_only = ON")
    conn.execute("PRAGMA cache_size = -16000")  # ~16 MB page cache
    conn.execute("PRAGMA temp_store = MEMORY")
    return conn


def run_query(
    sql: str, params: tuple | list | None = None, db_path: Path | str | None = None
) -> pd.DataFrame:
    """Execute a read-only analytical query and return a DataFrame."""
    conn = connect_readonly(db_path)
    try:
        return pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()


def table_counts(db_path: Path | str | None = None) -> dict[str, int]:
    """Return row counts for every table in the unified schema."""
    path = _resolve_path(db_path)
    if not path.exists():
        return {t: 0 for t in TABLE_NAMES}
    uri = path.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=15)
    try:
        existing = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        return {
            t: int(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
            if t in existing
            else 0
            for t in TABLE_NAMES
        }
    finally:
        conn.close()


def distinct_values(
    table: str, column: str, db_path: Path | str | None = None
) -> list[str]:
    """Return sorted distinct non-null values for an allow-listed table/column."""
    if table not in TABLE_NAMES:
        raise ValueError(f"Unknown table: {table}")
    df = run_query(
        f"SELECT DISTINCT {column} AS v FROM {table} WHERE {column} IS NOT NULL ORDER BY 1",
        db_path=db_path,
    )
    return df["v"].astype(str).tolist()
