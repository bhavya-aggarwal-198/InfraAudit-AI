"""Pipeline dispatcher registry for worker_node."""

from app.pipelines.anomaly import run_anomaly_pipeline
from app.pipelines.completeness import run_completeness_pipeline
from app.pipelines.geometry import run_geometry_pipeline
from app.pipelines.vision import run_vision_pipeline
from app.schemas.engineering import EngineeringFactRead, FindingCreate


def run_registered_pipeline(
    pipeline_name: str,
    project_id: str,
    audit_id: str,
    facts: list[EngineeringFactRead],
    suspect_document_ids: set[str] | None = None,
    suspect_tables: set[tuple[str, int, str]] | None = None,
) -> tuple[bool, list[FindingCreate], int]:
    """Run a fact-based validation pipeline by name."""
    if pipeline_name == "geometry":
        findings, count = run_geometry_pipeline(
            project_id,
            audit_id,
            facts,
            suspect_document_ids=suspect_document_ids,
            suspect_tables=suspect_tables,
        )
        return True, findings, count
    if pipeline_name == "completeness":
        findings, count = run_completeness_pipeline(project_id, audit_id, facts)
        return True, findings, count
    if pipeline_name == "anomaly":
        findings, count = run_anomaly_pipeline(project_id, audit_id, facts)
        return True, findings, count
    if pipeline_name == "vision":
        findings, count = run_vision_pipeline(project_id, audit_id, facts)
        return True, findings, count
    return False, [], 0
