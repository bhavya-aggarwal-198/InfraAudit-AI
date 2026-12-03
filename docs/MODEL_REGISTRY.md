# InfraAudit AI — Central Model Registry & Measured Inference

Implemented in `backend/app/services/llm/model_registry.py` and exposed at `GET /api/v1/models/health`.

| Model | Provider | Modality | Role | Measured CPU Latency | Fallback |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `qwen2.5:3b` | Ollama | `text` | Routine structured extraction | `8.051 s` (JSON `{"status":"ok"}`) | `deterministic_parser` |
| `qwen2.5:7b` | Ollama | `text` | Complex reasoning & reflection | `17.582 s` (JSON `{"status":"ok"}`) | `deterministic_reflection` |
| `gemma3:4b` | Ollama | `text` | Independent false-positive critic | `12.638 s` (JSON `{"status":"ok"}`) | `deterministic_critic` |
| `qwen2.5vl:3b` | Ollama | `vision` | High-res drawing crop reading | `98.62 s` (PNG `CARRIAGEWAY 5000 mm`) | `rapidocr_and_native_cad_text` |
| `rapidocr` | ONNXRuntime | `ocr` | Rasterized table crops (`TCS LOCATION`) | `6.53 s` (cold load on p.2 crop) | `native_pymupdf_text` |
| `bge-small` | Local ST | `embedding` | Hybrid RAG semantic vectors | Lazy-loaded on demand | `bm25_exact_keyword` |
| `bge-reranker` | Local CrossEnc | `reranker` | Evidence passage reranking | Lazy-loaded on demand | `rrf_bm25_ranking` |
| `pymupdf` | Local Library | `parser` | Native PDF text, bboxes, PNG renders | `< 0.5 s` per document | N/A |

- **Hardware:** Intel Core i5 (11th Gen), 16 GB RAM, CPU-only.
- **Safety:** Never silently substitutes a text-only model for `qwen2.5vl:3b`; failed/timed-out calls record `DEGRADED` status and `failure_reason`.
