"""Pipeline 5 — Completeness abstention until a checklist is documented."""

from app.schemas.engineering import EngineeringFactRead, FindingCreate


def run_completeness_pipeline(
    project_id: str,
    audit_id: str,
    facts: list[EngineeringFactRead],
) -> tuple[list[FindingCreate], int]:
    """Return NOT_APPLICABLE behavior because no required-field checklist is documented."""
    del project_id, audit_id, facts
    return [], 0