# InfraAudit AI — Codebase Audit & Capability Matrix

**Audit Date:** 2026-12-02  
**Baseline Issue Investigated:** Documents showed `PROCESSED` with `0` findings because `fact_extractor.py` only extracted `Bridge/Culvert/Flyover` keywords (misclassifying 476 schedule lines as `FLYOVER`), `pdf_extractor.py` never OCR'd embedded rasterized `TCS LOCATION` table images, and `audit_repo.py` marked `0`-comparison audits as `COMPLETED`.

## Capability Matrix

| Component | Location | Status | Evidence / Tests |
| :--- | :--- | :--- | :--- |
| FastAPI REST API (`/api/v1`) | `backend/app/main.py`, `api/v1/*.py` | `VERIFIED_WORKING` | `test_api_vertical_slice.py` (21/21 pytest pass) |
| Central Model Registry & VLM Adapter | `backend/app/services/llm/model_registry.py` | `VERIFIED_WORKING` | Dynamic Ollama `/api/tags` + `qwen2.5vl:3b` (`98.62s`), `qwen2.5:3b` (`8.051s`), `gemma3:4b` (`12.638s`), `qwen2.5:7b` (`17.582s`) |
| PDF + Drawing Crop + RapidOCR Extraction | `backend/app/services/extraction/pdf_extractor.py`, `drawing_analyzer.py` | `VERIFIED_WORKING` | Extracts native CAD text + embedded raster table crops (`6.53s` cold RapidOCR) + cached PNG renders |
| Engineering Fact & Chainage Normaliser | `backend/app/services/normalization/fact_extractor.py`, `chainage.py`, `units.py` | `VERIFIED_WORKING` | `test_normalization.py` + NH-753B Test C verification |
| Pipeline 1: Cross-Document & Internal TCS Consistency | `backend/app/pipelines/consistency.py` | `VERIFIED_WORKING` | Detects `7000 vs 5000 mm`, `40 vs 10 mm BC`, `10% vs 2% CBR`, `570 vs 750 m` |
| Pipeline 2: Technical Compliance (Hybrid RAG) | `backend/app/services/rag/standards_store.py` | `PARTIALLY_WORKING` | BM25 + optional BGE-Small/FAISS; 3 sample clauses; returns `NOT_EVALUATED` when missing |
| Pipeline 3: Financial BOQ Validation | `backend/app/pipelines/financial.py` | `VERIFIED_WORKING` | `test_pipelines_and_graph.py` |
| Pipeline 4: Geometry & Chainage Interval Arithmetic | `backend/app/pipelines/geometry.py` | `VERIFIED_WORKING` | Detects `570 vs 750 m` (`180 m` diff), overlaps, gaps, width/span hierarchy |
| Pipeline 5: Completeness Validation | `backend/app/pipelines/completeness.py` | `VERIFIED_WORKING` | `test_pipelines_and_graph.py` |
| Pipeline 6: Vision & Drawing Validation | `backend/app/pipelines/vision.py` | `VERIFIED_WORKING` | Flags native overlay text over rasterized table crops; `qwen2.5vl:3b` optional |
| Pipeline 7: Statistical Anomaly Detection | `backend/app/pipelines/anomaly.py` | `VERIFIED_WORKING` | MAD outlier candidates (`n >= 5`) |
| LangGraph Reflection, Critic & Verifier | `backend/app/workflows/audit_graph.py` | `VERIFIED_WORKING` | Bounded `max_reflection_cycles=2`, `deterministic_verifier_node` |
| NetworkX Evidence Graph | `backend/app/services/evidence/graph_builder.py` | `VERIFIED_WORKING` | `/api/v1/projects/{id}/evidence-graph` |
| Report Export (JSON, CSV, PDF, XLSX) | `backend/app/services/reporting/exporter.py` | `VERIFIED_WORKING` | `test_api_vertical_slice.py` |
| React Appraisal Console | `frontend/src/App.tsx` | `VERIFIED_WORKING` | `npm run build` (`3.17s`), `vitest` (`1/1` pass), Demo mode, Detect/Challenge/Verify/Explain, Chainage Explorer |
