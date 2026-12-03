"""Unit tests for entity matching and deterministic consistency validation."""

from decimal import Decimal

from app.pipelines.consistency import run_consistency_pipeline
from app.schemas.common import EntityType, QuantityType, SourceReference
from app.schemas.engineering import EngineeringFactRead
from app.services.entity_matching.matcher import match_entities_across_documents
from app.services.normalization.chainage import parse_chainage


def _make_fact(
    doc_id: str,
    filename: str,
    page: int,
    entity_id: str,
    entity_name: str,
    code: str | None,
    chainage_str: str,
    qtype: QuantityType,
    orig_val: str,
    orig_unit: str,
    norm_val: Decimal,
    norm_unit: str,
) -> EngineeringFactRead:
    return EngineeringFactRead(
        id=f"f_{doc_id}_{entity_id}_{qtype.value}",
        project_id="proj-1",
        document_id=doc_id,
        entity_id=entity_id,
        entity_type=EntityType.BRIDGE,
        entity_name=entity_name,
        structure_code=code,
        chainage=parse_chainage(chainage_str),
        quantity_type=qtype,
        original_value=orig_val,
        original_unit=orig_unit,
        normalised_value=norm_val,
        normalised_unit=norm_unit,
        source_reference=SourceReference(
            document_id=doc_id,
            original_filename=filename,
            page_number=page,
            source_text=f"{entity_name} {qtype.value}: {orig_val} {orig_unit}",
            extraction_method="test",
        ),
    )


def test_different_bridges_with_similar_names_do_not_match() -> None:
    f1 = _make_fact(
        "doc-1", "dpr.pdf", 2, "e1", "Ganga Minor Bridge 1", "MNB-01", "Proposed Ch. 12+200",
        QuantityType.OVERALL_BRIDGE_LENGTH, "45", "m", Decimal(45), "m"
    )
    f2 = _make_fact(
        "doc-2", "sched.pdf", 2, "e2", "Ganga Minor Bridge 2", "MNB-02", "Proposed Ch. 48+900",
        QuantityType.OVERALL_BRIDGE_LENGTH, "60", "m", Decimal(60), "m"
    )
    groups = match_entities_across_documents([f1, f2])
    assert groups == []


def test_consistency_detects_length_conflict_and_ignores_equivalent_mm() -> None:
    facts = [
        _make_fact(
            "doc-1", "dpr.pdf", 1, "e1", "Major Bridge MJB-01", "MJB-01", "Proposed Ch. 25+500",
            QuantityType.OVERALL_BRIDGE_LENGTH, "120", "m", Decimal(120), "m"
        ),
        _make_fact(
            "doc-2", "sched.pdf", 1, "e1", "Major Bridge MJB-01", "MJB-01", "Proposed Ch. 25.500 km",
            QuantityType.OVERALL_BRIDGE_LENGTH, "145", "m", Decimal(145), "m"
        ),
        _make_fact(
            "doc-1", "dpr.pdf", 1, "e1", "Major Bridge MJB-01", "MJB-01", "Proposed Ch. 25+500",
            QuantityType.CARRIAGEWAY_WIDTH, "12000", "mm", Decimal(12), "m"
        ),
        _make_fact(
            "doc-2", "sched.pdf", 1, "e1", "Major Bridge MJB-01", "MJB-01", "Proposed Ch. 25.500 km",
            QuantityType.CARRIAGEWAY_WIDTH, "12.0", "m", Decimal(12), "m"
        ),
        _make_fact(
            "doc-2", "sched.pdf", 1, "e1", "Major Bridge MJB-01", "MJB-01", "Proposed Ch. 25.500 km",
            QuantityType.DECK_WIDTH, "15.5", "m", Decimal("15.5"), "m"
        ),
    ]

    findings, compared = run_consistency_pipeline("proj-1", "audit-1", facts)
    assert compared == 2
    assert len(findings) == 1
    finding = findings[0]
    assert finding.rule_id == "CONS-OVERALL_BRIDGE_LENGTH-001"
    assert finding.numerical_difference == "25"
    assert len(finding.supporting_references) == 2
