# InfraAudit AI — Benchmark & NH-753B Verification Results

## 1. Synthetic Benchmark Suite (`backend/app/evaluation/benchmark.py`)
Executed on Intel Core i5 (11th Gen), 16 GB RAM, CPU-only:

| Configuration | Scenarios | Precision | Recall | F1 Score | False Positives | Time (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Baseline A (Deterministic Rules) | 11 | 1.0000 | 1.0000 | 1.0000 | 0 | 2.10 |
| Baseline B (Naive Single-Pass Fuzzy) | 5 | 0.2000 | 1.0000 | 0.3333 | 4 | 0.13 |
| Advanced C (LangGraph + Reflection + Critic + Verifier) | 5 | 1.0000 | 1.0000 | 1.0000 | 0 | 64.45 |

## 2. NH-753B Schedule + Synthetic Drawing Verification (Isolated Test Run)
- **Inputs:** 5-page Technical Schedule + 20-page Synthetic TCS Drawing (`task-337`).
- **Result:** `AuditStatus.COMPLETED_WITH_FINDINGS`, `facts_compared = 1246`, `findings = 48` (prior to narrowing single-TCS drawing gap checks).
- **All 4 Injected Mutations Detected:**
  1. `TCS-1` Carriageway Width conflict: `5 m` vs `7 m` (diff `2 m`, Critical)
  2. `TCS-1` BC Thickness conflict: `10 mm` vs `40 mm` (diff `30 mm`, Critical)
  3. `TCS-1` Effective CBR conflict: `2 %` vs `10 %` (diff `8 %`, Critical)
  4. `Segment 116+670 to 117+240 (TCS-1)` Length discrepancy & Chainage arithmetic mismatch: `750 m` vs `570 m` (diff `180 m`, Critical)
