# InfraAudit AI V4 — Hierarchical Multi-Agent Architecture

## 1. Architectural Principle
InfraAudit AI V4 separates **models** (`qwen2.5vl:3b`, `granite3.2-vision:2b`, `gemma3:4b`, `qwen2.5:3b`, `qwen2.5:7b`, `qwen3.5:9b`, `bge-small`, `bge-reranker`, `rapidocr`, `docling`, `pymupdf`) from **logical agents** (`33` versioned specifications in `backend/app/agents/registry.py`). Deterministic tasks (Decimal arithmetic, unit conversions, chainage bounds, hash verification, Trust Gate checksums) run deterministically in Python (`Decimal`), never delegating arithmetic to an LLM.

## 2. Four-Tier Hierarchy & LangGraph Orchestration (`backend/app/workflows/audit_graph.py`)
- **Tier 1 (Planning & Document Intelligence):** `planner` (`master_orchestrator_node`) + `universal_extractor` (`pymupdf`, selective `docling`, selective `rapidocr`, capability classification `CAPABILITY_MATRIX`, revision tracking).
- **Tier 2 (Specialist Engineering Intelligence & Hybrid RAG):** `worker` (`specialist_worker_node`) executes applicable deterministic pipelines (`consistency`, `financial`, `geometry`, `completeness`, `compliance`, `anomaly`, `vision`) across all pages without stopping at the first error, plus `HybridStandardsRetriever` (`BM25` + `bge-small`/FAISS + `bge-reranker` CrossEncoder + query decomposition + corrective retrieval).
- **Tier 3 (Recursive Reflection & Cross-Model Criticism, Stages A–G):**
  - `independent_investigator`: blind cross-family `Document Challenger` (`gemma3:4b` when LLM enabled) examining raw `<untrusted_data>` citations without seeing Stage A hypotheses.
  - `adversarial_critic`: challenges unit conversion, chainages, components, Trust Gate uncertainty, and hallucinated standard clauses (whitelisted strictly against `HybridStandardsRetriever`).
  - `corrective_revision`: conditional standards corrective retrieval, Python `Decimal` recalculation, and `qwen2.5:7b` synthesis.
  - `independent_evaluator`: emits `ACCEPT | REJECT | REQUEST_REEXTRACTION | REQUEST_RETRIEVAL | REQUEST_RECALCULATION | REQUIRE_HUMAN_REVIEW`; enforces bounded cycles (`1` Fast, `2` Balanced, `3` Deep) and early-stop when signature repeats (no progress).
- **Tier 4 (Consolidation, Heavyweight Adjudication & Section 23 Release Gate):**
  - `conflict_resolver`: deduplicates overlapping findings across pipelines.
  - `chief_auditor`: `qwen3.5:9b` (`think=False` structured JSON adjudication with `APPROVE_FINDING | REJECT_FINDING | REQUEST_REANALYSIS | REQUIRE_HUMAN_REVIEW`, never overriding verified Decimal math; falls back gracefully to `qwen2.5:7b` / deterministic gate on RAM/timeout failure).
  - `final_evidence_gate`: enforces valid citations, positive Decimal difference, authenticated standards, and Trust Gate severity bounds; partitions outputs and emits `AuditCoverageLedger`.

## 3. Knowledge Graph & Audit Modes
- **NetworkX Entity-Relationship Graph (`graph_builder.py`):** `MultiDiGraph` connecting `Document`, `DocumentRevision` (`SUPERSEDES`), `RoadSegment`, `TypicalCrossSection`, `Chainage` (`LOCATED_AT`), `Measurement` (`MEASURED_IN`, `VERIFIED_BY`), `StandardClause` (`APPLIES_TO`), and `Finding` (`SUPPORTED_BY`, `CONTRADICTS`).
- **Execution Modes:** `fast` (deterministic-first), `balanced` (Hybrid RAG + cross-model reflection up to 2 cycles), `deep` (all model families + 3 reflection cycles + `qwen3.5:9b` Chief Auditor).
