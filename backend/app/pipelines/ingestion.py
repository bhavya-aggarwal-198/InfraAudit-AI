"""Document ingestion pipeline: validation, deduplication, extraction, and persistence."""

import json
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import DuplicateDocumentError, IngestionError, NotFoundError
from app.core.security import compute_sha256, safe_resolve_path, validate_upload
from app.models.orm import DocumentORM, DocumentPageORM, EngineeringFactORM, ProjectORM
from app.schemas.common import DocumentCategory
from app.services.extraction.page_cache import PageExtractionCache
from app.services.extraction.pdf_extractor import ExtractedPageData, extract_pdf_pages
from app.services.extraction.tabular_extractor import extract_tabular_file
from app.services.normalization.fact_extractor import extract_facts_from_blocks


def ingest_document(
    session: Session,
    settings: Settings,
    project_id: str,
    filename: str,
    content: bytes,
    document_category: DocumentCategory = DocumentCategory.DPR_CHAPTER,
    revision: str = "R0",
) -> DocumentORM:
    """Validate, store, extract, and persist a document and its engineering facts."""
    project = session.get(ProjectORM, project_id)
    if project is None:
        raise NotFoundError(f"Project '{project_id}' not found.")

    safe_name, ext = validate_upload(
        filename=filename,
        content=content,
        max_size_bytes=settings.max_upload_size_bytes,
        allowed_extensions=settings.ALLOWED_EXTENSIONS,
    )
    sha256 = compute_sha256(content)

    existing_stmt = select(DocumentORM).where(
        DocumentORM.project_id == project_id,
        DocumentORM.sha256_hash == sha256,
    )
    existing = session.execute(existing_stmt).scalar_one_or_none()
    if existing is not None:
        raise DuplicateDocumentError(
            f"Document '{safe_name}' is a duplicate of already ingested '{existing.original_filename}' (SHA-256: {sha256[:12]})."
        )

    doc_id = str(uuid4())
    project_upload_dir = safe_resolve_path(settings.uploads_dir, project_id)
    project_upload_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{doc_id}_{safe_name}"
    storage_path = safe_resolve_path(project_upload_dir, stored_filename)
    storage_path.write_bytes(content)

    doc_orm = DocumentORM(
        id=doc_id,
        project_id=project_id,
        original_filename=safe_name,
        stored_filename=stored_filename,
        storage_path=str(storage_path),
        file_extension=ext,
        file_size_bytes=len(content),
        sha256_hash=sha256,
        document_category=document_category.value,
        revision=revision,
        processing_status="PENDING",
    )
    session.add(doc_orm)
    session.flush()

    try:
        pages = _extract_by_extension(storage_path, ext, sha256, settings)
        all_blocks = []
        for page_data in pages:
            page_orm = DocumentPageORM(
                document_id=doc_id,
                page_number=page_data.page_number,
                printed_page_label=page_data.printed_page_label,
                page_type=page_data.page_type,
                page_width=page_data.page_width,
                page_height=page_data.page_height,
                rotation=page_data.rotation,
                raw_text=page_data.raw_text,
                blocks_json=json.dumps([b.model_dump() for b in page_data.blocks], ensure_ascii=False),
                extraction_method=page_data.extraction_method,
            )
            session.add(page_orm)
            all_blocks.extend(page_data.blocks)

        facts = extract_facts_from_blocks(
            project_id=project_id,
            document_id=doc_id,
            original_filename=safe_name,
            blocks=all_blocks,
        )
        for fact in facts:
            fact_orm = EngineeringFactORM(
                project_id=fact.project_id,
                document_id=fact.document_id,
                entity_id=fact.entity_id,
                entity_type=fact.entity_type.value,
                entity_name=fact.entity_name,
                structure_code=fact.structure_code,
                chainage_raw=fact.chainage.raw_text if fact.chainage else None,
                chainage_type=fact.chainage.chainage_type.value if fact.chainage else "unspecified",
                chainage_km=str(fact.chainage.km_value) if fact.chainage else None,
                chainage_m=str(fact.chainage.metres_value) if fact.chainage else None,
                quantity_type=fact.quantity_type.value,
                original_value=fact.original_value,
                original_unit=fact.original_unit,
                normalised_value=str(fact.normalised_value),
                normalised_unit=fact.normalised_unit,
                page_number=fact.source_reference.page_number,
                printed_page_label=fact.source_reference.printed_page_label,
                section=fact.source_reference.section,
                table_or_drawing_id=fact.source_reference.table_or_drawing_id,
                bounding_box_json=(
                    fact.source_reference.bounding_box.model_dump_json()
                    if fact.source_reference.bounding_box
                    else None
                ),
                source_text=fact.source_reference.source_text,
                extraction_method=fact.source_reference.extraction_method,
                verification_status=fact.verification_status,
            )
            session.add(fact_orm)

        tcs_ids = sorted({f.structure_code for f in facts if f.structure_code})
        units_found = sorted({f.original_unit for f in facts if f.original_unit})
        rotations = sorted({p.rotation for p in pages if p.rotation != 0})
        scanned_empty = sum(1 for p in pages if p.page_type == "SCANNED" and len(p.raw_text.strip()) < 20)

        if len(facts) == 0:
            support_level = "UNSUPPORTED"
        elif scanned_empty > 0:
            support_level = "PARTIAL"
        else:
            support_level = "SUPPORTED"

        understanding = {
            "detected_category": document_category.value,
            "pages_total": len(pages),
            "rotations_fixed": rotations,
            "tcs_or_entity_ids": tcs_ids,
            "units_discovered": units_found,
            "facts_extracted": len(facts),
            "support_level": support_level,
        }

        doc_orm.page_count = len(pages)
        doc_orm.processing_status = "PROCESSED"
        doc_orm.support_level = support_level
        doc_orm.understanding_report_json = json.dumps(understanding, ensure_ascii=False)
        session.commit()
        session.refresh(doc_orm)
        return doc_orm
    except Exception as exc:
        doc_orm.processing_status = "FAILED"
        doc_orm.error_message = str(exc)
        session.commit()
        if isinstance(exc, IngestionError):
            raise
        raise IngestionError(f"Failed to ingest '{safe_name}': {exc}") from exc


def _extract_by_extension(
    file_path: Path,
    ext: str,
    sha256_hash: str,
    settings: Settings,
) -> list[ExtractedPageData]:
    if ext == ".pdf":
        cache = PageExtractionCache(settings.cache_dir, config_tag="v3_rot_trust")
        return extract_pdf_pages(
            pdf_path=file_path,
            sha256_hash=sha256_hash,
            max_pages=settings.MAX_PDF_PAGES,
            cache=cache,
            renders_dir=settings.cache_dir / "renders",
        )
    if ext in {".csv", ".xlsx"}:
        return extract_tabular_file(file_path=file_path, extension=ext)
    return [
        ExtractedPageData(
            page_number=1,
            printed_page_label=None,
            page_type="SCANNED",
            page_width=0.0,
            page_height=0.0,
            rotation=0,
            raw_text="",
            blocks=[],
            extraction_method="image_stored_pending_ocr",
        )
    ]
