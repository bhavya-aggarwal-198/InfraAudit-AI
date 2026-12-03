"""Canary self-test: verifies pipeline detection capability before each audit run."""

from decimal import Decimal

from app.pipelines.consistency import run_consistency_pipeline
from app.pipelines.geometry import run_geometry_pipeline
from app.schemas.common import EntityType, QuantityType, SourceReference
from app.schemas.engineering import EngineeringFactRead
from app.services.normalization.chainage import parse_chainage


def _canary_fact(
    doc_id: str,
    eid: str,
    etype: EntityType,
    ename: str,
    code: str,
    qtype: QuantityType,
    val: str,
    unit: str,
    ch: str | None = None,
) -> EngineeringFactRead:
    return EngineeringFactRead(
        id=f"canary_{doc_id}_{eid}_{qtype.value}",
        project_id="canary",
        document_id=doc_id,
        entity_id=eid,
        entity_type=etype,
        entity_name=ename,
        structure_code=code,
        chainage=parse_chainage(ch) if ch else None,
        quantity_type=qtype,
        original_value=val,
        original_unit=unit,
        normalised_value=Decimal(val),
        normalised_unit=unit,
        source_reference=SourceReference(
            document_id=doc_id,
            original_filename="canary.pdf",
            page_number=1,
            source_text=f"{ename} {qtype.value}: {val} {unit}",
            extraction_method="canary",
        ),
    )


def run_canary_self_test() -> tuple[int, int]:
    """Run 3 synthetic canary mutations and return (caught_count, total_canaries)."""
    caught = 0

    # Canary 1: Chainage arithmetic mismatch
    c1_facts = [
        _canary_fact("d1", "seg1", EntityType.ROAD_SEGMENT, "Seg 1", "TCS-1", QuantityType.SEGMENT_START_M, "1000", "m", "1+000"),
        _canary_fact("d1", "seg1", EntityType.ROAD_SEGMENT, "Seg 1", "TCS-1", QuantityType.SEGMENT_END_M, "1500", "m", "1+000"),
        _canary_fact("d1", "seg1", EntityType.ROAD_SEGMENT, "Seg 1", "TCS-1", QuantityType.SEGMENT_LENGTH, "700", "m", "1+000"),
    ]
    f1, _ = run_geometry_pipeline("canary", "canary_1", c1_facts)
    if any(f.rule_id == "GEOM-CHAINAGE-001" for f in f1):
        caught += 1

    # Canary 2: Width conflict
    c2_facts = [
        _canary_fact("d1", "t1", EntityType.TCS, "TCS-1 (main_carriageway)", "TCS-1", QuantityType.CARRIAGEWAY_WIDTH, "7", "m"),
        _canary_fact("d1", "t2", EntityType.TCS, "TCS-1 (main_carriageway)", "TCS-1", QuantityType.CARRIAGEWAY_WIDTH, "5", "m"),
    ]
    f2, _ = run_consistency_pipeline("canary", "canary_2", c2_facts)
    if any("CARRIAGEWAY_WIDTH" in f.rule_id for f in f2):
        caught += 1

    # Canary 3: Layer thickness conflict
    c3_facts = [
        _canary_fact("d1", "t1", EntityType.TCS, "TCS-1 (main_carriageway)", "TCS-1", QuantityType.BC_THICKNESS, "40", "mm"),
        _canary_fact("d1", "t2", EntityType.TCS, "TCS-1 (main_carriageway)", "TCS-1", QuantityType.BC_THICKNESS, "10", "mm"),
    ]
    f3, _ = run_consistency_pipeline("canary", "canary_3", c3_facts)
    if any("BC_THICKNESS" in f.rule_id for f in f3):
        caught += 1

    return caught, 3
