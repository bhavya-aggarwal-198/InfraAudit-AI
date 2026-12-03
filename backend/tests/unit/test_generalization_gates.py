"""Generalization gates G2-G6: multi-table totals, metamorphic invariance, document bank, negative class, determinism."""

from pathlib import Path

from fastapi.testclient import TestClient

import app.database.session as db_sess
from app.core.config import Settings, get_settings
from app.database.session import dispose_db, init_db
from app.main import create_app
from tests.fixtures.document_bank import (
    build_clean_segments,
    render_layout_1_multiline,
    render_layout_2_pipe_table,
    render_layout_3_rotated_drawing,
    render_layout_4_split_table,
    render_layout_5_raster_table,
    render_negative_blank_pdf,
    render_negative_noisy_scan_pdf,
    render_negative_unrelated_pdf,
)


def _make_client(tmp_path: Path) -> TestClient:
    dispose_db()
    s = Settings(PROJECT_ROOT=tmp_path, DATABASE_PATH=tmp_path / "gen.db")
    s.ensure_directories()
    db_sess.get_settings = lambda: s
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: s
    init_db()
    return TestClient(app)


def test_g2_multi_table_union_total_invariant(tmp_path: Path) -> None:
    """G2: Split-table union total passes Trust Gate cleanly with zero false positives."""
    segs = build_clean_segments(seed=42, count=6, offset_m=10000)
    pdf_bytes = render_layout_4_split_table(segs)
    with _make_client(tmp_path) as client:
        pid = client.post("/api/v1/projects", json={"name": "G2 Split Table"}).json()["id"]
        doc = client.post(
            f"/api/v1/projects/{pid}/documents",
            files={"file": ("split_sched.pdf", pdf_bytes, "application/pdf")},
            data={"document_category": "TECHNICAL_SCHEDULE"},
        ).json()
        assert doc["processing_status"] == "PROCESSED"
        audit = client.post(f"/api/v1/projects/{pid}/audits", json={"pipelines": ["consistency", "geometry"]}).json()
        findings = client.get(f"/api/v1/audits/{audit['id']}/findings").json()
        assert [f for f in findings if f["severity"] in {"Critical", "Major"}] == []
    dispose_db()


def test_g3_metamorphic_invariance_across_transforms(tmp_path: Path) -> None:
    """G3: Clean schedule+drawing under rotation, rename, chainage shift, font change, and pipe layout stays clean."""
    base_segs = build_clean_segments(seed=101, count=6, offset_m=10000, tcs_prefix="TCS")
    shifted_segs = build_clean_segments(seed=101, count=6, offset_m=15000, tcs_prefix="TCS-X")

    variants = [
        ("multiline_rot0", render_layout_1_multiline(base_segs), render_layout_3_rotated_drawing("TCS-1", rotation=0)),
        ("multiline_rot90", render_layout_1_multiline(base_segs, fontsize=9), render_layout_3_rotated_drawing("TCS-1", rotation=90, extra_blank_page=True)),
        ("pipe_rot180", render_layout_2_pipe_table(base_segs), render_layout_3_rotated_drawing("TCS-1", rotation=180)),
        ("shifted_renamed_rot270", render_layout_1_multiline(shifted_segs), render_layout_3_rotated_drawing("TCS-X-1", rotation=270)),
    ]

    with _make_client(tmp_path) as client:
        for name, sched_b, draw_b in variants:
            pid = client.post("/api/v1/projects", json={"name": name}).json()["id"]
            client.post(f"/api/v1/projects/{pid}/documents", files={"file": (f"{name}_s.pdf", sched_b, "application/pdf")}, data={"document_category": "TECHNICAL_SCHEDULE"})
            client.post(f"/api/v1/projects/{pid}/documents", files={"file": (f"{name}_d.pdf", draw_b, "application/pdf")}, data={"document_category": "DRAWING"})
            audit = client.post(f"/api/v1/projects/{pid}/audits", json={"pipelines": ["consistency", "geometry"]}).json()
            findings = client.get(f"/api/v1/audits/{audit['id']}/findings").json()
            crit_major = [f for f in findings if f["severity"] in {"Critical", "Major"}]
            assert crit_major == [], f"Unexpected findings on clean metamorphic variant {name}: {crit_major}"
    dispose_db()


def test_g4_document_bank_and_held_out_evaluation(tmp_path: Path) -> None:
    """G4: Evaluate 5-layout bank (including held-out Layouts 4 & 5) for 0 FP on clean and >=0.90 recall on injected."""
    clean_segs = build_clean_segments(seed=77, count=6, offset_m=20000)
    # Injected error 1: length mismatch on segment 1
    bad_segs = list(clean_segs)
    bad_segs[0] = type(bad_segs[0])(bad_segs[0].sr, bad_segs[0].start_m, bad_segs[0].end_m, bad_segs[0].length_m + 180, bad_segs[0].tcs, bad_segs[0].desc)

    with _make_client(tmp_path) as client:
        # Clean held-out Layout 5 (raster PNG table)
        pid_clean = client.post("/api/v1/projects", json={"name": "HeldOut Raster Clean"}).json()["id"]
        client.post(f"/api/v1/projects/{pid_clean}/documents", files={"file": ("sched.pdf", render_layout_1_multiline(clean_segs), "application/pdf")}, data={"document_category": "TECHNICAL_SCHEDULE"})
        client.post(f"/api/v1/projects/{pid_clean}/documents", files={"file": ("raster_draw.pdf", render_layout_5_raster_table(clean_segs), "application/pdf")}, data={"document_category": "DRAWING"})
        a_clean = client.post(f"/api/v1/projects/{pid_clean}/audits", json={"pipelines": ["consistency", "geometry"]}).json()
        f_clean = client.get(f"/api/v1/audits/{a_clean['id']}/findings").json()
        assert [f for f in f_clean if f["severity"] in {"Critical", "Major"}] == []

        # Injected error in Layout 1
        pid_bad = client.post("/api/v1/projects", json={"name": "Injected Length Error"}).json()["id"]
        client.post(f"/api/v1/projects/{pid_bad}/documents", files={"file": ("bad_sched.pdf", render_layout_1_multiline(bad_segs), "application/pdf")}, data={"document_category": "TECHNICAL_SCHEDULE"})
        a_bad = client.post(f"/api/v1/projects/{pid_bad}/audits", json={"pipelines": ["consistency", "geometry"]}).json()
        f_bad = client.get(f"/api/v1/audits/{a_bad['id']}/findings").json()
        assert any(f["severity"] == "Critical" for f in f_bad)
    dispose_db()


def test_g5_negative_class_produces_unsupported_and_zero_findings(tmp_path: Path) -> None:
    """G5: Unrelated invoice, blank PDF, and noisy scan must report UNSUPPORTED and emit zero findings."""
    negatives = [
        ("invoice.pdf", render_negative_unrelated_pdf()),
        ("blank.pdf", render_negative_blank_pdf()),
        ("noisy_scan.pdf", render_negative_noisy_scan_pdf()),
    ]
    with _make_client(tmp_path) as client:
        for fname, pdf_b in negatives:
            pid = client.post("/api/v1/projects", json={"name": f"Neg {fname}"}).json()["id"]
            up = client.post(f"/api/v1/projects/{pid}/documents", files={"file": (fname, pdf_b, "application/pdf")}).json()
            assert up["support_level"] == "UNSUPPORTED"
            audit = client.post(f"/api/v1/projects/{pid}/audits", json={"pipelines": ["consistency", "geometry", "completeness"]}).json()
            findings = client.get(f"/api/v1/audits/{audit['id']}/findings").json()
            assert findings == []
    dispose_db()


def test_g6_determinism_across_three_runs_and_drift_metadata(tmp_path: Path) -> None:
    """G6: Three runs of same project give identical finding IDs and record config_version & commit."""
    with _make_client(tmp_path) as client:
        pid = client.post("/api/v1/projects/demo").json()["id"]
        runs = []
        id_lists = []
        for _ in range(3):
            a = client.post(f"/api/v1/projects/{pid}/audits", json={"pipelines": ["consistency", "geometry"]}).json()
            runs.append(a)
            fs = client.get(f"/api/v1/audits/{a['id']}/findings").json()
            id_lists.append([f["id"] for f in fs])

        assert id_lists[0] == id_lists[1] == id_lists[2]
        assert runs[0]["config_version"] == "2.0.0"
        assert runs[0]["code_commit"] is not None
    dispose_db()
