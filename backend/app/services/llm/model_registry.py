"""Central model registry with dynamic Ollama discovery, digest tracking, and fallbacks."""

import base64
import json
import time
from dataclasses import dataclass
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


class ModelRegistry:
    """Tracks availability, digests, latency, memory needs, and fallbacks for all models."""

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
            ),
            "bge-small": RegisteredModel(
                name="bge-small",
                provider="local_sentence_transformers",
                role="Dense semantic embeddings for Hybrid Agentic RAG",
                modality="embedding",
                fallback="bm25_exact_keyword",
                family="bge",
            ),
            "bge-reranker": RegisteredModel(
                name="bge-reranker",
                provider="local_cross_encoder",
                role="Cross-encoder passage reranking for Hybrid RAG",
                modality="reranker",
                fallback="rrf_bm25_ranking",
                family="bge",
            ),
            "rapidocr": RegisteredModel(
                name="rapidocr",
                provider="local_onnxruntime",
                role="Selective OCR for rasterized tables & scanned pages",
                modality="ocr",
                fallback="native_pymupdf_text",
                family="ppocr",
            ),
            "docling": RegisteredModel(
                name="docling",
                provider="local_library",
                role="Layout-aware document structure, headings, and table conversion",
                modality="layout",
                fallback="pymupdf_text_blocks",
                family="docling",
            ),
            "pymupdf": RegisteredModel(
                name="pymupdf",
                provider="local_library",
                role="Native PDF text, bounding boxes, and high-DPI rendering",
                modality="parser",
                availability="AVAILABLE",
                family="pymupdf",
            ),
        }

    def get(self, name: str) -> RegisteredModel | None:
        return self._models.get(name)

    def get_digest(self, name: str) -> str:
        m = self._models.get(name)
        return (m.digest or "unknown") if m else "unknown"

    def refresh_availability(self, settings: Settings) -> list[dict[str, Any]]:
        """Discover Ollama models dynamically (including digests) and verify local components."""
        url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/tags"
        ollama_map: dict[str, dict[str, Any]] = {}
        ollama_error: str | None = None
        try:
            with httpx.Client(timeout=4.0) as client:
                resp = client.get(url)
                resp.raise_for_status()
                for m in resp.json().get("models", []):
                    ollama_map[m.get("name", "")] = m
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
                    if m.availability not in {"DEGRADED"}:
                        m.availability = "AVAILABLE"
                        m.failure_reason = None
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
            }
            for m in self._models.values()
        ]

    def record_success(self, model_name: str, latency_s: float) -> None:
        if model_name in self._models:
            m = self._models[model_name]
            m.availability = "AVAILABLE"
            m.latency_seconds = round(latency_s, 3)
            m.last_successful_inference = datetime.now(UTC).isoformat()
            m.failure_reason = None

    def record_failure(self, model_name: str, latency_s: float, reason: str) -> None:
        if model_name in self._models:
            m = self._models[model_name]
            m.availability = "DEGRADED"
            m.latency_seconds = round(latency_s, 3)
            m.failure_reason = reason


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
        "keep_alive": 0,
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
    t0 = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            raw = resp.json().get("message", {}).get("content", "").strip()
        dt = time.perf_counter() - t0
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            registry.record_failure(model, dt, "Non-object JSON response")
            return None, dt, "Non-object JSON response"
        registry.record_success(model, dt)
        return parsed, dt, None
    except (httpx.HTTPError, json.JSONDecodeError, ValueError) as exc:
        dt = time.perf_counter() - t0
        registry.record_failure(model, dt, str(exc))
        return None, dt, str(exc)
