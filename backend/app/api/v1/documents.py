"""Document upload, listing, and page inspection endpoints."""

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundError
from app.core.security import safe_resolve_path
from app.database.session import get_db_session
from app.models.orm import DocumentORM
from app.pipelines.ingestion import ingest_document
from app.repositories import audit_repo
from app.schemas.api import DocumentCategoryUpdate, DocumentPageRead, DocumentRead
from app.schemas.common import DocumentCategory
from app.services.extraction.drawing_analyzer import render_page_png

router = APIRouter(tags=["documents"])


@router.post(
    "/projects/{project_id}/documents",
    response_model=DocumentRead,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    project_id: str,
    file: UploadFile = File(...),
    document_category: DocumentCategory = Form(default=DocumentCategory.DPR_CHAPTER),
    revision: str = Form(default="R0"),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> DocumentRead:
    content = await file.read()
    doc = await run_in_threadpool(
        ingest_document,
        session=session,
        settings=settings,
        project_id=project_id,
        filename=file.filename or "unnamed",
        content=content,
        document_category=document_category,
        revision=revision,
    )
    return DocumentRead.model_validate(doc)


@router.get("/projects/{project_id}/documents", response_model=list[DocumentRead])
def list_documents(
    project_id: str,
    session: Session = Depends(get_db_session),
) -> list[DocumentRead]:
    docs = audit_repo.list_project_documents(session, project_id)
    return [DocumentRead.model_validate(d) for d in docs]


@router.get("/documents/{document_id}/pages/{page_number}", response_model=DocumentPageRead)
def get_document_page(
    document_id: str,
    page_number: int,
    session: Session = Depends(get_db_session),
) -> DocumentPageRead:
    return audit_repo.get_document_page(session, document_id, page_number)


@router.get("/documents/{document_id}/pages/{page_number}/image")
def get_document_page_image(
    document_id: str,
    page_number: int,
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Return rendered PNG of a PDF page (from cache or rendered on demand)."""
    import pymupdf

    doc = session.get(DocumentORM, document_id)
    if doc is None:
        raise NotFoundError(f"Document '{document_id}' not found.")
    renders_dir = settings.cache_dir / "renders"
    img_path = safe_resolve_path(renders_dir, f"{doc.sha256_hash}_p{page_number}.png")
    if not img_path.exists():
        pdf_doc = pymupdf.open(doc.storage_path)
        try:
            if page_number < 1 or page_number > pdf_doc.page_count:
                raise NotFoundError(f"Page {page_number} out of range.")
            img_path = render_page_png(
                pdf_doc[page_number - 1], renders_dir, doc.sha256_hash, page_number
            )
        finally:
            pdf_doc.close()
    return FileResponse(path=str(img_path), media_type="image/png", filename=img_path.name)


@router.get("/documents/{document_id}/file")
def get_document_raw_file(
    document_id: str,
    session: Session = Depends(get_db_session),
) -> FileResponse:
    """Serve stored PDF/document bytes cleanly for PDF.js rendering."""
    doc = session.get(DocumentORM, document_id)
    if doc is None:
        raise NotFoundError(f"Document '{document_id}' not found.")
    media = "application/pdf" if doc.file_extension == ".pdf" else "application/octet-stream"
    return FileResponse(path=doc.storage_path, media_type=media, filename=doc.original_filename)


@router.patch("/documents/{document_id}/classification", response_model=DocumentRead)
def override_document_classification(
    document_id: str,
    payload: DocumentCategoryUpdate,
    session: Session = Depends(get_db_session),
) -> DocumentRead:
    """Allow appraisal officer to manually override document classification when UNCLASSIFIED."""
    doc = audit_repo.update_document_category(session, document_id, payload.document_category)
    return DocumentRead.model_validate(doc)
