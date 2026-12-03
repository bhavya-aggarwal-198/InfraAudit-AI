# 14 — Limitations and Roadmap

## Transparent Current Limitations
1. **Visual Drawing Pipeline (Pipeline 6):** `qwen2.5vl:3b` is installed and reachable, but automated high-resolution drawing tiling & CAD annotation extraction is deferred to post-hackathon.
2. **Scanned PDF OCR:** `pdf_extractor.py` detects `SCANNED` pages (<20 chars), while full RapidOCR/OpenCV preprocessing integration is planned for Phase 3 expansion.
3. **Standards Corpus:** `HybridStandardsRetriever` ships with 3 verified sample IRC/MoRTH clauses; full IRC/MoRTH PDF indexing requires authorised local standard documents.
4. **Sync SQLite Session:** Uses synchronous SQLAlchemy (`sqlite:///`) in FastAPI's threadpool because `greenlet` is not installed in the current virtual environment.

## Post-Hackathon Roadmap
- Full Docling table extraction + RapidOCR fallback on scanned DPR annexures.
- Tiled Qwen-VL engineering drawing dimension extraction.
- Expanded IRC/MoRTH executable rule library and PostgreSQL multi-user deployment.
