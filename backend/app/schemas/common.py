"""Common enums and provenance schemas for InfraAudit AI."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class DocumentCategory(StrEnum):
    DPR_CHAPTER = "DPR_CHAPTER"
    TECHNICAL_SCHEDULE = "TECHNICAL_SCHEDULE"
    BOQ = "BOQ"
    DRAWING = "DRAWING"
    TYPICAL_CROSS_SECTION = "TYPICAL_CROSS_SECTION"
    ALIGNMENT_DRAWING = "ALIGNMENT_DRAWING"
    PAVEMENT_DESIGN = "PAVEMENT_DESIGN"
    DRAINAGE = "DRAINAGE"
    BRIDGE_GAD = "BRIDGE_GAD"
    MATERIAL_SPEC = "MATERIAL_SPEC"
    CONTRACT_DOC = "CONTRACT_DOC"
    INSPECTION_REPORT = "INSPECTION_REPORT"
    REVISION_ADDENDUM = "REVISION_ADDENDUM"
    SURVEY = "SURVEY"
    STANDARD = "STANDARD"
    UNCLASSIFIED = "UNCLASSIFIED"
    OTHER = "OTHER"


class AuditMode(StrEnum):
    FAST = "fast"
    BALANCED = "balanced"
    DEEP = "deep"


class ChainageType(StrEnum):
    EXISTING = "existing"
    PROPOSED = "proposed"
    DESIGN = "design"
    UNSPECIFIED = "unspecified"


class EntityType(StrEnum):
    HIGHWAY_PROJECT = "HIGHWAY_PROJECT"
    ROAD_SEGMENT = "ROAD_SEGMENT"
    TCS = "TCS"
    BRIDGE = "BRIDGE"
    CULVERT = "CULVERT"
    FLYOVER = "FLYOVER"
    UNDERPASS = "UNDERPASS"
    INTERCHANGE = "INTERCHANGE"
    CARRIAGEWAY = "CARRIAGEWAY"
    PAVEMENT_LAYER = "PAVEMENT_LAYER"
    MEDIAN = "MEDIAN"
    SHOULDER = "SHOULDER"
    EMBANKMENT = "EMBANKMENT"
    BOQ_ITEM = "BOQ_ITEM"
    SCHEDULE_ENTRY = "SCHEDULE_ENTRY"


class QuantityType(StrEnum):
    OVERALL_BRIDGE_LENGTH = "overall_bridge_length"
    SPAN_LENGTH = "span_length"
    EFFECTIVE_LENGTH = "effective_length"
    DECK_WIDTH = "deck_width"
    CARRIAGEWAY_WIDTH = "carriageway_width"
    MEDIAN_WIDTH = "median_width"
    PAVED_SHOULDER_WIDTH = "paved_shoulder_width"
    EARTHEN_SHOULDER_WIDTH = "earthen_shoulder_width"
    SERVICE_ROAD_WIDTH = "service_road_width"
    SLIP_ROAD_WIDTH = "slip_road_width"
    CONNECTING_ROAD_WIDTH = "connecting_road_width"
    CONNECTING_ROAD_PRESENT = "connecting_road_present"
    CAMBER_PERCENT = "camber_percent"
    BC_THICKNESS = "bc_thickness"
    DBM_THICKNESS = "dbm_thickness"
    WMM_THICKNESS = "wmm_thickness"
    GSB_THICKNESS = "gsb_thickness"
    SUBGRADE_THICKNESS = "subgrade_thickness"
    EFFECTIVE_CBR_PERCENT = "effective_cbr_percent"
    LANE_COUNT = "lane_count"
    DESIGN_SPEED = "design_speed"
    CHAINAGE_LOCATION = "chainage_location"
    SEGMENT_START_M = "segment_start_m"
    SEGMENT_END_M = "segment_end_m"
    SEGMENT_LENGTH = "segment_length"
    TCS_DESCRIPTION_TEXT = "tcs_description_text"
    CULVERT_SPAN = "culvert_span"


class Severity(StrEnum):
    CRITICAL = "Critical"
    MAJOR = "Major"
    MINOR = "Minor"
    ADVISORY = "Advisory"
    INFORMATIONAL = "Informational"
    UNDETERMINED = "Undetermined"


class VerificationStatus(StrEnum):
    CONFIRMED_DISCREPANCY = "CONFIRMED_DISCREPANCY"
    VERIFIED_AGREEMENT = "VERIFIED_AGREEMENT"
    POTENTIAL_DISCREPANCY = "POTENTIAL_DISCREPANCY"
    CANNOT_ASSESS = "CANNOT_ASSESS"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    REJECTED_HYPOTHESIS = "REJECTED_HYPOTHESIS"


class EvaluatorDecision(StrEnum):
    ACCEPT = "ACCEPT"
    REJECT = "REJECT"
    REQUEST_REEXTRACTION = "REQUEST_REEXTRACTION"
    REQUEST_RETRIEVAL = "REQUEST_RETRIEVAL"
    REQUEST_RECALCULATION = "REQUEST_RECALCULATION"
    REQUIRE_HUMAN_REVIEW = "REQUIRE_HUMAN_REVIEW"


class ChiefDecision(StrEnum):
    APPROVE_FINDING = "APPROVE_FINDING"
    REJECT_FINDING = "REJECT_FINDING"
    REQUEST_REANALYSIS = "REQUEST_REANALYSIS"
    REQUIRE_HUMAN_REVIEW = "REQUIRE_HUMAN_REVIEW"


class EvidenceCompleteness(StrEnum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    INSUFFICIENT = "INSUFFICIENT"


class MachineStatus(StrEnum):
    VERIFIED_CANDIDATE = "VERIFIED_CANDIDATE"
    REJECTED = "REJECTED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    NOT_EVALUATED = "NOT_EVALUATED"


class HumanReviewStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CORRECTED = "CORRECTED"
    ESCALATED = "ESCALATED"


class AuditStatus(StrEnum):
    PENDING = "PENDING"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    PROCESSING = "PROCESSING"
    AUDITED = "AUDITED"
    UNSUPPORTED = "UNSUPPORTED"
    COMPLETED = "COMPLETED"
    COMPLETED_WITH_FINDINGS = "COMPLETED_WITH_FINDINGS"
    COMPLETED_WITH_LIMITATIONS = "COMPLETED_WITH_LIMITATIONS"
    INCONCLUSIVE = "INCONCLUSIVE"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class ExtractionUncertainty(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class BoundingBox(BaseModel):
    """PDF bounding box in points from top-left origin."""

    x0: float
    y0: float
    x1: float
    y1: float
    page_width: float
    page_height: float
    rotation: int = 0
    coordinate_system: Literal["pdf_points_top_left"] = "pdf_points_top_left"


class SourceReference(BaseModel):
    """Exact provenance reference to a source document location."""

    document_id: str
    original_filename: str
    page_number: int = Field(ge=1)
    printed_page_label: str | None = None
    section: str | None = None
    table_or_drawing_id: str | None = None
    bounding_box: BoundingBox | None = None
    source_text: str
    extraction_method: str
