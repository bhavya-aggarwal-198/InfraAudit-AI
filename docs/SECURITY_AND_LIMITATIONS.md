# InfraAudit AI — Security & Limitations

## Implemented Safeguards
- **100% Local-First:** All Ollama models (`127.0.0.1:11434`), SQLite DB, RapidOCR, and BGE embeddings run locally with zero external API calls. Telemetry env vars (`LANGCHAIN_TRACING_V2=false`, `HF_HUB_DISABLE_TELEMETRY=1`, `DO_NOT_TRACK=1`) are enforced in `logging.py`.
- **Upload & Path-Traversal Security:** `security.py` sanitizes filenames, enforces `safe_resolve_path`, validates size/extension/magic bytes (`%PDF-`, `PK`, PNG/JPEG), and rejects duplicate SHA-256 uploads (`409`).
- **Prompt Injection Defense:** Document text passed to LLMs is wrapped in `<untrusted_data>` tags; LLMs have zero shell/filesystem tools.

## Known Limitations
- Prototype binds to `127.0.0.1` with no authentication/RBAC (single-workstation appraisal mode).
- `qwen2.5vl:3b` takes ~98.6 s on CPU for a single crop, so drawing ingestion uses RapidOCR (`~6.5 s` cold) + native CAD text by default, with `qwen2.5vl:3b` optional/selective.
- Sync SQLite session (`sqlite:///`) used because `greenlet` is not installed in the current venv.
