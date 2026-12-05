"""SQLAlchemy ORM models for InfraAudit AI."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _uuid() -> str:
    return str(uuid4())


class ProjectORM(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    highway_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    state_region: Mapped[str | None] = mapped_column(String(128), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    documents: Mapped[list["DocumentORM"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    audits: Mapped[list["AuditORM"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class DocumentORM(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_extension: Mapped[str] = mapped_column(String(16), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    document_category: Mapped[str] = mapped_column(String(64), default="DPR_CHAPTER")
    revision: Mapped[str] = mapped_column(String(64), default="R0")
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    processing_status: Mapped[str] = mapped_column(String(32), default="PENDING")
    support_level: Mapped[str] = mapped_column(String(32), default="SUPPORTED")
    understanding_report_json: Mapped[str] = mapped_column(Text, default="{}")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    project: Mapped["ProjectORM"] = relationship(back_populates="documents")
    pages: Mapped[list["DocumentPageORM"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    facts: Mapped[list["EngineeringFactORM"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class DocumentPageORM(Base):
    __tablename__ = "document_pages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    printed_page_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    page_type: Mapped[str] = mapped_column(String(32), default="NATIVE_TEXT")
    page_width: Mapped[float] = mapped_column(Float, default=0.0)
    page_height: Mapped[float] = mapped_column(Float, default=0.0)
    rotation: Mapped[int] = mapped_column(Integer, default=0)
    raw_text: Mapped[str] = mapped_column(Text, default="")
    blocks_json: Mapped[str] = mapped_column(Text, default="[]")
    extraction_method: Mapped[str] = mapped_column(String(64), default="pymupdf")

    document: Mapped["DocumentORM"] = relationship(back_populates="pages")


class EngineeringFactORM(Base):
    __tablename__ = "engineering_facts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    entity_id: Mapped[str] = mapped_column(String(64), index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_name: Mapped[str] = mapped_column(String(255), nullable=False)
    structure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    chainage_raw: Mapped[str | None] = mapped_column(String(128), nullable=True)
    chainage_type: Mapped[str] = mapped_column(String(32), default="unspecified")
    chainage_km: Mapped[str | None] = mapped_column(String(32), nullable=True)
    chainage_m: Mapped[str | None] = mapped_column(String(32), nullable=True)
    quantity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    original_value: Mapped[str] = mapped_column(String(128), nullable=False)
    original_unit: Mapped[str] = mapped_column(String(32), default="")
    normalised_value: Mapped[str] = mapped_column(String(128), nullable=False)
    normalised_unit: Mapped[str] = mapped_column(String(32), default="")
    page_number: Mapped[int] = mapped_column(Integer, default=1)
    printed_page_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    section: Mapped[str | None] = mapped_column(String(255), nullable=True)
    table_or_drawing_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    bounding_box_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_text: Mapped[str] = mapped_column(Text, default="")
    extraction_method: Mapped[str] = mapped_column(String(64), default="deterministic_regex")
    verification_status: Mapped[str] = mapped_column(String(32), default="EXTRACTED")

    document: Mapped["DocumentORM"] = relationship(back_populates="facts")


class AuditORM(Base):
    __tablename__ = "audits"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="QUEUED", index=True)
    audit_mode: Mapped[str] = mapped_column(String(32), default="fast")
    pipelines_requested: Mapped[str] = mapped_column(Text, default='["consistency"]')
    pipelines_executed: Mapped[str] = mapped_column(Text, default="[]")
    pipelines_skipped: Mapped[str] = mapped_column(Text, default="[]")
    documents_reviewed: Mapped[int] = mapped_column(Integer, default=0)
    facts_compared: Mapped[int] = mapped_column(Integer, default=0)
    findings_count: Mapped[int] = mapped_column(Integer, default=0)
    unresolved_findings_count: Mapped[int] = mapped_column(Integer, default=0)
    rejected_findings_count: Mapped[int] = mapped_column(Integer, default=0)
    config_version: Mapped[str] = mapped_column(String(32), default="4.0.0")
    code_commit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model_versions_json: Mapped[str] = mapped_column(Text, default="{}")
    cache_keys_json: Mapped[str] = mapped_column(Text, default="[]")
    coverage_ledger_json: Mapped[str] = mapped_column(Text, default="{}")
    agent_traces_json: Mapped[str] = mapped_column(Text, default="[]")
    reflection_history_json: Mapped[str] = mapped_column(Text, default="[]")
    retrieval_traces_json: Mapped[str] = mapped_column(Text, default="[]")
    unresolved_findings_json: Mapped[str] = mapped_column(Text, default="[]")
    rejected_findings_json: Mapped[str] = mapped_column(Text, default="[]")
    peak_ram_mb: Mapped[float] = mapped_column(Float, default=0.0)
    model_calls: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    project: Mapped["ProjectORM"] = relationship(back_populates="audits")
    findings: Mapped[list["FindingORM"]] = relationship(
        back_populates="audit", cascade="all, delete-orphan"
    )


class FindingORM(Base):
    __tablename__ = "findings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    audit_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("audits.id", ondelete="CASCADE"), index=True
    )
    pipeline_name: Mapped[str] = mapped_column(String(64), nullable=False)
    engineering_entity_id: Mapped[str] = mapped_column(String(128), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    rule_id: Mapped[str] = mapped_column(String(64), nullable=False)
    observed_value: Mapped[str] = mapped_column(String(128), nullable=False)
    comparison_value: Mapped[str | None] = mapped_column(String(128), nullable=True)
    expected_value: Mapped[str | None] = mapped_column(String(128), nullable=True)
    units: Mapped[str | None] = mapped_column(String(32), nullable=True)
    numerical_difference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    supporting_references_json: Mapped[str] = mapped_column(Text, default="[]")
    applicable_standard: Mapped[str | None] = mapped_column(String(255), nullable=True)
    suggested_corrective_action: Mapped[str] = mapped_column(Text, default="")
    verification_checks_json: Mapped[str] = mapped_column(Text, default="[]")
    extraction_uncertainty: Mapped[str] = mapped_column(String(32), default="LOW")
    evidence_completeness: Mapped[str] = mapped_column(String(32), default="COMPLETE")
    reflection_outcome: Mapped[str | None] = mapped_column(String(255), nullable=True)
    machine_status: Mapped[str] = mapped_column(String(32), default="VERIFIED_CANDIDATE")
    verification_status: Mapped[str] = mapped_column(String(32), default="CONFIRMED_DISCREPANCY")
    category: Mapped[str] = mapped_column(String(64), default="engineering_consistency")
    component_identity: Mapped[str | None] = mapped_column(String(128), nullable=True)
    chainage_label: Mapped[str | None] = mapped_column(String(128), nullable=True)
    revision_info: Mapped[str | None] = mapped_column(String(64), nullable=True)
    chief_decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    agent_execution_refs_json: Mapped[str] = mapped_column(Text, default="[]")
    revision_status: Mapped[str] = mapped_column(String(32), default="NEW")
    proof_json: Mapped[str] = mapped_column(Text, default="{}")
    human_review_status: Mapped[str] = mapped_column(String(32), default="PENDING")
    human_review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    audit: Mapped["AuditORM"] = relationship(back_populates="findings")


class AuditExecutionEventORM(Base):
    """Persistent monotonic execution event log for live observability and historical replay."""

    __tablename__ = "audit_execution_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    audit_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("audits.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    sequence_number: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    document_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    pipeline_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    agent_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    agent_execution_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    parent_execution_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    finding_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    previous_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    current_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reflection_iteration: Mapped[int] = mapped_column(Integer, default=0)
    evidence_refs_json: Mapped[str] = mapped_column(Text, default="[]")
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
