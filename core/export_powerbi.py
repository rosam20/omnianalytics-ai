"""Export all 8 unified star-schema tables to CSV for Power BI ingestion."""

from __future__ import annotations

from pathlib import Path

from .config import POWERBI_EXPORT_DIR
from .database import TABLE_NAMES, run_query


def export_all_csv(out_dir: Path = POWERBI_EXPORT_DIR) -> dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    for table in TABLE_NAMES:
        df = run_query(f"SELECT * FROM {table}")
        df.to_csv(out_dir / f"{table}.csv", index=False)
        counts[table] = len(df)
    return counts


if __name__ == "__main__":
    exported = export_all_csv()
    print(f"Exported {len(exported)} tables to {POWERBI_EXPORT_DIR}:")
    for tbl, cnt in exported.items():
        print(f"  {tbl:14s}: {cnt:,} rows")
