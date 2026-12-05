"""Central model registry with dynamic Ollama discovery, live telemetry metrics, and fallbacks."""

import base64
import json
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx

from app.core.config import Settings


@dataclass
class RegisteredModel:
    name: str
    provider: str
    role: str
    modality: str  # text | vision | embedding | reranker | ocr | parser | layout
    availability: str = "UNKNOWN"  # AVAILABLE | DEGRADED | UNAVAILABLE | UNKNOWN
    last_successful_inference: str | None = None
    latency_seconds: float | None = None
    failure_reason: str | None = None
    fallback: str | None = None
    size_bytes: int | None = None
    digest: str | None = None
    recommended_num_ctx: int = 4096
    min_free_ram_mb: int = 1500
    family: str = ""
    parameter_count: str | None = None
    assigned_agents: list[str] = field(default_factory=list)
    # Live telemetry tracking
    execution_status: str = "IDLE"  # IDLE | QUEUED | LOADING_MODEL | RUNNING
    active_agent_id: str | None = None
    active_document: str | None = None
    active_pipeline: str | None = None
    active_task: str | None = None
    inference_calls: int = 0
    successful_executions: int = 0
    failed_executions: int = 0
    retry_count: int = 0
    total_inference_seconds: float = 0.0
    last_load_ms: float | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    tokens_per_second: float | None = None


class ModelRegistry:
    """Tracks availability, digests, live inference state, and telemetry for all local engines."""

    def __init__(self) -> None:
        self._models: dict[str, RegisteredModel] = {
            "qwen2.5vl:3b": RegisteredModel(
                name="qwen2.5vl:3b",
                provider="ollama",
                role="Primary multimodal evidence & drawing crop extraction",
                modality="vision",
                fallback="rapidocr_and_native_cad_text",
                recommended_num_ctx=2048,
                min_free_ram_mb=2800,
                family="qwen-vl",
                parameter_count="3.8B",
                assigned_agents=["Primary Vision Analysis Agent"],
            ),
            "granite3.2-vision:2b": RegisteredModel(
                name="granite3.2-vision:2b",
                provider="ollama",
                role="Complex table, document, and disputed evidence visual verification",
                modality="vision",
                fallback="qwen2.5vl_and_rapidocr",
                recommended_num_ctx=4096,
                min_free_ram_mb=2400,
                family="granite-vision",
                parameter_count="2.5B",
                assigned_agents=["Independent Visual Verification Agent"],
            ),
            "gemma3:4b": RegisteredModel(
                name="gemma3:4b",
                provider="ollama",
                role="Independent visual and semantic false-positive critic",
                modality="text",
                fallback="deterministic_critic",
                recommended_num_ctx=4096,
                min_free_ram_mb=3200,
                family="gemma",
                parameter_count="4.3B",
                assigned_agents=["Document Challenger Agent", "Adversarial Critic Agent"],
            ),
            "qwen2.5:3b": RegisteredModel(
                name="qwen2.5:3b",
                provider="ollama",
                role="Reflection, criticism, hallucination check, and lightweight evaluation",
                modality="text",
                fallback="deterministic_parser",
                recommended_num_ctx=4096,
                min_free_ram_mb=2000,
                family="qwen2.5",
                parameter_count="3.1B",
                assigned_agents=[
                    "Document Classification Agent",
                    "Initial Hypothesis Agent",
                    "Adversarial Critic Agent",
                    "Alternative Explanation Agent",
                    "Hallucination Detection Agent",
                    "Independent Evaluator Agent",
                ],
            ),
            "qwen2.5:7b": RegisteredModel(
                name="qwen2.5:7b",
                provider="ollama",
                role="Audit planning, evidence consolidation, and specialist synthesis",
                modality="text",
                fallback="deterministic_reflection",
                recommended_num_ctx=4096,
                min_free_ram_mb=4200,
                family="qwen2.5",
                parameter_count="7.6B",
                assigned_agents=[
                    "Dynamic Audit Planning Agent",
                    "Revised Analysis Agent",
                    "Evidence Consolidation Agent",
                ],
            ),
            "qwen3.5:9b": RegisteredModel(
                name="qwen3.5:9b",
                provider="ollama",
                role="Heavyweight Chief Audit Agent final reasoning & adjudication",
                modality="text",
                fallback="qwen2.5:7b_and_deterministic_gate",
                recommended_num_ctx=4096,
                min_free_ram_mb=5500,
                family="qwen3.5",
                parameter_count="9.0B",
                assigned_agents=["Chief Audit Agent"],
            ),
            "bge-small": RegisteredModel(
                name="bge-small",
                provider="local_sentence_transformers",
                role="Dense semantic embeddings for Hybrid Agentic RAG",
                modality="embedding",
                fallback="bm25_exact_keyword",
                family="bge",
                parameter_count="33M",
                assigned_agents=["Corrective Retrieval Agent", "Engineering Standards Retrieval Agent"],
            ),
            "bge-reranker": RegisteredModel(
                name="bge-reranker",
                provider="local_cross_encoder",
                role="Cross-encoder passage reranking for Hybrid RAG",
                modality="reranker",
                fallback="rrf_bm25_ranking",
                family="bge",
                parameter_count="278M",
                assigned_agents=["Engineering Standards Retrieval Agent"],
            ),
            "rapidocr": RegisteredModel(
                name="rapidocr",
                provider="local_onnxruntime",
                role="Selective OCR for rasterized tables & scanned pages",
                modality="ocr",
                fallback="native_pymupdf_text",
                family="ppocr",
                assigned_agents=["OCR Recovery Agent"],
            ),
            "docling": RegisteredModel(
                name="docling",
                provider="local_library",
                role="Layout-aware document structure, headings, and table conversion",
                modality="layout",
                fallback="pymupdf_text_blocks",
                family="docling",
                assigned_agents=["Document Structure Understanding Agent", "Table Intelligence Agent"],
            ),
            "pymupdf": RegisteredModel(
                name="pymupdf",
                provider="local_library",
                role="Native PDF text, bounding boxes, and high-DPI rendering",
                modality="parser",
                availability="AVAILABLE",
                family="pymupdf",
                assigned_agents=["Native PDF Extraction Agent", "Engineering Drawing Interpretation Agent"],
            ),
        }

    def get(self, name: str) -> RegisteredModel | None:
        return self._models.get(name)

    def get_digest(self, name: str) -> str:
        m = self._models.get(name)
        return (m.digest or "unknown") if m else "unknown"

    def set_execution_state(
        self,
        model_name: str,
        status: str,
        *,
        agent_id: str | None = None,
        document: str | None = None,
        pipeline: str | None = None,
        task: str | None = None,
    ) -> None:
        m = self._models.get(model_name)
        if not m:
            return
        m.execution_status = status
        m.active_agent_id = agent_id
        m.active_document = document
        m.active_pipeline = pipeline
        m.active_task = task

    def refresh_availability(self, settings: Settings) -> list[dict[str, Any]]:
        """Discover Ollama models dynamically (tags + digests + /api/ps active loaded state)."""
        base = settings.OLLAMA_BASE_URL.rstrip("/")
        ollama_map: dict[str, dict[str, Any]] = {}
        loaded_names: set[str] = set()
        ollama_error: str | None = None
        try:
            with httpx.Client(timeout=4.0) as client:
                resp = client.get(f"{base}/api/tags")
                resp.raise_for_status()
                for m in resp.json().get("models", []):
                    ollama_map[m.get("name", "")] = m
                ps_resp = client.get(f"{base}/api/ps")
                if ps_resp.status_code == 200:
                    for pm in ps_resp.json().get("models", []):
                        loaded_names.add(pm.get("name", ""))
        except (httpx.HTTPError, ValueError) as exc:
            ollama_error = str(exc)

        for m in self._models.values():
            if m.provider == "ollama":
                if ollama_error:
                    m.availability = "UNAVAILABLE"
                    m.failure_reason = ollama_error
                elif m.name in ollama_map:
                    meta = ollama_map[m.name]
                    m.size_bytes = meta.get("size")
                    m.digest = meta.get("digest")
                    details = meta.get("details") or {}
                    if details.get("parameter_size"):
                        m.parameter_count = str(details["parameter_size"])
                    if m.availability not in {"DEGRADED"}:
                        m.availability = "AVAILABLE"
                        m.failure_reason = None
                    if m.name in loaded_names and m.execution_status == "IDLE":
                        m.execution_status = "LOADED"
                    elif m.name not in loaded_names and m.execution_status == "LOADED":
                        m.execution_status = "IDLE"
                else:
                    m.availability = "UNAVAILABLE"
                    m.failure_reason = f"Model '{m.name}' not found in local Ollama."
            elif m.name == "bge-small":
                p = settings.PROJECT_ROOT / "models" / "bge-small"
                m.availability = "AVAILABLE" if p.exists() else "UNAVAILABLE"
                if not p.exists():
                    m.failure_reason = "models/bge-small directory missing"
            elif m.name == "bge-reranker":
                p = settings.PROJECT_ROOT / "models" / "bge-reranker"
                m.availability = "AVAILABLE" if p.exists() else "UNAVAILABLE"
                if not p.exists():
                    m.failure_reason = "models/bge-reranker directory missing"
            elif m.name == "rapidocr":
                try:
                    import rapidocr  # noqa: F401

                    m.availability = "AVAILABLE"
                except ImportError as exc:
                    m.availability = "UNAVAILABLE"
                    m.failure_reason = str(exc)
            elif m.name == "docling":
                try:
                    import docling  # noqa: F401

                    m.availability = "AVAILABLE"
                except ImportError as exc:
                    m.availability = "UNAVAILABLE"
                    m.failure_reason = str(exc)

        return [
            {
                "name": m.name,
                "provider": m.provider,
                "role": m.role,
                "modality": m.modality,
                "availability": m.availability,
                "last_successful_inference": m.last_successful_inference,
                "latency_seconds": m.latency_seconds,
                "failure_reason": m.failure_reason,
                "fallback": m.fallback,
                "size_bytes": m.size_bytes,
                "digest": m.digest,
                "recommended_num_ctx": m.recommended_num_ctx,
                "parameter_count": m.parameter_count,
                "execution_status": m.execution_status,
                "assigned_agents": m.assigned_agents,
                "active_agent_id": m.active_agent_id,
                "active_document": m.active_document,
                "active_pipeline": m.active_pipeline,
                "active_task": m.active_task,
                "inference_calls": m.inference_calls,
                "successful_executions": m.successful_executions,
                "failed_executions": m.failed_executions,
                "retry_count": m.retry_count,
                "total_inference_seconds": round(m.total_inference_seconds, 3),
                "mean_latency_seconds": (
                    round(m.total_inference_seconds / m.inference_calls, 3)
                    if m.inference_calls > 0
                    else None
                ),
                "last_load_ms": m.last_load_ms,
                "input_tokens": m.input_tokens,
                "output_tokens": m.output_tokens,
                "tokens_per_second": m.tokens_per_second,
            }
            for m in self._models.values()
        ]

    def record_success(
        self,
        model_name: str,
        latency_s: float,
        *,
        load_ms: float | None = None,
        prompt_tokens: int = 0,
        eval_tokens: int = 0,
        eval_duration_ns: int = 0,
        retries: int = 0,
    ) -> None:
        m = self._models.get(model_name)
        if not m:
            return
        m.availability = "AVAILABLE"
        m.execution_status = "IDLE"
        m.active_agent_id = None
        m.active_task = None
        m.latency_seconds = round(latency_s, 3)
        m.last_successful_inference = datetime.now(UTC).isoformat()
        m.failure_reason = None
        m.inference_calls += 1
        m.successful_executions += 1
        m.retry_count += retries
        m.total_inference_seconds += latency_s
        if load_ms is not None:
            m.last_load_ms = round(load_ms, 2)
        m.input_tokens += prompt_tokens
        m.output_tokens += eval_tokens
        if eval_tokens > 0 and eval_duration_ns > 0:
            m.tokens_per_second = round(eval_tokens / (eval_duration_ns / 1e9), 2)

    def record_failure(self, model_name: str, latency_s: float, reason: str, retries: int = 0) -> None:
        m = self._models.get(model_name)
        if not m:
            return
        m.availability = "DEGRADED"
        m.execution_status = "IDLE"
        m.active_agent_id = None
        m.active_task = None
        m.latency_seconds = round(latency_s, 3)
        m.failure_reason = reason
        m.inference_calls += 1
        m.failed_executions += 1
        m.retry_count += retries
        m.total_inference_seconds += latency_s


_REGISTRY = ModelRegistry()


def get_model_registry() -> ModelRegistry:
    return _REGISTRY


def call_vision_model_json(
    base_url: str,
    image_bytes: bytes,
    prompt: str,
    model: str = "qwen2.5vl:3b",
    timeout: float = 120.0,
    num_ctx: int | None = None,
) -> tuple[dict[str, Any] | None, float, str | None]:
    """Send a real PNG crop to a vision model with model-appropriate context window."""
    registry = get_model_registry()
    reg_entry = registry.get(model)
    effective_ctx = num_ctx or (reg_entry.recommended_num_ctx if reg_entry else 4096)
    b64 = base64.b64encode(image_bytes).decode("ascii")
    url = f"{base_url.rstrip('/')}/api/chat"
    payload = {
        "model": model,
        "stream": False,
        "format": "json",
        "keep_alive": 300,
        "options": {"num_ctx": effective_ctx, "num_predict": 384, "temperature": 0.0},
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are an engineering drawing reader. Read only what is visibly printed "
                    "in the image. Never invent numbers. Respond ONLY with valid JSON."
                ),
            },
            {"role": "user", "content": prompt, "images": [b64]},
        ],
    }
    registry.set_execution_state(model, "RUNNING", agent_id="T2-10-primary-vision", task="Vision crop OCR verification")
    t0 = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            body = resp.json()
            raw = body.get("message", {}).get("content", "").strip()
        dt = time.perf_counter() - t0
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            registry.record_failure(model, dt, "Non-object JSON response")
            return None, dt, "Non-object JSON response"
        registry.record_success(
            model,
            dt,
            load_ms=(body.get("load_duration", 0) or 0) / 1e6,
            prompt_tokens=int(body.get("prompt_eval_count", 0) or 0),
            eval_tokens=int(body.get("eval_count", 0) or 0),
            eval_duration_ns=int(body.get("eval_duration", 0) or 0),
        )
        return parsed, dt, None
    except (httpx.HTTPError, json.JSONDecodeError, ValueError) as exc:
        dt = time.perf_counter() - t0
        registry.record_failure(model, dt, str(exc))
        return None, dt, str(exc)
