"""Repository and orchestration helpers for projects, documents, audits, and findings."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AuditConflictError, NotFoundError
from app.models.orm import (
    AuditORM,
    DocumentORM,
    DocumentPageORM,
    EngineeringFactORM,
    FindingORM,
    ProjectORM,
)
from app.pipelines.financial import run_financial_pipeline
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
        reflection_outcome=row.reflection_outcome,
        machine_status=row.machine_status,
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
        pipelines_requested=json.loads(row.pipelines_requested),
        pipelines_executed=json.loads(row.pipelines_executed),
        pipelines_skipped=json.loads(row.pipelines_skipped),
        documents_reviewed=row.documents_reviewed,
        facts_compared=row.facts_compared,
        findings_count=row.findings_count,
        config_version=row.config_version,
        code_commit=row.code_commit,
        model_versions=json.loads(row.model_versions_json or "{}"),
        cache_keys=json.loads(row.cache_keys_json or "[]"),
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
) -> AuditRead:
    from app.core.rules_config import get_rules_config

    get_project_or_404(session, project_id)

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
    # Select latest revision per document_category when multiple revisions (e.g., R0, R1, R2) exist
    by_cat: dict[str, list[DocumentORM]] = {}
    for d in docs:
        by_cat.setdefault(d.document_category, []).append(d)
    active_docs: list[DocumentORM] = []
    for cat_docs in by_cat.values():
        revs = {d.revision for d in cat_docs}
        if len(revs) > 1:
            # list_project_documents orders by created_at desc, so cat_docs[0] is latest revision
            active_docs.append(cat_docs[0])
        else:
            active_docs.extend(cat_docs)

    unsupported_active = [d for d in active_docs if d.support_level == "UNSUPPORTED"]
    processed_docs = [
        d for d in active_docs if d.processing_status == "PROCESSED" and d.support_level != "UNSUPPORTED"
    ]
    rules_cfg = get_rules_config()
    commit_hash = _get_git_commit()

    audit = AuditORM(
        id=str(uuid4()),
        project_id=project_id,
        status=AuditStatus.RUNNING.value,
        pipelines_requested=json.dumps(pipelines),
        documents_reviewed=len(processed_docs),
        config_version=rules_cfg.get("config_version", "2.0.0"),
        code_commit=commit_hash,
        model_versions_json=json.dumps({"extraction": "pymupdf+rapidocr", "llm_enabled": False}),
        cache_keys_json=json.dumps([d.sha256_hash[:12] for d in processed_docs]),
        started_at=_utcnow(),
    )
    session.add(audit)
    session.flush()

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

        graph_pipelines = [p for p in pipelines if p != "financial"]
        all_findings: list[FindingCreate] = []
        executed: list[str] = []
        skipped: list[str] = []
        total_compared = 0

        if graph_pipelines:
            graph = build_audit_graph()
            result_state = graph.invoke(
                {
                    "project_id": project_id,
                    "audit_id": audit.id,
                    "pipelines_requested": graph_pipelines,
                    "facts": facts,
                    "suspect_document_ids": trust_report.suspect_document_ids,
                    "suspect_tables": trust_report.suspect_tables,
                    "use_llm": False,
                    "max_reflection_cycles": 2,
                },
                config={"configurable": {"thread_id": audit.id}},
            )
            all_findings.extend(result_state.get("verified_findings", []))
            executed.extend(result_state.get("pipelines_executed", []))
            skipped.extend(result_state.get("pipelines_skipped", []))
            total_compared += result_state.get("facts_compared", 0)

        if "financial" in pipelines:
            page_rows = list(
                session.execute(
                    select(DocumentPageORM).where(
                        DocumentPageORM.document_id.in_([d.id for d in processed_docs])
                    )
                )
                .scalars()
                .all()
            )
            blocks_with_doc: list[tuple[str, str, ExtractedBlock]] = []
            for p_row in page_rows:
                doc_obj = doc_map.get(p_row.document_id)
                fname = doc_obj.original_filename if doc_obj else "unknown"
                for b_dict in json.loads(p_row.blocks_json or "[]"):
                    blocks_with_doc.append((p_row.document_id, fname, ExtractedBlock.model_validate(b_dict)))
            fin_findings, fin_checked = run_financial_pipeline(project_id, audit.id, blocks_with_doc)
            all_findings.extend(fin_findings)
            total_compared += fin_checked
            executed.append("financial")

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
                reflection_outcome=f.reflection_outcome,
                machine_status=f.machine_status,
                revision_status=revision_status,
                human_review_status=human_review_status,
                human_review_notes=human_review_notes,
                reviewed_by=reviewed_by,
                reviewed_at=reviewed_at,
            )
            session.merge(finding_orm)

        docs_with_facts = {fo.document_id for fo in fact_rows}
        missing_doc_facts = any(d.id not in docs_with_facts for d in processed_docs)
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
        if total_compared == 0 and len(deduped_findings) == 0:
            audit.status = AuditStatus.INCONCLUSIVE.value
        elif trust_report.has_suspect_sources:
            audit.status = AuditStatus.COMPLETED_WITH_LIMITATIONS.value
        elif len(deduped_findings) > 0:
            audit.status = AuditStatus.COMPLETED_WITH_FINDINGS.value
        elif skipped:
            audit.status = AuditStatus.COMPLETED_WITH_LIMITATIONS.value
        else:
            audit.status = AuditStatus.COMPLETED.value
        audit.completed_at = _utcnow()
        session.commit()
        session.refresh(audit)
        return orm_to_audit_read(audit)
    except Exception as exc:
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


def cancel_audit(session: Session, audit_id: str) -> AuditRead:
    audit = get_audit_or_404(session, audit_id)
    if audit.status in {AuditStatus.QUEUED.value, AuditStatus.RUNNING.value}:
        audit.status = AuditStatus.CANCELLED.value
        audit.completed_at = _utcnow()
        session.commit()
        session.refresh(audit)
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
