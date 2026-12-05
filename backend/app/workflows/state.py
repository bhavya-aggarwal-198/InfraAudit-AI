"""Typed LangGraph state for InfraAudit AI V4 hierarchical multi-agent orchestration."""

from pathlib import Path
from typing import Any, TypedDict

from app.schemas.engineering import EngineeringFactRead, ExtractedBlock, FindingCreate


class AuditGraphState(TypedDict, total=False):
    project_id: str
    audit_id: str
    audit_mode: str  # fast | balanced | deep
    use_llm: bool
    disable_cache: bool
    ollama_base_url: str
    cache_dir: Path | None
    standards_dir: Path | None
    bge_small_dir: Path | None
    bge_reranker_dir: Path | None

    # Document intelligence & coverage inputs
    document_hashes: dict[str, str]
    document_understandings: list[dict[str, Any]]
    pages_total: int
    pages_processed: int
    pages_failed: int
    extraction_methods_used: list[str]

    # Extracted facts & raw blocks
    facts: list[EngineeringFactRead]
    blocks_with_doc: list[tuple[str, str, ExtractedBlock]]
    suspect_document_ids: set[str]
    suspect_tables: set[tuple[str, int, str]]

    # Planning & pipeline execution
    pipelines_requested: list[str]
    audit_plan: list[str]
    pipelines_executed: list[str]
    pipelines_skipped: list[str]
    unsupported_checks: list[str]
    facts_compared: int

    # Reflection & adjudication state
    candidate_findings: list[FindingCreate]
    independent_checks: dict[int, dict[str, Any]]
    critic_results: dict[int, dict[str, Any]]
    corrective_action: str
    reflection_cycle: int
    max_reflection_cycles: int
    last_reflection_signature: str
    evaluator_decision: str
    needs_refinement: bool
    reflection_history: list[dict[str, Any]]
    retrieval_traces: list[dict[str, Any]]
    chief_adjudications: dict[int, dict[str, Any]]

    # Final partitioned outputs & traces
    verified_findings: list[FindingCreate]
    unresolved_findings: list[dict[str, Any]]
    rejected_findings: list[dict[str, Any]]
    coverage_ledger: dict[str, Any]
    agent_traces: list[dict[str, Any]]
    node_trace: list[str]
    model_calls: int
    peak_ram_mb: float
