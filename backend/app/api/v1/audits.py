"""Audit execution, status, cancellation, and real-time monotonic SSE event streaming endpoints."""

import json
import time

from fastapi import APIRouter, Depends, Header, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.database.session import get_db_session, get_engine
from app.repositories import audit_repo
from app.schemas.api import AuditCreate, AuditExecutionEventRead, AuditRead
from app.services.events.event_bus import list_audit_events

router = APIRouter(tags=["audits"])

_TERMINAL_STATUSES = {
    "AUDITED",
    "UNSUPPORTED",
    "COMPLETED",
    "COMPLETED_WITH_FINDINGS",
    "COMPLETED_WITH_LIMITATIONS",
    "INCONCLUSIVE",
    "PARTIAL",
    "FAILED",
    "CANCELLED",
}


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
    if req.async_execution:
        return audit_repo.start_background_audit(
            session=session,
            project_id=project_id,
            pipelines=req.pipelines,
            allow_concurrent=req.allow_concurrent,
            audit_mode=req.audit_mode.value,
            use_llm=req.use_llm,
            disable_cache=req.disable_cache,
        )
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


@router.get("/audits/{audit_id}/events/history", response_model=list[AuditExecutionEventRead])
def get_audit_event_history(
    audit_id: str,
    after_seq: int = Query(default=0, ge=0),
    project_id: str | None = Query(default=None),
    session: Session = Depends(get_db_session),
) -> list[AuditExecutionEventRead]:
    """Return persisted monotonic execution events for replay and page-refresh recovery."""
    audit = audit_repo.get_audit_or_404(session, audit_id)
    if project_id and audit.project_id != project_id:
        raise NotFoundError(f"Audit '{audit_id}' not found in project '{project_id}'.")
    return list_audit_events(session, audit_id, after_seq=after_seq, limit=1000)


@router.get("/audits/{audit_id}/events")
def stream_audit_events(
    audit_id: str,
    after_seq: int = Query(default=0, ge=0),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    session: Session = Depends(get_db_session),
) -> StreamingResponse:
    """Monotonic Server-Sent Events stream with Last-Event-ID replay and live tailing."""
    audit = audit_repo.get_audit_or_404(session, audit_id)
    start_seq = after_seq
    if last_event_id and last_event_id.isdigit():
        start_seq = max(start_seq, int(last_event_id))

    initial_snapshot = audit_repo.orm_to_audit_read(audit)

    def _event_gen():
        cursor_seq = start_seq
        engine = get_engine()
        # 1. Emit initial snapshot
        snap_json = json.dumps(initial_snapshot.model_dump(mode="json"))
        yield f"event: audit_status\ndata: {snap_json}\n\n"

        # 2. Replay persisted events > cursor_seq and tail live while RUNNING/QUEUED
        max_idle_polls = 600
        polls = 0
        while polls < max_idle_polls:
            with Session(engine) as s:
                events = list_audit_events(s, audit_id, after_seq=cursor_seq, limit=200)
                for ev in events:
                    cursor_seq = ev.sequence_number
                    ev_json = json.dumps(ev.model_dump(mode="json"))
                    yield f"id: {ev.sequence_number}\nevent: {ev.event_type}\ndata: {ev_json}\n\n"

                cur_audit = audit_repo.get_audit_or_404(s, audit_id)
                if cur_audit.status in _TERMINAL_STATUSES:
                    final_json = json.dumps(audit_repo.orm_to_audit_read(cur_audit).model_dump(mode="json"))
                    yield f"event: audit_status\ndata: {final_json}\n\n"
                    break

            polls += 1
            time.sleep(0.4)

    return StreamingResponse(_event_gen(), media_type="text/event-stream")
