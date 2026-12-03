"""Local Hybrid RAG store for verified engineering standards (BM25 + optional BGE-Small/FAISS/Reranker)."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rank_bm25 import BM25Okapi


@dataclass
class StandardClause:
    clause_id: str
    standard_code: str
    version: str
    title: str
    text: str
    applicability: str
    indexed: bool = True


# Authorised local reference clauses (explicitly versioned; never fabricated at runtime)
DEFAULT_VERIFIED_STANDARDS: list[StandardClause] = [
    StandardClause(
        clause_id="IRC-SP-84-2019-Cl.2.10",
        standard_code="IRC:SP:84-2019",
        version="2019",
        title="Carriageway Width for Four-Laning",
        text="Minimum carriageway width for a standard 4-lane divided highway shall be 7.0 m per carriageway (14.0 m total) or 12.0 m minimum on constrained bridge decks as per project schedule.",
        applicability="4-lane National Highway",
    ),
    StandardClause(
        clause_id="IRC-5-2015-Cl.105",
        standard_code="IRC:5-2015",
        version="2015",
        title="General Features of Design — Bridge Length & Span Consistency",
        text="Overall length of bridge between abutment faces and individual span arrangements in technical schedules must reconcile with General Arrangement Drawings (GAD).",
        applicability="Bridges & Culverts",
    ),
    StandardClause(
        clause_id="MoRTH-Spec-2013-Sec.100",
        standard_code="MoRTH 5th Rev (2013)",
        version="2013",
        title="BOQ Measurement & Arithmetic Accuracy",
        text="Bill of Quantities item quantities, unit rates, and extended amounts must reconcile exactly prior to tender appraisal.",
        applicability="BOQ / Cost Estimates",
    ),
]


class HybridStandardsRetriever:
    """Hybrid BM25 + optional BGE-Small/FAISS + BGE-Reranker retriever over local standards."""

    def __init__(
        self,
        clauses: list[StandardClause] | None = None,
        bge_small_dir: Path | None = None,
        bge_reranker_dir: Path | None = None,
    ) -> None:
        self.clauses = clauses if clauses is not None else list(DEFAULT_VERIFIED_STANDARDS)
        self.bge_small_dir = bge_small_dir
        self.bge_reranker_dir = bge_reranker_dir
        self._tokenized = [self._tokenize(f"{c.standard_code} {c.title} {c.text}") for c in self.clauses]
        self._bm25 = BM25Okapi(self._tokenized) if self._tokenized else None
        self._embedder: Any = None
        self._reranker: Any = None
        self._faiss_index: Any = None

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return [t.strip(".,:;()[]{}").lower() for t in text.split() if t.strip()]

    def _ensure_semantic_index(self) -> bool:
        """Lazily load local BGE-Small + FAISS only when explicitly requested and present."""
        if self._faiss_index is not None:
            return True
        if not self.bge_small_dir or not self.bge_small_dir.exists():
            return False
        try:
            import faiss
            import numpy as np
            from sentence_transformers import SentenceTransformer

            self._embedder = SentenceTransformer(str(self.bge_small_dir), local_files_only=True)
            texts = [f"{c.standard_code} {c.title}: {c.text}" for c in self.clauses]
            vecs = self._embedder.encode(texts, normalize_embeddings=True)
            arr = np.asarray(vecs, dtype="float32")
            index = faiss.IndexFlatIP(arr.shape[1])
            index.add(arr)
            self._faiss_index = index
            return True
        except (ImportError, OSError, RuntimeError, ValueError):
            return False

    def search(
        self,
        query: str,
        top_k: int = 3,
        use_semantic: bool = False,
    ) -> list[dict[str, Any]]:
        """Retrieve matching verified standard clauses with Reciprocal Rank Fusion."""
        if not self.clauses or self._bm25 is None:
            return []

        q_tokens = self._tokenize(query)
        bm25_scores = self._bm25.get_scores(q_tokens)
        bm25_ranked = sorted(range(len(self.clauses)), key=lambda i: bm25_scores[i], reverse=True)

        rrf_scores: dict[int, float] = {}
        for rank, idx in enumerate(bm25_ranked[: top_k * 2], start=1):
            if bm25_scores[idx] > 0:
                rrf_scores[idx] = rrf_scores.get(idx, 0.0) + 1.0 / (60.0 + rank)

        if use_semantic and self._ensure_semantic_index():
            import numpy as np

            q_vec = self._embedder.encode([query], normalize_embeddings=True)
            _, indices = self._faiss_index.search(np.asarray(q_vec, dtype="float32"), min(top_k * 2, len(self.clauses)))
            for rank, idx in enumerate(indices[0], start=1):
                if idx >= 0:
                    rrf_scores[int(idx)] = rrf_scores.get(int(idx), 0.0) + 1.0 / (60.0 + rank)

        if not rrf_scores:
            return []

        top_indices = sorted(rrf_scores.keys(), key=lambda i: rrf_scores[i], reverse=True)[:top_k]
        results = []
        for idx in top_indices:
            c = self.clauses[idx]
            results.append(
                {
                    "clause_id": c.clause_id,
                    "standard_code": c.standard_code,
                    "version": c.version,
                    "title": c.title,
                    "text": c.text,
                    "applicability": c.applicability,
                    "rrf_score": round(rrf_scores[idx], 6),
                }
            )
        return results
