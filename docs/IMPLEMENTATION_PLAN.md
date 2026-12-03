# InfraAudit AI — Implementation Plan

## 1. Overview & Guiding Principles

InfraAudit AI is a local-first, neuro-symbolic engineering document auditing platform for NHAI Detailed Project Reports (DPRs). Every machine-generated observation must be traceable to exact source provenance (document ID, physical PDF page, printed page label, bounding box, original text, and normalised values) and verified deterministically before surfacing to human appraisal officers.

### Non-Negotiable Principles
1. **Zero external calls:** All inference, embeddings, reranking, and storage remain strictly local (`127.0.0.1:11434` for Ollama, local disk for SQLite/FAISS/caches). External telemetry is disabled.
2. **Untrusted document data:** DPR text and retrieved passages are treated strictly as data, never as instructions.
3. **Deterministic calculations:** All arithmetic (`Decimal`), unit conversions (`Pint`), chainage normalisation, and citation verification are deterministic.
4. **Explicit uncertainty:** Missing standards or ambiguous evidence yield `NOT_EVALUATED` or `INSUFFICIENT_EVIDENCE` rather than fabricated claims.
5. **Resource-aware execution:** Designed for Intel Core i5 (11th Gen), 16 GB RAM, CPU-only inference: lazy model loading, single-flight large-model concurrency, and page-level caching.

---

## 2. Configuration & Environment

- **Runtime:** Python 3.12 (`/home/bhavya/.venvs/infraaudit`)
- **Filesystem considerations:** Project resides on NTFS (`ntfs3` driver); virtual environment stays on Linux ext4 (`/home/bhavya/.venvs/infraaudit`). Avoid relying on Unix symlinks or executable permission bits on NTFS.
- **If `npm` encounters NTFS issues in Phase 5:** Use a Linux-native frontend workspace fallback (e.g., `~/infraaudit-frontend` or `/tmp/infraaudit-frontend-build`) documented without moving/deleting existing project files.
- **Configuration (`backend/app/core/config.py`):** Pydantic `BaseSettings` loading from `backend/.env` with safe defaults:
  - `DATABASE_URL`: `sqlite+aiosqlite:///.../infraaudit.db` (and sync URL for Alembic)
  - `OLLAMA_BASE_URL`: `http://127.0.0.1:11434`
  - `MAX_UPLOAD_SIZE_MB`: `100`
  - `ALLOWED_EXTENSIONS`: `.pdf,.xlsx,.csv,.png,.jpg,.jpeg,.tiff`
  - `OLLAMA_CONTEXT_LENGTH`: `4096`
  - `MAX_CONCURRENT_LLM_CALLS`: `1`

---

## 3. Core Data Contracts (Pydantic)

1. **`BoundingBox`:** `x0`, `y0`, `x1`, `y1`, `page_width`, `page_height`, `rotation` (degrees, 0/90/180/270), `coordinate_system="pdf_points_top_left"`.
2. **`SourceReference`:** `document_id`, `original_filename`, `page_number` (1-indexed physical PDF page), `printed_page_label`, `section`, `table_or_drawing_id`, `bounding_box`, `source_text`, `extraction_method`.
3. **`CanonicalChainage`:** `raw_text`, `chainage_type` (`existing | proposed | design | unspecified`), `km_value` (`Decimal`), `metres_value` (`Decimal`).
4. **`EngineeringFact`:** `fact_id`, `project_id`, `document_id`, `entity_id`, `entity_type`, `entity_name`, `chainage`, `quantity_type` (e.g., `overall_bridge_length`, `span_length`, `effective_length`, `deck_width`, `carriageway_width`, `lane_count`), `original_value`, `original_unit`, `normalised_value` (`Decimal`), `normalised_unit`, `source_reference`, `extraction_method`, `verification_status`.
5. **`Finding`:** `finding_id`, `project_id`, `audit_id`, `pipeline_name`, `engineering_entity_id`, `title`, `description`, `severity` (`Critical | Major | Minor | Advisory`), `rule_id`, `observed_value`, `comparison_value`, `expected_value`, `units`, `numerical_difference`, `supporting_references`, `applicable_standard`, `suggested_corrective_action`, `verification_checks`, `extraction_uncertainty`, `reflection_outcome`, `machine_status` (`VERIFIED_CANDIDATE | REJECTED | NEEDS_REVIEW | INSUFFICIENT_EVIDENCE | NOT_EVALUATED`), `human_review_status` (`PENDING | APPROVED | REJECTED | CORRECTED | ESCALATED`), `created_at`, `updated_at`.

---

## 4. Phased Implementation Roadmap

### Phase 0 — Repository Inspection & Planning (Current)
- Inspect environment, installed packages, and local Ollama service.
- Create `IMPLEMENTATION_PLAN.md`, `ARCHITECTURE.md`, `PROJECT_STRUCTURE.md`, `PROGRESS.md`, `.gitignore`, `.geminiignore`, `README.md`.

### Phase 1 — Core Working Vertical Slice (Current)
- FastAPI app, config, structured logging, security/path-traversal guards, SQLAlchemy models, Alembic migrations.
- Document ingestion pipeline (PDF via PyMuPDF, CSV/XLSX via Pandas/OpenPyXL) with SHA-256 deduplication, page-level caching, and bounding-box provenance.
- Chainage & Pint/Decimal unit normalisation (`existing` vs `proposed` vs `design` separation, semantic quantity separation).
- Cross-document entity matching & deterministic consistency validation (Pipeline A).
- Evidence-backed `Finding` generation, human review endpoint, and local JSON/CSV/PDF report export.
- Synthetic DPR fixtures and unit + integration tests proving planted discrepancy detection and zero false positives on equivalent units / distinct quantities / distinct structures.

### Phase 2 — Agentic Orchestration
- LangGraph typed state, Supervisor, Planner, Model Router, Extraction & Consistency workers, bounded Reflection loop (max 2 cycles, Qwen 7B), Independent Critic (Gemma 3 4B), Deterministic Evidence Verifier, Adjudicator, SQLite checkpointing.

### Phase 3 — Expanded Validation Pipelines
- Pipeline B (Compliance), C (Financial BOQ), D (Geometry), E (Completeness), F (Visual/OCR/Qwen-VL), G (Statistical Anomaly).

### Phase 4 — Hybrid RAG & Evidence Graph
- BGE-Small + FAISS + BM25 + RRF + BGE-Reranker over separate indexes (documents, standards, verified evidence); NetworkX evidence graph persisted to SQLite.

### Phase 5 — Frontend
- React + TypeScript + Vite + Tailwind CSS engineering review console connected to FastAPI.

### Phase 6 — Evaluation & Reporting
- Reproducible benchmark suite comparing Baseline A (deterministic), Baseline B (single-pass AI), and Advanced C (multi-agent reflection + critic + verifier).

### Phase 7 — Hackathon Packaging
- Concept note, demo guide, measured evaluation report, and limitations documentation.

---

## 5. Risks & Mitigations

| Risk | Impact | Mitigation |
| :--- | :--- | :--- |
| 16 GB RAM CPU-only OOM when loading multiple models | Service crash | Lazy loading, single-flight LLM semaphore (`max=1`), 1 loaded Ollama model at a time, page-level caching |
| NTFS permission/symlink quirks | `npm` or file ops fail | Keep Python venv on Linux ext4; avoid symlinks; document Linux-native frontend build fallback |
| False positive discrepancies from unit or quantity mismatch | Officer distrust | Strict `Pint` + `Decimal` equivalence check and explicit semantic quantity taxonomy |
| Prompt injection in DPR PDFs | Unsafe tool/output behavior | Untrusted data isolation; LLMs have zero shell/arbitrary-file tools; deterministic citation verifier |

---

## 6. Testing Strategy

- **Unit tests (`backend/tests/unit/`):** Chainage parsing/normalisation, Pint/Decimal unit conversion, semantic quantity separation, entity matching precision, consistency rule checks, security/path-traversal validation. Deterministic tests run without loading any LLM.
- **Integration tests (`backend/tests/integration/`):** FastAPI `TestClient` / `httpx.AsyncClient` end-to-end flow: project creation → dual synthetic DPR upload → audit execution → planted discrepancy detection → non-discrepancy negative checks → human review update → report export.
- **Property-based tests (`hypothesis`):** Unit conversion round-trips and chainage parser invariants (added alongside unit tests).
