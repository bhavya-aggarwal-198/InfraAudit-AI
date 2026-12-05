# Final Verification — Test Execution Report

## Verified baseline

- Backend: 64 tests passed in 78.55 seconds.
- Frontend: 8 tests passed across 2 test files.
- Frontend: production build passed; TypeScript and Vite compilation completed.
- Python lint: Ruff passed across `app` and `tests`.
- Live backend health: `status=ok`, `database_ok=true`.
- Live Ollama: reachable; text smoke tests passed for six registered models.
- Live E2E: synthetic demo project created and audit completed with 4 findings.
- Live frontend: development server loaded at `127.0.0.1:5173` and displayed real project/audit data.

## Commands

- `backend: pytest -q`
- `backend: ruff check app tests`
- `frontend: npm test -- --run`
- `frontend: npm run build`
- Ollama: real `/api/chat` smoke calls for qwen2.5:3b, qwen2.5:7b, qwen3.5:9b, qwen2.5vl:3b, gemma3:4b, and granite3.2-vision:2b.

## Remaining warnings

- Recharts emits JSDOM zero-dimension warnings during component tests; the browser build completed successfully.
- Vite reports large graph/chart/PDF chunks, but no build failure.
- Frontend tests do not yet exercise real SSE reconnect, PDF coordinate geometry, or stale async overlap.
