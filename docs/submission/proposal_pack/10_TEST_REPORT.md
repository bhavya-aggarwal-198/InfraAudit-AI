# 10 — Test Report

## Backend Test Suite
- **Command:** `/home/bhavya/.venvs/infraaudit/bin/pytest -v` (in `backend/`)
- **Result:** **20 passed, 0 failed** in `4.18s`
- **Test Modules:**
  - `tests/unit/test_normalization.py` (5 passed, including Hypothesis property test)
  - `tests/unit/test_matching_and_consistency.py` (2 passed)
  - `tests/unit/test_pipelines_and_graph.py` (7 passed)
  - `tests/unit/test_security.py` (4 passed)
  - `tests/integration/test_api_vertical_slice.py` (1 passed end-to-end)
  - `tests/benchmark/test_benchmark_suite.py` (1 passed)

## Frontend Build & Test Suite
- **Build Command:** `npm run build` (`tsc && vite build` in `frontend/`) -> **Succeeded in 3.19s** (`dist/assets/index-Dtdw1X5u.js 170.61 kB`)
- **Test Command:** `npm test` (`vitest run` in `frontend/`) -> **1 passed, 0 failed** in `2.21s` (`src/App.test.tsx`)

## Live API & Ollama Smoke Tests
- `GET /api/v1/health` -> `{'status': 'ok', 'database_ok': True}`
- `GET /api/v1/models/health` -> `ollama_reachable: True` (`qwen2.5:7b`, `qwen2.5vl:3b`, `qwen2.5:3b`, `gemma3:4b`)
- `scripts/run_evaluation.py` JSON smoke tests: `qwen2.5:3b` (8.051s), `gemma3:4b` (12.638s), `qwen2.5:7b` (17.582s) all succeeded.
