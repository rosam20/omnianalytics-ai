"""Fast, cached hybrid VectorStore for both Semantic Layer & Policy Knowledge Base.

Performance optimization over original supply_chain_intelligence:
- Policy markdown files are loaded, chunked, and vectorized ONCE at initialization
  instead of re-reading and re-fitting TF-IDF on every query.
- Optional ChromaDB + sentence-transformers backend when USE_CHROMA=true and extras installed.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .config import KNOWLEDGE_DIR, RAG_EMBEDDING_MODEL, RAG_PERSIST_DIR, USE_CHROMA


def load_policy_documents(knowledge_dir: Path = KNOWLEDGE_DIR) -> list[dict]:
    """Load markdown policy files and split them into heading-aware chunks."""
    chunks: list[dict] = []
    if not knowledge_dir.exists():
        return chunks
    for path in sorted(knowledge_dir.glob("*.md")):
        raw = path.read_text(encoding="utf-8").strip()
        if not raw:
            continue
        sections = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
        for idx, section in enumerate(sections):
            clean = section.replace("\n", " ").strip()
            chunks.append(
                {
                    "id": f"policy:{path.stem}:{idx}",
                    "type": "policy",
                    "name": path.stem,
                    "source": path.name,
                    "text": clean,
                }
            )
    return chunks


class VectorStore:
    """In-memory TF-IDF cosine store with optional ChromaDB dense embedding backend."""

    def __init__(self, use_chroma: bool = USE_CHROMA):
        self.use_chroma = use_chroma
        self.vec = TfidfVectorizer(
            ngram_range=(1, 2), sublinear_tf=True, stop_words="english"
        )
        self.docs: list[dict] = []
        self.matrix = None
        self._chroma_collection = None
        self._st_model = None

    def add(self, docs: list[dict]) -> "VectorStore":
        self.docs = list(docs)
        if not self.docs:
            self.matrix = None
            return self

        self.matrix = self.vec.fit_transform([d["text"] for d in self.docs])

        if self.use_chroma:
            try:
                import chromadb
                from sentence_transformers import SentenceTransformer

                RAG_PERSIST_DIR.mkdir(parents=True, exist_ok=True)
                self._st_model = SentenceTransformer(RAG_EMBEDDING_MODEL)
                client = chromadb.PersistentClient(path=str(RAG_PERSIST_DIR))
                col = client.get_or_create_collection("unified_analytics_kb")
                embeddings = self._st_model.encode(
                    [d["text"] for d in self.docs], normalize_embeddings=True
                ).tolist()
                col.upsert(
                    ids=[d["id"] for d in self.docs],
                    documents=[d["text"] for d in self.docs],
                    metadatas=[
                        {
                            "type": d.get("type", "doc"),
                            "name": d.get("name", ""),
                            "source": d.get("source", "unknown"),
                        }
                        for d in self.docs
                    ],
                    embeddings=embeddings,
                )
                self._chroma_collection = col
            except Exception:
                # Gracefully remain on cached TF-IDF index
                self._chroma_collection = None
                self._st_model = None
        return self

    def search(
        self,
        query: str,
        k: int = 5,
        doc_types: set[str] | None = None,
    ) -> list[dict]:
        if not query or not self.docs:
            return []

        if self._chroma_collection is not None and self._st_model is not None:
            try:
                where = {"type": {"$in": list(doc_types)}} if doc_types else None
                q_emb = self._st_model.encode(
                    [query], normalize_embeddings=True
                ).tolist()[0]
                res = self._chroma_collection.query(
                    query_embeddings=[q_emb],
                    n_results=min(k, len(self.docs)),
                    where=where,
                )
                return [
                    {
                        "id": doc_id,
                        "type": meta.get("type", "doc"),
                        "name": meta.get("name", ""),
                        "source": meta.get("source", "unknown"),
                        "text": text,
                        "score": round(float(1.0 - dist), 4),
                    }
                    for doc_id, text, meta, dist in zip(
                        res["ids"][0],
                        res["documents"][0],
                        res["metadatas"][0],
                        res["distances"][0],
                    )
                ]
            except Exception:
                pass

        if self.matrix is None:
            return []
        q_vec = self.vec.transform([query])
        scores = (self.matrix @ q_vec.T).toarray().ravel()
        order = np.argsort(-scores)
        results: list[dict] = []
        for idx in order:
            sc = float(scores[idx])
            if sc <= 0:
                break
            doc = self.docs[int(idx)]
            if doc_types and doc.get("type") not in doc_types:
                continue
            results.append({**doc, "score": round(sc, 4)})
            if len(results) >= k:
                break
        return results
