# InfraAudit AI — System Architecture

For visual Mermaid diagrams, see [ARCHITECTURE.md](ARCHITECTURE.md).

## 1. Implemented Local-First Architecture
- **Presentation:** React + TypeScript + Vite + Tailwind CSS (`frontend/`).
- **API Layer:** FastAPI `/api/v1` (`backend/app/main.py`) with CORS, domain exception mapping, upload magic-byte/size/path-traversal security, and FileResponse report/image serving.
- **Document Intelligence:** `ingestion.py` -> `pdf_extractor.py` / `tabular_extractor.py` -> `drawing_analyzer.py` (selective cropping + RapidOCR + cached PNG renders) -> `fact_extractor.py` -> `chainage.py` & `units.py` (`Pint` + `Decimal`).
- **Agentic & Validation Layer:** LangGraph (`audit_graph.py`) orchestrating `planner` -> `worker` (7 pipelines) -> `reflection` (`qwen2.5:7b`) -> `critic` (`gemma3:4b`) -> `deterministic_verifier`, backed by `ModelRegistry` (`model_registry.py`) and Hybrid Standards RAG (`standards_store.py`).
- **Persistence & Graph:** SQLite + Alembic (`infraaudit.db`) and NetworkX Evidence Graph (`graph_builder.py`).

## 2. Pluggable Extension Points
- **Standards Library (`standards_store.py`):** Accepts versioned `StandardClause` records (`clause_id`, `standard_code`, `version`, `applicability`) without modifying pipeline code.
- **Rule & Pipeline Registry (`registry.py`):** New deterministic validators register by pipeline name and return `FindingCreate` contracts.

## 3. Verified Local Mode vs. Proposed Scaling Path
- **Verified Now:** Single-node FastAPI + SQLite + local Ollama (`127.0.0.1:11434`), page-level SHA-256 caching, `300.8 pages/min` on native demo pages (`+9.3 MB` RSS).
- **Proposed Scaling Path (Not Yet Implemented):** Multi-worker Celery/Redis queue, PostgreSQL, S3-compatible object storage, and on-premise GPU inference.
