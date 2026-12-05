# InfraAudit-AI Performance Verification

## Baseline Deep Audit

- Project: real NH-753B two-document project (`9e4786cc-5c33-4cb5-b835-5b5e458b52ef`)
- Documents: 25 pages total in the two uploaded PDFs
- Audit: Deep, LLM enabled, cold-cache-disabled benchmark
- Stored duration: 2 h 36 m 53 s
- Started: 2026-12-05 12:58:52
- Completed: 2026-12-05 15:35:45
- Model calls: 379
- Facts compared: 1,532
- Findings: 43
- Unresolved findings: 42
- Peak RAM recorded: 14,834.9 MB
- The run produced 379 model calls; 34 anomaly candidates were not the appropriate scope for LLM reflection, and all 43 persisted candidates participated in costly graph fan-out.

## Post-Change Warm Fast Audit

- Project: the same real NH-753B two-document project
- Audit: Fast, LLM disabled, warm application/cache state
- Duration: 6.986 s
- Facts compared: 1,532
- Findings: 43
- Model calls: 0
- Peak RAM recorded: 8,884.8 MB
- CPU sample: 26.5%
- RAM: 56.0%
- Swap: 0.0%

The Fast result preserves the same measured candidate/findings count and facts coverage as the baseline Deep run. It is not a controlled cold-cache-to-cold-cache accuracy comparison; it establishes Fast warm behavior only.

## Measured Bottleneck Analysis

1. Ollama CPU inference and model switching dominate Deep execution.
2. Reflection fan-out was proportional to candidate count rather than genuine ambiguity.
3. Anomaly candidates, which are deterministic statistical observations, were incorrectly eligible for expensive independent model and revision work.
4. RAG retrievers were recreated in graph stages.
5. Ollama calls used `keep_alive=0` by default.

## Implemented Performance Changes

- Ollama default keep-alive changed from 0 to 300 seconds.
- A process-level standards retriever cache was added.
- Graph stages now reuse the cached retriever.
- A deterministic ambiguity gate excludes anomaly, completeness, and vision candidates from semantic LLM challenger, critic, revision, and Chief calls.
- The Chief Auditor loop is bounded to 12 genuinely ambiguous LLM candidates.
- The final deterministic evidence gate remains independent of LLM approval.
- The frontend orchestration view shows cumulative measured trace duration, cache-hit count, and the slowest recorded agent step.

## Regression Verification

- Backend: 65 tests passed.
- Frontend: 8 tests passed across 2 test files.
- Production frontend build passed.
- Targeted graph/reflection suite: 23 tests passed.
- Ruff lint passed.

## Remaining Verification

- An optimized warm Deep audit was started, but had not reached a terminal status in the available execution window and is reported as RUNNING rather than completed.
- No unsupported/accuracy claim is made until optimized findings are compared against the baseline finding set and reviewed evidence-by-evidence.
- Cold cache versus warm cache Deep timings require a separate repeat after the running audit reaches completion or is safely cancelled.
