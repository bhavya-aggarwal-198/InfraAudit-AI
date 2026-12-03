"""Blind Revision Challenge integration test.

Exercises the 4-step appraisal officer workflow:
1. Schedule (6.00 m service road) vs Drawing R0 (6000 mm) -> 0 findings (unit-normalized agreement).
2. Drawing R1 (6500 mm) -> NEW 0.5 m discrepancy, deterministic Replay Check VERIFIED,
   officer review APPROVED, and NHAI Observation Letter PDF export.
3. Drawing R2 (6000 mm) -> finding transitions to RESOLVED with officer review preserved.
4. Drawing R3 (blank page) -> finding transitions to CANNOT_REASSESS.
"""

from io import BytesIO
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

import app.database.session as db_session
from app.core.config import Settings, get_settings
from app.database.session import dispose_db, init_db
from app.main import create_app


def _make_pdf(lines: list[tuple[int, int, str] | str]) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 780
    for item in lines:
        if isinstance(item, tuple):
            x, iy, text = item
            c.drawString(x, iy, text)
        else:
            c.drawString(50, y, item)
            y -= 20
    c.showPage()
    c.save()
    return buf.getvalue()


@pytest.fixture()
async def client(tmp_path: Path):
    dispose_db()
    test_settings = Settings(
        PROJECT_ROOT=tmp_path,
        DATABASE_PATH=tmp_path / "test_blind_revision.db",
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
async def test_blind_revision_challenge_lifecycle(client: AsyncClient) -> None:
    proj_resp = await client.post(
        "/api/v1/projects",
        json={"name": "Blind Revision Test Highway", "highway_code": "NH-99"},
    )
    assert proj_resp.status_code == 201
    project_id = proj_resp.json()["id"]

    schedule_pdf = _make_pdf(
        [
            "TECHNICAL SCHEDULE B - TYPICAL CROSS SECTIONS",
            "TCS-1: Km 10+000 to Km 11+000, Length 1000 m",
            "Four-lane carriageway with 6.00 m service road on both sides.",
        ]
    )
    drawing_r0_pdf = _make_pdf(
        [
            (50, 780, "TYPICAL CROSS SECTION TCS-1"),
            (50, 760, "CHAINAGE 10+000 TO 11+000 LENGTH 1000"),
            (100, 680, "SERVICE ROAD"),
            (120, 650, "6000"),
        ]
    )
    drawing_r1_pdf = _make_pdf(
        [
            (50, 780, "TYPICAL CROSS SECTION TCS-1"),
            (50, 760, "CHAINAGE 10+000 TO 11+000 LENGTH 1000"),
            (100, 680, "SERVICE ROAD"),
            (120, 650, "6500"),
        ]
    )
    drawing_r2_pdf = _make_pdf(
        [
            (50, 780, "TYPICAL CROSS SECTION TCS-1"),
            (50, 760, "CHAINAGE 10+000 TO 11+000 LENGTH 1000"),
            (100, 680, "SERVICE ROAD"),
            (120, 650, "6000"),
        ]
    )
    drawing_r3_blank_pdf = _make_pdf([])

    up_sched = await client.post(
        f"/api/v1/projects/{project_id}/documents",
        files={"file": ("Technical_Schedule.pdf", schedule_pdf, "application/pdf")},
        data={"document_category": "TECHNICAL_SCHEDULE", "revision": "R0"},
    )
    assert up_sched.status_code == 201

    # Step 1: R0 agreement (6.00 m vs 6000 mm) -> 0 findings
    up_r0 = await client.post(
        f"/api/v1/projects/{project_id}/documents",
        files={"file": ("TCS_Drawing_R0.pdf", drawing_r0_pdf, "application/pdf")},
        data={"document_category": "DRAWING", "revision": "R0"},
    )
    assert up_r0.status_code == 201

    audit_r0 = await client.post(
        f"/api/v1/projects/{project_id}/audits",
        json={"pipelines": ["consistency"], "allow_concurrent": True},
    )
    assert audit_r0.status_code == 201
    assert audit_r0.json()["findings_count"] == 0

    # Step 2: R1 discrepancy (6.00 m vs 6500 mm) -> NEW finding, Replay Check VERIFIED, Officer APPROVED
    up_r1 = await client.post(
        f"/api/v1/projects/{project_id}/documents",
        files={"file": ("TCS_Drawing_R1.pdf", drawing_r1_pdf, "application/pdf")},
        data={"document_category": "DRAWING", "revision": "R1"},
    )
    assert up_r1.status_code == 201

    audit_r1 = await client.post(
        f"/api/v1/projects/{project_id}/audits",
        json={"pipelines": ["consistency"], "allow_concurrent": True},
    )
    assert audit_r1.status_code == 201
    audit_r1_id = audit_r1.json()["id"]
    assert audit_r1.json()["findings_count"] >= 1

    r1_findings = (await client.get(f"/api/v1/audits/{audit_r1_id}/findings")).json()
    svc_finding = next(
        f for f in r1_findings if "service" in f["title"].lower() or "service_road" in f["engineering_entity_id"].lower()
    )
    assert svc_finding["revision_status"] == "NEW"
    assert svc_finding["numerical_difference"] in {"0.5", "0.50"}

    replay_resp = await client.post(f"/api/v1/findings/{svc_finding['id']}/replay")
    assert replay_resp.status_code == 200
    assert replay_resp.json()["replay_status"] == "VERIFIED"

    review_resp = await client.patch(
        f"/api/v1/findings/{svc_finding['id']}/review",
        json={
            "human_review_status": "APPROVED",
            "human_review_notes": "Confirmed 6.00 m vs 6500 mm mismatch",
            "reviewed_by": "appraisal.officer@nhai.org",
        },
    )
    assert review_resp.status_code == 200
    assert review_resp.json()["human_review_status"] == "APPROVED"

    pdf_resp = await client.get(f"/api/v1/audits/{audit_r1_id}/export?format=pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.content[:4] == b"%PDF"

    # Step 3: R2 reconciled (6.00 m vs 6000 mm) -> RESOLVED with officer review preserved
    up_r2 = await client.post(
        f"/api/v1/projects/{project_id}/documents",
        files={"file": ("TCS_Drawing_R2.pdf", drawing_r2_pdf, "application/pdf")},
        data={"document_category": "DRAWING", "revision": "R2"},
    )
    assert up_r2.status_code == 201

    audit_r2 = await client.post(
        f"/api/v1/projects/{project_id}/audits",
        json={"pipelines": ["consistency"], "allow_concurrent": True},
    )
    assert audit_r2.status_code == 201
    assert audit_r2.json()["findings_count"] == 0

    proj_findings_r2 = (await client.get(f"/api/v1/projects/{project_id}/findings")).json()
    resolved_f = next(f for f in proj_findings_r2 if f["id"] == svc_finding["id"])
    assert resolved_f["revision_status"] == "RESOLVED"
    assert resolved_f["human_review_status"] == "APPROVED"

    # Step 4: R3 blank crop -> CANNOT_REASSESS
    up_r3 = await client.post(
        f"/api/v1/projects/{project_id}/documents",
        files={"file": ("TCS_Drawing_R3_Blank.pdf", drawing_r3_blank_pdf, "application/pdf")},
        data={"document_category": "DRAWING", "revision": "R3"},
    )
    assert up_r3.status_code == 201

    audit_r3 = await client.post(
        f"/api/v1/projects/{project_id}/audits",
        json={"pipelines": ["consistency"], "allow_concurrent": True},
    )
    assert audit_r3.status_code == 201

    proj_findings_r3 = (await client.get(f"/api/v1/projects/{project_id}/findings")).json()
    reassess_f = next(f for f in proj_findings_r3 if f["id"] == svc_finding["id"])
    assert reassess_f["revision_status"] == "CANNOT_REASSESS"
