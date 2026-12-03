"""Gate tests for Tasks 2, 3, 4, 5: suppression rule, deterministic IDs, severity gate, and component scoping."""

from decimal import Decimal
from pathlib import Path

import app.database.session as db_sess
from app.core.config import Settings
from app.database.session import dispose_db, init_db
from app.pipelines.consistency import run_consistency_pipeline
from app.pipelines.geometry import run_geometry_pipeline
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


def test_g4_g9_source_evidence_and_off_grid_synthetic_cases() -> None:
    def text_fact(eid: str, text: str, page: int, code: str = "TCS-SYN") -> EngineeringFactRead:
        ref = SourceReference(
            document_id="d_g4_g9", original_filename="synthetic.pdf", page_number=page,
            source_text=text, extraction_method="synthetic", table_or_drawing_id="SYN-TCS",
            section=f"{code} synthetic source",
        )
        return EngineeringFactRead(
            id=f"f_{eid}", project_id="p1", document_id="d_g4_g9", entity_id=eid,
            entity_type=EntityType.TCS, entity_name=f"{code} (drawing_title)", structure_code=code,
            quantity_type=QuantityType.TCS_DESCRIPTION_TEXT, original_value=text, original_unit="text",
            normalised_value=Decimal(1), normalised_unit="text", source_reference=ref,
        )

    facts = [
        text_fact("g4a", "EMBANKMENT BOUNDARY <3.0M", 3),
        text_fact("g4b", "SCHEDULE EMBANKMENT BOUNDARY <= 3m", 1),
        text_fact("g5", "250 mm WMM versus 250 mm REINFORCED WMM", 15),
        text_fact("g6", "PQC 300 mm versus 230 mm", 19),
        text_fact("g7", "2250 M LENGTH; no matching schedule chainage", 2),
        text_fact("g8", "CARRIGEWAY GRNULAR CHAMBER missing parentheses", 4),
        text_fact("g9", "contiguous rows 80-81 and 101-102; off-grid lengths 545 and 285", 5),
    ]
    findings, checked = run_consistency_pipeline("p1", "a1", facts)
    g4_g9 = [finding for finding in findings if finding.rule_id.startswith("G4-") or finding.rule_id.startswith("G5-") or finding.rule_id.startswith("G6-") or finding.rule_id.startswith("G7-") or finding.rule_id.startswith("G8-") or finding.rule_id.startswith("G9-")]
    assert checked >= 1
    assert len(g4_g9) >= 6
    assert any(finding.rule_id.startswith("G7-") and finding.machine_status == MachineStatus.NOT_EVALUATED.value for finding in g4_g9)
    assert any(finding.rule_id.startswith("G9-") and "545" in finding.observed_value and "285" in finding.observed_value for finding in g4_g9)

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


def test_ocr_vision_disagreement_marks_table_suspect() -> None:
    facts = _seg_fact("doc_readers", "r1", "1000", "1500", "500") + _seg_fact(
        "doc_readers", "r2", "1500", "2000", "500"
    )
    for fact in facts:
        fact.source_reference.table_or_drawing_id = "full_page_location_table"
        fact.source_reference.extraction_method = "rapidocr_drawing_full_page_350dpi"
        fact.source_reference.source_text = (
            "OCR_TABLE: 1+000 | 1+500 | 500\n"
            'VLM_EXTRACTED: {"rows":[{"from":"1+000","to":"1+500","length_m":450}]}'
        )

    trust = evaluate_trust_gate(facts)

    assert trust.sources[0].agreement is False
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


def test_rotated_pavement_callout_uses_cross_section_axis_for_component() -> None:
    from app.services.normalization.fact_extractor import _infer_component_scope

    def block(text: str, x0: float, y0: float, x1: float, y1: float) -> ExtractedBlock:
        return ExtractedBlock(
            text=text,
            page_number=14,
            bounding_box=BoundingBox(
                x0=x0, y0=y0, x1=x1, y1=y1,
                page_width=1191, page_height=842, rotation=270,
            ),
        )

    main_label = block("CARRIAGEWAY", 633, 674, 640, 723)
    connector_label = block("CONNECTING ROAD", 485, 879, 492, 941)
    main_wmm = block("250 mm REINFORCED WMM", 352, 741, 359, 823)
    connector_wmm = block("180 mm REINFORCED WMM", 354, 926, 361, 1008)
    page_blocks = [main_label, connector_label, main_wmm, connector_wmm]

    assert _infer_component_scope(main_wmm, page_blocks) == "main_carriageway"
    assert _infer_component_scope(connector_wmm, page_blocks) == "connecting_road"


def test_full_page_ocr_rows_reassemble_three_tables_by_position() -> None:
    from app.services.extraction.drawing_analyzer import format_location_table_rows

    def quad(x: float, y: float) -> list[list[float]]:
        return [[x, y], [x + 20, y], [x + 20, y + 10], [x, y + 10]]

    boxes = [
        quad(100, 100), quad(140, 100), quad(180, 100), quad(200, 100),
        quad(400, 100), quad(440, 100), quad(480, 100), quad(500, 100),
        quad(700, 100), quad(740, 100), quad(780, 100), quad(800, 100),
        quad(100, 130), quad(140, 130), quad(180, 130), quad(200, 130),
    ]
    texts = [
        "1", "156+500", "156+630", "130",
        "14", "138+430", "138+710", "280",
        "27", "156+500", "156+630", "130",
        "2", "156+740", "158+600", "1860",
    ]

    rows = format_location_table_rows(boxes, texts)

    assert "156+500 | 156+630 | 130" in rows
    assert "138+430 | 138+710 | 280" in rows
    assert "156+740 | 158+600 | 1860" in rows


def test_extractor_preserves_schedule_and_drawing_descriptions_without_widths() -> None:
    from app.services.normalization.fact_extractor import extract_facts_from_blocks

    blocks = [
        ExtractedBlock(text="124+040", page_number=1),
        ExtractedBlock(text="124+590", page_number=1),
        ExtractedBlock(text="550", page_number=1),
        ExtractedBlock(text="TCS-8C", page_number=1),
        ExtractedBlock(text="RS Wall Approach with Existing Road as Slip Road on LHS", page_number=1),
        ExtractedBlock(text="TCS-8C", page_number=12),
        ExtractedBlock(text="EXISTING ROAD AS SLIP ROAD ON BOTH SIDES", page_number=12),
    ]

    facts = extract_facts_from_blocks("p1", "d1", "synthetic.pdf", blocks)
    descriptions = [fact for fact in facts if "description" in fact.entity_name.lower() or "title" in fact.entity_name.lower()]

    assert any("schedule_description" in fact.entity_name and "Existing Road as Slip Road on LHS" in fact.source_reference.source_text for fact in descriptions)
    assert any("drawing_title" in fact.entity_name and "BOTH SIDES" in fact.source_reference.source_text for fact in descriptions)


def test_extractor_recognizes_slip_width_7000_from_label_context() -> None:
    from app.services.normalization.fact_extractor import extract_facts_from_blocks

    blocks = [
        ExtractedBlock(text="TCS-13A", page_number=19),
        ExtractedBlock(text="SLIP ROAD", page_number=19, bounding_box=BoundingBox(x0=490, y0=850, x1=500, y1=890, page_width=1191, page_height=842, rotation=270)),
        ExtractedBlock(text="7000", page_number=19, bounding_box=BoundingBox(x0=495, y0=860, x1=505, y1=875, page_width=1191, page_height=842, rotation=270)),
    ]
    facts = extract_facts_from_blocks("p1", "d1", "synthetic.pdf", blocks)
    width = next(f for f in facts if f.quantity_type == QuantityType.SLIP_ROAD_WIDTH)
    assert width.normalised_value == Decimal(7)
    assert width.entity_name.endswith("(slip_road)")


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
    schedule_facts[0].entity_name = "Synthetic segment length mutation"
    drawing_facts[0].entity_name = "Synthetic segment length mutation"

    trust = evaluate_trust_gate(drawing_facts)
    assert not trust.suspect_tables
    findings, _ = run_consistency_pipeline("p1", "a1", schedule_facts + drawing_facts)
    mutation = next(f for f in findings if f.rule_id == "CONS-SEGMENT_LENGTH-001")
    assert mutation.observed_value == "750 m"
    assert mutation.comparison_value == "570 m"
    assert mutation.supporting_references
    assert all(ref.page_number >= 1 for ref in mutation.supporting_references)


def test_suspect_table_suppression_does_not_hide_trusted_sibling_table() -> None:
    bad = _seg_fact("doc_tables", "bad", "1000", "1570", "750")
    good = _seg_fact("doc_tables", "good", "2000", "2570", "750")
    for fact in bad:
        fact.source_reference.table_or_drawing_id = "crop_bad"
    for fact in good:
        fact.source_reference.table_or_drawing_id = "crop_good"

    findings, _ = run_geometry_pipeline(
        "p1",
        "a1",
        bad + good,
        suspect_document_ids={"doc_tables"},
        suspect_tables={("doc_tables", 2, "crop_bad")},
    )

    assert len(findings) == 1
    assert findings[0].engineering_entity_id == "good"


def test_three_table_tcs_union_matches_printed_total_and_corruption_fails() -> None:
    def make_rows(doc_id: str, table_id: str, count: int, total: int, start: int, printed_total: str = "") -> list[EngineeringFactRead]:
        lengths = [total // count] * count
        for index in range(total % count):
            lengths[index] += 1
        facts: list[EngineeringFactRead] = []
        chainage = start
        for index, length in enumerate(lengths):
            extra = f" TOTAL LENGTH: {printed_total}" if printed_total else ""
            end = chainage + length
            facts.extend(_split_table_fact(doc_id, f"{table_id}_r{index}", table_id, str(chainage), str(end), str(length), extra))
            chainage = end
        return facts

    facts = (
        make_rows("d_tcs1", "crop_1", 13, 4780, 100000, "19325")
        + make_rows("d_tcs1", "crop_2", 13, 7510, 110000)
        + make_rows("d_tcs1", "crop_3", 11, 7035, 120000)
    )
    for item in facts:
        item.structure_code = "TCS-SYN"

    trust = evaluate_trust_gate(facts)
    assert len(trust.sources) == 3
    assert all(source.status == "VERIFIED" for source in trust.sources)
    assert all(source.table_total_ok is True for source in trust.sources)

    corrupted = [fact.model_copy(deep=True) for fact in facts]
    target = next(fact for fact in corrupted if fact.entity_id == "crop_3_r10" and fact.quantity_type == QuantityType.SEGMENT_LENGTH)
    target.normalised_value += Decimal(2)
    target.original_value = str(target.normalised_value)
    bad_report = evaluate_trust_gate(corrupted)
    assert {source.table_or_source for source in bad_report.sources if source.status == "EXTRACTION_SUSPECT"} == {"crop_1", "crop_2", "crop_3"}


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
        fact("8b_d", "TCS-S8B", "TCS-S8B (slip_road)", "7500", 11, QuantityType.SLIP_ROAD_WIDTH, "7.5", "m"),
        fact("13a_s", "TCS-S13A", "TCS-S13A (schedule_description)", "7.5M SLIP ROAD ON RHS", 3, QuantityType.SLIP_ROAD_WIDTH, "7.5", "m"),
        fact("13a_t", "TCS-S13A", "TCS-S13A (drawing_title)", "7.5 M SLIP ROAD ON RHS", 19, QuantityType.SLIP_ROAD_WIDTH, "7.5", "m"),
        fact("13a_d", "TCS-S13A", "TCS-S13A (slip_road)", "7000", 19, QuantityType.SLIP_ROAD_WIDTH, "7", "m"),
    ]

    findings, _ = run_consistency_pipeline("p1", "a1", facts)
    candidates = [f for f in findings if f.rule_id == "DESC-GEOM-CANDIDATE-001"]
    assert len([f for f in candidates if "S8B" in f.engineering_entity_id]) == 1
    assert len([f for f in candidates if "S13A" in f.engineering_entity_id]) == 1


def test_five_tcs_candidates_merge_schedule_title_and_dimension_sources() -> None:
    def scoped_fact(
        code: str,
        kind: str,
        page: int,
        text: str,
        qtype: QuantityType,
        value: str,
        unit: str,
    ) -> EngineeringFactRead:
        ref = SourceReference(
            document_id=f"doc_{kind}",
            original_filename="synthetic.pdf",
            page_number=page,
            section=f"{code} ({kind})",
            table_or_drawing_id="TCS_SCHEDULE" if kind == "schedule_description" else code,
            source_text=text,
            extraction_method="synthetic",
        )
        return EngineeringFactRead(
            id=f"{code}_{kind}_{page}_{value}", project_id="p1", document_id=ref.document_id,
            entity_id=f"{code}_{kind}_{page}", entity_type=EntityType.TCS,
            entity_name=f"{code} ({kind})", structure_code=code, quantity_type=qtype,
            original_value=value, original_unit=unit, normalised_value=Decimal(value),
            normalised_unit=unit, source_reference=ref,
        )

    facts = [
        scoped_fact("TCS-9B", "schedule_description", 2, "with 5.5m connecting road on RHS", QuantityType.CONNECTING_ROAD_PRESENT, "1", "count"),
        scoped_fact("TCS-9B", "drawing_title", 14, "without connecting road", QuantityType.CONNECTING_ROAD_PRESENT, "0", "count"),
        scoped_fact("TCS-9B", "connecting_road", 14, "5500 connecting road", QuantityType.CONNECTING_ROAD_WIDTH, "5.5", "m"),
        scoped_fact("TCS-13B", "schedule_description", 1, "5.5m slip road on LHS; at-grade RHS", QuantityType.SLIP_ROAD_WIDTH, "5.5", "m"),
        scoped_fact("TCS-13B", "drawing_title", 20, "7.5m slip road RHS; at-grade RHS", QuantityType.SLIP_ROAD_WIDTH, "7.5", "m"),
        scoped_fact("TCS-13B", "slip_road", 20, "5500 slip road", QuantityType.SLIP_ROAD_WIDTH, "5.5", "m"),
        scoped_fact("TCS-8C", "schedule_description", 1, "existing road as slip road on LHS", QuantityType.SLIP_ROAD_WIDTH, "5.5", "m"),
        scoped_fact("TCS-8C", "drawing_title", 12, "slip road on both sides", QuantityType.SLIP_ROAD_WIDTH, "7.5", "m"),
        scoped_fact("TCS-8C", "service_road", 12, "10000 service road left", QuantityType.SERVICE_ROAD_WIDTH, "10", "m"),
        scoped_fact("TCS-8B", "schedule_description", 1, "5.5m slip roads both sides", QuantityType.SLIP_ROAD_WIDTH, "5.5", "m"),
        scoped_fact("TCS-8B", "drawing_title", 11, "5.5m slip road both sides", QuantityType.SLIP_ROAD_WIDTH, "5.5", "m"),
        scoped_fact("TCS-8B", "slip_road", 11, "7500 slip road", QuantityType.SLIP_ROAD_WIDTH, "7.5", "m"),
        scoped_fact("TCS-13A", "schedule_description", 3, "7.5m slip road RHS", QuantityType.SLIP_ROAD_WIDTH, "7.5", "m"),
        scoped_fact("TCS-13A", "drawing_title", 19, "7.5m slip road RHS", QuantityType.SLIP_ROAD_WIDTH, "7.5", "m"),
        scoped_fact("TCS-13A", "slip_road", 19, "7000 slip road", QuantityType.SLIP_ROAD_WIDTH, "7", "m"),
    ]

    findings, _ = run_consistency_pipeline("p1", "a1", facts)
    candidates = [finding for finding in findings if finding.rule_id == "DESC-GEOM-CANDIDATE-001"]
    assert len(candidates) == 5
    assert {finding.engineering_entity_id.split(":")[1] for finding in candidates} == {
        "TCS-9B", "TCS-13B", "TCS-8C", "TCS-8B", "TCS-13A"
    }
    for finding in candidates:
        assert finding.severity == "Major"
        assert len({ref.document_id for ref in finding.supporting_references}) >= 2
        assert any(check.passed for check in finding.verification_checks)

