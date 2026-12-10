"""BM25 + dense retrieval with reciprocal-rank fusion.

FAISS is used when it is installed. Numpy scores the same vectors and is the
fallback, and also the check that the FAISS neighbors match.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any, Protocol

import numpy as np

TOKEN = re.compile(r"[a-z0-9_]+")


def tokenize(text: str) -> list[str]:
    return TOKEN.findall(text.lower())


def memory_document(memory: dict[str, Any]) -> str:
    relation = str(memory.get("relation", "")).replace("_", " ")
    return f"{memory.get('subject', '')} {relation} {memory.get('object', '')}"


def rrf(rankings: list[list[str]], k: int = 60) -> list[str]:
    scores: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking):
            scores[doc_id] += 1.0 / (k + rank + 1)
    return sorted(scores, key=lambda doc_id: (-scores[doc_id], doc_id))


class Embedder(Protocol):
    def encode(self, texts: list[str]) -> np.ndarray: ...


class HashEmbedder:
    """Deterministic bag-of-tokens vectors for tests. Not a semantic model."""

    def __init__(self, dim: int = 256) -> None:
        self.dim = dim

    def encode(self, texts: list[str]) -> np.ndarray:
        vectors = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for token in tokenize(text):
                vectors[row, hash(token) % self.dim] += 1.0
        return _normalize(vectors)


class BgeM3Embedder:
    def __init__(self, model_path: str, device: str | None = None, batch_size: int = 32) -> None:
        import torch
        from transformers import AutoModel, AutoTokenizer

        self.batch_size = batch_size
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tokenizer = AutoTokenizer.from_pretrained(model_path)
        self.model = AutoModel.from_pretrained(model_path, torch_dtype=torch.float16 if self.device.startswith("cuda") else torch.float32)
        self.model.to(self.device).eval()
        self.torch = torch

    def encode(self, texts: list[str]) -> np.ndarray:
        rows = []
        torch = self.torch
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            tokens = self.tokenizer(
                batch,
                padding=True,
                truncation=True,
                max_length=512,
                return_tensors="pt",
            )
            tokens = {key: value.to(self.device) for key, value in tokens.items()}
            with torch.no_grad():
                hidden = self.model(**tokens).last_hidden_state[:, 0]
            rows.append(hidden.float().cpu().numpy())
        if not rows:
            return np.zeros((0, 1), dtype=np.float32)
        return _normalize(np.concatenate(rows, axis=0))


def _normalize(vectors: np.ndarray) -> np.ndarray:
    if vectors.size == 0:
        return vectors.astype(np.float32)
    vectors = vectors.astype(np.float32, copy=False)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms = np.maximum(norms, 1e-12)
    return vectors / norms


def _same_top(
    doc_vectors: np.ndarray,
    query_vector: np.ndarray,
    numpy_ids: list[int],
    faiss_ids: list[int],
) -> bool:
    if not numpy_ids or not faiss_ids:
        return numpy_ids == faiss_ids
    if numpy_ids[0] == faiss_ids[0]:
        return True
    scores = doc_vectors @ query_vector
    return abs(float(scores[numpy_ids[0]] - scores[faiss_ids[0]])) <= 1e-4


def _dense_search(doc_vectors: np.ndarray, query_vector: np.ndarray, k: int) -> list[int]:
    scores = doc_vectors @ query_vector
    order = np.argsort(-scores)
    return [int(index) for index in order[:k]]


def _faiss_search(doc_vectors: np.ndarray, query_vector: np.ndarray, k: int) -> list[int]:
    import faiss

    index = faiss.IndexFlatIP(doc_vectors.shape[1])
    docs = np.ascontiguousarray(doc_vectors.astype(np.float32))
    query = np.ascontiguousarray(query_vector.astype(np.float32).reshape(1, -1))
    index.add(docs)
    _, neighbors = index.search(query, min(k, docs.shape[0]))
    return [int(index) for index in neighbors[0] if index >= 0]


class HybridRetriever:
    def __init__(
        self,
        documents: list[dict[str, Any]],
        embedder: Embedder | None = None,
        use_faiss: bool = True,
    ) -> None:
        from rank_bm25 import BM25Okapi

        self.documents = documents
        self.ids = [doc["id"] for doc in documents]
        tokenized = [tokenize(doc["text"]) for doc in documents]
        self.bm25 = BM25Okapi(tokenized) if tokenized else None
        self.embedder = embedder
        self.doc_vectors = None
        self.backend = "bm25"
        if embedder is not None and documents:
            self.doc_vectors = embedder.encode([doc["text"] for doc in documents])
            self.backend = "numpy"
            self.faiss_ok = False
            if use_faiss:
                try:
                    import faiss  # noqa: F401

                    self.backend = "faiss"
                    self.faiss_ok = True
                except ImportError:
                    self.faiss_ok = False

    def _bm25_rank(self, query: str, k: int) -> list[str]:
        if self.bm25 is None or not self.documents:
            return []
        scores = self.bm25.get_scores(tokenize(query))
        order = np.argsort(-np.asarray(scores))
        return [self.ids[int(index)] for index in order[:k]]

    def _dense_rank(self, query: str, k: int) -> list[str]:
        if self.embedder is None or self.doc_vectors is None or not self.documents:
            return []
        query_vector = self.embedder.encode([query])[0]
        numpy_ids = _dense_search(self.doc_vectors, query_vector, k)
        if self.backend == "faiss":
            faiss_ids = _faiss_search(self.doc_vectors, query_vector, k)
            if not _same_top(self.doc_vectors, query_vector, numpy_ids, faiss_ids):
                self.backend = "numpy_faiss_mismatch"
                return [self.ids[index] for index in numpy_ids]
            return [self.ids[index] for index in faiss_ids]
        return [self.ids[index] for index in numpy_ids]

    def search(self, query: str, k: int = 8, mode: str = "hybrid") -> list[str]:
        if mode == "bm25":
            return self._bm25_rank(query, k)
        if mode == "dense":
            return self._dense_rank(query, k)
        dense = self._dense_rank(query, k)
        sparse = self._bm25_rank(query, k)
        if dense and sparse:
            return rrf([sparse, dense])[:k]
        return (dense or sparse)[:k]
