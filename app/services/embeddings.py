"""Pluggable embedding provider.

Preferred backend: sentence-transformers (semantic). When unavailable (offline /
restricted network), falls back to a TF-IDF embedder fitted on the schema
catalog, which gives strong lexical recall so the system runs fully offline.
A hashing embedder is the last resort if TF-IDF has not been fitted yet.

All vectors are L2-normalized float32, so FAISS inner-product == cosine.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter

import numpy as np

from app.config import settings
from app.core.logging_config import get_logger

log = get_logger(__name__)
_TOKEN = re.compile(r"[a-z0-9_]+")
_STOP = {"the", "a", "an", "of", "for", "and", "to", "in", "on", "by", "with",
         "table", "column", "columns", "domain", "records", "stores", "this", "that"}


def _tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP and len(t) > 1]


class EmbeddingProvider:
    def __init__(self) -> None:
        self.dim = settings.embedding_dim
        self.backend = "hashing"
        self._model = None
        self._vocab: dict[str, int] = {}
        self._idf: np.ndarray | None = None
        if settings.use_sentence_transformers:
            self._try_load_sentence_transformers()

    def _try_load_sentence_transformers(self) -> None:
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore

            self._model = SentenceTransformer(settings.embedding_model)
            self.dim = self._model.get_sentence_embedding_dimension()
            self.backend = f"sentence-transformers:{settings.embedding_model}"
            log.info("Embedding backend = %s (dim=%d)", self.backend, self.dim)
        except Exception as exc:
            log.warning("sentence-transformers unavailable (%s); using TF-IDF/hashing fallback.", exc)
            self._model = None

    # -- fitting (only needed for TF-IDF fallback) --------------------------
    def fit(self, corpus: list[str]) -> None:
        if self._model is not None:
            return  # ST needs no fitting
        df: Counter = Counter()
        for doc in corpus:
            for tok in set(_tokenize(doc)):
                df[tok] += 1
        self._vocab = {tok: i for i, tok in enumerate(sorted(df))}
        n = max(len(corpus), 1)
        idf = np.zeros(len(self._vocab), dtype="float32")
        for tok, i in self._vocab.items():
            idf[i] = math.log((1 + n) / (1 + df[tok])) + 1.0
        self._idf = idf
        self.dim = len(self._vocab)
        self.backend = f"tfidf(vocab={self.dim})"
        log.info("Embedding backend = %s", self.backend)

    # -- public API ---------------------------------------------------------
    def encode(self, texts: list[str]) -> np.ndarray:
        if self._model is not None:
            return self._model.encode(texts, normalize_embeddings=True,
                                      convert_to_numpy=True).astype("float32")
        if self._idf is not None:
            return self._tfidf_encode(texts)
        return self._hash_encode(texts)

    def encode_one(self, text: str) -> np.ndarray:
        return self.encode([text])[0]

    # -- TF-IDF fallback ----------------------------------------------------
    def _tfidf_encode(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype="float32")
        for i, text in enumerate(texts):
            counts = Counter(t for t in _tokenize(text) if t in self._vocab)
            for tok, c in counts.items():
                j = self._vocab[tok]
                out[i, j] = (1.0 + math.log(c)) * self._idf[j]
            norm = np.linalg.norm(out[i])
            if norm > 0:
                out[i] /= norm
        return out

    # -- hashing last resort ------------------------------------------------
    def _hash_encode(self, texts: list[str]) -> np.ndarray:
        dim = settings.embedding_dim
        out = np.zeros((len(texts), dim), dtype="float32")
        for i, text in enumerate(texts):
            for tok in _tokenize(text):
                h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
                out[i, h % dim] += 1.0 if (h >> 7) & 1 else -1.0
            norm = np.linalg.norm(out[i])
            if norm > 0:
                out[i] /= norm
        return out


_provider = None


def get_embedding_provider() -> EmbeddingProvider:
    global _provider
    if _provider is None:
        _provider = EmbeddingProvider()
    return _provider
