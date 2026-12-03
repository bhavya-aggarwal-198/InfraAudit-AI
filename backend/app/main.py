"""FastAPI application entrypoint for InfraAudit AI."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import audits, documents, evidence, findings, health, projects, reports, standards
from app.core.config import get_settings
from app.core.exceptions import InfraAuditError
from app.core.lifecycle import lifespan


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="Multi-Agent Neuro-Symbolic Engineering Intelligence for NHAI DPR Auditing.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:4173",
            "http://localhost:4173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(InfraAuditError)
    async def domain_exception_handler(request: Request, exc: InfraAuditError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error_code": exc.error_code,
                "message": exc.message,
                "detail": exc.detail,
            },
        )

    api_prefix = "/api/v1"
    app.include_router(health.router, prefix=api_prefix)
    app.include_router(projects.router, prefix=api_prefix)
    app.include_router(documents.router, prefix=api_prefix)
    app.include_router(audits.router, prefix=api_prefix)
    app.include_router(findings.router, prefix=api_prefix)
    app.include_router(reports.router, prefix=api_prefix)
    app.include_router(evidence.router, prefix=api_prefix)
    app.include_router(standards.router, prefix=api_prefix)

    return app


app = create_app()
