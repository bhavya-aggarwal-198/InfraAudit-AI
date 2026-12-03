"""Pipeline 5 — Completeness validation against explicit project checklists."""

from app.schemas.engineering import EngineeringFactRead, FindingCreate


def run_completeness_pipeline(
    project_id: str,
    audit_id: str,
    facts: list[EngineeringFactRead],
) -> tuple[list[FindingCreate], int]:
    """Completeness is NOT_APPLICABLE until a documented, project-specific checklist exists."""
    del project_id, audit_id, facts
    return [], 0
