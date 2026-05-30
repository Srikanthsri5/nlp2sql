"""Schema retrieval over 800+ tables.

Performs a simple semantic search using FAISS:
1. Embeds each table's name, description, and columns.
2. Cosine similarity search using the FAISS index finds the Top-K tables.
3. Automatically pulls in direct foreign-key neighbor tables so they are whitelisted for SQL joins.
"""
from __future__ import annotations

import json
import os
from collections import defaultdict

import faiss
import numpy as np

from app.config import settings
from app.core.exceptions import RetrievalError
from app.core.logging_config import get_logger
from app.services.embeddings import get_embedding_provider

log = get_logger(__name__)


class SchemaRetriever:
    def __init__(self) -> None:
        self.tables: list[dict] = []
        self.by_name: dict[str, dict] = {}
        self.index: faiss.Index | None = None
        self.embedder = get_embedding_provider()
        self.join_graph: dict[str, set[str]] = defaultdict(set)

    # -- lifecycle ----------------------------------------------------------
    def load(self) -> None:
        path = settings.schema_catalog_path
        if not os.path.exists(path):
            raise RetrievalError(f"Schema catalog not found at {path}. Run generate_schema_catalog.")
        with open(path) as f:
            catalog = json.load(f)
        self.tables = catalog["tables"]
        self.by_name = {t["name"]: t for t in self.tables}
        self._build_join_graph()
        self._build_index()
        log.info("Loaded %d tables; FAISS index built (backend=%s).",
                 len(self.tables), self.embedder.backend)

    def _table_document(self, t: dict) -> str:
        cols = ", ".join(f"{c['name']} ({c.get('description', '')})" for c in t["columns"])
        return (f"table {t['name']}. domain {t['domain']}. {t['description']} "
                f"columns: {cols}")

    def _build_join_graph(self) -> None:
        self.join_graph = defaultdict(set)
        for t in self.tables:
            for col in t["columns"]:
                if "fk" in col:
                    ref_table = col["fk"].split(".")[0]
                    self.join_graph[t["name"]].add(ref_table)
                    self.join_graph[ref_table].add(t["name"])
            for rel in t.get("relationships", []):
                ref_table = rel["references"].split(".")[0]
                self.join_graph[t["name"]].add(ref_table)
                self.join_graph[ref_table].add(t["name"])

    def _build_index(self) -> None:
        docs = [self._table_document(t) for t in self.tables]
        self.embedder.fit(docs)  # no-op when sentence-transformers is active
        vecs = self.embedder.encode(docs)
        dim = vecs.shape[1]
        index = faiss.IndexFlatIP(dim)  # inner product on normalized vecs == cosine
        index.add(vecs)
        self.index = index

    # -- retrieval ----------------------------------------------------------
    def retrieve(self, question: str, top_k: int | None = None) -> dict:
        if self.index is None:
            raise RetrievalError("Retriever not loaded. Call load() first.")
        top_k = top_k or settings.top_k_tables
        qv = self.embedder.encode_one(question).reshape(1, -1)
        scores, idxs = self.index.search(qv, min(top_k, len(self.tables)))

        seed: list[tuple[str, float]] = []
        for score, idx in zip(scores[0], idxs[0]):
            if idx < 0:
                continue
            if score < settings.retrieval_min_score and seed:
                continue
            seed.append((self.tables[idx]["name"], float(score)))

        selected = {name for name, _ in seed}
        # Direct relationship expansion: add directly joinable neighbors
        for name in list(selected):
            selected.update(self.join_graph.get(name, []))

        chosen = [self.by_name[n] for n in selected if n in self.by_name]
        chosen.sort(key=lambda t: any(name == t["name"] for name, _ in seed), reverse=True)

        return {
            "tables": chosen,
            "top_score": seed[0][1] if seed else 0.0,
        }


_retriever: SchemaRetriever | None = None


def get_retriever() -> SchemaRetriever:
    global _retriever
    if _retriever is None:
        _retriever = SchemaRetriever()
        _retriever.load()
    return _retriever


