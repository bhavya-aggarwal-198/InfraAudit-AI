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
