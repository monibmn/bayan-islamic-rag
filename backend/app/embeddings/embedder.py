"""
Thin wrapper around BAAI/bge-m3 for dense embedding generation.

We use FlagEmbedding's BGEM3FlagModel because it natively supports the
dense+sparse+multi-vector outputs BGE-M3 is known for. This deployment uses
its dense vector for pgvector cosine search and combines it with a separate
PostgreSQL lexical channel before cross-encoder reranking.

The model is loaded lazily and cached at module level so the FastAPI
process and the batch ingestion script both pay the load cost exactly once.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np

from app.config import get_settings


@lru_cache
def _get_model():
    from FlagEmbedding import BGEM3FlagModel

    settings = get_settings()
    use_fp16 = settings.embedding_device != "cpu"
    return BGEM3FlagModel(
        settings.embedding_model,
        use_fp16=use_fp16,
        device=settings.embedding_device,
    )


def embed_texts(texts: list[str], batch_size: int = 16) -> np.ndarray:
    """Embed a batch of texts, returning an (N, embedding_dim) float32 array."""
    if not texts:
        return np.empty((0, get_settings().embedding_dim), dtype=np.float32)

    model = _get_model()
    output = model.encode(
        texts,
        batch_size=batch_size,
        max_length=512,
        return_dense=True,
        return_sparse=False,
        return_colbert_vecs=False,
    )
    return np.asarray(output["dense_vecs"], dtype=np.float32)


def embed_query(text: str) -> list[float]:
    """Embed a single user question for retrieval. Returns a plain list so
    it can be passed directly into a pgvector query parameter.
    """
    vec = embed_texts([text])[0]
    return vec.tolist()
