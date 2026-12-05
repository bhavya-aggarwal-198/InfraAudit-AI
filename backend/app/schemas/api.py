"""API request and response DTOs."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import (
    AuditMode,
    AuditStatus,
    HumanReviewStatus,
    SourceReference,
)
from app.schemas.engineering import VerificationCheck


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    highway_code: str | None = Field(default=None, max_length=64)
    state_region: str | None = Field(default=None, max_length=128)
    description: str | None = None


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    highway_code: str | None = None
    state_region: str | None = None
    description: str | None = None
    created_at: datetime
    updated_at: datetime


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    original_filename: str
    file_extension: str
    file_size_bytes: int
    sha256_hash: str
    document_category: str
    revision: str
    page_count: int
    processing_status: str
    support_level: str = "SUPPORTED"
    error_message: str | None = None
    created_at: datetime


class DocumentPageRead(BaseModel):
    id: str
    document_id: str
    page_number: int
    printed_page_label: str | None = None
    page_type: str
    page_width: float
    page_height: float
    rotation: int
    raw_text: str
    extraction_method: str


class AuditCreate(BaseModel):
    pipelines: list[str] = Field(default_factory=lambda: ["consistency"])
    audit_mode: AuditMode = AuditMode.FAST
    use_llm: bool | None = None
    disable_cache: bool = False
    allow_concurrent: bool = False


class AuditRead(BaseModel):
    id: str
    project_id: str
    status: AuditStatus
    audit_mode: str = "fast"
    pipelines_requested: list[str]
    pipelines_executed: list[str]
    pipelines_skipped: list[str]
    documents_reviewed: int
    facts_compared: int
    findings_count: int
    unresolved_findings_count: int = 0
    rejected_findings_count: int = 0
    config_version: str = "4.0.0"
    code_commit: str | None = None
    model_versions: dict = Field(default_factory=dict)
    cache_keys: list[str] = Field(default_factory=list)
    coverage_ledger: dict = Field(default_factory=dict)
    agent_traces: list[dict] = Field(default_factory=list)
    reflection_history: list[dict] = Field(default_factory=list)
    retrieval_traces: list[dict] = Field(default_factory=list)
    unresolved_findings: list[dict] = Field(default_factory=list)
    rejected_findings: list[dict] = Field(default_factory=list)
    peak_ram_mb: float = 0.0
    model_calls: int = 0
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class FindingRead(BaseModel):
    id: str
    project_id: str
    audit_id: str
    pipeline_name: str
    engineering_entity_id: str
    title: str
    description: str
    severity: str
    rule_id: str
    observed_value: str
    comparison_value: str | None = None
    expected_value: str | None = None
    units: str | None = None
    numerical_difference: str | None = None
    supporting_references: list[SourceReference]
    applicable_standard: str | None = None
    suggested_corrective_action: str
    verification_checks: list[VerificationCheck]
    extraction_uncertainty: str
    evidence_completeness: str = "COMPLETE"
    reflection_outcome: str | None = None
    machine_status: str
    verification_status: str = "CONFIRMED_DISCREPANCY"
    category: str = "engineering_consistency"
    component_identity: str | None = None
    chainage_label: str | None = None
    revision_info: str | None = None
    chief_decision: str | None = None
    agent_execution_refs: list[str] = Field(default_factory=list)
    revision_status: str = "NEW"
    proof: dict = Field(default_factory=dict)
    human_review_status: HumanReviewStatus
    human_review_notes: str | None = None
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class FindingReviewUpdate(BaseModel):
    human_review_status: HumanReviewStatus
    human_review_notes: str | None = None
    reviewed_by: str = Field(min_length=1, max_length=128)


class ReplayCheckResponse(BaseModel):
    finding_id: str
    replay_status: str  # VERIFIED | INVALIDATED_HASH_CHANGED | MISSING_SOURCE
    recomputed_difference: str | None = None
    stored_proof: dict = Field(default_factory=dict)
    detail: str


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    database_ok: bool


class ModelInfo(BaseModel):
    name: str
    provider: str = "ollama"
    role: str = ""
    modality: str = "text"
    availability: str = "AVAILABLE"
    last_successful_inference: str | None = None
    latency_seconds: float | None = None
    failure_reason: str | None = None
    fallback: str | None = None
    size_bytes: int | None = None
    digest: str | None = None
    recommended_num_ctx: int = 4096
    available: bool = True


class ModelHealthResponse(BaseModel):
    ollama_reachable: bool
    endpoint: str
    models: list[ModelInfo]
    degraded_count: int = 0
    unavailable_count: int = 0
    error: str | None = None
