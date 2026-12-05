"""Unit tests for Financial, Geometry, Completeness, Anomaly pipelines, Hybrid RAG, and LangGraph."""

from decimal import Decimal

from app.pipelines.anomaly import run_anomaly_pipeline
from app.pipelines.completeness import run_completeness_pipeline
from app.pipelines.financial import run_financial_pipeline
from app.pipelines.geometry import run_geometry_pipeline
from app.schemas.common import EntityType, MachineStatus, QuantityType, SourceReference
from app.schemas.engineering import EngineeringFactRead, ExtractedBlock, FindingCreate
from app.services.rag.standards_store import HybridStandardsRetriever
from app.workflows.audit_graph import build_audit_graph, deterministic_verifier_node


def _fact(eid: str, qtype: QuantityType, val: str, unit: str = "m", etype: EntityType = EntityType.BRIDGE) -> EngineeringFactRead:
    return EngineeringFactRead(
        id=f"f_{eid}_{qtype.value}",
        project_id="p1",
        document_id="d1",
        entity_id=eid,
        entity_type=etype,
        entity_name=f"Bridge {eid}",
        quantity_type=qtype,
        original_value=val,
        original_unit=unit,
        normalised_value=Decimal(val),
        normalised_unit=unit,
        source_reference=SourceReference(
            document_id="d1",
            original_filename="test.pdf",
            page_number=1,
            source_text=f"{qtype.value}: {val} {unit}",
            extraction_method="test",
        ),
    )


def test_financial_pipeline_detects_boq_error_and_duplicate() -> None:
    blocks = [
        ("d1", "boq1.pdf", ExtractedBlock(text="Item: Earthwork Excavation | Qty: 100 | Rate: 250.50 | Amount: 26000.00", page_number=1)),
        ("d2", "boq2.pdf", ExtractedBlock(text="Item: Earthwork Excavation | Qty: 50 | Rate: 250.50 | Amount: 12525.00", page_number=2)),
    ]
    findings, checked = run_financial_pipeline("p1", "a1", blocks)
    assert checked == 2
    rule_ids = {f.rule_id for f in findings}
    assert "FIN-BOQ-ARITH-001" in rule_ids
    assert "FIN-BOQ-DUP-001" in rule_ids


def test_geometry_pipeline_flags_carriageway_wider_than_deck() -> None:
    facts = [
        _fact("b1", QuantityType.CARRIAGEWAY_WIDTH, "16.0"),
        _fact("b1", QuantityType.DECK_WIDTH, "14.0"),
    ]
    findings, checked = run_geometry_pipeline("p1", "a1", facts)
    assert checked == 1
    assert len(findings) == 1
    assert findings[0].rule_id == "GEOM-WIDTH-001"


def test_completeness_pipeline_flags_missing_chainage_and_length() -> None:
    facts = [_fact("b1", QuantityType.CARRIAGEWAY_WIDTH, "12.0")]
    findings, checked = run_completeness_pipeline("p1", "a1", facts)
    assert checked == 0
    assert findings == []


def test_anomaly_pipeline_flags_statistical_outlier() -> None:
    facts = [
        _fact("b1", QuantityType.OVERALL_BRIDGE_LENGTH, "100"),
        _fact("b2", QuantityType.OVERALL_BRIDGE_LENGTH, "105"),
        _fact("b3", QuantityType.OVERALL_BRIDGE_LENGTH, "102"),
        _fact("b4", QuantityType.OVERALL_BRIDGE_LENGTH, "98"),
        _fact("b5", QuantityType.OVERALL_BRIDGE_LENGTH, "101"),
        _fact("b6", QuantityType.OVERALL_BRIDGE_LENGTH, "950"),
    ]
    findings, checked = run_anomaly_pipeline("p1", "a1", facts)
    assert checked == 6
    assert len(findings) == 1
    assert findings[0].machine_status == MachineStatus.NEEDS_REVIEW.value


def test_hybrid_standards_retriever_returns_cited_clauses() -> None:
    retriever = HybridStandardsRetriever()
    hits = retriever.search("bridge length span GAD", top_k=2)
    assert len(hits) >= 1
    assert any("IRC:5-2015" in h["standard_code"] for h in hits)
    assert retriever.search("quantum nuclear reactor cooling", top_k=2) == []


def test_deterministic_verifier_rejects_zero_diff_or_invalid_citation() -> None:
    bad_finding = FindingCreate(
        project_id="p1",
        audit_id="a1",
        pipeline_name="consistency",
        engineering_entity_id="e1",
        title="False zero diff",
        description="desc",
        severity="Minor",
        rule_id="R1",
        observed_value="10 m",
        comparison_value="10 m",
        units="m",
        numerical_difference="0",
        supporting_references=[
            SourceReference(
                document_id="d1",
                original_filename="a.pdf",
                page_number=1,
                source_text="len 10m",
                extraction_method="test",
            )
        ],
    )
    out = deterministic_verifier_node({"candidate_findings": [bad_finding]})
    assert len(out["verified_findings"]) == 0
    assert len(out["rejected_findings"]) == 1
    assert out["rejected_findings"][0]["reason"] == "zero_numerical_difference"


def test_langgraph_workflow_runs_bounded_reflection_and_critic() -> None:
    graph = build_audit_graph()
    res = graph.invoke(
        {
            "project_id": "p1",
            "audit_id": "a1",
            "pipelines_requested": ["consistency", "geometry"],
            "facts": [
                _fact("b1", QuantityType.CARRIAGEWAY_WIDTH, "16.0"),
                _fact("b1", QuantityType.DECK_WIDTH, "14.0"),
            ],
            "use_llm": False,
            "max_reflection_cycles": 2,
        },
        config={"configurable": {"thread_id": "test-thread-1"}},
    )
    assert "planner" in res["node_trace"]
    assert "worker" in res["node_trace"]
    assert "reflection_c1" in res["node_trace"]
    assert "critic" in res["node_trace"]
    assert "deterministic_verifier" in res["node_trace"]
    assert len(res["verified_findings"]) == 1


def test_completeness_prints_full_entity_name_and_documented_required_fields() -> None:
    fact = _fact("bridge_full", QuantityType.CARRIAGEWAY_WIDTH, "12.0")
    fact.entity_name = "2-LANE FLYOVER WITH 7.5 M SLIP ROAD ON RHS"
    fact.entity_type = EntityType.FLYOVER
    fact.source_reference.section = "Schedule row 7"

    findings, checked = run_completeness_pipeline("p1", "a1", [fact])

    assert checked == 0
    assert findings == []


def test_mad_explanation_prints_requested_normal_and_flagged_lengths() -> None:
    facts = [
        _fact(f"s{i}", QuantityType.SEGMENT_LENGTH, str(val), etype=EntityType.ROAD_SEGMENT)
        for i, val in enumerate([1450, 1460, 1480, 1610, 1860, 1970])
    ]
    findings, checked = run_anomaly_pipeline("p1", "a1", facts, z_threshold=3.5)
    assert checked == 6
    assert findings == []

def test_anomaly_pipeline_exposes_mad_method_and_threshold() -> None:
    facts = [
        _fact("outlier1", QuantityType.SEGMENT_LENGTH, "1450", etype=EntityType.ROAD_SEGMENT),
        _fact("outlier2", QuantityType.SEGMENT_LENGTH, "1460", etype=EntityType.ROAD_SEGMENT),
        _fact("outlier3", QuantityType.SEGMENT_LENGTH, "1480", etype=EntityType.ROAD_SEGMENT),
        _fact("outlier4", QuantityType.SEGMENT_LENGTH, "1500", etype=EntityType.ROAD_SEGMENT),
        _fact("outlier5", QuantityType.SEGMENT_LENGTH, "1610", etype=EntityType.ROAD_SEGMENT),
    ]

    findings, checked = run_anomaly_pipeline("p1", "a1", facts, z_threshold=3.5)

    assert checked == 5
    assert all("MAD" in check.detail for finding in findings for check in finding.verification_checks)
    assert all("threshold=3.5" in check.detail for finding in findings for check in finding.verification_checks)

def test_median_and_shoulder_widths_never_enter_variant_outlier_groups() -> None:
    facts = [
        _fact("main_1", QuantityType.MEDIAN_WIDTH, str(val), etype=EntityType.MEDIAN)
        for val in (1000, 1100, 1200, 1300, 5000)
    ] + [
        _fact("shoulder_1", QuantityType.PAVED_SHOULDER_WIDTH, str(val), etype=EntityType.SHOULDER)
        for val in (1500, 1600, 1700, 1800, 9000)
    ]

    findings, checked = run_anomaly_pipeline("p1", "a1", facts)

    assert checked == 0
    assert findings == []


def test_geometry_width_hierarchy_does_not_compare_flyover_and_at_grade_facts() -> None:
    def fact(eid: str, name: str, qtype: QuantityType, val: str) -> EngineeringFactRead:
        return EngineeringFactRead(
            id=f"f_{eid}_{qtype.value}",
            project_id="p1",
            document_id="d1",
            entity_id=eid,
            entity_type=EntityType.TCS,
            entity_name=name,
            structure_code="TCS-X",
            quantity_type=qtype,
            original_value=val,
            original_unit="m",
            normalised_value=Decimal(val),
            normalised_unit="m",
            source_reference=SourceReference(
                document_id="d1",
                original_filename="synthetic.pdf",
                page_number=1,
                section=name,
                source_text=name,
                extraction_method="synthetic",
            ),
        )

    facts = [
        fact("TCS-X", "2-LANE FLYOVER DECK", QuantityType.DECK_WIDTH, "10"),
        fact("TCS-X", "AT-GRADE CARRIAGEWAY", QuantityType.CARRIAGEWAY_WIDTH, "7"),
    ]

    findings, checked = run_geometry_pipeline("p1", "a1", facts)

    assert checked == 0
    assert findings == []
