"""Typed LangGraph state for InfraAudit AI multi-agent workflow."""

from typing import Any, TypedDict

from app.schemas.engineering import EngineeringFactRead, FindingCreate


class AuditGraphState(TypedDict, total=False):
    project_id: str
    audit_id: str
    pipelines_requested: list[str]
    pipelines_executed: list[str]
    pipelines_skipped: list[str]
    facts: list[EngineeringFactRead]
    suspect_document_ids: set[str]
    suspect_tables: set[tuple[str, int, str]]
    candidate_findings: list[FindingCreate]
    verified_findings: list[FindingCreate]
    rejected_findings: list[dict[str, Any]]
    reflection_cycle: int
    max_reflection_cycles: int
    needs_refinement: bool
    use_llm: bool
    ollama_base_url: str
    model_calls: int
    facts_compared: int
    audit_plan: list[str]
    node_trace: list[str]
