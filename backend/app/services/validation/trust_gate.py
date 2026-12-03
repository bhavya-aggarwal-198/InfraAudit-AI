"""Trust Gate: verifies extraction invariants before allowing Critical/Major findings."""

from dataclasses import dataclass, field
from decimal import Decimal

from app.schemas.common import EntityType, QuantityType
from app.schemas.engineering import EngineeringFactRead


@dataclass
class SourceTrustStatus:
    document_id: str
    table_or_source: str
    total_rows: int
    valid_rows: int
    status: str  # VERIFIED | EXTRACTION_SUSPECT
    reason: str | None = None


@dataclass
class TrustGateReport:
    sources: list[SourceTrustStatus] = field(default_factory=list)
    suspect_document_ids: set[str] = field(default_factory=set)

    @property
    def has_suspect_sources(self) -> bool:
        return len(self.suspect_document_ids) > 0


def evaluate_trust_gate(facts: list[EngineeringFactRead]) -> TrustGateReport:
    """Check extraction checksums per (document_id, extraction_method) before auditing.

    For road-segment tables, verifies `end_m - start_m == segment_length`.
    If > 20% of extracted rows in a raster/OCR table fail arithmetic checksums (e.g. clipped
    digits), the source is marked EXTRACTION_SUSPECT so no false-positive Critical/Major
    findings can rest on it.
    """
    by_seg: dict[tuple[str, str], dict[QuantityType, EngineeringFactRead]] = {}
    for f in facts:
        if f.entity_type == EntityType.ROAD_SEGMENT:
            by_seg.setdefault((f.document_id, f.entity_id), {})[f.quantity_type] = f

    doc_stats: dict[tuple[str, str], list[bool]] = {}
    for (doc_id, _), qmap in by_seg.items():
        if (
            QuantityType.SEGMENT_START_M in qmap
            and QuantityType.SEGMENT_END_M in qmap
            and QuantityType.SEGMENT_LENGTH in qmap
        ):
            s_val = qmap[QuantityType.SEGMENT_START_M].normalised_value
            e_val = qmap[QuantityType.SEGMENT_END_M].normalised_value
            l_val = qmap[QuantityType.SEGMENT_LENGTH].normalised_value
            method = qmap[QuantityType.SEGMENT_LENGTH].source_reference.extraction_method
            ok = abs((e_val - s_val) - l_val) <= Decimal(1)
            doc_stats.setdefault((doc_id, method), []).append(ok)

    report = TrustGateReport()
    for (doc_id, method), checks in doc_stats.items():
        total = len(checks)
        valid = sum(1 for c in checks if c)
        # Raster/OCR tables with >=2 rows and >20% arithmetic failures indicate clipped/misread OCR
        if "drawing" in method and total >= 2 and (valid / total) < 0.8:
            report.sources.append(
                SourceTrustStatus(
                    document_id=doc_id,
                    table_or_source=method,
                    total_rows=total,
                    valid_rows=valid,
                    status="EXTRACTION_SUSPECT",
                    reason=f"Only {valid}/{total} OCR table rows passed end - start == length checksum.",
                )
            )
            report.suspect_document_ids.add(doc_id)
        else:
            report.sources.append(
                SourceTrustStatus(
                    document_id=doc_id,
                    table_or_source=method,
                    total_rows=total,
                    valid_rows=valid,
                    status="VERIFIED",
                )
            )

    return report
