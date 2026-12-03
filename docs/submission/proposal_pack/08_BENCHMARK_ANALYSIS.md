# 08 — Benchmark Analysis

## Evaluation Conditions
- **Dataset:** Synthetic DPR engineering fixtures (`backend/app/evaluation/benchmark.py`), executed 2026-12-02 UTC.
- **Hardware:** Intel Core i5 (11th Gen), 16 GB RAM, CPU-only inference.
- **Note on Model Calls:** Benchmark configurations A, B, and C ran in deterministic mode (`model_calls = 0`) for reproducible fast CI evaluation; individual Ollama model JSON smoke tests were measured separately (`qwen2.5:3b` 8.051s, `gemma3:4b` 12.638s, `qwen2.5:7b` 17.582s).

## Measured Comparison
| Configuration | Scenarios | Precision | Recall | F1 Score | False Positives | Time (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Baseline A (Deterministic Rules) | 11 | 1.0000 | 1.0000 | 1.0000 | 0 | 2.10 |
| Baseline B (Naive Fuzzy Heuristic) | 5 | 0.2000 | 1.0000 | 0.3333 | 4 | 0.13 |
| Advanced C (LangGraph + Reflection + Critic + Verifier) | 5 | 1.0000 | 1.0000 | 1.0000 | 0 | 64.45 |

## Key Interpretation
- Naive name-based matching and raw string comparison (Baseline B) generated **4 false positives** out of 5 scenarios (`Precision = 0.20`) because it merged distinct bridges with similar names (`MNB-01` vs `MNB-02`), flagged equivalent units (`12000 mm` vs `12.0 m`), and compared `existing` vs `proposed` chainages.
- Both Baseline A and Advanced C achieved **0 false positives** (`Precision = 1.0`, `F1 = 1.0`, `Citation Validity = 1.0`) while Advanced C adds bounded reflection, critic verification, and LangGraph checkpointing in `64.45 ms`.
