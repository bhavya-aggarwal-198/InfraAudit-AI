"""Canonical engineering fact and chainage schemas."""

from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.common import (
    BoundingBox,
    ChainageType,
    EntityType,
    QuantityType,
    SourceReference,
)


class CanonicalChainage(BaseModel):
    """Normalised chainage preserving original notation and chainage type."""

    raw_text: str
    chainage_type: ChainageType = ChainageType.UNSPECIFIED
    km_value: Decimal
    metres_value: Decimal


class ExtractedBlock(BaseModel):
    """A text block or table row extracted from a document page."""

    text: str
    page_number: int = Field(ge=1)
    printed_page_label: str | None = None
    bounding_box: BoundingBox | None = None
    block_type: str = "text"
    table_or_drawing_id: str | None = None
    section: str | None = None
    extraction_method: str = "pymupdf"


class EngineeringFactCreate(BaseModel):
    """Structured engineering fact extracted from a document."""

    project_id: str
    document_id: str
    entity_id: str
    entity_type: EntityType
    entity_name: str
    structure_code: str | None = None
    chainage: CanonicalChainage | None = None
    quantity_type: QuantityType
    original_value: str
    original_unit: str = ""
    normalised_value: Decimal
    normalised_unit: str = ""
    source_reference: SourceReference
    verification_status: str = "EXTRACTED"


class EngineeringFactRead(EngineeringFactCreate):
    id: str


class VerificationCheck(BaseModel):
    """Record of an individual deterministic verification check."""

    check_name: str
    passed: bool
    detail: str


class AgentTraceEvent(BaseModel):
    """Execution record for a single logical agent step."""

    agent_id: str
    agent_name: str
    tier: int = Field(ge=1, le=4)
    model_name: str = "deterministic"
    status: str = "completed"  # pending | active | completed | failed | skipped
    decision: str | None = None
    input_summary: str = ""
    output_summary: str = ""
    duration_ms: float = 0.0
    memory_mb: float | None = None
    cache_hit: bool = False
    error: str | None = None
    timestamp: str = ""


class ReflectionStepRecord(BaseModel):
    """Structured record of one bounded reflection cycle (Stages A-G)."""

    cycle: int
    finding_title: str
    hypothesis_summary: str
    independent_check: str
    critic_objections: list[str] = Field(default_factory=list)
    corrective_action: str | None = None
    revised_conclusion: str | None = None
    evaluator_decision: str = "ACCEPT"
    models_used: list[str] = Field(default_factory=list)


class RetrievalDecisionRecord(BaseModel):
    """Trace explaining why standards clauses were retrieved, used, or rejected."""

    query: str
    sub_queries: list[str] = Field(default_factory=list)
    clauses_returned: list[str] = Field(default_factory=list)
    reranker_used: bool = False
    semantic_used: bool = False
    corrective_retry: bool = False
    decision: str = "AUTHENTICATED"
    reason: str = ""


class AuditCoverageLedger(BaseModel):
    """Comprehensive page, check, and entity coverage ledger for an audit run."""

    pages_total: int = 0
    pages_processed: int = 0
    pages_failed: int = 0
    applicable_checks: list[str] = Field(default_factory=list)
    completed_checks: list[str] = Field(default_factory=list)
    skipped_checks: list[str] = Field(default_factory=list)
    unsupported_checks: list[str] = Field(default_factory=list)
    unresolved_checks: list[str] = Field(default_factory=list)
    entities_extracted: int = 0
    entities_matched: int = 0
    entities_unmatched: int = 0
    coverage_status: str = "NO_VERIFIED_DISCREPANCIES"  # NO_VERIFIED_DISCREPANCIES | ALL_CHECKS_PASSED | AUDIT_INCOMPLETE | INSUFFICIENT_EVIDENCE
    extraction_methods_used: list[str] = Field(default_factory=list)


class FindingCreate(BaseModel):
    """Machine-generated engineering review observation."""

    project_id: str
    audit_id: str
    pipeline_name: str
    engineering_entity_id: str
    category: str = "engineering_consistency"
    subcategory: str = "general"
    component_identity: str | None = None
    chainage_label: str | None = None
    revision_info: str | None = None
    title: str
    description: str
    severity: str
    rule_id: str
    observed_value: str
    comparison_value: str | None = None
    expected_value: str | None = None
    units: str | None = None
    numerical_difference: str | None = None
    supporting_references: list[SourceReference] = Field(min_length=1)
    applicable_standard: str | None = None
    suggested_corrective_action: str = ""
    verification_checks: list[VerificationCheck] = Field(default_factory=list)
    extraction_uncertainty: str = "LOW"
    evidence_completeness: str = "COMPLETE"
    reflection_outcome: str | None = None
    machine_status: str = "VERIFIED_CANDIDATE"
    verification_status: str = "CONFIRMED_DISCREPANCY"
    chief_decision: str | None = None
    agent_execution_refs: list[str] = Field(default_factory=list)
    retrieval_trace: list[dict] = Field(default_factory=list)
