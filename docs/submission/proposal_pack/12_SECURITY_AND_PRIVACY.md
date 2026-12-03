# 12 — Security and Privacy

## Implemented Safeguards
- **100% Local-First Execution:** No cloud LLM APIs; Ollama runs locally on `127.0.0.1:11434`. External telemetry (`LANGCHAIN_TRACING_V2`, `HF_HUB_DISABLE_TELEMETRY`, `DO_NOT_TRACK`) is disabled in `logging.py`.
- **Upload & Path-Traversal Protection:** `security.py` sanitizes filenames, enforces `safe_resolve_path` within `uploads/`, checks file size limits, extension allowlists, and magic bytes (`%PDF-`, `PK`, PNG/JPEG), and rejects duplicate SHA-256 uploads.
- **Prompt Injection Isolation:** Document excerpts sent to local LLMs are wrapped in `<untrusted_data>` tags; LLMs have zero shell or filesystem execution tools.
- **Data Exclusions:** `.gitignore` and `.geminiignore` exclude `data/`, `models/`, `cache/`, `outputs/`, `logs/`, `uploads/`, and `*.db`.

## Remaining Security Limitations (Prototype)
- No authentication/RBAC on FastAPI endpoints (intended for local single-officer workstation use; `127.0.0.1` binding only).
- SQLite database file is unencrypted at rest.
- Production multi-user deployment would require OAuth2/JWT, TLS, and per-tenant authorization.
