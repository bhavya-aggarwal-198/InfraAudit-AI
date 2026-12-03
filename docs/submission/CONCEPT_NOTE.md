# InfraAudit AI — Concept Note
**NHAI Innovation Hackathon 8.0 | Theme: DPR Review Automation**  
**Tagline:** *Detect. Challenge. Verify. Explain.*

---

## 1. Executive Summary & Problem Statement
Detailed Project Reports (DPRs) for National Highway projects span thousands of pages across engineering designs, Typical Cross Section (TCS) drawings, technical schedules, Bills of Quantities (BOQs), cost estimates, and geotechnical/survey reports. Manual appraisal is sample-based, officer-dependent, and slow to cross-verify against evolving IRC Codes and MoRTH Specifications—allowing chainage mismatches, conflicting pavement thicknesses, and BOQ arithmetic errors to surface only during execution.

**InfraAudit AI** is a local-first, **neuro-symbolic engineering document auditing platform** built as decision-support software for NHAI appraisal officers, PMC consultants, and technical auditors. It is **not** a PDF chatbot or an autonomous approval authority; human engineers retain final decision responsibility.

---

## 2. Solution & Methodology
InfraAudit AI enforces five non-negotiable engineering principles:
1. **Evidence before conclusions:** Every observation traces to its source document, physical page number, extracted value, and `pdf_points_top_left` bounding box.
2. **Deterministic before AI:** Chainage subtraction, `Pint`/`Decimal` unit conversions (`7000 mm == 7 m`), and BOQ arithmetic use exact deterministic code—never an LLM.
3. **AI for ambiguity:** Local Ollama models (`qwen2.5:3b`, `qwen2.5:7b`, `qwen2.5vl:3b`, `gemma3:4b`) and RapidOCR handle unstructured text, rasterized drawing tables, and false-positive criticism.
4. **Verification before reporting:** Every candidate finding passes through a bounded LangGraph workflow (**Detect → Challenge → Verify → Explain**) where an independent critic and deterministic evidence verifier gate publication.
5. **Human authority & explicit uncertainty:** Missing standards return `NOT_EVALUATED`; audits with zero comparisons return `INCONCLUSIVE`; every finding supports officer `APPROVED` / `REJECTED` / `ESCALATED` review.

---

## 3. Architecture & Technology Stack
- **Backend:** Python 3.12, FastAPI (`/api/v1`), Pydantic v2, SQLAlchemy + SQLite + Alembic.
- **Document Intelligence:** PyMuPDF (`pymupdf`) for native CAD/text + bounding boxes + high-DPI rendering, RapidOCR (`onnxruntime`) for embedded raster tables, Pandas/OpenPyXL for CSV/XLSX, SHA-256 deduplication, and page-level disk caching (`v2_drawing_ocr`).
- **Agentic Orchestration:** LangGraph (`MemorySaver` checkpointing, `max_reflection_cycles = 2`), Central `ModelRegistry` (`127.0.0.1:11434`), single-flight concurrency, and `<untrusted_data>` prompt-injection isolation.
- **Validation & Knowledge:** Seven validation pipelines (Cross-Document Consistency, Technical Compliance via Hybrid BM25 + BGE-Small/FAISS, Financial BOQ, Geometry & Chainage Interval Arithmetic, Completeness, Vision/Drawing, and MAD Statistical Anomaly) + NetworkX Evidence Graph.
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Lucide Icons (navy/teal appraisal console with side-by-side page image preview, linear Chainage Explorer, Evidence Graph, and JSON/CSV/PDF/XLSX export).

---

## 4. Measured Verification & Performance (CPU-Only Laptop)
Tested on **Intel Core i5 (11th Gen), 16 GB RAM, CPU-only**:
- **Native Schedule + Drawing Demo E2E:** `0.399 s` for 2 pages (`300.8 pages/min`), RSS memory `199.6 MB → 208.9 MB` (`+9.3 MB`).
- **Selective RapidOCR on Rasterized Drawing Crop:** `6.53 s` cold load on `TCS LOCATION` table crop.
- **Local Ollama JSON Inference:** `qwen2.5:3b` (`8.051 s`), `gemma3:4b` (`12.638 s`), `qwen2.5:7b` (`17.582 s`), `qwen2.5vl:3b` PNG crop (`98.62 s`).
- **Synthetic Benchmark:** Naive fuzzy matching produced `4` false positives (`F1 = 0.3333`), whereas InfraAudit AI achieved `Precision = 1.0`, `Recall = 1.0`, `F1 = 1.0`, `Citation Validity = 1.0` (`0` false positives).

---

## 5. Intended Application & Scaling Path
- **Immediate Use:** Local workstation appraisal assistant for NHAI Regional Offices and HQ technical divisions—zero cloud data leakage.
- **Scaling Path (Proposed Post-Hackathon):** PostgreSQL for multi-officer concurrency, Celery/Redis worker pool for multi-thousand-page batch ingestion, object storage for rendered sheets, and optional on-premise GPU Ollama nodes.
