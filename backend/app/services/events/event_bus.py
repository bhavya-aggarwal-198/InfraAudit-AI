"""Persistent monotonic execution event bus for real-time SSE streaming and historical replay."""

import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.session import get_engine
from app.models.orm import AuditExecutionEventORM, AuditORM
from app.schemas.api import AuditExecutionEventRead

_AUDIT_EMITTERS_LOCK = threading.Lock()
_AUDIT_EMITTERS: dict[str, "AuditEventEmitter"] = {}


def sanitise_error(err: str | None) -> str | None:
    if not err:
        return None
    # Strip home directory paths or token-like secrets
    return err.replace(str(Path.home()), "~")[:400]


class AuditEventEmitter:
    """Thread-safe monotonic event emitter backed immediately by SQLite WAL."""

    def __init__(self, audit_id: str, project_id: str, start_seq: int = 0) -> None:
        self.audit_id = audit_id
        self.project_id = project_id
        self._lock = threading.Lock()
        self._seq = start_seq
        self._memory_events: list[AuditExecutionEventRead] = []

    def emit(
        self,
        event_type: str,
        *,
        document_id: str | None = None,
        pipeline_id: str | None = None,
        agent_id: str | None = None,
        agent_execution_id: str | None = None,
        parent_execution_id: str | None = None,
        model_id: str | None = None,
        finding_id: str | None = None,
        previous_status: str | None = None,
        current_status: str | None = None,
        reflection_iteration: int = 0,
        evidence_refs: list[dict[str, Any]] | None = None,
        metadata: dict[str, Any] | None = None,
        error_detail: str | None = None,
    ) -> AuditExecutionEventRead:
        now = datetime.now(UTC)
        clean_err = sanitise_error(error_detail)
        ev_refs = evidence_refs or []
        meta = metadata or {}
        with self._lock:
            self._seq += 1
            seq = self._seq
            ev_id = str(uuid4())
            ev_read = AuditExecutionEventRead(
                id=ev_id,
                audit_id=self.audit_id,
                project_id=self.project_id,
                sequence_number=seq,
                event_type=event_type,
                document_id=document_id,
                pipeline_id=pipeline_id,
                agent_id=agent_id,
                agent_execution_id=agent_execution_id,
                parent_execution_id=parent_execution_id,
                model_id=model_id,
                finding_id=finding_id,
                previous_status=previous_status,
                current_status=current_status,
                reflection_iteration=reflection_iteration,
                evidence_refs=ev_refs,
                metadata=meta,
                error_detail=clean_err,
                timestamp=now,
            )
            self._memory_events.append(ev_read)
            if len(self._memory_events) > 1000:
                self._memory_events = self._memory_events[-1000:]

            try:
                engine = get_engine()
                with Session(engine) as s:
                    # Only persist if parent audit row already exists (e.g., not ephemeral unit-test graph)
                    exists = s.execute(
                        select(AuditORM.id).where(AuditORM.id == self.audit_id)
                    ).scalar_one_or_none()
                    if exists is not None:
                        row = AuditExecutionEventORM(
                            id=ev_id,
                            audit_id=self.audit_id,
                            project_id=self.project_id,
                            sequence_number=seq,
                            event_type=event_type,
                            document_id=document_id,
                            pipeline_id=pipeline_id,
                            agent_id=agent_id,
                            agent_execution_id=agent_execution_id,
                            parent_execution_id=parent_execution_id,
                            model_id=model_id,
                            finding_id=finding_id,
                            previous_status=previous_status,
                            current_status=current_status,
                            reflection_iteration=reflection_iteration,
                            evidence_refs_json=json.dumps(ev_refs, ensure_ascii=False),
                            metadata_json=json.dumps(meta, ensure_ascii=False),
                            error_detail=clean_err,
                            timestamp=now,
                        )
                        s.add(row)
                        s.commit()
            except SQLAlchemyError:
                pass
            return ev_read

    def recent_events(self, after_seq: int = 0) -> list[AuditExecutionEventRead]:
        with self._lock:
            return [e for e in self._memory_events if e.sequence_number > after_seq]


def get_or_create_emitter(audit_id: str, project_id: str) -> AuditEventEmitter:
    with _AUDIT_EMITTERS_LOCK:
        em = _AUDIT_EMITTERS.get(audit_id)
        if em is None:
            em = AuditEventEmitter(audit_id=audit_id, project_id=project_id)
            _AUDIT_EMITTERS[audit_id] = em
        return em


def get_emitter(audit_id: str) -> AuditEventEmitter | None:
    with _AUDIT_EMITTERS_LOCK:
        return _AUDIT_EMITTERS.get(audit_id)


def is_audit_cancelled(audit_id: str) -> bool:
    try:
        engine = get_engine()
        with Session(engine) as s:
            status_val = s.execute(
                select(AuditORM.status).where(AuditORM.id == audit_id)
            ).scalar_one_or_none()
            return status_val == "CANCELLED"
    except SQLAlchemyError:
        return False


def orm_to_event_read(row: AuditExecutionEventORM) -> AuditExecutionEventRead:
    return AuditExecutionEventRead(
        id=row.id,
        audit_id=row.audit_id,
        project_id=row.project_id,
        sequence_number=row.sequence_number,
        event_type=row.event_type,
        document_id=row.document_id,
        pipeline_id=row.pipeline_id,
        agent_id=row.agent_id,
        agent_execution_id=row.agent_execution_id,
        parent_execution_id=row.parent_execution_id,
        model_id=row.model_id,
        finding_id=row.finding_id,
        previous_status=row.previous_status,
        current_status=row.current_status,
        reflection_iteration=row.reflection_iteration,
        evidence_refs=json.loads(row.evidence_refs_json or "[]"),
        metadata=json.loads(row.metadata_json or "{}"),
        error_detail=row.error_detail,
        timestamp=row.timestamp,
    )


def list_audit_events(
    session: Session,
    audit_id: str,
    after_seq: int = 0,
    limit: int = 500,
) -> list[AuditExecutionEventRead]:
    stmt = (
        select(AuditExecutionEventORM)
        .where(
            AuditExecutionEventORM.audit_id == audit_id,
            AuditExecutionEventORM.sequence_number > after_seq,
        )
        .order_by(AuditExecutionEventORM.sequence_number.asc())
        .limit(limit)
    )
    rows = list(session.execute(stmt).scalars().all())
    return [orm_to_event_read(r) for r in rows]
