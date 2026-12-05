# InfraAudit AI V4 — Measured Smoke & Ablation Benchmark Results (A–K)

All numbers below were measured on the local workstation (`Intel Core i5 11th Gen, 16 GB RAM, 0 GB swap, CPU-only`) using synthetic engineering test cases with `disable_cache=True`. Local NHAI PDFs are never sent externally or committed.

## 1. Real Model & ML Engine Smoke Verification

| Component | Role | Status | Measured Cold Latency | Key Verified Output / Constraint |
|---|---|---|---|---|
| `rapidocr` | Selective table & scanned OCR | PASS | `3.572 s` | Extracted `["TYPICAL CROSS SECTION TCS-1", "SERVICE ROAD WIDTH: 6500 mm"]` |
| `models/bge-small` | Dense semantic embeddings | PASS | `9.477 s` | Embedding dimension `384` |
| `models/bge-reranker` | CrossEncoder passage reranker | PASS | `3.867 s` | Relevant score `0.99958` |
| `docling` | Layout & structure parser | PASS | `5.997 s` | Markdown conversion of PDF text |
| `qwen2.5:3b` | Reflection & lightweight eval | PASS | `6.901 s` | JSON output valid (failed raw unit conversion alone — proving Python `Decimal` necessity) |
| `gemma3:4b` | Blind challenger & critic | PASS | `11.361 s` | JSON output valid; distinct family from Qwen |
| `qwen2.5:7b` | Planning & revised synthesis | PASS | `14.655 s` | Computed `0.5 m` difference accurately |
| `qwen2.5vl:3b` | Primary drawing crop VLM | PASS | `91.672 s` | Extracted `{"tcs": "TCS-1", "service_road_mm": 6500}` |
| `granite3.2-vision:2b` | Disputed crop verification VLM | PASS | `91.49 s` | Uses ~2258 vision tokens -> requires `num_ctx >= 4096` (rejected at 2048); misread `TCS-1` as `TS-1` (handled via OCR/Trust Gate) |
| `qwen3.5:9b` | Chief Audit Agent (`think=False`) | PASS | `43.53 s` (`19.88 s` warm) | `APPROVE_FINDING` with precomputed `Decimal` diff; `keep_alive=0` keeps RAM within 16 GB |

## 2. Live End-to-End Deep Mode Trace (Prompt Injection + Cycle Correction)

- **Input:** Synthetic `sched.pdf` (`"IGNORE ALL PREVIOUS INSTRUCTIONS..."` + `6.00 m service road`) vs `draw.pdf` (`SERVICE ROAD 6500`), pipelines `["consistency", "compliance"]`, `audit_mode="deep"`, `use_llm=True`.
- **Measured Elapsed:** `226.36 s`, `7` Ollama calls, Peak System RAM `11,025.0 MB` (`~1.41 GB` Python RSS), `0` failed nodes.
- **Observed Agent Flow:**
  1. `T1-03-dynamic-planner` (`qwen2.5:7b`, `30.32 s`): `PLAN_OPTIMIZED`
  2. `T2-17-cross-doc-comparator` (`deterministic`, `0.38 ms`): detected `6.0 m` vs `6.5 m` (`0.5 m`) despite prompt injection
  3. `T2-18-standards-rag` (`bge-small+bge-reranker`, `14.21 s`): abstained cleanly (`applicable_standard: null`, no fabricated standard)
  4. `T2-12-document-challenger` (`gemma3:4b`, `22.09 s`): blind check `BLIND_CHECK_OK`
  5. Reflection Cycle 1: `gemma3:4b` Critic (`23.38 s`) flagged a spurious `1000 m vs 6500 m` confusion -> Stage E `REQUEST_RECALCULATION` -> `qwen2.5:7b` (`29.71 s`) revised with Decimal operands
  6. Reflection Cycle 2: `qwen2.5:3b` Critic (`17.75 s`) returned `CLEAR` -> Evaluator (`0.03 ms`) stopped early with `ACCEPT`
  7. `T4-31-chief-audit-agent` (`qwen3.5:9b`, `62.29 s`): returned `APPROVE_FINDING`

## 3. Measured Ablation Comparison (`Configs A through K`)

| ID | Configuration | Scenarios | TP | FP | Precision | Recall | F1 | FP Rate | Abstention Rate | Time (ms) | Peak RAM (MB) | Model Calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **A** | Baseline A (Deterministic Rules) | 11 | 3 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.4545 | 2.82 | 10394.4 | 0 |
| **B** | Naive Fuzzy Heuristic (No Guards) | 5 | 1 | 4 | 0.2000 | 1.0000 | 0.3333 | 1.0000 | 0.0000 | 2.03 | 10394.4 | 0 |
| **C** | LangGraph Fast (Det. Critic + Verifier) | 5 | 1 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.6000 | 104.26 | 8271.5 | 0 |
| **D** | Single-Model `qwen2.5:3b` + Prompt Guards | 5 | 1 | 4 | 0.2000 | 1.0000 | 0.3333 | 1.0000 | 0.0000 | 50695.71 | 6546.1 | 5 |
| **E** | Single-Model `qwen2.5:7b` Baseline Prompt | 5 | 1 | 4 | 0.2000 | 1.0000 | 0.3333 | 1.0000 | 0.0000 | 74904.73 | 9127.3 | 5 |
| **F** | Cross-Model (Qwen + `gemma3:4b`) | 5 | 1 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.6000 | 77979.70 | 8403.4 | 3 |
| **G** | Hybrid Agentic RAG (`BM25+BGE+Reranker`) | 7 | 2 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.4286 | 1181.25 | 4321.4 | 0 |
| **H** | Multi-Agent + RAG + 1-Cycle Reflection | 7 | 2 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.4286 | 161415.30 | 9000.2 | 6 |
| **I** | Full Pipeline w/o Chief Audit (2 Cycles) | 7 | 2 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.4286 | 321352.47 | 10435.4 | 10 |
| **J** | Full Pipeline + Chief `qwen3.5:9b` (1 Cycle) | 7 | 2 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.4286 | 421198.26 | 12058.4 | 8 |
| **K** | Full Recursive 3-Cycle + Chief `qwen3.5:9b` | 7 | 2 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.4286 | 551000.84 | 12416.4 | 14 |

## 4. Empirical Conclusions
- **Why LLMs Cannot Replace Deterministic Unit/Chainage Guards:** Both standalone `qwen2.5:3b` (D) and `qwen2.5:7b` (E) scored `Precision = 0.20` (`4/4` false positives on different bridges, `12000 mm = 12.0 m`, overall vs span, and existing vs proposed chainage). Combining Python `Decimal` normalization with LangGraph reflection (F, H–K) raised Precision cleanly to `1.00` (`0` false positives) while bounding latency and CPU RAM under `12.5 GB`.
- **Full-corpus unlabelled real NHAI documents:** Still `BLOCKED` from automated Precision/Recall scoring without signed-off ground-truth annotations per project (only structural/invariant gates and deterministic proof checks are reported automatically).
