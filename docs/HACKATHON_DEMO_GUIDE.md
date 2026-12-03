# InfraAudit AI — Hackathon Demo Guide (3-Minute Script)

## Criteria Mapping
No official NHAI Hackathon 8.0 rubric file was found in the workspace; assuming standard criteria:
- **Innovation:** Neuro-symbolic separation + bounded LangGraph reflection/critic (`qwen2.5:7b` + `gemma3:4b`) + deterministic citation verifier.
- **Technical Depth:** Hybrid PDF + RapidOCR drawing-crop + CAD spatial extraction + `Pint`/`Decimal` + NetworkX evidence graph.
- **Feasibility:** Runs 100% locally on Intel Core i5 11th Gen, 16 GB RAM, CPU-only.
- **Demo Quality:** One-click `Load Demo Project`, Detect/Challenge/Verify/Explain cards, side-by-side page image preview, and PDF/XLSX export.

## Timed 3-Minute Demo Sequence (Network Off)
1. **0:00–0:20 — System Status:** Open `System Status` tab; show backend DB OK and Central Model Registry (`qwen2.5:3b`, `qwen2.5:7b`, `qwen2.5vl:3b`, `gemma3:4b`, `rapidocr`, `bge-small`).
2. **0:20–0:40 — Load Demo Project:** Click **Load Demo Project** in header (`POST /api/v1/projects/demo` + auto-audit).
3. **0:40–1:10 — Audit Execution Summary:** Show `COMPLETED_WITH_FINDINGS`, real `Checks Compared`, executed pipelines, and `Not Evaluated` honesty.
4. **1:10–2:10 — Chainage Finding (Detect / Challenge / Verify / Explain):** Select `Segment Length discrepancy (570 m vs 750 m)` or `Carriageway Width conflict (5 m vs 7 m)`; walk through all 4 stages.
5. **2:10–2:30 — Side-by-Side Source & Drawing Image:** Click **Open Source Page & Image** to show rendered drawing + extracted text side-by-side.
6. **2:30–3:00 — Standards & Export:** Query an unavailable standard (`NOT_EVALUATED`), approve a finding, and export **PDF / XLSX / CSV / JSON**.

## Fallback Plan
If Ollama is slow or stopped during live demo, `Load Demo Project` and all deterministic + RapidOCR pipelines complete in `< 2 s` without external network or GPU.
