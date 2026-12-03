# 15 — Demonstration Script

1. **Start Backend & Frontend:**
   - Backend: `/home/bhavya/.venvs/infraaudit/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000` (from `backend/`)
   - Frontend: `npm run dev` (from `frontend/`, opens `http://127.0.0.1:5173`)
2. **System Status Tab:** Show live backend health (`database_ok: true`) and local Ollama models (`qwen2.5:7b`, `qwen2.5:3b`, `qwen2.5vl:3b`, `gemma3:4b`).
3. **Project Overview Tab:** Create a synthetic project (e.g., `NH-44 Four-Laning Package II`).
4. **Document Workspace Tab:** Upload two synthetic DPR PDFs (`DPR_Chapter_3_Structures.pdf` and `Technical_Schedule_B.pdf`). Show page count & `Inspect Page 1`.
5. **Run Audit:** Click **Run Multi-Pipeline Audit**.
6. **Audit & Findings Tab:**
   - Show the detected `25 m` Overall Bridge Length discrepancy for `Major Bridge MJB-01` (`120.0 m` vs `145.0 m`).
   - Highlight that `12000 mm == 12.0 m` (Carriageway Width) and `MNB-01` vs `MNB-02` (similar names, different chainages) produced **zero false positives**.
   - Click **Open Source Page** to show exact page provenance and bounding box coordinates.
   - Approve the finding under **Human Expert Review** and export **PDF / CSV / JSON / XLSX**.
7. **Evidence Graph & Standards Tabs:** Click a graph node to inspect relationships; query `IRC:5-2015` vs an unknown topic (`NOT_EVALUATED`).
