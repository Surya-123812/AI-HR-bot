"""
vector_store.py — Harness Technique: RETRIEVAL (Vector DB)
WHY: FAISS enables millisecond-speed semantic search over the company KB.
     No external server needed — runs entirely in-process.

HOW IT WORKS:
1. At startup, we chunk the company KB into paragraphs
2. Embed each chunk with sentence-transformers
3. Index in FAISS
4. At query time: embed the question, find top-K nearest chunks
"""
import faiss
import numpy as np
from pathlib import Path
from backend.retriever.embedder import embed, embed_query
from backend.utils.logger import get_logger

logger = get_logger(__name__)


class VectorStore:
    def __init__(self):
        self.index: faiss.Index | None = None
        self.chunks: list[str] = []
        self.dimension: int = 384  # all-MiniLM-L6-v2 output dim

    def build_from_text(self, text: str, chunk_size: int = 200):
        """
        Split text into chunks and build FAISS index.
        chunk_size: approx words per chunk.
        """
        self.chunks = self._chunk(text, chunk_size)
        if not self.chunks:
            logger.warning("No chunks to index")
            return

        vectors = embed(self.chunks).astype(np.float32)
        self.dimension = vectors.shape[1]

        # Inner product index (works with normalized vectors = cosine similarity)
        self.index = faiss.IndexFlatIP(self.dimension)
        self.index.add(vectors)
        logger.info(f"FAISS index built: {len(self.chunks)} chunks, dim={self.dimension}")

    def search(self, query: str, top_k: int = 3) -> list[str]:
        """Return top-K most relevant chunks for a query."""
        if self.index is None or not self.chunks:
            return []

        q_vec = embed_query(query).astype(np.float32)
        distances, indices = self.index.search(q_vec, top_k)

        results = []
        for idx, score in zip(indices[0], distances[0]):
            if idx >= 0 and score > 0.3:  # threshold: only return relevant chunks
                results.append(self.chunks[idx])
        return results

    @staticmethod
    def _chunk(text: str, chunk_size: int) -> list[str]:
        """
        Split on double newlines first (paragraphs), then by word count.
        WHY paragraphs: company KB is paragraph-structured; preserves context.
        """
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        chunks = []
        for para in paragraphs:
            words = para.split()
            if len(words) <= chunk_size:
                chunks.append(para)
            else:
                # Split long paragraphs into overlapping sub-chunks
                for i in range(0, len(words), chunk_size - 20):
                    chunk = " ".join(words[i:i + chunk_size])
                    if chunk:
                        chunks.append(chunk)
        return chunks


# ── Singleton ──────────────────────────────────────────────────────────────────
_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    global _store
    if _store is None:
        _store = VectorStore()
    return _store


def initialize_vector_store(kb_path: str = "./data/company_kb.txt"):
    """Call once at startup to load the company knowledge base."""
    store = get_vector_store()
    kb_file = Path(kb_path)
    if not kb_file.exists():
        logger.warning(f"KB file not found: {kb_path}")
        return
    text = kb_file.read_text()
    store.build_from_text(text)
    logger.info("Vector store ready [OK]")
