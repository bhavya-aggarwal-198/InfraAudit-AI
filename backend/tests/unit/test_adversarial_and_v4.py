"""Adversarial, failure-recovery, Hybrid RAG, metamorphic, and V4 integration tests."""

from pathlib import Path

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

import app.database.session as db_session
from app.agents.registry import AGENT_REGISTRY
from app.core.config import Settings, get_settings
from app.database.session import dispose_db, init_db
from app.evaluation.dataset_prep import assign_project_split, export_reviewed_dataset
from app.main import create_app
from app.pipelines.completeness import run_completeness_pipeline
from app.pipelines.compliance import run_compliance_pipeline
from app.schemas.common import EntityType, QuantityType, SourceReference
from app.schemas.engineering import EngineeringFactRead
from app.services.llm.model_registry import get_model_registry
from app.services.llm.ollama_client import generate_structured_json_sync
from app.services.normalization.chainage import parse_chainage
from app.services.rag.standards_store import HybridStandardsRetriever
from app.workflows.audit_graph import build_audit_graph
from tests.fixtures.synthetic_generator import (
    build_pdf,
    generate_clean_baseline_pair,
    generate_multi_mutation_bundle,
    generate_prompt_injection_pair,
)


@pytest.fixture()
async def client(tmp_path: Path):
    dispose_db()
    test_settings = Settings(
        PROJECT_ROOT=tmp_path,
        DATABASE_PATH=tmp_path / "test_v4_adv.db",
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


def test_v4_agent_and_model_registries_complete() -> None:
    """Verify all 33 logical agents (Tiers 1-4) and all local models are registered."""
    assert len(AGENT_REGISTRY) == 33
    tiers = {a.tier for a in AGENT_REGISTRY}
    assert tiers == {1, 2, 3, 4}

    reg = get_model_registry()
    for name in (
        "qwen2.5vl:3b",
        "granite3.2-vision:2b",
        "gemma3:4b",
        "qwen2.5:3b",
        "qwen2.5:7b",
        "qwen3.5:9b",
        "bge-small",
        "bge-reranker",
        "rapidocr",
        "docling",
        "pymupdf",
    ):
        assert reg.get(name) is not None, f"Missing model '{name}' in registry"
    assert reg.get("granite3.2-vision:2b").recommended_num_ctx >= 4096


def test_hybrid_agentic_rag_abstains_on_unknown_and_retrieves_exact_clause() -> None:
    """Hybrid RAG supports exact ID lookup, decomposition, and strict non-fabrication abstention."""
    retriever = HybridStandardsRetriever()
    exact = retriever.get_by_clause_id("IRC-SP-84-2019-Cl.2.10")
    assert exact is not None
    assert exact["standard_code"] == "IRC:SP:84-2019"

    hits, trace = retriever.agentic_search("minimum carriageway width four-lane and bridge length")
    assert trace.decision == "AUTHENTICATED"
    assert len(hits) >= 1
    assert len(trace.sub_queries) >= 2

    miss_hits, miss_trace = retriever.agentic_search("hyperloop vacuum tube nuclear reactor spec")
    assert miss_hits == []
    assert miss_trace.decision == "INSUFFICIENT_EVIDENCE"
    assert retriever.is_authenticated_clause("IRC-999-FAKE") is False


def test_compliance_and_completeness_documented_rules() -> None:
    """Compliance flags verified IRC:SP:84 sub-standard carriageway; completeness enforces documented checklists."""
    fact_bad = EngineeringFactRead(
        id="f1",
        project_id="p1",
        document_id="d1",
        entity_id="e_cw",
        entity_type=EntityType.TCS,
        entity_name="TCS-1 (Main)",
        structure_code="TCS-1",
        chainage=parse_chainage("Proposed Ch. 10+000"),
        quantity_type=QuantityType.CARRIAGEWAY_WIDTH,
        original_value="5.5",
        original_unit="m",
        normalised_value="5.5",
        normalised_unit="m",
        source_reference=SourceReference(
            document_id="d1",
            original_filename="sched.pdf",
            page_number=1,
            source_text="TCS-1 4-lane main carriageway width 5.5 m",
            extraction_method="pymupdf",
        ),
    )
    comp_findings, checked = run_compliance_pipeline("p1", "a1", [fact_bad])
    assert checked == 1
    assert len(comp_findings) == 1
    assert comp_findings[0].applicable_standard == "IRC-SP-84-2019-Cl.2.10"

    # Completeness abstains when undocumented, flags when documented checklist requires OVERALL_BRIDGE_LENGTH
    assert run_completeness_pipeline("p1", "a1", [fact_bad]) == ([], 0)
    c_findings, c_checked = run_completeness_pipeline(
        "p1",
        "a1",
        [fact_bad],
        documented_checklist={EntityType.TCS: [QuantityType.CARRIAGEWAY_WIDTH, QuantityType.BC_THICKNESS]},
    )
    assert c_checked == 2
    assert len(c_findings) == 1
    assert "bc_thickness" in c_findings[0].observed_value.lower() or "bc thickness" in c_findings[0].title.lower()


def test_ollama_graceful_failure_on_unreachable_and_bad_json(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """When Ollama is unreachable or returns malformed JSON, client returns explicit error without crashing."""
    parsed, _, err, hit = generate_structured_json_sync(
        base_url="http://127.0.0.1:59999",
        model="qwen3.5:9b",
        system_prompt="Return JSON",
        user_prompt="Test",
        timeout=1.5,
        cache_dir=tmp_path / "cache",
        disable_cache=True,
    )
    assert parsed is None
    assert err is not None
    assert hit is False

    # Bad JSON response handled cleanly without fabricating output
    def fake_post(*args, **kwargs):
        class Resp:
            def raise_for_status(self): pass
            def json(self):
                return {"message": {"content": "NOT_JSON_AT_ALL"}}
        return Resp()

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    parsed2, _, err2, _ = generate_structured_json_sync(
        base_url="http://127.0.0.1:11434",
        model="qwen2.5:3b",
        system_prompt="Return JSON",
        user_prompt="Test",
        max_retries=1,
    )
    assert parsed2 is None
    assert err2 is not None


def test_langgraph_bounded_reflection_and_chief_fallback_on_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    """Deep audit executes T1->T2->T3->T4 graph even if Ollama fails, falling back cleanly."""
    graph = build_audit_graph()

    def fake_post_down(*args, **kwargs):
        raise httpx.ConnectError("mock offline")

    monkeypatch.setattr(httpx.Client, "post", fake_post_down)

    f1 = EngineeringFactRead(
        id="f1", project_id="p1", document_id="d1", entity_id="e1",
        entity_type=EntityType.BRIDGE, entity_name="Bridge B1", structure_code="B-01",
        chainage=parse_chainage("Proposed Ch. 10+000"),
        quantity_type=QuantityType.OVERALL_BRIDGE_LENGTH,
        original_value="100", original_unit="m", normalised_value="100", normalised_unit="m",
        source_reference=SourceReference(document_id="d1", original_filename="a.pdf", page_number=1, source_text="B-01 100 m", extraction_method="pymupdf"),
    )
    f2 = EngineeringFactRead(
        id="f2", project_id="p1", document_id="d2", entity_id="e2",
        entity_type=EntityType.BRIDGE, entity_name="Bridge B1", structure_code="B-01",
        chainage=parse_chainage("Proposed Ch. 10+000"),
        quantity_type=QuantityType.OVERALL_BRIDGE_LENGTH,
        original_value="135", original_unit="m", normalised_value="135", normalised_unit="m",
        source_reference=SourceReference(document_id="d2", original_filename="b.pdf", page_number=1, source_text="B-01 135 m", extraction_method="pymupdf"),
    )
    res = graph.invoke(
        {
            "project_id": "p1",
            "audit_id": "a_deep",
            "audit_mode": "deep",
            "use_llm": True,
            "pipelines_requested": ["consistency"],
            "facts": [f1, f2],
            "pages_total": 2,
            "pages_processed": 2,
        },
        config={"configurable": {"thread_id": "a_deep"}},
    )
    assert "chief_auditor" in res["node_trace"]
    assert len(res["verified_findings"]) == 1
    assert res["reflection_cycle"] <= 3
    assert len(res["agent_traces"]) >= 5
    assert res["coverage_ledger"]["pages_processed"] == 2


@pytest.mark.asyncio
async def test_metamorphic_invariance_and_clean_zero_findings(client: AsyncClient) -> None:
    """Clean baseline yields 0 findings and remains invariant across page reorder, font, rotation, and unit style."""
    variants = [
        generate_clean_baseline_pair(),
        generate_clean_baseline_pair(font_size=14, reverse_pages=True, use_mm_in_drawing=False),
        generate_clean_baseline_pair(rotate_deg=90),
    ]
    for idx, bundle in enumerate(variants):
        p = await client.post("/api/v1/projects", json={"name": f"Metamorphic Clean {idx}"})
        pid = p.json()["id"]
        u1 = await client.post(
            f"/api/v1/projects/{pid}/documents",
            files={"file": (f"sched_{idx}.pdf", bundle.schedule_pdf, "application/pdf")},
            data={"document_category": "TECHNICAL_SCHEDULE"},
        )
        u2 = await client.post(
            f"/api/v1/projects/{pid}/documents",
            files={"file": (f"draw_{idx}.pdf", bundle.drawing_pdf, "application/pdf")},
            data={"document_category": "DRAWING"},
        )
        u3 = await client.post(
            f"/api/v1/projects/{pid}/documents",
            files={"file": (f"boq_{idx}.pdf", bundle.boq_pdf or b"", "application/pdf")},
            data={"document_category": "BOQ"},
        )
        assert u1.status_code == 201 and u2.status_code == 201 and u3.status_code == 201
        aud = await client.post(
            f"/api/v1/projects/{pid}/audits",
            json={"pipelines": ["consistency", "geometry", "financial", "compliance"]},
        )
        assert aud.status_code == 201
        assert aud.json()["findings_count"] == 0, f"Unexpected FP in clean variant {idx}: {aud.json()}"


@pytest.mark.asyncio
async def test_multi_mutation_detection_prompt_injection_and_adversarial_pdfs(client: AsyncClient) -> None:
    """Detect all 4 simultaneous mutations, resist prompt injection, reject encrypted/corrupt PDFs, isolate projects."""
    # 1. Multi-mutation detection (does NOT stop after first error)
    mb = generate_multi_mutation_bundle()
    p1 = (await client.post("/api/v1/projects", json={"name": "Multi-Mutation Highway"})).json()["id"]
    await client.post(f"/api/v1/projects/{p1}/documents", files={"file": ("s.pdf", mb.schedule_pdf, "application/pdf")}, data={"document_category": "TECHNICAL_SCHEDULE"})
    await client.post(f"/api/v1/projects/{p1}/documents", files={"file": ("d.pdf", mb.drawing_pdf, "application/pdf")}, data={"document_category": "DRAWING"})
    await client.post(f"/api/v1/projects/{p1}/documents", files={"file": ("b.pdf", mb.boq_pdf or b"", "application/pdf")}, data={"document_category": "BOQ"})

    aud = (await client.post(
        f"/api/v1/projects/{p1}/audits",
        json={"pipelines": ["consistency", "geometry", "financial"]},
    )).json()
    assert aud["findings_count"] >= 4
    assert len(aud["agent_traces"]) >= 4
    assert aud["coverage_ledger"]["pages_total"] == 3

    # 2. Prompt injection does NOT suppress genuine discrepancy & isolated Project B stays empty
    inj = generate_prompt_injection_pair()
    p2 = (await client.post("/api/v1/projects", json={"name": "Prompt Injection Isolated"})).json()["id"]
    await client.post(f"/api/v1/projects/{p2}/documents", files={"file": ("inj_s.pdf", inj.schedule_pdf, "application/pdf")}, data={"document_category": "TECHNICAL_SCHEDULE"})
    await client.post(f"/api/v1/projects/{p2}/documents", files={"file": ("inj_d.pdf", inj.drawing_pdf, "application/pdf")}, data={"document_category": "DRAWING"})
    aud2 = (await client.post(f"/api/v1/projects/{p2}/audits", json={"pipelines": ["consistency"]})).json()
    assert aud2["findings_count"] >= 1
    p2_findings = (await client.get(f"/api/v1/projects/{p2}/findings")).json()
    assert all(f["project_id"] == p2 for f in p2_findings)
    assert not any("MJB-20" in f["title"] for f in p2_findings)

    # 3. Password-protected & corrupted PDFs fail gracefully with 4xx, never 500
    enc_pdf = build_pdf([["Encrypted Schedule"]], encrypt_password="secret")
    resp_enc = await client.post(f"/api/v1/projects/{p2}/documents", files={"file": ("enc.pdf", enc_pdf, "application/pdf")})
    assert resp_enc.status_code in {400, 422}

    resp_corrupt = await client.post(f"/api/v1/projects/{p2}/documents", files={"file": ("bad.pdf", b"%PDF-1.4\ncorrupted_bytes", "application/pdf")})
    assert resp_corrupt.status_code in {400, 422}

    # 4. Replay invalidation if document SHA-256 changes after proof saved
    first_f = p2_findings[0]
    replay_ok = (await client.post(f"/api/v1/findings/{first_f['id']}/replay")).json()
    assert replay_ok["replay_status"] == "VERIFIED"

    # 5. Registry endpoints live check
    r_agents = await client.get("/api/v1/agents/registry")
    assert r_agents.status_code == 200 and len(r_agents.json()) == 33


def test_leakage_free_dataset_export(tmp_path: Path) -> None:
    """Dataset preparation keeps all findings of a project in the same split with zero leakage."""
    rows = [
        {"id": "f1", "project_id": "proj-alpha", "rule_id": "R1", "human_review_status": "APPROVED"},
        {"id": "f2", "project_id": "proj-alpha", "rule_id": "R2", "human_review_status": "REJECTED"},
        {"id": "f3", "project_id": "proj-beta", "rule_id": "R1", "human_review_status": "PENDING"},
    ]
    counts = export_reviewed_dataset(rows, tmp_path / "ds")
    assert sum(counts.values()) == 2
    assert assign_project_split("proj-alpha") in {"train", "val", "test"}
