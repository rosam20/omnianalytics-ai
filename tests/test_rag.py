"""Tests for unified Semantic Layer + Policy Hybrid RAG."""

from core.agents import SchemaRAGAgent
from core.semantic_layer import SemanticLayer
from core.vector_store import load_policy_documents


def test_semantic_layer_contains_all_domains():
    sem = SemanticLayer()
    assert set(sem.domains) == {"commerce", "inventory", "deliveries"}
    assert "revenue" in sem.metrics
    assert "stock_quantity" in sem.metrics
    assert "late_delivery_rate" in sem.metrics
    assert "warehouse" in sem.dimensions
    assert "supplier" in sem.dimensions


def test_policy_documents_loaded():
    chunks = load_policy_documents()
    assert len(chunks) >= 6
    sources = {c["source"] for c in chunks}
    assert "inventory_policy.md" in sources
    assert "supplier_policy.md" in sources
    assert "analytics_governance.md" in sources


def test_rag_retrieves_definitions_and_policies():
    rag = SchemaRAGAgent(SemanticLayer())
    def_hits = rag.retrieve("average order value formula", k=3, doc_types={"metric"})
    assert def_hits and def_hits[0]["name"] == "aov"

    pol_hits = rag.retrieve("reorder point lead time coverage", k=3, doc_types={"policy"})
    assert pol_hits and pol_hits[0]["source"] == "inventory_policy.md"

    sup_hits = rag.retrieve("late deliveries procurement escalation", k=3, doc_types={"policy"})
    assert sup_hits and sup_hits[0]["source"] == "supplier_policy.md"
