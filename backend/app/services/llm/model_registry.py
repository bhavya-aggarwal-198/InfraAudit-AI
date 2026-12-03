"""Central model registry with dynamic Ollama discovery, vision inference, and latency/failure tracking."""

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
    modality: str  # text | vision | embedding | reranker | ocr | parser
    availability: str = "UNKNOWN"  # AVAILABLE | DEGRADED | UNAVAILABLE | UNKNOWN
    last_successful_inference: str | None = None
    latency_seconds: float | None = None
    failure_reason: str | None = None
    fallback: str | None = None
    size_bytes: int | None = None


class ModelRegistry:
    """Tracks availability, latency, and fallbacks for all local AI/document models."""

    def __init__(self) -> None:
        self._models: dict[str, RegisteredModel] = {
            "qwen2.5:3b": RegisteredModel(
                name="qwen2.5:3b",
                provider="ollama",
                role="Routine structured extraction",
                modality="text",
                fallback="deterministic_parser",
            ),
            "qwen2.5:7b": RegisteredModel(
                name="qwen2.5:7b",
                provider="ollama",
                role="Complex reasoning and reflection",
                modality="text",
                fallback="deterministic_reflection",
            ),
            "qwen2.5vl:3b": RegisteredModel(
                name="qwen2.5vl:3b",
                provider="ollama",
                role="Engineering drawing crop interpretation",
                modality="vision",
                fallback="rapidocr_and_native_cad_text",
            ),
            "gemma3:4b": RegisteredModel(
                name="gemma3:4b",
                provider="ollama",
                role="Independent false-positive critic",
                modality="text",
                fallback="deterministic_critic",
            ),
            "bge-small": RegisteredModel(
                name="bge-small",
                provider="local_sentence_transformers",
                role="Semantic embeddings for Hybrid RAG",
                modality="embedding",
                fallback="bm25_exact_keyword",
            ),
            "bge-reranker": RegisteredModel(
                name="bge-reranker",
                provider="local_cross_encoder",
                role="Evidence passage reranking",
                modality="reranker",
                fallback="rrf_bm25_ranking",
            ),
            "rapidocr": RegisteredModel(
                name="rapidocr",
                provider="local_onnxruntime",
                role="Selective OCR for rasterized tables & scanned pages",
                modality="ocr",
                fallback="native_pymupdf_text",
            ),
            "pymupdf": RegisteredModel(
                name="pymupdf",
                provider="local_library",
                role="Native PDF text, bounding boxes, and high-DPI rendering",
                modality="parser",
                availability="AVAILABLE",
            ),
        }

    def refresh_availability(self, settings: Settings) -> list[dict[str, Any]]:
        """Discover Ollama models dynamically and verify local model directories."""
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
                    m.size_bytes = ollama_map[m.name].get("size")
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
    timeout: float = 90.0,
) -> tuple[dict[str, Any] | None, float, str | None]:
    """Send a real PNG crop to the vision model; never substitutes a text-only model."""
    registry = get_model_registry()
    b64 = base64.b64encode(image_bytes).decode("ascii")
    url = f"{base_url.rstrip('/')}/api/chat"
    payload = {
        "model": model,
        "stream": False,
        "format": "json",
        "options": {"num_ctx": 2048, "temperature": 0.0},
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
