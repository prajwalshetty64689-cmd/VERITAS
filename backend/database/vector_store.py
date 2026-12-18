"""Vector embedding and cosine similarity utilities for pgvector & local dev."""

import math
from typing import Iterable, List, Optional

from config import get_settings
from services.ml_nlp_engine import fallback_hashed_embedding, neural_embed, neural_embed_batch


def _normalize(vec: List[float]) -> List[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return vec
    return [v / norm for v in vec]


def hashed_ngram_embedding(text: str, dim: int = 384) -> List[float]:
    """Deterministic lightweight semantic hashing fallback."""
    return fallback_hashed_embedding(text, dim=dim)


def generate_embeddings_batch(texts: List[str]) -> List[List[float]]:
    """Batch-encode texts using SentenceTransformer all-MiniLM-L6-v2 (or fallback)."""
    settings = get_settings()
    return neural_embed_batch(texts, dim=settings.embedding_dim)


def generate_embedding(text: str) -> List[float]:
    """Generate a dense embedding vector using OpenAI, SentenceTransformer (all-MiniLM-L6-v2), or hashing fallback."""
    settings = get_settings()
    dim = settings.embedding_dim

    if settings.active_llm_provider() == "openai" and settings.openai_api_key:
        try:
            from openai import OpenAI

            client = OpenAI(api_key=settings.openai_api_key)
            resp = client.embeddings.create(
                model="text-embedding-3-small",
                input=text[:4000],
                dimensions=dim,
            )
            return _normalize(list(resp.data[0].embedding))
        except Exception:
            pass

    return neural_embed(text, dim=dim)


def cosine_similarity(vec_a: Optional[Iterable[float]], vec_b: Optional[Iterable[float]]) -> float:
    """Compute cosine similarity in [-1.0, 1.0] between two vectors."""
    if not vec_a or not vec_b:
        return 0.0
    a = list(vec_a)
    b = list(vec_b)
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(-1.0, min(1.0, dot / (norm_a * norm_b)))
