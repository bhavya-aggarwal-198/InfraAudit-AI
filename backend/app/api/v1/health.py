"""Health and local model connectivity endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.agents.registry import get_agent_registry
from app.core.config import Settings, get_settings
from app.database.session import get_db_session
from app.schemas.api import HealthResponse, ModelHealthResponse, ModelInfo
from app.services.llm.model_registry import get_model_registry

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    db_ok = False
    try:
        session.execute(text("SELECT 1"))
        db_ok = True
    except SQLAlchemyError:
        db_ok = False
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        database_ok=db_ok,
    )


@router.get("/models/health", response_model=ModelHealthResponse)
def models_health(settings: Settings = Depends(get_settings)) -> ModelHealthResponse:
    registry = get_model_registry()
    entries = registry.refresh_availability(settings)
    models = [
        ModelInfo(
            **e,
            available=(e["availability"] == "AVAILABLE"),
        )
        for e in entries
    ]
    ollama_ok = any(m.provider == "ollama" and m.availability != "UNAVAILABLE" for m in models)
    degraded = sum(1 for m in models if m.availability == "DEGRADED")
    unavail = sum(1 for m in models if m.availability == "UNAVAILABLE")
    return ModelHealthResponse(
        ollama_reachable=ollama_ok,
        endpoint=settings.OLLAMA_BASE_URL,
        models=models,
        degraded_count=degraded,
        unavailable_count=unavail,
    )


@router.get("/agents/registry")
def list_agents_registry() -> list[dict[str, object]]:
    """Return the versioned 33-agent hierarchical specification registry."""
    return get_agent_registry()


@router.get("/benchmarks/summary")
def benchmark_summary() -> dict:
    """Run the reproducible synthetic ablation benchmark suite (Configs A..K)."""
    from app.evaluation.benchmark import run_benchmark_suite

    return run_benchmark_suite()
