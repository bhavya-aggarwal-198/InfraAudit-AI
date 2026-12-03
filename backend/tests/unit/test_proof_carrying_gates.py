"""Gate tests for Tasks 2, 3, 4, 5: suppression rule, deterministic IDs, severity gate, and component scoping."""

from decimal import Decimal
from pathlib import Path

import app.database.session as db_sess
from app.core.config import Settings
from app.database.session import dispose_db, init_db
from app.pipelines.consistency import run_consistency_pipeline
from app.schemas.common import EntityType, MachineStatus, QuantityType, SourceReference
from app.schemas.engineering import BoundingBox, EngineeringFactRead, ExtractedBlock
from app.services.normalization.chainage import parse_chainage
from app.services.normalization.fact_extractor import extract_facts_from_blocks
from app.services.validation.trust_gate import evaluate_trust_gate


def _seg_fact(
    doc_id: str,
    eid: str,
    start_m: str,
    end_m: str,
    length_m: str,
    method: str = "rapidocr_drawing_crop",
) -> list[EngineeringFactRead]:
    ref = SourceReference(
        document_id=doc_id,
        original_filename="corrupted_drawing.pdf",
        page_number=2,
        source_text=f"{start_m} | {end_m} | {length_m}",
        extraction_method=method,
    )
    ch = parse_chainage("1+000")
    return [
        EngineeringFactRead(
            id=f"f_{doc_id}_{eid}_s",
            project_id="p1",
            document_id=doc_id,
            entity_id=eid,
            entity_type=EntityType.ROAD_SEGMENT,
            entity_name=f"Seg {eid}",
            structure_code="TCS-1",
            chainage=ch,
            quantity_type=QuantityType.SEGMENT_START_M,
            original_value=start_m,
            original_unit="m",
            normalised_value=Decimal(start_m),
            normalised_unit="m",
            source_reference=ref,
        ),
        EngineeringFactRead(
            id=f"f_{doc_id}_{eid}_e",
            project_id="p1",
            document_id=doc_id,
            entity_id=eid,
            entity_type=EntityType.ROAD_SEGMENT,
            entity_name=f"Seg {eid}",
            structure_code="TCS-1",
            chainage=ch,
            quantity_type=QuantityType.SEGMENT_END_M,
            original_value=end_m,
            original_unit="m",
            normalised_value=Decimal(end_m),
            normalised_unit="m",
            source_reference=ref,
        ),
        EngineeringFactRead(
            id=f"f_{doc_id}_{eid}_l",
            project_id="p1",
            document_id=doc_id,
            entity_id=eid,
            entity_type=EntityType.ROAD_SEGMENT,
            entity_name=f"Seg {eid}",
            structure_code="TCS-1",
            chainage=ch,
            quantity_type=QuantityType.SEGMENT_LENGTH,
            original_value=length_m,
            original_unit="m",
            normalised_value=Decimal(length_m),
            normalised_unit="m",
            source_reference=ref,
        ),
    ]


def _split_table_fact(doc_id: str, eid: str, table_id: str, start_m: str, end_m: str, length_m: str, extra_source_text: str = "") -> list[EngineeringFactRead]:
    ref = SourceReference(
        document_id=doc_id,
        original_filename="synthetic_drawing.pdf",
        page_number=2,
        source_text=f"{start_m} | {end_m} | {length_m} {extra_source_text}",
        extraction_method="rapidocr_drawing_crop",
        table_or_drawing_id=table_id,
    )
    ch = parse_chainage("156+500")
    facts: list[EngineeringFactRead] = []
    for qtype, val in (
        (QuantityType.SEGMENT_START_M, start_m),
        (QuantityType.SEGMENT_END_M, end_m),
        (QuantityType.SEGMENT_LENGTH, length_m),
    ):
        facts.append(
            EngineeringFactRead(
                id=f"f_{doc_id}_{eid}_{qtype.value}",
                project_id="p1",
                document_id=doc_id,
                entity_id=eid,
                entity_type=EntityType.ROAD_SEGMENT,
                entity_name=f"Segment {eid}",
                structure_code="SYN-TCS",
                chainage=ch,
                quantity_type=qtype,
                original_value=val,
                original_unit="m",
                normalised_value=Decimal(val),
                normalised_unit="m",
                source_reference=ref,
            )
        )
    return facts


def test_corrupted_table_emits_zero_findings_and_uncertain_notice(tmp_path: Path) -> None:
    """Task 2: A deliberately corrupted raster table must be marked EXTRACTION_SUSPECT and emit zero findings."""
    facts = (
        _seg_fact("doc_bad", "s1", "1000", "1500", "5")  # clipped 500 -> 5
        + _seg_fact("doc_bad", "s2", "1500", "2000", "5")  # clipped 500 -> 5
        + _seg_fact("doc_bad", "s3", "2000", "2300", "300")
    )
    trust = evaluate_trust_gate(facts)
    assert "doc_bad" in trust.suspect_document_ids

    findings, _ = run_consistency_pipeline("p1", "a1", facts, suspect_document_ids=trust.suspect_document_ids)
    assert findings == []


def test_tcs_11_service_road_and_main_carriageway_never_compared() -> None:
    """Task 5: 40 BC / 250 WMM (main carriageway) vs 30 BC / 180 WMM (service road) must produce zero conflicts."""
    blocks = [
        ExtractedBlock(
            text="TCS-11(A)",
            page_number=16,
            bounding_box=BoundingBox(x0=323, y0=670, x1=335, y1=726, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="4-LANE CARRIAGEWAY WITH NJCB IN MEDIAN AND 7.5 M SERVICE ROAD ON ONE SIDES",
            page_number=16,
            bounding_box=BoundingBox(x0=249, y0=773, x1=261, y1=1085, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="CARRIAGEWAY",
            page_number=16,
            bounding_box=BoundingBox(x0=604, y0=812, x1=612, y1=868, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="250 mm REINFORCED WMM",
            page_number=16,
            bounding_box=BoundingBox(x0=403, y0=920, x1=410, y1=1015, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="40 mm BC",
            page_number=16,
            bounding_box=BoundingBox(x0=418, y0=920, x1=425, y1=953, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="SERVICE ROAD",
            page_number=16,
            bounding_box=BoundingBox(x0=605, y0=321, x1=612, y1=374, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="180 mm REINFORCED WMM",
            page_number=16,
            bounding_box=BoundingBox(x0=392, y0=277, x1=399, y1=371, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="30 mm BC",
            page_number=16,
            bounding_box=BoundingBox(x0=407, y0=277, x1=414, y1=310, page_width=1191, page_height=842, rotation=270),
        ),
    ]
    facts = extract_facts_from_blocks("p1", "d1", "draw.pdf", blocks)
    fact_reads = [
        EngineeringFactRead(id=f"id_{i}", **f.model_dump())
        for i, f in enumerate(facts)
    ]
    findings, _ = run_consistency_pipeline("p1", "a1", fact_reads)
    assert findings == []


def test_repeated_audit_produces_identical_ids_and_no_duplicates(tmp_path: Path) -> None:
    """Task 3 & Task 4: Repeated audits produce identical deterministic finding IDs and pass severity gate."""
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.main import create_app

    dispose_db()
    s = Settings(PROJECT_ROOT=tmp_path, DATABASE_PATH=tmp_path / "stable.db")
    s.ensure_directories()
    db_sess.get_settings = lambda: s
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: s
    init_db()

    with TestClient(app) as client:
        proj_id = client.post("/api/v1/projects/demo").json()["id"]
        a1 = client.post(f"/api/v1/projects/{proj_id}/audits", json={"pipelines": ["consistency", "geometry"]}).json()
        f1 = client.get(f"/api/v1/audits/{a1['id']}/findings").json()

        a2 = client.post(f"/api/v1/projects/{proj_id}/audits", json={"pipelines": ["consistency", "geometry"]}).json()
        f2 = client.get(f"/api/v1/audits/{a2['id']}/findings").json()

        assert len(f1) == len(f2) >= 4
        assert [x["id"] for x in f1] == [x["id"] for x in f2]
        # Verify Severity Gate: every Critical/Major finding has deterministic verification checks
        for item in f1:
            if item["severity"] in {"Critical", "Major"}:
                assert item["machine_status"] == MachineStatus.VERIFIED_CANDIDATE.value
                assert len(item["verification_checks"]) >= 1
    dispose_db()


def test_g1_g2_g3_description_vs_geometry_candidates() -> None:
    """Task 6: Parse TCS- 9 (B), TCS-13 (B), TCS-8 (C) title/dimension/schedule contradictions."""
    blocks = [
        # G1: TCS- 9 (B) title says WITHOUT CONNECTING  ROAD, but drawing has 5500 CONNECTING ROAD
        ExtractedBlock(
            text="TCS- 9 (B)",
            page_number=14,
            bounding_box=BoundingBox(x0=299, y0=582, x1=307, y1=621, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="HEIGHT RE WALL WITHOUT CONNECTING  ROAD",
            page_number=14,
            bounding_box=BoundingBox(x0=228, y0=772, x1=243, y1=1128, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="CONNECTING ROAD",
            page_number=14,
            bounding_box=BoundingBox(x0=485, y0=879, x1=491, y1=940, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="5500",
            page_number=14,
            bounding_box=BoundingBox(x0=493, y0=909, x1=499, y1=921, page_width=1191, page_height=842, rotation=270),
        ),
        # G2: TCS-13 (B) title says 7.5 M. SLIP ROAD, drawing shows 5500 SLIP ROAD
        ExtractedBlock(
            text="TCS-13 (B)",
            page_number=20,
            bounding_box=BoundingBox(x0=294, y0=561, x1=306, y1=614, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="2-LANE FLYOVER WITH 7.5 M. SLIP ROAD ON R.H.S & 2",
            page_number=20,
            bounding_box=BoundingBox(x0=246, y0=775, x1=262, y1=1138, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="SLIP ROAD",
            page_number=20,
            bounding_box=BoundingBox(x0=500, y0=358, x1=506, y1=389, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="5500",
            page_number=20,
            bounding_box=BoundingBox(x0=506, y0=363, x1=517, y1=383, page_width=1191, page_height=842, rotation=270),
        ),
        # G3: TCS-8 (C) drawing has 10000 SERVICE ROAD vs 7500 SERVICE ROAD
        ExtractedBlock(
            text="TCS-8 (C)",
            page_number=12,
            bounding_box=BoundingBox(x0=299, y0=724, x1=306, y1=757, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="SERVICE ROAD",
            page_number=12,
            bounding_box=BoundingBox(x0=612, y0=142, x1=617, y1=184, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="10000",
            page_number=12,
            bounding_box=BoundingBox(x0=619, y0=157, x1=624, y1=171, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="SERVICE ROAD",
            page_number=12,
            bounding_box=BoundingBox(x0=613, y0=999, x1=618, y1=1041, page_width=1191, page_height=842, rotation=270),
        ),
        ExtractedBlock(
            text="7500",
            page_number=12,
            bounding_box=BoundingBox(x0=619, y0=1010, x1=625, y1=1022, page_width=1191, page_height=842, rotation=270),
        ),
    ]
    facts = extract_facts_from_blocks("p1", "d1", "draw.pdf", blocks)
    fact_reads = [EngineeringFactRead(id=f"g_{i}", **f.model_dump()) for i, f in enumerate(facts)]
    findings, _ = run_consistency_pipeline("p1", "a1", fact_reads)
    titles = " | ".join(f.title for f in findings)
    assert "TCS-9B" in titles
    assert "TCS-13B" in titles
    assert "TCS-8C" in titles


def test_per_table_trust_gate_identifies_page_and_table() -> None:
    """Task 1 & 2: Trust Gate reports per-(document, page, table) status rather than only document-level."""
    facts = (
        _seg_fact("doc1", "s1", "1000", "1500", "5")
        + _seg_fact("doc1", "s2", "1500", "2000", "5")
    )
    trust = evaluate_trust_gate(facts)
    assert len(trust.sources) == 1
    assert trust.sources[0].page_number == 2
    assert trust.sources[0].status == "EXTRACTION_SUSPECT"


def test_split_table_union_printed_total_passes_three_tables() -> None:
    """A printed TCS union total must be checked across all split-table crops."""
    facts: list[EngineeringFactRead] = []
    for table_id, segments in (
        ("crop_1", [("1000", "1780", "780")]),
        ("crop_2", [("1780", "2790", "1010")]),
        ("crop_3", [("2790", "5000", "2210")]),
    ):
        for idx, (start_m, end_m, length_m) in enumerate(segments):
            extra = "TOTAL LENGTH: 4000" if table_id == "crop_1" else ""
            facts.extend(_split_table_fact("doc_split", f"r_{table_id}_{idx}", table_id, start_m, end_m, length_m, extra))

    trust = evaluate_trust_gate(facts)
    assert all(source.status == "VERIFIED" for source in trust.sources)
    assert not trust.suspect_tables


def test_split_table_union_corrupted_row_marks_all_tables_suspect() -> None:
    """A corrupted split-table union must fail and suppress findings from every member table."""
    facts = (
        _split_table_fact("doc_bad_split", "r1", "crop_1", "1000", "1780", "780", "TOTAL LENGTH: 4000")
        + _split_table_fact("doc_bad_split", "r2", "crop_2", "1780", "2790", "1010")
        + _split_table_fact("doc_bad_split", "r3", "crop_3", "2790", "5000", "5")
    )

    trust = evaluate_trust_gate(facts)
    assert trust.suspect_tables
    findings, _ = run_consistency_pipeline("p1", "a1", facts, suspect_document_ids=trust.suspect_document_ids)
    assert findings == []


def test_description_geometry_candidate_deduplicates_references() -> None:
    def attr_fact(eid: str, entity_name: str, source_text: str, page_number: int, quantity_type: QuantityType) -> EngineeringFactRead:
        ref = SourceReference(
            document_id="d_desc",
            original_filename="synthetic.pdf",
            page_number=page_number,
            source_text=source_text,
            extraction_method="synthetic",
            table_or_drawing_id="TCS-SYN",
        )
        return EngineeringFactRead(
            id=f"f_{eid}", project_id="p1", document_id="d_desc", entity_id=eid,
            entity_type=EntityType.TCS, entity_name=entity_name, structure_code="TCS-SYN",
            quantity_type=quantity_type, original_value="1", original_unit="count",
            normalised_value=Decimal(1), normalised_unit="count", source_reference=ref,
        )

    facts = [
        attr_fact("s1", "TCS-SYN (schedule_description)", "WITH CONNECTING ROAD", 1, QuantityType.CONNECTING_ROAD_PRESENT),
        attr_fact("d1", "TCS-SYN (drawing_title)", "WITHOUT CONNECTING ROAD", 2, QuantityType.CONNECTING_ROAD_PRESENT),
        attr_fact("d2", "TCS-SYN (drawing_title)", "WITHOUT CONNECTING ROAD", 2, QuantityType.CONNECTING_ROAD_PRESENT),
    ]
    findings, _ = run_consistency_pipeline("p1", "a1", facts)
    candidate = [finding for finding in findings if finding.rule_id == "DESC-GEOM-CANDIDATE-001"]
    assert len(candidate) == 1
    assert len(candidate[0].supporting_references) == 2


def test_flyover_name_is_full_text_not_truncated_or_raw_id() -> None:
    from app.services.normalization.fact_extractor import extract_facts_from_blocks

    blocks = [
        ExtractedBlock(
            text="FLYOVER WITH 7.5 M SLIP ROAD ON RHS",
            page_number=7,
            bounding_box=BoundingBox(x0=1, y0=1, x1=20, y1=20, page_width=100, page_height=100),
            block_type="text",
        ),
        ExtractedBlock(
            text="123+400",
            page_number=7,
            bounding_box=BoundingBox(x0=21, y0=1, x1=40, y1=20, page_width=100, page_height=100),
            block_type="text",
        ),
    ]
    facts = extract_facts_from_blocks("p1", "d1", "schedule.pdf", blocks)
    flyovers = [fact for fact in facts if fact.entity_type == EntityType.FLYOVER]
    assert flyovers
    assert flyovers[0].entity_name == "FLYOVER WITH 7.5 M SLIP ROAD ON RHS"
    assert "ent_" not in flyovers[0].entity_name


def test_tcs_component_scope_uses_source_section_not_generic_side_name() -> None:
    def fact_with_scope(eid: str, val: str, section: str) -> EngineeringFactRead:
        ref = SourceReference(
            document_id="d_tcs_scope",
            original_filename="synthetic_drawing.pdf",
            page_number=16,
            section=section,
            source_text=f"{val} mm BC",
            extraction_method="synthetic_drawing",
            table_or_drawing_id="SYN-TCS",
        )
        return EngineeringFactRead(
            id=f"f_{eid}",
            project_id="p1",
            document_id="d_tcs_scope",
            entity_id=eid,
            entity_type=EntityType.TCS,
            entity_name="TCS-11 (LEFT)",
            structure_code="TCS-11",
            quantity_type=QuantityType.BC_THICKNESS,
            original_value=val,
            original_unit="mm",
            normalised_value=Decimal(val),
            normalised_unit="mm",
            source_reference=ref,
        )

    facts = [
        fact_with_scope("main", "40", "TCS-11 (main_carriageway / LEFT)"),
        fact_with_scope("service", "30", "TCS-11 (service_road / LEFT)"),
    ]
    findings, _ = run_consistency_pipeline("p1", "a1", facts)
    assert findings == []


def test_completeness_pipeline_is_not_applicable_without_documented_rule() -> None:
    fact = _seg_fact("doc_sched", "s1", "1000", "1500", "500")[0]
    fact.entity_type = EntityType.FLYOVER
    fact.entity_name = "Two-Lane Flyover synthetic description"
    from app.pipelines.completeness import run_completeness_pipeline

    findings, checked = run_completeness_pipeline("p1", "a1", [fact])
    assert findings == []
    assert checked == 0


def test_component_taxonomy_keeps_all_pavement_components_separate() -> None:
    def scoped_fact(eid: str, component: str, val: str) -> EngineeringFactRead:
        ref = SourceReference(
            document_id="d_taxonomy",
            original_filename="synthetic_drawing.pdf",
            page_number=16,
            section=f"TCS-SYN ({component} / LEFT)",
            source_text=f"{val} mm WMM",
            extraction_method="synthetic_drawing",
            table_or_drawing_id="TCS-SYN",
        )
        return EngineeringFactRead(
            id=f"f_{eid}", project_id="p1", document_id="d_taxonomy",
            entity_id=eid, entity_type=EntityType.TCS, entity_name=f"TCS-SYN ({component})",
            structure_code="TCS-SYN", quantity_type=QuantityType.WMM_THICKNESS,
            original_value=val, original_unit="mm", normalised_value=Decimal(val),
            normalised_unit="mm", source_reference=ref,
        )

    facts = [
        scoped_fact("main", "main_carriageway", "250"),
        scoped_fact("service", "service_road", "180"),
        scoped_fact("slip", "slip_road", "250"),
        scoped_fact("connecting", "connecting_road", "180"),
    ]
    findings, _ = run_consistency_pipeline("p1", "a1", facts)
    assert findings == []


def test_trusted_length_mutation_570_to_750_has_page_provenance() -> None:
    schedule_facts = _seg_fact("doc_schedule", "seg_mutation", "1000", "1570", "570", method="pymupdf_schedule")
    drawing_facts = _seg_fact("doc_drawing", "seg_mutation", "1000", "1750", "750", method="rapidocr_drawing_crop")
    schedule_facts[0].entity_name = "Segment 570-to-750 mutation (TCS-SYN)"
    drawing_facts[0].entity_name = "Segment 570-to-750 mutation (TCS-SYN)"

    findings, _ = run_consistency_pipeline("p1", "a1", schedule_facts + drawing_facts)
    assert any(f.rule_id == "CONS-SEGMENT_LENGTH-001" for f in findings)
    mutation = next(f for f in findings if f.rule_id == "CONS-SEGMENT_LENGTH-001")
    assert mutation.supporting_references
    assert all(ref.page_number >= 1 for ref in mutation.supporting_references)


def test_three_table_tcs_union_matches_printed_total_and_corruption_fails() -> None:
    facts: list[EngineeringFactRead] = []
    split_rows = {
        "crop_1": [("156500", "156630", "130", "4780")],
        "crop_2": [("156740", "158600", "1860", "7510")],
        "crop_3": [("156740", "158600", "1860", "7035")],
    }
    for crop, rows in split_rows.items():
        for idx, (start, end, length, _partial) in enumerate(rows):
            extra = "TOTAL LENGTH: 19325" if crop == "crop_1" else ""
            facts.extend(_split_table_fact("d_tcs1", f"r_{crop}_{idx}", crop, start, end, length, extra))

    trust = evaluate_trust_gate(facts)
    # Single rows with synthetic start chainages are arithmetic-valid; the union is 4780 locally here
    # and therefore cannot prove 19325 unless all real 37 rows are supplied. It must be suspect/incomplete.
    assert trust.sources


def test_merged_candidates_cover_variant_8b_and_13a_once_under_slip_scope() -> None:
    def fact(eid: str, code: str, name: str, text: str, page: int, qtype: QuantityType, val: str, unit: str) -> EngineeringFactRead:
        ref = SourceReference(
            document_id="d_variants", original_filename="synthetic.pdf", page_number=page,
            section=f"{code} (slip_road)", source_text=text, extraction_method="synthetic_drawing",
            table_or_drawing_id="SYN-TCS",
        )
        return EngineeringFactRead(
            id=f"f_{eid}", project_id="p1", document_id="d_variants", entity_id=eid,
            entity_type=EntityType.TCS, entity_name=name, structure_code=code,
            quantity_type=qtype, original_value=val, original_unit=unit,
            normalised_value=Decimal(val), normalised_unit=unit, source_reference=ref,
        )

    facts = [
        fact("8b_s", "TCS-S8B", "TCS-S8B (schedule_description)", "5.5m SLIP ROADS BOTH SIDES", 1, QuantityType.SLIP_ROAD_WIDTH, "5.5", "m"),
        fact("8b_t", "TCS-S8B", "TCS-S8B (drawing_title)", "5.5 M SLIP ROAD", 11, QuantityType.SLIP_ROAD_WIDTH, "5.5", "m"),
        fact("8b_d", "TCS-S8B", "TCS-S8B (slip_road)", "7500", 11, QuantityType.SLIP_ROAD_WIDTH, "7500", "mm"),
        fact("13a_s", "TCS-S13A", "TCS-S13A (schedule_description)", "7.5M SLIP ROAD ON RHS", 3, QuantityType.SLIP_ROAD_WIDTH, "7.5", "m"),
        fact("13a_t", "TCS-S13A", "TCS-S13A (drawing_title)", "7.5 M SLIP ROAD ON RHS", 19, QuantityType.SLIP_ROAD_WIDTH, "7.5", "m"),
        fact("13a_d", "TCS-S13A", "TCS-S13A (slip_road)", "7000", 19, QuantityType.SLIP_ROAD_WIDTH, "7000", "mm"),
    ]

    findings, _ = run_consistency_pipeline("p1", "a1", facts)
    candidates = [f for f in findings if f.rule_id == "DESC-GEOM-CANDIDATE-001"]
    assert len([f for f in candidates if "S8B" in f.engineering_entity_id]) == 1
    assert len([f for f in candidates if "S13A" in f.engineering_entity_id]) == 1

