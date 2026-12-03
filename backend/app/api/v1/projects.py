"""Project management endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db_session
from app.pipelines.ingestion import ingest_document
from app.repositories import audit_repo
from app.schemas.api import ProjectCreate, ProjectRead
from app.schemas.common import DocumentCategory

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    session: Session = Depends(get_db_session),
) -> ProjectRead:
    project = audit_repo.create_project(session, payload)
    return ProjectRead.model_validate(project)


@router.get("", response_model=list[ProjectRead])
def list_projects(
    session: Session = Depends(get_db_session),
) -> list[ProjectRead]:
    rows = audit_repo.list_projects(session)
    return [ProjectRead.model_validate(r) for r in rows]


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(
    project_id: str,
    session: Session = Depends(get_db_session),
) -> ProjectRead:
    project = audit_repo.get_project_or_404(session, project_id)
    return ProjectRead.model_validate(project)


@router.post("/demo", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_demo_project(
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> ProjectRead:
    """Create a self-contained synthetic demo project with schedule + drawing discrepancies."""
    import pymupdf

    def _pdf(pages: list[list[str]], width: float = 842, height: float = 595) -> bytes:
        doc = pymupdf.open()
        try:
            for lines in pages:
                p = doc.new_page(width=width, height=height)
                y = 60
                for line in lines:
                    p.insert_text((50, y), line, fontsize=11)
                    y += 22
            return doc.tobytes()
        finally:
            doc.close()

    proj = audit_repo.create_project(
        session,
        ProjectCreate(
            name="Synthetic Highway Audit Demo (4-Lane Package)",
            highway_code="DEMO-NH-01",
            state_region="Gujarat (Synthetic)",
            description="Offline demonstration project with synthetic TCS Schedule and TCS Drawing.",
        ),
    )

    sched_pdf = _pdf(
        [
            [
                "TECHNICAL SCHEDULE - TYPICAL CROSS SECTIONS",
                "1",
                "10+000",
                "10+570",
                "570",
                "TCS-1",
                "Four-Lane Carriageway with NJCB in Median and Embankment <= 3m",
            ]
        ]
    )
    drawing_pdf = _pdf(
        [
            [
                "TYPICAL CROSS SECTION - TCS-1 (SYNTHETIC DEMO)",
                "SCALE: N.T.S.",
                "TCS-1",
                "CARRIAGEWAY 7000 mm (RHS) | 40 mm BC | 50 mm DBM | 250 mm REINFORCED WMM | 200 mm GSB",
                "CARRIAGEWAY 5000 mm (LHS) | 10 mm BC | 2% effective CBR",
                "NOTES: 1) THE EFFECTIVE CBR OF 10% SHALL BE ADOPTED.",
                "10+000",
                "10+570",
                "750",
                "TCS-1",
                "TCS LOCATION: Sr. No. 1 Chainage 10+000 to 10+570 Length 750 m",
            ]
        ],
        width=1191,
        height=842,
    )

    ingest_document(
        session, settings, proj.id, "Demo_TCS_Schedule.pdf", sched_pdf, DocumentCategory.TECHNICAL_SCHEDULE, "R0"
    )
    ingest_document(
        session, settings, proj.id, "Demo_TCS_Drawing.pdf", drawing_pdf, DocumentCategory.DRAWING, "R1"
    )
    return ProjectRead.model_validate(proj)
