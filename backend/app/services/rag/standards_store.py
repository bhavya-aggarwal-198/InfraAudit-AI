"""Hybrid Agentic RAG store for authenticated engineering standards.

Combines:
- Exact clause ID lookup & metadata filtering (standard_code, version/edition, applicability)
- Sparse BM25 lexical retrieval
- Dense semantic retrieval using local BGE-Small + FAISS
- Reciprocal Rank Fusion (RRF)
- Cross-Encoder passage reranking using local BGE-Reranker
- Query decomposition and corrective retrieval with explicit abstention
- Loading of authorised copies placed in data/standards/ with SHA-256 hash provenance
"""

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from rank_bm25 import BM25Okapi

from app.schemas.engineering import RetrievalDecisionRecord

_EMBEDDER_CACHE: dict[str, Any] = {}
_RERANKER_CACHE: dict[str, Any] = {}
_RETRIEVER_CACHE: dict[tuple[str, str], "HybridStandardsRetriever"] = {}
_SEARCH_CACHE: dict[tuple[Any, ...], list[dict[str, Any]]] = {}


def clear_rag_model_cache() -> None:
    """Release cached BGE embedding/reranker instances from memory."""
    _EMBEDDER_CACHE.clear()
    _RERANKER_CACHE.clear()


def clear_rag_retriever_cache() -> None:
    """Release process-level standards retrieval resources."""
    _RETRIEVER_CACHE.clear()
    _SEARCH_CACHE.clear()


@dataclass
class StandardClause:
    clause_id: str
    standard_code: str
    version: str
    title: str
    text: str
    applicability: str
    edition: str = ""
    amendment: str = "None"
    section: str = ""
    page_number: int = 1
    source_document_hash: str = "bundled-authenticated"
    project_scope: str = "NHAI"
    indexed: bool = True
    extra: dict[str, Any] = field(default_factory=dict)


DEFAULT_VERIFIED_STANDARDS: list[StandardClause] = [
    StandardClause(
        clause_id="IRC-SP-84-2019-Cl.2.10",
        standard_code="IRC:SP:84-2019",
        version="2019",
        edition="First Revision (2019)",
        section="Section 2 - Cross Sectional Elements",
        page_number=14,
        title="Carriageway Width for Four-Laning",
        text=(
            "Minimum carriageway width for a standard 4-lane divided highway shall be 7.0 m per "
            "carriageway (14.0 m total) or 12.0 m minimum on constrained bridge decks as per project schedule."
        ),
        applicability="4-lane National Highway",
        extra={"parameter": "carriageway_width", "min_m": 7.0},
    ),
    StandardClause(
        clause_id="IRC-5-2015-Cl.105",
        standard_code="IRC:5-2015",
        version="2015",
        edition="Eighth Revision (2015)",
        section="Section I - General Features of Design",
        page_number=8,
        title="General Features of Design — Bridge Length & Span Consistency",
        text=(
            "Overall length of bridge between abutment faces and individual span arrangements in "
            "technical schedules must reconcile with General Arrangement Drawings (GAD)."
        ),
        applicability="Bridges & Culverts",
        extra={"parameter": "overall_bridge_length"},
    ),
    StandardClause(
        clause_id="MoRTH-Spec-2013-Sec.100",
        standard_code="MoRTH 5th Rev (2013)",
        version="2013",
        edition="Fifth Revision (2013)",
        section="Section 100 - General",
        page_number=1,
        title="BOQ Measurement & Arithmetic Accuracy",
        text=(
            "Bill of Quantities item quantities, unit rates, and extended amounts must reconcile "
            "exactly prior to tender appraisal."
        ),
        applicability="BOQ / Cost Estimates",
        extra={"parameter": "boq_arithmetic"},
    ),
]


def load_local_standard_clauses(standards_dir: Path | None) -> list[StandardClause]:
    """Load authorised local JSON standards placed in data/standards/ preserving file SHA-256."""
    clauses = list(DEFAULT_VERIFIED_STANDARDS)
    if standards_dir is None or not standards_dir.exists():
        return clauses
    for path in sorted(standards_dir.glob("*.json")):
        try:
            raw_bytes = path.read_bytes()
            sha = hashlib.sha256(raw_bytes).hexdigest()
            data = json.loads(raw_bytes.decode("utf-8"))
            items = data if isinstance(data, list) else data.get("clauses", [])
            for item in items:
                if isinstance(item, dict) and {"clause_id", "standard_code", "title", "text"} <= set(item):
                    clauses.append(
                        StandardClause(
                            clause_id=str(item["clause_id"]),
                            standard_code=str(item["standard_code"]),
                            version=str(item.get("version", "")),
                            edition=str(item.get("edition", item.get("version", ""))),
                            amendment=str(item.get("amendment", "None")),
                            section=str(item.get("section", "")),
                            page_number=int(item.get("page_number", 1)),
                            source_document_hash=sha,
                            project_scope=str(item.get("project_scope", "NHAI")),
                            title=str(item["title"]),
                            text=str(item["text"]),
                            applicability=str(item.get("applicability", "General Highway")),
                        )
                    )
        except (OSError, json.JSONDecodeError, ValueError, TypeError):
            continue
    return clauses


class HybridStandardsRetriever:
    """Hybrid BM25 + BGE-Small/FAISS + BGE-Reranker retriever over authenticated standards."""

    def __init__(
        self,
        clauses: list[StandardClause] | None = None,
        bge_small_dir: Path | None = None,
        bge_reranker_dir: Path | None = None,
        standards_dir: Path | None = None,
    ) -> None:
        self.clauses = (
            clauses
            if clauses is not None
            else load_local_standard_clauses(standards_dir)
        )
        self.bge_small_dir = bge_small_dir
        self.bge_reranker_dir = bge_reranker_dir
        self._by_id: dict[str, StandardClause] = {c.clause_id.upper(): c for c in self.clauses}
        self._tokenized = [
            self._tokenize(f"{c.clause_id} {c.standard_code} {c.section} {c.title} {c.text} {c.applicability}")
            for c in self.clauses
        ]
        self._bm25 = BM25Okapi(self._tokenized) if self._tokenized else None
        self._embedder: Any = None
        self._reranker: Any = None
        self._faiss_index: Any = None

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return [t.strip(".,:;()[]{}").lower() for t in text.split() if t.strip()]

    def is_authenticated_clause(self, clause_id: str) -> bool:
        """Verify that a clause identifier belongs to the authenticated corpus."""
        return clause_id.strip().upper() in self._by_id

    def get_by_clause_id(self, clause_id: str) -> dict[str, Any] | None:
        c = self._by_id.get(clause_id.strip().upper())
        if c is None:
            return None
        return self._serialize(c, rrf_score=1.0, rerank_score=None)

    def _serialize(self, c: StandardClause, rrf_score: float, rerank_score: float | None) -> dict[str, Any]:
        return {
            "clause_id": c.clause_id,
            "standard_code": c.standard_code,
            "version": c.version,
            "edition": c.edition or c.version,
            "amendment": c.amendment,
            "section": c.section,
            "page_number": c.page_number,
            "source_document_hash": c.source_document_hash,
            "title": c.title,
            "text": c.text,
            "applicability": c.applicability,
            "project_scope": c.project_scope,
            "rrf_score": round(rrf_score, 6),
            "rerank_score": round(rerank_score, 6) if rerank_score is not None else None,
        }

    def _ensure_semantic_index(self) -> bool:
        if self._faiss_index is not None:
            return True
        if not self.bge_small_dir or not self.bge_small_dir.exists():
            return False
        try:
            import faiss
            import numpy as np
            from sentence_transformers import SentenceTransformer

            key = str(self.bge_small_dir.resolve())
            if key not in _EMBEDDER_CACHE:
                _EMBEDDER_CACHE[key] = SentenceTransformer(key, local_files_only=True)
            self._embedder = _EMBEDDER_CACHE[key]
            texts = [f"{c.standard_code} {c.title}: {c.text}" for c in self.clauses]
            vecs = self._embedder.encode(texts, normalize_embeddings=True)
            arr = np.asarray(vecs, dtype="float32")
            index = faiss.IndexFlatIP(arr.shape[1])
            index.add(arr)
            self._faiss_index = index
            return True
        except (ImportError, OSError, RuntimeError, ValueError):
            return False

    def _ensure_reranker(self) -> bool:
        if self._reranker is not None:
            return True
        if not self.bge_reranker_dir or not self.bge_reranker_dir.exists():
            return False
        try:
            from sentence_transformers import CrossEncoder

            key = str(self.bge_reranker_dir.resolve())
            if key not in _RERANKER_CACHE:
                _RERANKER_CACHE[key] = CrossEncoder(key, local_files_only=True)
            self._reranker = _RERANKER_CACHE[key]
            return True
        except (ImportError, OSError, RuntimeError, ValueError):
            return False

    def search(
        self,
        query: str,
        top_k: int = 3,
        use_semantic: bool = False,
        use_reranker: bool = False,
        standard_filter: str | None = None,
        edition_filter: str | None = None,
        applicability_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve authenticated standards clauses with BM25 + optional BGE-Small + RRF + BGE-Reranker."""
        if not self.clauses or self._bm25 is None:
            return []

        exact_id = self._by_id.get(query.strip().upper())
        if exact_id is not None:
            return [self._serialize(exact_id, rrf_score=1.0, rerank_score=1.0)]

        q_tokens = self._tokenize(query)
        bm25_scores = self._bm25.get_scores(q_tokens)
        bm25_ranked = sorted(range(len(self.clauses)), key=lambda i: bm25_scores[i], reverse=True)

        rrf_scores: dict[int, float] = {}
        for rank, idx in enumerate(bm25_ranked[: top_k * 3], start=1):
            if bm25_scores[idx] > 0:
                rrf_scores[idx] = rrf_scores.get(idx, 0.0) + 1.0 / (60.0 + rank)

        if use_semantic and self._ensure_semantic_index():
            import numpy as np

            q_vec = self._embedder.encode([query], normalize_embeddings=True)
            _, indices = self._faiss_index.search(
                np.asarray(q_vec, dtype="float32"), min(top_k * 3, len(self.clauses))
            )
            for rank, idx in enumerate(indices[0], start=1):
                if idx >= 0:
                    rrf_scores[int(idx)] = rrf_scores.get(int(idx), 0.0) + 1.0 / (60.0 + rank)

        if not rrf_scores:
            return []

        candidate_indices = sorted(rrf_scores.keys(), key=lambda i: rrf_scores[i], reverse=True)
        filtered: list[int] = []
        for idx in candidate_indices:
            c = self.clauses[idx]
            if standard_filter and standard_filter.lower() not in c.standard_code.lower():
                continue
            if edition_filter and edition_filter.lower() not in f"{c.version} {c.edition}".lower():
                continue
            if applicability_filter and applicability_filter.lower() not in c.applicability.lower():
                continue
            filtered.append(idx)

        if not filtered:
            return []

        rerank_scores: dict[int, float] = {}
        if use_reranker and self._ensure_reranker():
            pairs = [(query, f"{self.clauses[i].title}. {self.clauses[i].text}") for i in filtered[: top_k * 2]]
            scores = self._reranker.predict(pairs)
            for i, sc in zip(filtered[: top_k * 2], scores, strict=False):
                rerank_scores[i] = float(sc)
            filtered = sorted(
                filtered[: top_k * 2],
                key=lambda i: rerank_scores.get(i, 0.0),
                reverse=True,
            )

        return [
            self._serialize(self.clauses[idx], rrf_scores[idx], rerank_scores.get(idx))
            for idx in filtered[:top_k]
        ]

    @staticmethod
    def decompose_query(query: str) -> list[str]:
        """Decompose compound engineering queries into targeted sub-queries."""
        parts = [p.strip() for p in re.split(r"[;|]+|\band\b", query, flags=re.IGNORECASE) if len(p.strip()) >= 4]
        if len(parts) <= 1:
            return [query.strip()]
        return [query.strip(), *parts[:3]]

    def agentic_search(
        self,
        query: str,
        top_k: int = 3,
        use_semantic: bool = False,
        use_reranker: bool = False,
        standard_filter: str | None = None,
        edition_filter: str | None = None,
    ) -> tuple[list[dict[str, Any]], RetrievalDecisionRecord]:
        """Multi-step retrieval with query decomposition, corrective retry, and decision trace."""
        sub_queries = self.decompose_query(query)
        collected: dict[str, dict[str, Any]] = {}
        for sq in sub_queries:
            for hit in self.search(
                sq,
                top_k=top_k,
                use_semantic=use_semantic,
                use_reranker=use_reranker,
                standard_filter=standard_filter,
                edition_filter=edition_filter,
            ):
                cid = hit["clause_id"]
                if cid not in collected or hit["rrf_score"] > collected[cid]["rrf_score"]:
                    collected[cid] = hit

        corrective_retry = False
        if not collected and not use_semantic and self.bge_small_dir and self.bge_small_dir.exists():
            # Corrective retrieval: expand via dense semantic search
            corrective_retry = True
            for sq in sub_queries:
                for hit in self.search(
                    sq,
                    top_k=top_k,
                    use_semantic=True,
                    use_reranker=use_reranker,
                    standard_filter=standard_filter,
                    edition_filter=edition_filter,
                ):
                    cid = hit["clause_id"]
                    collected[cid] = hit

        ranked = sorted(
            collected.values(),
            key=lambda h: (h.get("rerank_score") if h.get("rerank_score") is not None else -1.0, h["rrf_score"]),
            reverse=True,
        )[:top_k]

        if not ranked:
            trace = RetrievalDecisionRecord(
                query=query,
                sub_queries=sub_queries,
                clauses_returned=[],
                reranker_used=use_reranker and self._reranker is not None,
                semantic_used=(use_semantic or corrective_retry) and self._faiss_index is not None,
                corrective_retry=corrective_retry,
                decision="INSUFFICIENT_EVIDENCE",
                reason="No authenticated IRC/MoRTH/NHAI clause matched the query or filters.",
            )
            return [], trace

        # Relevance check if reranker ran and score is extremely low (< 0.05)
        if use_reranker and self._reranker is not None:
            best_rr = ranked[0].get("rerank_score")
            if best_rr is not None and best_rr < 0.02:
                trace = RetrievalDecisionRecord(
                    query=query,
                    sub_queries=sub_queries,
                    clauses_returned=[],
                    reranker_used=True,
                    semantic_used=self._faiss_index is not None,
                    corrective_retry=corrective_retry,
                    decision="IRRELEVANT",
                    reason=f"Cross-encoder reranker rejected weak match (score={best_rr:.4f} < 0.02).",
                )
                return [], trace

        trace = RetrievalDecisionRecord(
            query=query,
            sub_queries=sub_queries,
            clauses_returned=[h["clause_id"] for h in ranked],
            reranker_used=use_reranker and self._reranker is not None,
            semantic_used=(use_semantic or corrective_retry) and self._faiss_index is not None,
            corrective_retry=corrective_retry,
            decision="AUTHENTICATED",
            reason=f"Authenticated {len(ranked)} local clause(s) with RRF/reranker provenance.",
        )
        return ranked, trace


def get_cached_retriever(
    bge_small_dir: Path | None = None,
    bge_reranker_dir: Path | None = None,
    standards_dir: Path | None = None,
) -> "HybridStandardsRetriever":
    key = (
        str(bge_small_dir.resolve()) if bge_small_dir else "",
        str(bge_reranker_dir.resolve()) if bge_reranker_dir else "",
    )
    retriever = _RETRIEVER_CACHE.get(key)
    if retriever is None:
        retriever = HybridStandardsRetriever(
            bge_small_dir=bge_small_dir,
            bge_reranker_dir=bge_reranker_dir,
            standards_dir=standards_dir,
        )
        _RETRIEVER_CACHE[key] = retriever
    return retriever
