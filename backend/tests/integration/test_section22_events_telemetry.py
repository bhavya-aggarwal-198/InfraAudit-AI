"""Section 22 integration tests: monotonic event ledger, SSE replay, telemetry, async audits, PDF serving."""

from __future__ import annotations

import asyncio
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
        DATABASE_PATH=tmp_path / "test_section22.db",
    )
    test_settings.ensure_directories()

    application = create_app()
    application.dependency_overrides[get_settings] = lambda: test_settings
    db_session.get_settings = lambda: test_settings  # type: ignore[assignment]
    init_db()

    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac

    dispose_db()


@pytest.mark.asyncio
async def test_section22_monotonic_events_sse_replay_telemetry_and_pdf(client: AsyncClient) -> None:
    # 1. System telemetry endpoint reports real local RAM/CPU metrics
    tel_resp = await client.get("/api/v1/system/telemetry")
    assert tel_resp.status_code == 200
    tel = tel_resp.json()
    assert tel["memory_total_mb"] > 0
    assert tel["process_rss_mb"] > 0
    assert isinstance(tel["loaded_models"], list)

    # 2. Setup two isolated projects and upload synthetic PDFs
    p1 = (await client.post("/api/v1/projects", json={"name": "Proj One", "highway_code": "NH-1"})).json()
    p2 = (await client.post("/api/v1/projects", json={"name": "Proj Two", "highway_code": "NH-2"})).json()

    dpr_bytes, sched_bytes = create_synthetic_dpr_pair()
    up1 = await client.post(
        f"/api/v1/projects/{p1['id']}/documents",
        files={"file": ("DPR_Chapter_3_Structures.pdf", dpr_bytes, "application/pdf")},
        data={"document_category": "DPR_CHAPTER", "revision": "R0"},
    )
    assert up1.status_code == 201
    doc1 = up1.json()

    up2 = await client.post(
        f"/api/v1/projects/{p1['id']}/documents",
        files={"file": ("Technical_Schedule_B.pdf", sched_bytes, "application/pdf")},
        data={"document_category": "TECHNICAL_SCHEDULE", "revision": "R0"},
    )
    assert up2.status_code == 201

    # 3. Raw PDF streaming + manual classification override
    pdf_resp = await client.get(f"/api/v1/documents/{doc1['id']}/file")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"].startswith("application/pdf")
    assert pdf_resp.content.startswith(b"%PDF-")

    patch_resp = await client.patch(
        f"/api/v1/documents/{doc1['id']}/classification",
        json={"document_category": "TECHNICAL_SCHEDULE"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["document_category"] == "TECHNICAL_SCHEDULE"

    # 4. Run synchronous audit cleanly without Ollama dependency
    audit_resp = await client.post(
        f"/api/v1/projects/{p1['id']}/audits",
        json={"pipelines": ["consistency"], "audit_mode": "fast", "use_llm": False},
    )
    assert audit_resp.status_code == 201
    audit = audit_resp.json()
    audit_id = audit["id"]

    # 5. Monotonic event ledger history + incremental after_seq + project isolation
    hist_resp = await client.get(f"/api/v1/audits/{audit_id}/events/history")
    assert hist_resp.status_code == 200
    events = hist_resp.json()
    assert len(events) >= 4
    seqs = [ev["sequence_number"] for ev in events]
    assert seqs == sorted(seqs)
    assert len(set(seqs)) == len(seqs)
    event_types = {ev["event_type"] for ev in events}
    assert "AUDIT_STARTED" in event_types
    assert "PIPELINE_STARTED" in event_types
    assert "AUDIT_COMPLETED" in event_types or "AUDIT_COMPLETED_WITH_FINDINGS" in event_types

    # Incremental replay strictly after sequence 2
    tail_resp = await client.get(f"/api/v1/audits/{audit_id}/events/history?after_seq=2")
    assert tail_resp.status_code == 200
    assert all(ev["sequence_number"] > 2 for ev in tail_resp.json())

    # Cross-project isolation check
    iso_resp = await client.get(
        f"/api/v1/audits/{audit_id}/events/history",
        params={"project_id": p2["id"]},
    )
    assert iso_resp.status_code == 404

    # 6. SSE stream replay honors Last-Event-ID and streams monotonic SSE frames
    sse_resp = await client.get(
        f"/api/v1/audits/{audit_id}/events",
        headers={"Last-Event-ID": "2"},
    )
    assert sse_resp.status_code == 200
    assert "text/event-stream" in sse_resp.headers["content-type"]
    sse_body = sse_resp.text
    assert "event: audit_status" in sse_body
    assert "id: 1\n" not in sse_body
    assert f"id: {seqs[-1]}\n" in sse_body


@pytest.mark.asyncio
async def test_section22_async_background_execution_and_cancel(client: AsyncClient) -> None:
    proj = (await client.post("/api/v1/projects", json={"name": "Async Proj", "highway_code": "NH-9"})).json()
    dpr_bytes, sched_bytes = create_synthetic_dpr_pair()
    up = await client.post(
        f"/api/v1/projects/{proj['id']}/documents",
        files={"file": ("DPR_Async.pdf", dpr_bytes, "application/pdf")},
        data={"document_category": "DPR_CHAPTER", "revision": "R0"},
    )
    assert up.status_code == 201
    up2 = await client.post(
        f"/api/v1/projects/{proj['id']}/documents",
        files={"file": ("Technical_Schedule_Async.pdf", sched_bytes, "application/pdf")},
        data={"document_category": "TECHNICAL_SCHEDULE", "revision": "R0"},
    )
    assert up2.status_code == 201

    # Start async background audit
    start_resp = await client.post(
        f"/api/v1/projects/{proj['id']}/audits",
        json={
            "pipelines": ["consistency"],
            "audit_mode": "fast",
            "use_llm": False,
            "async_execution": True,
        },
    )
    assert start_resp.status_code == 201
    audit_id = start_resp.json()["id"]

    # Poll until background worker reaches terminal state
    terminal = None
    terminal_states = {
        "AUDITED",
        "PARTIAL",
        "UNSUPPORTED",
        "COMPLETED",
        "COMPLETED_WITH_FINDINGS",
        "COMPLETED_WITH_LIMITATIONS",
        "INCONCLUSIVE",
        "FAILED",
        "CANCELLED",
    }
    for _ in range(50):
        await asyncio.sleep(0.15)
        st = await client.get(f"/api/v1/audits/{audit_id}")
        assert st.status_code == 200
        if st.json()["status"] in terminal_states:
            terminal = st.json()
            break
    assert terminal is not None

    # Persisted events exist after async completion
    hist = await client.get(f"/api/v1/audits/{audit_id}/events/history")
    assert hist.status_code == 200
    assert len(hist.json()) >= 3

    # Start another async audit and cancel it via POST /cancel
    start2 = await client.post(
        f"/api/v1/projects/{proj['id']}/audits",
        json={
            "pipelines": ["consistency"],
            "audit_mode": "fast",
            "use_llm": False,
            "async_execution": True,
        },
    )
    assert start2.status_code == 201
    cancel_resp = await client.post(f"/api/v1/audits/{start2.json()['id']}/cancel")
    assert cancel_resp.status_code == 200
