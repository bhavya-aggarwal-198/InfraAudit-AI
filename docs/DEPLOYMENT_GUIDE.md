# InfraAudit AI — Deployment & Run Guide

## Prerequisites
- Python 3.12 virtual environment at `/home/bhavya/.venvs/infraaudit`
- Node.js & npm (for React frontend)
- Ollama running locally (`systemctl --user start ollama.service`) at `http://127.0.0.1:11434`

## 1. Environment
```bash
source setup_env.sh
```

## 2. Database Migration
```bash
cd backend
/home/bhavya/.venvs/infraaudit/bin/alembic upgrade head
```

## 3. Start Backend
```bash
cd backend
/home/bhavya/.venvs/infraaudit/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## 4. Start Frontend
```bash
cd frontend
npm run dev
```
Open `http://127.0.0.1:5173`.
