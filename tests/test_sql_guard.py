"""Tests for the unified SQL defense-in-depth guardrail."""

import pytest

from core.sql_guard import UnsafeSQLError, validate_sql


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "   /* comment only */  ",
        "DROP TABLE orders",
        "DELETE FROM orders",
        "UPDATE products SET price = 0",
        "INSERT INTO suppliers VALUES (99, 'X', 'North', 5, 'Standard')",
        "SELECT 1; DROP TABLE orders",
        "PRAGMA table_info(orders)",
        "ATTACH DATABASE 'evil.db' AS evil",
        "SELECT * FROM sqlite_master",
        "SELECT * FROM secret_table",
        "SELECT load_extension('evil')",
        "SELECT readfile('/etc/passwd')",
        "/* stealth */ DELETE FROM inventory",
    ],
)
def test_blocks_unsafe_queries(sql):
    with pytest.raises(UnsafeSQLError):
        validate_sql(sql)


def test_enforces_and_caps_row_limit():
    assert validate_sql("SELECT * FROM orders").endswith("LIMIT 1000")
    assert validate_sql("SELECT * FROM orders LIMIT 5000").endswith("LIMIT 1000")
    assert validate_sql("SELECT * FROM orders LIMIT 25").endswith("LIMIT 25")


def test_allows_cte_and_safe_string_literals():
    sql = "WITH m AS (SELECT status FROM orders WHERE status = 'delete') SELECT * FROM m"
    out = validate_sql(sql)
    assert out.startswith("WITH") and out.endswith("LIMIT 1000")


def test_allows_all_unified_tables():
    for tbl in (
        "customers",
        "suppliers",
        "warehouses",
        "products",
        "inventory",
        "orders",
        "order_items",
        "deliveries",
    ):
        assert validate_sql(f"SELECT COUNT(*) FROM {tbl}").startswith("SELECT")
