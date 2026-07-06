"""
embedder.py — Harness Technique: RETRIEVAL (Embeddings layer)
WHY: Converts text → dense vectors so we can do semantic search.
     Uses sentence-transformers (free, runs locally, no API needed).
MODEL: all-MiniLM-L6-v2 — small (80MB), fast, good quality.
"""
from sentence_transformers import SentenceTransformer
from backend.config import get_settings
from backend.utils.logger import get_logger
import numpy as np
from functools import lru_cache

settings = get_settings()
logger = get_logger(__name__)


@lru_cache(maxsize=1)
def get_embedder() -> SentenceTransformer:
    """Load model once and cache it. WHY: loading takes ~2s."""
    logger.info(f"Loading embedding model: {settings.embedding_model}")
    return SentenceTransformer(settings.embedding_model)


def embed(texts: list[str]) -> np.ndarray:
    """Embed a list of strings → float32 numpy array of shape (N, dim)."""
    model = get_embedder()
    return model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)


def embed_query(query: str) -> np.ndarray:
    """Embed a single query string → shape (1, dim)."""
    return embed([query])
