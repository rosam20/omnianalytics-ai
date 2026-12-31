"""Initialize or regenerate the unified 8-table enterprise SQLite database."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.config import DB_PATH
from core.data_generator import generate_data

if __name__ == "__main__":
    counts = generate_data()
    print(f"Database ready at {DB_PATH}")
    for table, count in counts.items():
        print(f"  {table:14s}: {count:,} rows")
