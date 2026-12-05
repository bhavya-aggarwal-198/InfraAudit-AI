# InfraAudit AI V4 — Installation, Verification & Launch Guide

## Prerequisites & Environment
- Python virtual environment: `/home/bhavya/.venvs/infraaudit`
- Local Ollama server: `http://127.0.0.1:11434`
- Verified local models (`ollama list`): `qwen2.5:3b`, `qwen2.5:7b`, `qwen3.5:9b`, `gemma3:4b`, `qwen2.5vl:3b`, `granite3.2-vision:2b`
- Local embedding/reranker/OCR/layout artifacts under `models/` (`bge-small`, `bge-reranker`, `docling`, `ocr`)

## Database Migrations
```bash
cd backend
/home/bhavya/.venvs/infraaudit/bin/alembic upgrade head
```

## Full Verification Suite
```bash
make verify
```
Runs `ruff check app tests`, `tests/unit/test_no_overfitting.py`, all backend unit/integration/adversarial/benchmark pytest suites, and `frontend` (`tsc`, `vite build`, `vitest`).

## Launch Application
**Terminal 1 (Backend API on port 8000):**
```bash
cd backend
/home/bhavya/.venvs/infraaudit/bin/uvicorn app.main:app --reload --port 8000
```

**Terminal 2 (Frontend UI):**
```bash
cd frontend
npm run dev
```
Open the Vite URL (default `http://localhost:5173`), choose **Fast**, **Balanced**, or **Deep** audit mode in the header, inspect the **Agent Workflow** tab for live LangGraph execution traces and Coverage Ledger metrics, and use **Replay Check** on any finding for deterministic hash/math re-verification.
