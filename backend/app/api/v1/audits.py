"""Audit execution, status, and cancellation endpoints."""

import json

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database.session import get_db_session
from app.repositories import audit_repo
from app.schemas.api import AuditCreate, AuditRead

router = APIRouter(tags=["audits"])


@router.post(
    "/projects/{project_id}/audits",
    response_model=AuditRead,
    status_code=status.HTTP_201_CREATED,
)
def start_audit(
    project_id: str,
    payload: AuditCreate | None = None,
    session: Session = Depends(get_db_session),
) -> AuditRead:
    req = payload or AuditCreate()
    return audit_repo.run_project_audit(
        session=session,
        project_id=project_id,
        pipelines=req.pipelines,
        allow_concurrent=req.allow_concurrent,
        audit_mode=req.audit_mode.value,
        use_llm=req.use_llm,
        disable_cache=req.disable_cache,
    )


@router.get("/projects/{project_id}/audits", response_model=list[AuditRead])
def list_project_audits(
    project_id: str,
    session: Session = Depends(get_db_session),
) -> list[AuditRead]:
    return audit_repo.list_project_audits(session, project_id)


@router.get("/audits/{audit_id}", response_model=AuditRead)
def get_audit(
    audit_id: str,
    session: Session = Depends(get_db_session),
) -> AuditRead:
    audit = audit_repo.get_audit_or_404(session, audit_id)
    return audit_repo.orm_to_audit_read(audit)


@router.post("/audits/{audit_id}/cancel", response_model=AuditRead)
def cancel_audit(
    audit_id: str,
    session: Session = Depends(get_db_session),
) -> AuditRead:
    return audit_repo.cancel_audit(session, audit_id)


@router.get("/audits/{audit_id}/events")
def stream_audit_events(
    audit_id: str,
    session: Session = Depends(get_db_session),
) -> StreamingResponse:
    """Server-Sent Events snapshot stream of persisted audit status and metrics."""
    audit = audit_repo.get_audit_or_404(session, audit_id)
    read_model = audit_repo.orm_to_audit_read(audit)

    def _event_gen():
        payload = read_model.model_dump(mode="json")
        yield f"event: audit_status\ndata: {json.dumps(payload)}\n\n"

    return StreamingResponse(_event_gen(), media_type="text/event-stream")
