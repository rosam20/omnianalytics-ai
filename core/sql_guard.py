"""Unified defense-in-depth SQL safety validator.

Combines the strongest protections from both source projects:
1. Comment stripping + single-statement enforcement.
2. SELECT / WITH prefix requirement.
3. Forbidden DDL/DML/PRAGMA keyword check (outside string literals).
4. Blocked dangerous SQLite functions (load_extension, readfile, writefile).
5. Strict table allow-list across all 8 unified tables (with CTE tracking).
6. Automatic LIMIT enforcement & hard row cap.
"""

from __future__ import annotations

import re

from .config import ROW_LIMIT
from .database import TABLE_NAMES

ALLOWED_TABLES = set(TABLE_NAMES)

FORBIDDEN_KEYWORDS = {
    "insert",
    "update",
    "delete",
    "drop",
    "alter",
    "create",
    "replace",
    "truncate",
    "attach",
    "detach",
    "pragma",
    "vacuum",
    "reindex",
    "grant",
    "revoke",
    "trigger",
    "load_extension",
    "readfile",
    "writefile",
}

_COMMENT_BLOCK = re.compile(r"/\*.*?\*/", re.S)
_COMMENT_LINE = re.compile(r"--[^\n]*")
_STRING_LIT = re.compile(r"'(?:[^']|'')*'")
_START_SELECT = re.compile(r"(?is)^(select|with)\b")
_WORD = re.compile(r"[a-z_]+")
_CTE = re.compile(r"(?i)\b([a-z_]\w*)\s+as\s*\(")
_TABLE_REF = re.compile(r"(?i)\b(?:from|join)\s+([a-zA-Z_]\w*)")
_UNSAFE_FN = re.compile(r"\b(load_extension|readfile|writefile)\s*\(", re.I)
_TRAILING_LIMIT = re.compile(r"(?is)\blimit\s+(\d+)\s*$")


class UnsafeSQLError(ValueError):
    """Raised when a query violates read-only SQL safety rules."""


def _strip_comments(sql: str) -> str:
    return _COMMENT_LINE.sub(" ", _COMMENT_BLOCK.sub(" ", sql))


def validate_sql(sql: str, row_limit: int = ROW_LIMIT) -> str:
    """Validate SQL and return a safe copy with an enforced row cap."""
    if not isinstance(sql, str) or not sql.strip():
        raise UnsafeSQLError("Empty SQL query.")

    clean = _strip_comments(sql).strip().rstrip(";").strip()
    if not clean:
        raise UnsafeSQLError("Empty SQL query after stripping comments.")
    if ";" in clean:
        raise UnsafeSQLError("Multiple SQL statements are not allowed.")
    if not _START_SELECT.match(clean):
        raise UnsafeSQLError("Only SELECT or WITH queries are allowed.")

    no_strings = _STRING_LIT.sub("''", clean)

    if _UNSAFE_FN.search(no_strings):
        raise UnsafeSQLError("Potentially unsafe SQL function detected.")

    words = set(_WORD.findall(no_strings.lower()))
    bad = words & FORBIDDEN_KEYWORDS
    if bad:
        raise UnsafeSQLError(f"Forbidden keyword(s): {', '.join(sorted(bad))}")

    ctes = {m.lower() for m in _CTE.findall(no_strings)}
    for tbl in _TABLE_REF.findall(no_strings):
        if tbl.lower() not in (ALLOWED_TABLES | ctes):
            raise UnsafeSQLError(f"Table not allowed: {tbl}")

    m = _TRAILING_LIMIT.search(clean)
    if m:
        if int(m.group(1)) > row_limit:
            clean = clean[: m.start()] + f"LIMIT {row_limit}"
    else:
        clean += f"\nLIMIT {row_limit}"
    return clean
