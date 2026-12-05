"""Health, live system telemetry, and local model connectivity endpoints."""

from datetime import UTC, datetime

import httpx
import psutil
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.agents.registry import get_agent_registry
from app.core.config import Settings, get_settings
from app.database.session import get_db_session
from app.schemas.api import (
    HealthResponse,
    ModelHealthResponse,
    ModelInfo,
    SystemTelemetryResponse,
)
from app.services.llm.model_registry import get_model_registry
from app.services.llm.ollama_client import get_active_inference_count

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


@router.get("/system/telemetry", response_model=SystemTelemetryResponse)
def system_telemetry(settings: Settings = Depends(get_settings)) -> SystemTelemetryResponse:
    """Return real local workstation CPU, RAM, Ollama RSS, and active loaded model status."""
    vm = psutil.virtual_memory()
    proc_rss_mb = psutil.Process().memory_info().rss / (1024 * 1024)
    cpu_pct = psutil.cpu_percent(interval=0.05)

    ollama_rss_mb: float | None = None
    try:
        ollama_bytes = 0
        for p in psutil.process_iter(["name", "memory_info"]):
            pname = (p.info.get("name") or "").lower()
            if "ollama" in pname and p.info.get("memory_info"):
                ollama_bytes += int(p.info["memory_info"].rss)
        if ollama_bytes > 0:
            ollama_rss_mb = round(ollama_bytes / (1024 * 1024), 1)
    except (psutil.Error, OSError):
        pass

    loaded_models: list[str] = []
    try:
        with httpx.Client(timeout=2.0) as client:
            ps_resp = client.get(f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/ps")
            if ps_resp.status_code == 200:
                loaded_models = [
                    str(m.get("name", ""))
                    for m in ps_resp.json().get("models", [])
                    if m.get("name")
                ]
    except (httpx.HTTPError, ValueError):
        pass

    return SystemTelemetryResponse(
        cpu_percent=round(cpu_pct, 1),
        memory_used_mb=round((vm.total - vm.available) / (1024 * 1024), 1),
        memory_available_mb=round(vm.available / (1024 * 1024), 1),
        memory_total_mb=round(vm.total / (1024 * 1024), 1),
        process_rss_mb=round(proc_rss_mb, 1),
        ollama_rss_mb=ollama_rss_mb,
        loaded_models=loaded_models,
        active_inference_calls=get_active_inference_count(),
        timestamp=datetime.now(UTC),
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
