# InfraAudit AI — Initial Repository & Engineering Audit

**Audit Date:** 2026-12-02  
**Scope:** Complete inspection of `InfraAudit-AI` (excluding `data/`, `models/`, `cache/`, `outputs/`, `logs/`, `uploads/`, `node_modules/`).

---

## 1. Current Implementation Inventory

| Component | Status | Notes |
| :--- | :--- | :--- |
| FastAPI Backend (`/api/v1`) | `IMPLEMENTED_AND_TESTED` | Health, model health, projects, documents, pages, audits, findings, review, report/export (`json`, `csv`, `pdf`). |
| SQLite + Alembic Migrations | `IMPLEMENTED_AND_TESTED` | Sync SQLAlchemy ORM (`6` tables) + Alembic `c5a38c1c2202_initial_schema.py`. |
| Document Ingestion (PDF, CSV, XLSX) | `IMPLEMENTED_AND_TESTED` | PyMuPDF line-level bounding boxes, page labels, page cache, SHA-256 dedup. |
| Engineering Normalisation | `IMPLEMENTED_AND_TESTED` | `CanonicalChainage` (`existing`/`proposed`/`design`), `Pint` + `Decimal` unit conversion. |
| Pipeline 1: Cross-Document Consistency | `IMPLEMENTED_AND_TESTED` | Deterministic entity matching & equivalent-quantity comparison. |
| LangGraph Multi-Agent Orchestration | `MISSING` | Reflection loop (`qwen2.5:7b`), Critic (`gemma3:4b`), Verifier, Adjudicator, Checkpointing not yet built. |
| Pipelines 2–7 (Compliance, Financial, Geometry, Completeness, Visual, Anomaly) | `MISSING` | Only Pipeline 1 (`consistency`) is implemented. |
| Hybrid RAG & NetworkX Evidence Graph | `MISSING` | `bge-small`, `FAISS`, `BM25`, `bge-reranker`, and `/evidence-graph` endpoint not yet built. |
| React Engineering Frontend | `MISSING` | `frontend/` directory is currently empty. |
| 20-Scenario Benchmark Suite | `MISSING` | Baseline A vs B vs C comparison not yet implemented. |
| Proposal Information Pack | `MISSING` | `docs/submission/proposal_pack/` not yet created. |

---

## 2. Prioritised Issues Found

### P0 (Critical Blockers for Hackathon Readiness)
1. **No Frontend UI (`frontend/` empty):** Officers cannot visually inspect projects, findings, side-by-side evidence, evidence graph, or human review workflow.
2. **No Multi-Agent Reflection & Criticism Loop:** Without LangGraph orchestration (`reflection` + `critic` + `deterministic verifier` + `adjudicator`), false-positive rejection/escalation and multi-agent innovation criteria cannot be demonstrated.
3. **No Technical Compliance / Financial / Completeness Pipelines:** Only Pipeline 1 is active; BOQ arithmetic, completeness checklists, and standards retrieval (`NOT_EVALUATED` when missing) are needed.
4. **No Benchmark Suite:** No measured evidence comparing Deterministic (A), Single-Pass AI (B), and Multi-Agent Reflection (C).

### P1 (Material Functional / Reliability Defects)
1. **Missing SSE Progress Stream (`/audits/{id}/events`), Evidence Graph (`/projects/{id}/evidence-graph`), and Standards (`/standards`) endpoints:** Required by API spec and frontend.
2. **Scanned PDF / OCR Fallback:** `pdf_extractor.py` marks low-text pages as `SCANNED` but does not yet run `rapidocr` fallback on scanned pages.
3. **CORS Middleware Missing:** FastAPI does not yet configure `CORSMiddleware` for localhost React dev server (`http://localhost:5173` / `127.0.0.1:5173`).

### P2 (Performance / Maintainability / Warnings)
1. **PyMuPDF `import fitz` FutureWarning:** `pdf_extractor.py` and `synthetic_dpr.py` use `import fitz`, emitting a deprecation warning in pytest; should use `import pymupdf`.
2. **XLSX Export Format:** `exporter.py` supports `json`, `csv`, `pdf`; adding `xlsx` completes the export matrix.
3. **SQLite on NTFS:** Project DB defaults to `data/processed/infraaudit.db` (NTFS); document option to point `DATABASE_PATH` to Linux-native storage (e.g., `/tmp` or `~/.local/share/infraaudit/`) for heavy concurrent workloads.

---

## 3. Remediation Plan

1. **Stage 1:** Fix P1/P2 backend items (`import pymupdf`, CORS, OCR fallback via `rapidocr`, XLSX export, `/evidence-graph`, `/standards`, `/audits/{id}/events` SSE).
2. **Stage 2 (Phase F):** Implement LangGraph multi-agent workflow (`audit_graph.py`) with bounded reflection (max 2 cycles), Qwen 7B / Qwen 3B / Gemma 3 4B integration (with deterministic fallback), Evidence Verifier, Adjudicator, and SQLite checkpointing.
3. **Stage 3 (Phase E & G):** Implement Financial (BOQ), Geometry, Completeness, Anomaly, and Compliance pipelines + Hybrid RAG (`bge-small` + `FAISS` + `BM25` + `bge-reranker`) + NetworkX Evidence Graph.
4. **Stage 4 (Phase I):** Build React + TypeScript + Vite + Tailwind CSS engineering console in `frontend/`, test production build & Vitest unit tests.
5. **Stage 5 (Phase J, K, L, M):** Run individual Ollama model smoke tests, security tests, and the 20-scenario benchmark suite (Baseline A vs B vs C).
6. **Stage 6 (Phase N & O):** Critical evaluation and complete 18-file `docs/submission/proposal_pack/`.
