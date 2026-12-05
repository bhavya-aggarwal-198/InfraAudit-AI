# InfraAudit AI — Security & Limitations

## Implemented Safeguards
- **100% Local-First Execution:** All Ollama models (`127.0.0.1:11434`), SQLite storage, RapidOCR, Docling, `bge-small`, and `bge-reranker` execute locally with zero external API calls (`LANGCHAIN_TRACING_V2=false`, `HF_HUB_DISABLE_TELEMETRY=1`, `DO_NOT_TRACK=1`).
- **Upload, Encryption & Path-Traversal Security:** `security.py` sanitizes filenames, enforces `safe_resolve_path`, validates size/extension/magic bytes, and rejects duplicate SHA-256 uploads (`409`). `pdf_extractor.py` explicitly rejects password-protected/encrypted PDFs (`doc.needs_pass`) and corrupt streams with clean HTTP 422 `IngestionError`.
- **Prompt Injection Defense & Tool Isolation:** Document excerpts passed to any LLM are wrapped inside `<untrusted_data>` tags with system-level data-only enforcement; models have zero shell, file-write, or SQL tools.
- **Deterministic Non-Fabrication & Proof Replay:** Numeric normalization (`mm/cm/m/km`) and arithmetic (`Decimal`) run strictly in Python. Cited standards are checked against `HybridStandardsRetriever.is_authenticated_clause` to strip unauthenticated clause hallucinations. Findings persist SHA-256 source hashes for zero-LLM deterministic replay (`POST /api/v1/findings/{id}/replay`).
- **RAM Protection (16 GB CPU / 0 GB Swap):** `ollama_client.py` enforces a sequential model lock (`threading.Lock`), explicit `unload_ollama_model` when switching models, `psutil` available-RAM gating prior to loading `qwen3.5:9b`, explicit `num_ctx=4096` for `granite3.2-vision:2b`, and singleton caching for `bge-small`/`bge-reranker`.

## Verified Operational Limits & Boundaries
- **CPU Inference Latency:** Single-image VLM inference (`qwen2.5vl:3b` ~91.7s; `granite3.2-vision:2b` ~91.5s) and heavyweight 9B adjudication (`qwen3.5:9b` ~20–69s) are bound by CPU memory bandwidth; `Fast` mode stays sub-second/deterministic while `Balanced` and `Deep` run selectively on discrepancy candidates only.
- **Vision OCR Precision:** Granite Vision (`granite3.2-vision:2b`) occasionally misreads adjacent characters on small labels (`TCS-1` vs `TS-1`) and consumes ~2,258 vision prompt tokens (requiring `num_ctx >= 4096`); visual readings are therefore cross-checked with RapidOCR + native vector text and gated by Trust Gate invariants rather than trusted blindly.
- **Abstention on Unfamiliar / Uncovered Scope:** Documents failing classification (`UNCLASSIFIED`) or lacking checklist rules/authenticated standards emit `UNSUPPORTED`, `NOT_APPLICABLE`, `INSUFFICIENT_EVIDENCE`, or `CANNOT_REASSESS` rather than guessing findings.
- **Single-Workstation Scope:** API binds to `127.0.0.1` without multi-tenant RBAC/authentication; engineering officers retain statutory approval authority.
