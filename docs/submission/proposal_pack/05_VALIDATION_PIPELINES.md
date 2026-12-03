# 05 — Validation Pipelines

1. **Pipeline 1 — Cross-Document Consistency (`consistency.py`):** Matches entities across documents using structure type, structure code, and chainage compatibility (`existing` vs `proposed` vs `design` never auto-matched), then compares equivalent `QuantityType`s using `Decimal` and `Pint`.
2. **Pipeline 2 — Technical Compliance (`standards_store.py`):** Hybrid BM25 + optional BGE-Small/FAISS retrieval over local verified IRC/MoRTH clauses; returns explicit `NOT_EVALUATED` when no applicable clause is indexed.
3. **Pipeline 3 — Financial BOQ Validation (`financial.py`):** Exact `Decimal` check of `Quantity × Rate == Amount` within tolerance and candidate duplicate detection (`NEEDS_REVIEW`).
4. **Pipeline 4 — Geometry Validation (`geometry.py`):** Checks `carriageway_width <= deck_width` and `span_length <= overall_bridge_length`.
5. **Pipeline 5 — Completeness Validation (`completeness.py`):** Verifies required `chainage_location` and `overall_bridge_length` fields for bridges/flyovers.
6. **Pipeline 7 — Statistical Anomaly Detection (`anomaly.py`):** Uses Median Absolute Deviation (MAD) when `n >= 5` comparable structures exist; outputs `Advisory` / `NEEDS_REVIEW` candidates only.
7. **Pipeline 6 — Visual Drawing Validation:** Deferred for full tiled Qwen-VL extraction; `qwen2.5vl:3b` is verified available in Ollama.
