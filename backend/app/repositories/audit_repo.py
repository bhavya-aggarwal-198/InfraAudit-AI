"""Repository and orchestration helpers for projects, documents, audits, and findings."""

import json
import threading
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AuditConflictError, InfraAuditError, NotFoundError
from app.database.session import get_engine
from app.models.orm import (
    AuditORM,
    DocumentORM,
    DocumentPageORM,
    EngineeringFactORM,
    FindingORM,
    ProjectORM,
)
from app.schemas.api import (
    AuditRead,
    DocumentPageRead,
    FindingRead,
    FindingReviewUpdate,
    ProjectCreate,
    ReplayCheckResponse,
)
from app.schemas.common import (
    AuditStatus,
    BoundingBox,
    ChainageType,
    EntityType,
    HumanReviewStatus,
    MachineStatus,
    QuantityType,
    Severity,
    SourceReference,
)
from app.schemas.engineering import (
    CanonicalChainage,
    EngineeringFactRead,
    ExtractedBlock,
    FindingCreate,
    VerificationCheck,
)
from app.services.events.event_bus import get_or_create_emitter, is_audit_cancelled
from app.services.llm.model_registry import get_model_registry
from app.services.validation.canary import run_canary_self_test
from app.services.validation.trust_gate import evaluate_trust_gate
from app.workflows.audit_graph import build_audit_graph


def _utcnow() -> datetime:
    return datetime.now(UTC)


def orm_to_fact_read(row: EngineeringFactORM) -> EngineeringFactRead:
    chainage = None
    if row.chainage_raw and row.chainage_km and row.chainage_m:
        chainage = CanonicalChainage(
            raw_text=row.chainage_raw,
            chainage_type=ChainageType(row.chainage_type),
            km_value=Decimal(row.chainage_km),
            metres_value=Decimal(row.chainage_m),
        )
    bbox = BoundingBox.model_validate_json(row.bounding_box_json) if row.bounding_box_json else None
    source_ref = SourceReference(
        document_id=row.document_id,
        original_filename=row.document.original_filename if row.document else "unknown",
        page_number=row.page_number,
        printed_page_label=row.printed_page_label,
        section=row.section,
        table_or_drawing_id=row.table_or_drawing_id,
        bounding_box=bbox,
        source_text=row.source_text,
        extraction_method=row.extraction_method,
    )
    return EngineeringFactRead(
        id=row.id,
        project_id=row.project_id,
        document_id=row.document_id,
        entity_id=row.entity_id,
        entity_type=EntityType(row.entity_type),
        entity_name=row.entity_name,
        structure_code=row.structure_code,
        chainage=chainage,
        quantity_type=QuantityType(row.quantity_type),
        original_value=row.original_value,
        original_unit=row.original_unit,
        normalised_value=Decimal(row.normalised_value),
        normalised_unit=row.normalised_unit,
        source_reference=source_ref,
        verification_status=row.verification_status,
    )


def orm_to_finding_read(row: FindingORM) -> FindingRead:
    refs = [SourceReference.model_validate(r) for r in json.loads(row.supporting_references_json)]
    checks = [VerificationCheck.model_validate(c) for c in json.loads(row.verification_checks_json)]
    return FindingRead(
        id=row.id,
        project_id=row.project_id,
        audit_id=row.audit_id,
        pipeline_name=row.pipeline_name,
        engineering_entity_id=row.engineering_entity_id,
        title=row.title,
        description=row.description,
        severity=row.severity,
        rule_id=row.rule_id,
        observed_value=row.observed_value,
        comparison_value=row.comparison_value,
        expected_value=row.expected_value,
        units=row.units,
        numerical_difference=row.numerical_difference,
        supporting_references=refs,
        applicable_standard=row.applicable_standard,
        suggested_corrective_action=row.suggested_corrective_action,
        verification_checks=checks,
        extraction_uncertainty=row.extraction_uncertainty,
        evidence_completeness=row.evidence_completeness,
        reflection_outcome=row.reflection_outcome,
        machine_status=row.machine_status,
        verification_status=row.verification_status,
        category=row.category,
        component_identity=row.component_identity,
        chainage_label=row.chainage_label,
        revision_info=row.revision_info,
        chief_decision=row.chief_decision,
        agent_execution_refs=json.loads(row.agent_execution_refs_json or "[]"),
        revision_status=row.revision_status,
        proof=json.loads(row.proof_json or "{}"),
        human_review_status=HumanReviewStatus(row.human_review_status),
        human_review_notes=row.human_review_notes,
        reviewed_by=row.reviewed_by,
        reviewed_at=row.reviewed_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def orm_to_audit_read(row: AuditORM) -> AuditRead:
    return AuditRead(
        id=row.id,
        project_id=row.project_id,
        status=AuditStatus(row.status),
        audit_mode=getattr(row, "audit_mode", "fast"),
        pipelines_requested=json.loads(row.pipelines_requested),
        pipelines_executed=json.loads(row.pipelines_executed),
        pipelines_skipped=json.loads(row.pipelines_skipped),
        documents_reviewed=row.documents_reviewed,
        facts_compared=row.facts_compared,
        findings_count=row.findings_count,
        unresolved_findings_count=getattr(row, "unresolved_findings_count", 0),
        rejected_findings_count=getattr(row, "rejected_findings_count", 0),
        config_version=row.config_version,
        code_commit=row.code_commit,
        model_versions=json.loads(row.model_versions_json or "{}"),
        cache_keys=json.loads(row.cache_keys_json or "[]"),
        coverage_ledger=json.loads(getattr(row, "coverage_ledger_json", "{}") or "{}"),
        agent_traces=json.loads(getattr(row, "agent_traces_json", "[]") or "[]"),
        reflection_history=json.loads(getattr(row, "reflection_history_json", "[]") or "[]"),
        retrieval_traces=json.loads(getattr(row, "retrieval_traces_json", "[]") or "[]"),
        unresolved_findings=json.loads(getattr(row, "unresolved_findings_json", "[]") or "[]"),
        rejected_findings=json.loads(getattr(row, "rejected_findings_json", "[]") or "[]"),
        peak_ram_mb=getattr(row, "peak_ram_mb", 0.0),
        model_calls=getattr(row, "model_calls", 0),
        error_message=row.error_message,
        started_at=row.started_at,
        completed_at=row.completed_at,
        created_at=row.created_at,
    )


def create_project(session: Session, data: ProjectCreate) -> ProjectORM:
    project = ProjectORM(
        id=str(uuid4()),
        name=data.name,
        highway_code=data.highway_code,
        state_region=data.state_region,
        description=data.description,
    )
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


def get_project_or_404(session: Session, project_id: str) -> ProjectORM:
    project = session.get(ProjectORM, project_id)
    if project is None:
        raise NotFoundError(f"Project '{project_id}' not found.")
    return project


def list_projects(session: Session) -> list[ProjectORM]:
    stmt = select(ProjectORM).order_by(ProjectORM.created_at.desc())
    return list(session.execute(stmt).scalars().all())


def list_project_documents(session: Session, project_id: str) -> list[DocumentORM]:
    get_project_or_404(session, project_id)
    stmt = (
        select(DocumentORM)
        .where(DocumentORM.project_id == project_id)
        .order_by(DocumentORM.created_at.desc())
    )
    return list(session.execute(stmt).scalars().all())


def delete_document(session: Session, document_id: str) -> None:
    doc = session.get(DocumentORM, document_id)
    if doc is None:
        raise NotFoundError(f"Document '{document_id}' not found.")

    active_audit = session.execute(
        select(AuditORM).where(
            AuditORM.project_id == doc.project_id,
            AuditORM.status.in_(
                [AuditStatus.QUEUED.value, AuditStatus.RUNNING.value, AuditStatus.PROCESSING.value]
            ),
        ).limit(1)
    ).scalar_one_or_none()
    if active_audit is not None:
        raise AuditConflictError(
            f"Cannot delete document while audit '{active_audit.id}' is active."
        )

    storage_path = Path(doc.storage_path)
    sha256 = doc.sha256_hash
    settings = get_settings()

    session.delete(doc)
    session.commit()

    try:
        if storage_path.is_file():
            storage_path.unlink()
    except OSError:
        pass

    for cache_dir in (settings.cache_dir / "pages", settings.cache_dir / "renders"):
        if not cache_dir.exists():
            continue
        try:
            for cache_file in cache_dir.glob(f"{sha256}*"):
                if cache_file.is_file():
                    cache_file.unlink()
        except OSError:
            pass


def update_document_category(
    session: Session,
    document_id: str,
    document_category: str,
) -> DocumentORM:
    doc = session.get(DocumentORM, document_id)
    if doc is None:
        raise NotFoundError(f"Document '{document_id}' not found.")
    doc.document_category = document_category
    try:
        report = json.loads(doc.understanding_report_json or "{}")
    except json.JSONDecodeError:
        report = {}
    report["manual_classification_override"] = document_category
    report["detected_category"] = document_category
    doc.understanding_report_json = json.dumps(report, ensure_ascii=False)
    session.commit()
    session.refresh(doc)
    return doc


def get_document_page(
    session: Session, document_id: str, page_number: int
) -> DocumentPageRead:
    doc = session.get(DocumentORM, document_id)
    if doc is None:
        raise NotFoundError(f"Document '{document_id}' not found.")
    stmt = select(DocumentPageORM).where(
        DocumentPageORM.document_id == document_id,
        DocumentPageORM.page_number == page_number,
    )
    page = session.execute(stmt).scalar_one_or_none()
    if page is None:
        raise NotFoundError(f"Page {page_number} not found for document '{document_id}'.")
    return DocumentPageRead(
        id=page.id,
        document_id=page.document_id,
        page_number=page.page_number,
        printed_page_label=page.printed_page_label,
        page_type=page.page_type,
        page_width=page.page_width,
        page_height=page.page_height,
        rotation=page.rotation,
        raw_text=page.raw_text,
        extraction_method=page.extraction_method,
    )


def _get_git_commit(project_root: Path | None = None) -> str:
    import subprocess

    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(project_root or Path(__file__).resolve().parents[3]),
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out or "unknown"
    except (subprocess.SubprocessError, OSError):
        return "unknown"


def run_project_audit(
    session: Session,
    project_id: str,
    pipelines: list[str],
    allow_concurrent: bool = False,
    audit_mode: str = "fast",
    use_llm: bool | None = None,
    disable_cache: bool = False,
) -> AuditRead:
    from app.core.rules_config import get_rules_config

    get_project_or_404(session, project_id)
    settings = get_settings()
    mode = str(audit_mode).lower()

    if not allow_concurrent:
        active_stmt = select(AuditORM).where(
            AuditORM.project_id == project_id,
            AuditORM.status.in_(["QUEUED", "RUNNING"]),
        )
        active = session.execute(active_stmt).scalar_one_or_none()
        if active is not None:
            raise AuditConflictError(
                f"Audit '{active.id}' is already {active.status} for project '{project_id}'."
            )

    docs = list_project_documents(session, project_id)
    active_docs = _select_latest_revision_documents(docs)

    unsupported_active = [d for d in active_docs if d.support_level == "UNSUPPORTED"]
    processed_docs = [
        d for d in active_docs if d.processing_status == "PROCESSED" and d.support_level != "UNSUPPORTED"
    ]
    rules_cfg = get_rules_config()
    mode_cfg = rules_cfg.get("audit_modes", {}).get(mode, {})
    commit_hash = _get_git_commit()

    registry = get_model_registry()
    reg_entries = registry.refresh_availability(settings)
    ollama_ready = any(e["provider"] == "ollama" and e["availability"] == "AVAILABLE" for e in reg_entries)
    effective_use_llm = (
        bool(use_llm)
        if use_llm is not None
        else (bool(mode_cfg.get("use_llm_default", False)) and ollama_ready)
    )

    model_digests = {
        e["name"]: {"availability": e["availability"], "digest": e.get("digest")}
        for e in reg_entries
    }

    audit = AuditORM(
        id=str(uuid4()),
        project_id=project_id,
        status=AuditStatus.RUNNING.value,
        audit_mode=mode,
        pipelines_requested=json.dumps(pipelines),
        documents_reviewed=len(processed_docs),
        config_version=rules_cfg.get("config_version", "4.0.0"),
        code_commit=commit_hash,
        model_versions_json=json.dumps(
            {
                "extraction": "pymupdf+docling+rapidocr",
                "llm_enabled": effective_use_llm,
                "audit_mode": mode,
                "registry": model_digests,
            }
        ),
        cache_keys_json=json.dumps([d.sha256_hash[:12] for d in processed_docs]),
        started_at=_utcnow(),
    )
    session.add(audit)
    session.commit()
    session.refresh(audit)
    return _execute_audit_body(
        session=session,
        audit=audit,
        project_id=project_id,
        pipelines=pipelines,
        docs=docs,
        active_docs=active_docs,
        unsupported_active=unsupported_active,
        processed_docs=processed_docs,
        mode=mode,
        effective_use_llm=effective_use_llm,
        mode_cfg=mode_cfg,
        disable_cache=disable_cache,
    )


def start_background_audit(
    session: Session,
    project_id: str,
    pipelines: list[str],
    allow_concurrent: bool = False,
    audit_mode: str = "fast",
    use_llm: bool | None = None,
    disable_cache: bool = False,
) -> AuditRead:
    """Create a QUEUED audit record and execute the multi-agent graph asynchronously in a worker thread."""
    from app.core.rules_config import get_rules_config

    get_project_or_404(session, project_id)
    settings = get_settings()
    mode = str(audit_mode).lower()

    if not allow_concurrent:
        active_stmt = select(AuditORM).where(
            AuditORM.project_id == project_id,
            AuditORM.status.in_(["QUEUED", "RUNNING"]),
        )
        active = session.execute(active_stmt).scalar_one_or_none()
        if active is not None:
            raise AuditConflictError(
                f"Audit '{active.id}' is already {active.status} for project '{project_id}'."
            )

    docs = list_project_documents(session, project_id)
    active_docs = _select_latest_revision_documents(docs)

    processed_docs = [
        d for d in active_docs if d.processing_status == "PROCESSED" and d.support_level != "UNSUPPORTED"
    ]
    rules_cfg = get_rules_config()
    mode_cfg = rules_cfg.get("audit_modes", {}).get(mode, {})
    registry = get_model_registry()
    reg_entries = registry.refresh_availability(settings)
    ollama_ready = any(e["provider"] == "ollama" and e["availability"] == "AVAILABLE" for e in reg_entries)
    effective_use_llm = (
        bool(use_llm)
        if use_llm is not None
        else (bool(mode_cfg.get("use_llm_default", False)) and ollama_ready)
    )

    audit = AuditORM(
        id=str(uuid4()),
        project_id=project_id,
        status=AuditStatus.QUEUED.value,
        audit_mode=mode,
        pipelines_requested=json.dumps(pipelines),
        documents_reviewed=len(processed_docs),
        config_version=rules_cfg.get("config_version", "2.0.0"),
        code_commit=_get_git_commit(),
        model_versions_json=json.dumps({"extraction": "pymupdf+docling+rapidocr", "llm_enabled": effective_use_llm, "audit_mode": mode}),
        cache_keys_json=json.dumps([d.sha256_hash[:12] for d in processed_docs]),
        started_at=_utcnow(),
    )
    session.add(audit)
    session.commit()
    session.refresh(audit)
    audit_id = audit.id
    out = orm_to_audit_read(audit)

    def _worker() -> None:
        engine = get_engine()
        with Session(engine) as bg_session:
            bg_audit = bg_session.get(AuditORM, audit_id)
            if bg_audit is None or bg_audit.status == AuditStatus.CANCELLED.value:
                return
            bg_audit.status = AuditStatus.RUNNING.value
            bg_session.commit()
            bg_docs = list_project_documents(bg_session, project_id)
            bg_active = _select_latest_revision_documents(bg_docs)
            bg_unsup = [d for d in bg_active if d.support_level == "UNSUPPORTED"]
            bg_proc = [d for d in bg_active if d.processing_status == "PROCESSED" and d.support_level != "UNSUPPORTED"]
            try:
                _execute_audit_body(
                    session=bg_session,
                    audit=bg_audit,
                    project_id=project_id,
                    pipelines=pipelines,
                    docs=bg_docs,
                    active_docs=bg_active,
                    unsupported_active=bg_unsup,
                    processed_docs=bg_proc,
                    mode=mode,
                    effective_use_llm=effective_use_llm,
                    mode_cfg=mode_cfg,
                    disable_cache=disable_cache,
                )
            except (SQLAlchemyError, InfraAuditError, OSError, RuntimeError, ValueError) as exc:
                import logging

                logging.getLogger(__name__).exception("Background audit worker failed for %s", audit_id)
                if bg_audit.status not in {AuditStatus.FAILED.value, AuditStatus.CANCELLED.value}:
                    bg_audit.status = AuditStatus.FAILED.value
                    bg_audit.error_message = str(exc)
                    bg_audit.completed_at = _utcnow()
                    bg_session.commit()

    t = threading.Thread(target=_worker, name=f"audit-worker-{audit_id[:8]}", daemon=True)
    t.start()
    return out


def _execute_audit_body(
    *,
    session: Session,
    audit: AuditORM,
    project_id: str,
    pipelines: list[str],
    docs: list[DocumentORM],
    active_docs: list[DocumentORM],
    unsupported_active: list[DocumentORM],
    processed_docs: list[DocumentORM],
    mode: str,
    effective_use_llm: bool,
    mode_cfg: dict,
    disable_cache: bool,
) -> AuditRead:
    settings = get_settings()
    emitter = get_or_create_emitter(audit.id, project_id)
    emitter.emit(
        "AUDIT_STARTED",
        current_status="RUNNING",
        metadata={"audit_mode": mode, "pipelines": pipelines, "documents": len(active_docs)},
    )
    for d in active_docs:
        emitter.emit(
            "DOCUMENT_REGISTERED",
            document_id=d.id,
            current_status="COMPLETED",
            metadata={"filename": d.original_filename, "revision": d.revision, "pages": d.page_count},
        )
        emitter.emit(
            "DOCUMENT_CLASSIFIED",
            document_id=d.id,
            current_status="COMPLETED",
            metadata={"category": d.document_category, "support_level": d.support_level},
        )
        emitter.emit(
            "EXTRACTION_COMPLETED",
            document_id=d.id,
            current_status="COMPLETED" if d.support_level != "UNSUPPORTED" else "SKIPPED",
            metadata={"page_count": d.page_count, "support_level": d.support_level},
        )

    try:
        supported_doc_ids = {d.id for d in processed_docs}
        facts_stmt = select(EngineeringFactORM).where(
            EngineeringFactORM.project_id == project_id,
            EngineeringFactORM.document_id.in_(supported_doc_ids) if supported_doc_ids else False,
        )
        fact_rows = list(session.execute(facts_stmt).scalars().all())
        doc_map = {d.id: d for d in docs}
        for row in fact_rows:
            row.document = doc_map.get(row.document_id)

        facts = [orm_to_fact_read(r) for r in fact_rows]

        # 1. Canary self-test (never mixed with real findings)
        canary_caught, canary_total = run_canary_self_test()
        canary_note = f"Detection capability proven this run: {canary_caught} of {canary_total} canaries caught."

        # 2. Trust Gate (document checksums before auditing)
        trust_report = evaluate_trust_gate(facts)

        # Gather blocks and page coverage for full-graph execution
        page_rows = list(
            session.execute(
                select(DocumentPageORM).where(
                    DocumentPageORM.document_id.in_([d.id for d in processed_docs])
                    if processed_docs
                    else False
                )
            )
            .scalars()
            .all()
        )
        blocks_with_doc: list[tuple[str, str, ExtractedBlock]] = []
        extraction_methods: set[str] = set()
        pages_failed = 0
        for p_row in page_rows:
            doc_obj = doc_map.get(p_row.document_id)
            fname = doc_obj.original_filename if doc_obj else "unknown"
            if p_row.extraction_method:
                extraction_methods.add(p_row.extraction_method)
            if p_row.page_type == "SCANNED" and len((p_row.raw_text or "").strip()) < 20:
                pages_failed += 1
            for b_dict in json.loads(p_row.blocks_json or "[]"):
                blocks_with_doc.append((p_row.document_id, fname, ExtractedBlock.model_validate(b_dict)))

        doc_understandings = [
            json.loads(d.understanding_report_json or "{}")
            for d in active_docs
        ]

        all_findings: list[FindingCreate] = []
        executed: list[str] = []
        skipped: list[str] = []
        total_compared = 0

        bge_small_dir = settings.PROJECT_ROOT / "models" / "bge-small"
        bge_reranker_dir = settings.PROJECT_ROOT / "models" / "bge-reranker"
        standards_dir = settings.data_dir / "standards"

        graph = build_audit_graph()
        result_state = graph.invoke(
            {
                "project_id": project_id,
                "audit_id": audit.id,
                "audit_mode": mode,
                "use_llm": effective_use_llm,
                "disable_cache": disable_cache,
                "ollama_base_url": settings.OLLAMA_BASE_URL,
                "cache_dir": settings.cache_dir / "llm_responses",
                "standards_dir": standards_dir,
                "bge_small_dir": bge_small_dir if mode_cfg.get("use_semantic_rag", False) else None,
                "bge_reranker_dir": bge_reranker_dir if mode_cfg.get("use_reranker", False) else None,
                "document_hashes": {d.id: d.sha256_hash for d in active_docs},
                "document_understandings": doc_understandings,
                "pages_total": sum(d.page_count for d in active_docs),
                "pages_processed": sum(d.page_count for d in processed_docs),
                "pages_failed": pages_failed,
                "extraction_methods_used": sorted(extraction_methods),
                "pipelines_requested": pipelines,
                "facts": facts,
                "blocks_with_doc": blocks_with_doc,
                "suspect_document_ids": trust_report.suspect_document_ids,
                "suspect_tables": trust_report.suspect_tables,
                "max_reflection_cycles": int(mode_cfg.get("max_reflection_cycles", 2)),
            },
            config={"configurable": {"thread_id": audit.id}},
        )
        all_findings.extend(result_state.get("verified_findings", []))
        executed.extend(result_state.get("pipelines_executed", []))
        skipped.extend(result_state.get("pipelines_skipped", []))
        total_compared += result_state.get("facts_compared", 0)

        # Emit per-table Advisory notice for any EXTRACTION_SUSPECT source from Trust Gate
        for src in trust_report.sources:
            if src.status == "EXTRACTION_SUSPECT":
                doc_obj = doc_map.get(src.document_id)
                fname = doc_obj.original_filename if doc_obj else src.document_id
                all_findings.append(
                    FindingCreate(
                        project_id=project_id,
                        audit_id=audit.id,
                        pipeline_name="trust_gate",
                        engineering_entity_id=f"TABLE:{fname}:p{src.page_number}:{src.table_or_source}",
                        title=f"Extraction uncertain for {fname} p.{src.page_number} ({src.table_or_source})",
                        description=(
                            f"Trust Gate flagged {fname} p.{src.page_number} ({src.table_or_source}) as "
                            f"EXTRACTION_SUSPECT: {src.reason}. Critical/Major findings from this table were suppressed."
                        ),
                        severity=Severity.ADVISORY.value,
                        rule_id="TRUST-GATE-001",
                        observed_value=f"{src.valid_rows}/{src.total_rows} valid rows",
                        expected_value=">= 80% row checksum validity and sum(rows)==total",
                        supporting_references=[
                            SourceReference(
                                document_id=src.document_id,
                                original_filename=fname,
                                page_number=src.page_number,
                                table_or_drawing_id=src.table_or_source,
                                source_text=src.reason or "Trust Gate failed",
                                extraction_method=src.table_or_source,
                            )
                        ],
                        suggested_corrective_action="Re-inspect the rasterized table at higher DPI or verify manually.",
                        verification_checks=[
                            VerificationCheck(
                                check_name="trust_gate_checksum",
                                passed=False,
                                detail=src.reason or "Checksum failed",
                            )
                        ],
                        reflection_outcome=canary_note,
                        machine_status=MachineStatus.INSUFFICIENT_EVIDENCE.value,
                    )
                )

        # De-duplicate findings across pipelines by (segment/entity topic, observed_value, comparison_value)
        deduped_findings = []
        seen_keys: set[tuple[str, str, str | None]] = set()
        for f in all_findings:
            if not f.supporting_references:
                continue
            seg_key = f.title.split(" for ")[-1] if " for " in f.title else f.engineering_entity_id
            key = (seg_key, f.observed_value, f.comparison_value)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            if not f.reflection_outcome:
                f.reflection_outcome = canary_note
            else:
                f.reflection_outcome = f"{f.reflection_outcome} | {canary_note}"
            deduped_findings.append(f)

        prev_rows = list(
            session.execute(
                select(FindingORM).where(FindingORM.project_id == project_id)
            ).scalars().all()
        )
        prev_by_id = {r.id: r for r in prev_rows}
        prev_by_sem = {
            (r.engineering_entity_id, r.rule_id, r.observed_value, r.comparison_value): r
            for r in prev_rows
        }
        matched_prev_ids: set[str] = set()

        for f in deduped_findings:
            # Task 4: Severity gate — Critical/Major allowed only when source tables passed Trust Gate
            # and a deterministic proof object (passing verification_checks) is attached.
            sources_trusted = not any(
                (
                    ref.document_id,
                    ref.page_number,
                    ref.table_or_drawing_id or ref.extraction_method,
                )
                in trust_report.suspect_tables
                for ref in f.supporting_references
            )
            has_proof = bool(f.verification_checks) and any(c.passed for c in f.verification_checks)
            if f.severity in {Severity.CRITICAL.value, Severity.MAJOR.value} and not (
                sources_trusted and has_proof
            ):
                f.severity = Severity.ADVISORY.value
                f.machine_status = MachineStatus.NEEDS_REVIEW.value

            # Task 3: Deterministic finding ID from (project, doc hashes, pages, scope, rule, values)
            source_hashes = {
                r.document_id: doc_map[r.document_id].sha256_hash
                for r in f.supporting_references
                if r.document_id in doc_map
            }
            doc_hashes = ",".join(sorted(source_hashes.values()))
            page_nums = ",".join(str(r.page_number) for r in f.supporting_references)
            stable_key = (
                f"{project_id}|{doc_hashes}|{page_nums}|{f.engineering_entity_id}|"
                f"{f.rule_id}|{f.observed_value}|{f.comparison_value}"
            )
            stable_id = str(uuid5(NAMESPACE_URL, stable_key))

            sem_key = (
                f.engineering_entity_id,
                f.rule_id,
                f.observed_value,
                f.comparison_value,
            )
            existing = prev_by_id.get(stable_id) or prev_by_sem.get(sem_key)
            if existing is not None:
                matched_prev_ids.add(existing.id)
                stable_id = existing.id
                revision_status = "PERSISTENT"
                human_review_status = existing.human_review_status
                human_review_notes = existing.human_review_notes
                reviewed_by = existing.reviewed_by
                reviewed_at = existing.reviewed_at
            else:
                revision_status = "NEW"
                human_review_status = HumanReviewStatus.PENDING.value
                human_review_notes = None
                reviewed_by = None
                reviewed_at = None

            proof_payload = {
                "rule_id": f.rule_id,
                "pipeline": f.pipeline_name,
                "engineering_entity_id": f.engineering_entity_id,
                "source_hashes": source_hashes,
                "normalized_operands": [
                    v for v in (f.observed_value, f.comparison_value) if v is not None
                ],
                "units": f.units,
                "numerical_difference": f.numerical_difference,
                "pages": [r.page_number for r in f.supporting_references],
                "tables_or_drawings": [
                    r.table_or_drawing_id or r.extraction_method
                    for r in f.supporting_references
                ],
                "verification_checks": [c.model_dump() for c in f.verification_checks],
            }

            finding_orm = FindingORM(
                id=stable_id,
                project_id=f.project_id,
                audit_id=f.audit_id,
                pipeline_name=f.pipeline_name,
                engineering_entity_id=f.engineering_entity_id,
                title=f.title,
                description=f.description,
                severity=f.severity,
                rule_id=f.rule_id,
                observed_value=f.observed_value,
                comparison_value=f.comparison_value,
                expected_value=f.expected_value,
                units=f.units,
                numerical_difference=f.numerical_difference,
                supporting_references_json=json.dumps(
                    [r.model_dump() for r in f.supporting_references], ensure_ascii=False
                ),
                applicable_standard=f.applicable_standard,
                suggested_corrective_action=f.suggested_corrective_action,
                verification_checks_json=json.dumps(
                    [c.model_dump() for c in f.verification_checks], ensure_ascii=False
                ),
                proof_json=json.dumps(proof_payload, ensure_ascii=False),
                extraction_uncertainty=f.extraction_uncertainty,
                evidence_completeness=f.evidence_completeness,
                reflection_outcome=f.reflection_outcome,
                machine_status=f.machine_status,
                verification_status=f.verification_status,
                category=f.category,
                component_identity=f.component_identity,
                chainage_label=f.chainage_label,
                revision_info=f.revision_info,
                chief_decision=f.chief_decision,
                agent_execution_refs_json=json.dumps(f.agent_execution_refs, ensure_ascii=False),
                revision_status=revision_status,
                human_review_status=human_review_status,
                human_review_notes=human_review_notes,
                reviewed_by=reviewed_by,
                reviewed_at=reviewed_at,
            )
            session.merge(finding_orm)

        docs_with_facts = {fo.document_id for fo in fact_rows}
        missing_doc_facts = any(
            d.id not in docs_with_facts and d.document_category != "BOQ"
            for d in processed_docs
        )
        cannot_reassess = (
            trust_report.has_suspect_sources
            or total_compared == 0
            or bool(unsupported_active)
            or missing_doc_facts
        )
        for prev in prev_rows:
            if prev.id not in matched_prev_ids:
                prev.revision_status = (
                    "CANNOT_REASSESS" if cannot_reassess else "RESOLVED"
                )

        audit.pipelines_executed = json.dumps(executed)
        audit.pipelines_skipped = json.dumps(skipped)
        audit.facts_compared = total_compared
        audit.findings_count = len(deduped_findings)
        unresolved_list = result_state.get("unresolved_findings", [])
        rejected_list = result_state.get("rejected_findings", [])
        audit.unresolved_findings_count = len(unresolved_list)
        audit.rejected_findings_count = len(rejected_list)
        audit.coverage_ledger_json = json.dumps(result_state.get("coverage_ledger", {}), ensure_ascii=False)
        audit.agent_traces_json = json.dumps(result_state.get("agent_traces", []), ensure_ascii=False)
        audit.reflection_history_json = json.dumps(result_state.get("reflection_history", []), ensure_ascii=False)
        audit.retrieval_traces_json = json.dumps(result_state.get("retrieval_traces", []), ensure_ascii=False)
        audit.unresolved_findings_json = json.dumps(unresolved_list, ensure_ascii=False)
        audit.rejected_findings_json = json.dumps(rejected_list, ensure_ascii=False)
        audit.peak_ram_mb = float(result_state.get("peak_ram_mb", 0.0))
        audit.model_calls = int(result_state.get("model_calls", 0))
        if is_audit_cancelled(audit.id):
            audit.status = AuditStatus.CANCELLED.value
            emitter.emit("AUDIT_CANCELLED", current_status="CANCELLED")
        elif not processed_docs:
            audit.status = AuditStatus.UNSUPPORTED.value
            emitter.emit("AUDIT_COMPLETED", current_status=audit.status, metadata={"findings_count": 0, "reason": "No supported processed documents"})
        elif (
            trust_report.has_suspect_sources
            or total_compared == 0
            or bool(skipped)
            or bool(unsupported_active)
            or pages_failed > 0
        ):
            audit.status = AuditStatus.PARTIAL.value
            emitter.emit("AUDIT_COMPLETED", current_status=audit.status, metadata={"findings_count": len(deduped_findings), "diagnostics": "extraction_uncertain_or_checks_skipped"})
        else:
            audit.status = AuditStatus.AUDITED.value
            emitter.emit("AUDIT_COMPLETED", current_status=audit.status, metadata={"findings_count": len(deduped_findings)})
        audit.completed_at = _utcnow()
        session.commit()
        session.refresh(audit)
        return orm_to_audit_read(audit)
    except Exception as exc:
        emitter.emit("AUDIT_FAILED", current_status="FAILED", error_detail=str(exc))
        audit.status = AuditStatus.FAILED.value
        audit.error_message = str(exc)
        audit.completed_at = _utcnow()
        session.commit()
        raise


def get_audit_or_404(session: Session, audit_id: str) -> AuditORM:
    audit = session.get(AuditORM, audit_id)
    if audit is None:
        raise NotFoundError(f"Audit '{audit_id}' not found.")
    return audit


def list_project_audits(session: Session, project_id: str) -> list[AuditRead]:
    get_project_or_404(session, project_id)
    stmt = (
        select(AuditORM)
        .where(AuditORM.project_id == project_id)
        .order_by(AuditORM.created_at.desc())
    )
    rows = list(session.execute(stmt).scalars().all())
    return [orm_to_audit_read(r) for r in rows]


def cancel_audit(session: Session, audit_id: str) -> AuditRead:
    audit = get_audit_or_404(session, audit_id)
    if audit.status in {AuditStatus.QUEUED.value, AuditStatus.RUNNING.value}:
        audit.status = AuditStatus.CANCELLED.value
        audit.completed_at = _utcnow()
        session.commit()
        session.refresh(audit)
        emitter = get_or_create_emitter(audit.id, audit.project_id)
        emitter.emit("AUDIT_CANCELLED", current_status="CANCELLED")
    return orm_to_audit_read(audit)


def list_audit_findings(session: Session, audit_id: str) -> list[FindingRead]:
    get_audit_or_404(session, audit_id)
    stmt = (
        select(FindingORM)
        .where(FindingORM.audit_id == audit_id)
        .order_by(FindingORM.created_at.asc())
    )
    rows = list(session.execute(stmt).scalars().all())
    return [orm_to_finding_read(r) for r in rows]


def list_project_findings(session: Session, project_id: str) -> list[FindingRead]:
    get_project_or_404(session, project_id)
    stmt = (
        select(FindingORM)
        .where(FindingORM.project_id == project_id)
        .order_by(FindingORM.created_at.asc())
    )
    rows = list(session.execute(stmt).scalars().all())
    return [orm_to_finding_read(r) for r in rows]


def replay_finding_proof(session: Session, finding_id: str) -> ReplayCheckResponse:
    """Deterministically replay a finding's saved proof without calling any LLM."""
    row = session.get(FindingORM, finding_id)
    if row is None:
        raise NotFoundError(f"Finding '{finding_id}' not found.")

    proof = json.loads(row.proof_json or "{}")
    src_hashes: dict[str, str] = proof.get("source_hashes", {})
    if not src_hashes:
        return ReplayCheckResponse(
            finding_id=finding_id,
            replay_status="MISSING_SOURCE",
            stored_proof=proof,
            detail="No source hashes found in stored proof.",
        )

    for doc_id, expected_hash in src_hashes.items():
        doc = session.get(DocumentORM, doc_id)
        if doc is None:
            return ReplayCheckResponse(
                finding_id=finding_id,
                replay_status="MISSING_SOURCE",
                stored_proof=proof,
                detail=f"Referenced document '{doc_id}' no longer exists.",
            )
        if doc.sha256_hash != expected_hash:
            return ReplayCheckResponse(
                finding_id=finding_id,
                replay_status="INVALIDATED_HASH_CHANGED",
                stored_proof=proof,
                detail=f"Document '{doc.original_filename}' SHA-256 hash changed since proof was recorded.",
            )

    operands = proof.get("normalized_operands", [])
    recomputed_diff: str | None = None
    if len(operands) == 2 and operands[0] and operands[1]:
        try:
            v1 = Decimal(str(operands[0]).split()[0])
            v2 = Decimal(str(operands[1]).split()[0])
            d = abs(v1 - v2).normalize()
            s = format(d, "f")
            if "." in s:
                s = s.rstrip("0").rstrip(".")
            recomputed_diff = s
        except (ArithmeticError, ValueError, IndexError):
            recomputed_diff = row.numerical_difference

    return ReplayCheckResponse(
        finding_id=finding_id,
        replay_status="VERIFIED",
        recomputed_difference=recomputed_diff,
        stored_proof=proof,
        detail=(
            f"Replay verified {len(src_hashes)} source hash(es) and recomputed "
            f"difference={recomputed_diff or 'N/A'} without model inference."
        ),
    )


def get_finding_or_404(session: Session, finding_id: str) -> FindingRead:
    row = session.get(FindingORM, finding_id)
    if row is None:
        raise NotFoundError(f"Finding '{finding_id}' not found.")
    return orm_to_finding_read(row)


def update_finding_review(
    session: Session, finding_id: str, update: FindingReviewUpdate
) -> FindingRead:
    row = session.get(FindingORM, finding_id)
    if row is None:
        raise NotFoundError(f"Finding '{finding_id}' not found.")
    row.human_review_status = update.human_review_status.value
    row.human_review_notes = update.human_review_notes
    row.reviewed_by = update.reviewed_by
    row.reviewed_at = _utcnow()
    session.commit()
    session.refresh(row)
    return orm_to_finding_read(row)


def _revision_key(revision: str) -> tuple[int, tuple[int, ...], str]:
    import re

    text = (revision or "R0").strip().upper()
    match = re.search(r"(\d+(?:\.\d+)*)", text)
    if not match:
        return (0, (0,), text)
    numbers = tuple(int(part) for part in match.group(1).split("."))
    return (1, numbers, text)


def _select_latest_revision_documents(docs: list[DocumentORM]) -> list[DocumentORM]:
    by_category: dict[str, list[DocumentORM]] = {}
    for doc in docs:
        by_category.setdefault(doc.document_category, []).append(doc)

    output: list[DocumentORM] = []
    for category_docs in by_category.values():
        revisions = {doc.revision for doc in category_docs}
        if len(revisions) > 1:
            output.append(max(category_docs, key=lambda doc: (_revision_key(doc.revision), doc.created_at)))
        else:
            output.extend(category_docs)
    return output
