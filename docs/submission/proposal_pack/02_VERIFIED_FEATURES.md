# 02 — Verified Features Matrix

| Feature Name | Status | Evidence of Implementation | Relevant Tests | Known Limitations |
| :--- | :--- | :--- | :--- | :--- |
| FastAPI REST API (`/api/v1`) | `IMPLEMENTED_AND_TESTED` | `backend/app/main.py`, `backend/app/api/v1/*.py` | `test_api_vertical_slice.py` | Sync SQLite session (`greenlet` absent in venv) |
| Document Ingestion (PDF, CSV, XLSX) | `IMPLEMENTED_AND_TESTED` | `backend/app/pipelines/ingestion.py`, `pdf_extractor.py`, `tabular_extractor.py` | `test_api_vertical_slice.py` | Scanned image OCR/Qwen-VL is stubbed for Phase 3 expansion |
| Chainage & Pint/Decimal Normalisation | `IMPLEMENTED_AND_TESTED` | `backend/app/services/normalization/chainage.py`, `units.py` | `test_normalization.py` | Assumes standard Indian highway chainage formats (`KM X+Y`, `Ch. X.Y km`) |
| Cross-Document Consistency (Pipeline 1) | `IMPLEMENTED_AND_TESTED` | `backend/app/pipelines/consistency.py`, `matcher.py` | `test_matching_and_consistency.py` | Deterministic regex/table patterns |
| Financial BOQ Validation (Pipeline 3) | `IMPLEMENTED_AND_TESTED` | `backend/app/pipelines/financial.py` | `test_pipelines_and_graph.py` | Requires structured `Item \| Qty \| Rate \| Amount` blocks |
| Geometry Validation (Pipeline 4) | `IMPLEMENTED_AND_TESTED` | `backend/app/pipelines/geometry.py` | `test_pipelines_and_graph.py` | Covers width & span hierarchy checks |
| Completeness Validation (Pipeline 5) | `IMPLEMENTED_AND_TESTED` | `backend/app/pipelines/completeness.py` | `test_pipelines_and_graph.py` | Covers bridge/flyover required fields |
| Statistical Anomaly Detection (Pipeline 7) | `IMPLEMENTED_AND_TESTED` | `backend/app/pipelines/anomaly.py` | `test_pipelines_and_graph.py` | Requires `n >= 5` comparable structures |
| LangGraph Reflection, Critic & Verifier | `IMPLEMENTED_AND_TESTED` | `backend/app/workflows/audit_graph.py` | `test_pipelines_and_graph.py` | Default API path uses `use_llm=False` deterministic mode unless LLM enabled |
| Hybrid Standards RAG (BM25 + FAISS/BGE) | `IMPLEMENTED_AND_TESTED` | `backend/app/services/rag/standards_store.py` | `test_pipelines_and_graph.py` | Includes 3 sample verified clauses; full IRC corpus not pre-loaded |
| NetworkX Evidence Graph API | `IMPLEMENTED_AND_TESTED` | `backend/app/services/evidence/graph_builder.py`, `evidence.py` | `frontend` & API | Built on demand per project |
| Report Export (JSON, CSV, PDF, XLSX) | `IMPLEMENTED_AND_TESTED` | `backend/app/services/reporting/exporter.py` | `test_api_vertical_slice.py` | Basic ReportLab layout |
| React Engineering Console | `IMPLEMENTED_AND_TESTED` | `frontend/src/App.tsx` | `App.test.tsx`, `npm run build` | Single-page React state (no external router) |
| Docling Complex Table / Qwen-VL Drawing | `PARTIALLY_IMPLEMENTED` | `docling` installed & verified; `qwen2.5vl:3b` available | Import check | Full multi-page drawing tiling deferred to post-hackathon |
