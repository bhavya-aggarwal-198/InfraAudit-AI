# 13 — Scalability and Feasibility

## Current Hardware Feasibility
- Verified running on **Intel Core i5 (11th Gen), 16 GB RAM, CPU-only** without dedicated GPU.
- **Page-Level Caching:** `PageExtractionCache` caches extracted PDF pages by `(sha256_hash, page_number, config_tag)` so re-audits skip redundant PDF parsing.
- **Lazy Loading & Single-Flight Concurrency:** Heavy models are never loaded at FastAPI startup; `MAX_CONCURRENT_LLM_CALLS = 1` prevents OOM on 16 GB RAM.

## Future Scaling Strategy
- **Database:** Switch SQLAlchemy URL from SQLite to PostgreSQL for concurrent multi-officer appraisal teams.
- **Async Job Queue:** Offload multi-thousand-page DPR ingestion to Celery/Dramatiq workers with SSE progress streaming (`/api/v1/audits/{id}/events`).
- **GPU Acceleration:** Optional CUDA/ROCm Ollama backend for faster `qwen2.5:7b` and `qwen2.5vl:3b` batch throughput.
