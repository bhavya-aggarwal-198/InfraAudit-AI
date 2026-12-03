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


class FindingCreate(BaseModel):
    """Machine-generated engineering review observation."""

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
    supporting_references: list[SourceReference] = Field(min_length=1)
    applicable_standard: str | None = None
    suggested_corrective_action: str = ""
    verification_checks: list[VerificationCheck] = Field(default_factory=list)
    extraction_uncertainty: str = "LOW"
    reflection_outcome: str | None = None
    machine_status: str = "VERIFIED_CANDIDATE"
