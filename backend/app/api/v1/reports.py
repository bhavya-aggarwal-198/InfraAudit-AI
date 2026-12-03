"""Audit report and file export endpoints."""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import ValidationError
from app.database.session import get_db_session
from app.repositories import audit_repo
from app.schemas.api import DocumentRead, ProjectRead
from app.services.reporting.exporter import build_audit_report_dict, write_report_artifact

router = APIRouter(tags=["reports"])


@router.get("/audits/{audit_id}/report")
def get_audit_report(
    audit_id: str,
    session: Session = Depends(get_db_session),
) -> dict:
    audit_orm = audit_repo.get_audit_or_404(session, audit_id)
    audit = audit_repo.orm_to_audit_read(audit_orm)
    project_orm = audit_repo.get_project_or_404(session, audit.project_id)
    project = ProjectRead.model_validate(project_orm)
    docs = [
        DocumentRead.model_validate(d)
        for d in audit_repo.list_project_documents(session, audit.project_id)
    ]
    findings = audit_repo.list_audit_findings(session, audit_id)
    return build_audit_report_dict(project, audit, docs, findings)


@router.get("/audits/{audit_id}/export")
def export_audit_report(
    audit_id: str,
    format: str = Query(default="json", pattern="^(json|csv|pdf|xlsx)$"),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    audit_orm = audit_repo.get_audit_or_404(session, audit_id)
    audit = audit_repo.orm_to_audit_read(audit_orm)
    project_orm = audit_repo.get_project_or_404(session, audit.project_id)
    project = ProjectRead.model_validate(project_orm)
    docs = [
        DocumentRead.model_validate(d)
        for d in audit_repo.list_project_documents(session, audit.project_id)
    ]
    findings = audit_repo.list_audit_findings(session, audit_id)
    report_data = build_audit_report_dict(project, audit, docs, findings)

    try:
        file_path = write_report_artifact(settings.outputs_dir, audit_id, format, report_data, findings)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc

    media_types = {
        "json": "application/json",
        "csv": "text/csv",
        "pdf": "application/pdf",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }
    return FileResponse(
        path=str(file_path),
        media_type=media_types[format],
        filename=file_path.name,
    )
