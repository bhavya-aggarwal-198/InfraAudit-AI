# InfraAudit AI — Seven Validation Pipelines

1. **Cross-Document & Internal Consistency (`consistency.py`):** Compares equivalent quantities across matched entities (`BRIDGE`, `ROAD_SEGMENT`, `TCS`) and detects internal same-page TCS conflicts (`CARRIAGEWAY_WIDTH`, `BC_THICKNESS`, `DBM_THICKNESS`, `WMM_THICKNESS`, `GSB_THICKNESS`, `EFFECTIVE_CBR_PERCENT`). Keeps `existing`, `proposed`, and `design` chainages strictly separate.
2. **Technical Compliance (`standards_store.py`):** Hybrid BM25 + optional BGE-Small/FAISS retrieval over local verified IRC/MoRTH clauses; returns explicit `NOT_EVALUATED` when no applicable standard is indexed.
3. **Financial & BOQ (`financial.py`):** Exact `Decimal` verification of `Quantity × Rate == Amount` and candidate duplicate BOQ detection (`NEEDS_REVIEW`).
4. **Geometry & Chainage Arithmetic (`geometry.py`):** Verifies `end_m - start_m == segment_length` (`GEOM-CHAINAGE-001`), detects interval overlaps (`GEOM-INTERVAL-OVERLAP-001`), alignment schedule gaps (`GEOM-INTERVAL-GAP-001`), and `carriageway_width <= deck_width` / `span_length <= overall_bridge_length`.
5. **Completeness (`completeness.py`):** Checks required fields (`chainage_location`, `overall_bridge_length`) on structural entities.
6. **Vision & Drawing (`vision.py` + `drawing_analyzer.py`):** Renders drawing sheets, crops embedded raster tables, runs RapidOCR + optional `qwen2.5vl:3b`, and flags overlay-over-raster edits (`VIS-OVERLAY-001`). Never computes dimensions from pixels on `N.T.S.` drawings.
7. **Statistical Anomaly (`anomaly.py`):** Median Absolute Deviation (MAD) outlier candidates (`n >= 5`), always marked `Advisory` / `NEEDS_REVIEW`.
