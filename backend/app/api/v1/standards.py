"""Engineering standards library and Hybrid RAG query endpoints."""

from fastapi import APIRouter, Query

from app.core.config import get_settings
from app.services.rag.standards_store import DEFAULT_VERIFIED_STANDARDS, HybridStandardsRetriever

router = APIRouter(prefix="/standards", tags=["standards"])


@router.get("")
def list_standards() -> list[dict]:
    return [
        {
            "clause_id": c.clause_id,
            "standard_code": c.standard_code,
            "version": c.version,
            "title": c.title,
            "text": c.text,
            "applicability": c.applicability,
            "indexed": c.indexed,
        }
        for c in DEFAULT_VERIFIED_STANDARDS
    ]


@router.get("/search")
def search_standards(
    q: str = Query(min_length=2),
    top_k: int = Query(default=3, ge=1, le=10),
    semantic: bool = Query(default=False),
) -> dict:
    settings = get_settings()
    retriever = HybridStandardsRetriever(
        bge_small_dir=settings.PROJECT_ROOT / "models" / "bge-small",
        bge_reranker_dir=settings.PROJECT_ROOT / "models" / "bge-reranker",
    )
    hits = retriever.search(query=q, top_k=top_k, use_semantic=semantic)
    if not hits:
        return {"status": "NOT_EVALUATED", "reason": "No matching verified standard clause found.", "results": []}
    return {"status": "EVALUATED", "results": hits}
