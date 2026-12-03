"""Findings listing, detail, and human expert review endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db_session
from app.repositories import audit_repo
from app.schemas.api import FindingRead, FindingReviewUpdate, ReplayCheckResponse

router = APIRouter(tags=["findings"])


@router.get("/audits/{audit_id}/findings", response_model=list[FindingRead])
def list_findings(
    audit_id: str,
    session: Session = Depends(get_db_session),
) -> list[FindingRead]:
    return audit_repo.list_audit_findings(session, audit_id)


@router.get("/projects/{project_id}/findings", response_model=list[FindingRead])
def list_project_findings(
    project_id: str,
    session: Session = Depends(get_db_session),
) -> list[FindingRead]:
    return audit_repo.list_project_findings(session, project_id)


@router.get("/findings/{finding_id}", response_model=FindingRead)
def get_finding(
    finding_id: str,
    session: Session = Depends(get_db_session),
) -> FindingRead:
    return audit_repo.get_finding_or_404(session, finding_id)


@router.post("/findings/{finding_id}/replay", response_model=ReplayCheckResponse)
def replay_finding(
    finding_id: str,
    session: Session = Depends(get_db_session),
) -> ReplayCheckResponse:
    return audit_repo.replay_finding_proof(session, finding_id)


@router.patch("/findings/{finding_id}/review", response_model=FindingRead)
def review_finding(
    finding_id: str,
    payload: FindingReviewUpdate,
    session: Session = Depends(get_db_session),
) -> FindingRead:
    return audit_repo.update_finding_review(session, finding_id, payload)
