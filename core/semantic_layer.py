"""Loads the unified semantic layer YAML and converts entries into RAG documents."""

from __future__ import annotations

from pathlib import Path

import yaml

from .config import SEMANTIC_PATH


class SemanticLayer:
    def __init__(self, path: Path = SEMANTIC_PATH):
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        self.domains: dict = raw.get("domains", {})
        self.base_from: str = raw["base_from"].strip()
        self.base_filter: str = raw["base_filter"].strip()
        self.tables: dict = raw["tables"]
        self.metrics: dict = raw["metrics"]
        self.dimensions: dict = raw["dimensions"]

    def domain_sql(self, domain: str) -> tuple[str, str]:
        d = self.domains.get(domain) or self.domains["commerce"]
        return d["base_from"].strip(), d["base_filter"].strip()

    def dim_sql(self, dim_name: str, domain: str = "commerce") -> str:
        dim = self.dimensions[dim_name]
        by_dom = dim.get("sql_by_domain")
        if by_dom and domain in by_dom:
            return by_dom[domain]
        return dim["sql"]

    def supports_dim(self, dim_name: str, domain: str) -> bool:
        dim = self.dimensions.get(dim_name)
        if not dim:
            return False
        allowed = dim.get("domains")
        return True if not allowed else domain in allowed

    def is_time_dim(self, dim_name: str) -> bool:
        return dim_name in self.dimensions and self.dimensions[dim_name].get("kind") == "time"

    def documents(self) -> list[dict]:
        """Convert tables, metrics, and dimensions into structured retrievable docs."""
        docs: list[dict] = []
        for name, t in self.tables.items():
            cols = "; ".join(f"{c}: {d}" for c, d in t["columns"].items())
            docs.append(
                {
                    "id": f"table:{name}",
                    "type": "table",
                    "name": name,
                    "source": "semantic_layer.yaml",
                    "text": f"table {name}. {t['description']} Columns: {cols}",
                }
            )
        for name, m in self.metrics.items():
            syn = ", ".join(m.get("synonyms", []))
            dom = m.get("domain", "commerce")
            docs.append(
                {
                    "id": f"metric:{name}",
                    "type": "metric",
                    "name": name,
                    "domain": dom,
                    "source": "semantic_layer.yaml",
                    "text": (
                        f"metric {name.replace('_', ' ')} ({dom}). {m['description']} "
                        f"Also called: {syn}. SQL: {m['sql']}"
                    ),
                }
            )
        for name, d in self.dimensions.items():
            syn = ", ".join(d.get("synonyms", []))
            docs.append(
                {
                    "id": f"dimension:{name}",
                    "type": "dimension",
                    "name": name,
                    "source": "semantic_layer.yaml",
                    "text": (
                        f"dimension {name.replace('_', ' ')}. {d['description']}. "
                        f"Also called: {syn}. SQL: {d['sql']}"
                    ),
                }
            )
        return docs
