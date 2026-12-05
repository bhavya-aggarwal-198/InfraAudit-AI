"""End-to-end Phase 1 integration test using FastAPI and synthetic DPR PDFs."""

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

import app.database.session as db_session
from app.core.config import Settings, get_settings
from app.database.session import dispose_db, init_db
from app.main import create_app
from tests.fixtures.synthetic_dpr import create_synthetic_dpr_pair


@pytest.fixture()
async def client(tmp_path: Path):
    dispose_db()
    test_settings = Settings(
        PROJECT_ROOT=tmp_path,
        DATABASE_PATH=tmp_path / "test_infraaudit.db",
    )
    test_settings.ensure_directories()

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    db_session.get_settings = lambda: test_settings  # type: ignore[assignment]
    init_db()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac

    dispose_db()


@pytest.mark.asyncio
async def test_phase1_vertical_slice_end_to_end(client: AsyncClient) -> None:
    # 1. Health check
    health_resp = await client.get("/api/v1/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["database_ok"] is True

    # 2. Create project
    proj_resp = await client.post(
        "/api/v1/projects",
        json={
            "name": "NH-44 Four-Laning Package II",
            "highway_code": "NH-44",
            "state_region": "Madhya Pradesh",
        },
    )
    assert proj_resp.status_code == 201
    project_id = proj_resp.json()["id"]

    # 3. Upload two synthetic DPR PDFs
    dpr_bytes, sched_bytes = create_synthetic_dpr_pair()

    up1 = await client.post(
        f"/api/v1/projects/{project_id}/documents",
        files={"file": ("DPR_Chapter_3_Structures.pdf", dpr_bytes, "application/pdf")},
        data={"document_category": "DPR_CHAPTER", "revision": "R0"},
    )
    assert up1.status_code == 201
    doc1_id = up1.json()["id"]
    assert up1.json()["page_count"] == 2
    assert up1.json()["processing_status"] == "PROCESSED"

    # Duplicate upload must be rejected (409)
    dup = await client.post(
        f"/api/v1/projects/{project_id}/documents",
        files={"file": ("DPR_Chapter_3_Structures.pdf", dpr_bytes, "application/pdf")},
    )
    assert dup.status_code == 409

    up2 = await client.post(
        f"/api/v1/projects/{project_id}/documents",
        files={"file": ("Technical_Schedule_B.pdf", sched_bytes, "application/pdf")},
        data={"document_category": "TECHNICAL_SCHEDULE", "revision": "R1"},
    )
    assert up2.status_code == 201

    # 4. Inspect extracted page provenance
    page_resp = await client.get(f"/api/v1/documents/{doc1_id}/pages/1")
    assert page_resp.status_code == 200
    assert "Major Bridge MJB-01" in page_resp.json()["raw_text"]

    # 5. Run consistency audit
    audit_resp = await client.post(
        f"/api/v1/projects/{project_id}/audits",
        json={"pipelines": ["consistency"]},
    )
    assert audit_resp.status_code == 201
    audit_data = audit_resp.json()
    assert audit_data["status"] == "AUDITED"
    assert audit_data["findings_count"] == 1
    audit_id = audit_data["id"]

    # 6. Verify findings: planted discrepancy detected, no false positives
    findings_resp = await client.get(f"/api/v1/audits/{audit_id}/findings")
    assert findings_resp.status_code == 200
    findings = findings_resp.json()
    assert len(findings) == 1

    f = findings[0]
    assert "Overall Bridge Length" in f["title"]
    assert f["numerical_difference"] == "25"
    assert f["machine_status"] == "VERIFIED_CANDIDATE"
    assert f["human_review_status"] == "PENDING"
    assert len(f["supporting_references"]) == 2
    for ref in f["supporting_references"]:
        assert ref["page_number"] == 1
        assert ref["bounding_box"] is not None
        assert ref["bounding_box"]["coordinate_system"] == "pdf_points_top_left"

    # 7. Human expert review
    rev_resp = await client.patch(
        f"/api/v1/findings/{f['id']}/review",
        json={
            "human_review_status": "APPROVED",
            "human_review_notes": "Confirmed 25m discrepancy against GAD.",
            "reviewed_by": "appraisal.officer@nhai.org",
        },
    )
    assert rev_resp.status_code == 200
    assert rev_resp.json()["human_review_status"] == "APPROVED"

    # 8. Report & exports (JSON, CSV, PDF)
    rep_resp = await client.get(f"/api/v1/audits/{audit_id}/report")
    assert rep_resp.status_code == 200
    assert rep_resp.json()["summary"]["findings_count"] == 1

    for fmt in ("json", "csv", "pdf", "xlsx"):
        exp_resp = await client.get(f"/api/v1/audits/{audit_id}/export?format={fmt}")
        assert exp_resp.status_code == 200
        assert len(exp_resp.content) > 50


@pytest.mark.asyncio
async def test_demo_project_detects_chainage_and_tcs_discrepancies(client: AsyncClient) -> None:
    demo_resp = await client.post("/api/v1/projects/demo")
    assert demo_resp.status_code == 201
    demo_id = demo_resp.json()["id"]

    audit_resp = await client.post(
        f"/api/v1/projects/{demo_id}/audits",
        json={"pipelines": ["consistency", "geometry"]},
    )
    assert audit_resp.status_code == 201
    data = audit_resp.json()
    assert data["status"] == "AUDITED"
    assert data["findings_count"] >= 4

    findings = (await client.get(f"/api/v1/audits/{data['id']}/findings")).json()
    titles = " | ".join(f["title"] for f in findings)
    assert "Segment Length discrepancy" in titles or "Chainage arithmetic mismatch" in titles
    assert "Carriageway Width" in titles
    assert "Bc Thickness" in titles
    assert "Effective Cbr Percent" in titles


@pytest.mark.asyncio
async def test_delete_uploaded_document(client: AsyncClient) -> None:
    proj_resp = await client.post(
        "/api/v1/projects",
        json={"name": "Deletion Test", "highway_code": "NH-TEST"},
    )
    project_id = proj_resp.json()["id"]
    dpr_bytes, _ = create_synthetic_dpr_pair()

    upload_resp = await client.post(
        f"/api/v1/projects/{project_id}/documents",
        files={"file": ("Delete_Me.pdf", dpr_bytes, "application/pdf")},
        data={"document_category": "DPR_CHAPTER", "revision": "R0"},
    )
    assert upload_resp.status_code == 201
    document_id = upload_resp.json()["id"]

    delete_resp = await client.delete(f"/api/v1/documents/{document_id}")
    assert delete_resp.status_code == 204

    list_resp = await client.get(f"/api/v1/projects/{project_id}/documents")
    assert list_resp.status_code == 200
    assert all(document["id"] != document_id for document in list_resp.json())

    missing_resp = await client.get(f"/api/v1/documents/{document_id}/pages/1")
    assert missing_resp.status_code == 404
