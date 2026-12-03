# Changelog

## 2026-12-02 — Hackathon Audit & Repair
- **Added:** `model_registry.py` with dynamic Ollama discovery, `qwen2.5vl:3b` vision adapter, and latency/failure tracking.
- **Added:** `drawing_analyzer.py` for high-DPI drawing rendering, embedded raster table cropping, RapidOCR extraction, and `/documents/{id}/pages/{page}/image` endpoint.
- **Upgraded:** `fact_extractor.py` to extract `ROAD_SEGMENT` schedule rows, `TCS` cross-section specs (carriageway, BC, DBM, WMM, GSB, CBR), and RapidOCR drawing table rows; fixed `FLYOVER` entity hijacking bug.
- **Upgraded:** `geometry.py` (`GEOM-CHAINAGE-001` interval arithmetic, overlaps, gaps), `consistency.py` (internal TCS conflicts + clean Decimal formatting), `vision.py`, and honest `AuditStatus` (`COMPLETED_WITH_FINDINGS`, `INCONCLUSIVE`).
- **Added:** `POST /api/v1/projects/demo` one-click demo project endpoint and upgraded React UI (`Load Demo Project`, Detect/Challenge/Verify/Explain cards, Chainage Explorer, rendered page image modal, Central Model Registry).
