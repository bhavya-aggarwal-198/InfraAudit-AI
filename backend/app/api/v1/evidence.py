"""Engineering evidence graph API endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db_session
from app.models.orm import EngineeringFactORM, FindingORM
from app.repositories import audit_repo
from app.services.evidence.graph_builder import build_project_evidence_graph

router = APIRouter(tags=["evidence"])


@router.get("/projects/{project_id}/evidence-graph")
def get_project_evidence_graph(
    project_id: str,
    session: Session = Depends(get_db_session),
) -> dict:
    audit_repo.get_project_or_404(session, project_id)
    docs = audit_repo.list_project_documents(session, project_id)
    facts = list(
        session.execute(
            select(EngineeringFactORM).where(EngineeringFactORM.project_id == project_id)
        )
        .scalars()
        .all()
    )
    findings = list(
        session.execute(
            select(FindingORM).where(FindingORM.project_id == project_id)
        )
        .scalars()
        .all()
    )
    return build_project_evidence_graph(project_id, docs, facts, findings)
