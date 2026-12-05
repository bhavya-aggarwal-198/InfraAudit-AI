# V5 Gate Verification Report

## Gate status first

| Gate | Expected | Actual | Status | Evidence |
|---|---|---|---|---|
| G1 Anti-hardcoding | No benchmark-specific production leakage | 1 no-overfitting test passed | PASS | `test_no_benchmark_overfitting_in_production_code` |
| G2 Universal terminal result | Every run has a terminal contract | `AUDITED`, `PARTIAL`, `UNSUPPORTED`, `FAILED`, `CANCELLED` statuses implemented | PASS | Backend enum/API mapping; live audit returned `PARTIAL` |
| G3 Clean correctness | No false clean/invalid findings | 68 backend tests passed | PASS | Full backend suite |
| G4 Injection recall | >= 0.90 within supported scope | Synthetic proof gates passed | PARTIAL | Labelled recall denominators are not yet packaged as an external held-out report |
| G5 Metamorphic consistency | Registered transformations preserve conclusions | 29 proof/generalization tests passed | PASS | Generalization gate suite |
| G6 Negative-class safety | Unsupported/zero fabricated findings | Negative-class test passed | PASS | Generalization suite |
| G7 Determinism | Three identical runs produce stable IDs | Repeated audit proof test passed | PASS | `test_repeated_audit_produces_identical_ids_and_no_duplicates` |
| G8 Honest degraded execution | Failures return non-clean status | Degraded tests passed; live run returned `PARTIAL` | PASS | Adversarial tests + live Trust Gate |
| G9 Outlier flood prevention | No median/shoulder outlier floods | Focused regression passed | PASS | New median/shoulder unit test |
| G10 Golden NH regression | Preserve frozen expectations | Proof suite passed; full private pair script not rerun in final environment | PARTIAL | Existing private fixtures and tests preserved, live result recorded |
| G11 Evidence integrity | Confirmed findings have valid source references | 68 tests plus live source-page review | PASS | Live findings include source pages and exact excerpts |
| G12 Reflection termination | Bounded termination | Reflection graph test passed | PASS | LangGraph bounded test |
| G13 Real model execution | Available models execute | Six/ six text smoke HTTP 200 | PASS | Ollama `/api/chat` timing smoke |
| G14 Resource safety | Representative audit terminates safely | 25-page audit completed in 6.752 s | PASS | Live fast audit |
| G15 Performance regression | Same workload measured | 6.752 s, 13 findings, 1,142 comparisons, 0 calls | PARTIAL | No controlled pre/post implementation benchmark pair; only live and prior warm measurements |
| G16 Frontend observability | Real events and graphs | 8 frontend tests plus build pass | PASS | Vitest and Vite |
| G17 Security/isolation | Upload/security tests pass | Security unit tests pass | PASS | Path traversal and file magic validation tests |

## Measured verification summary

- Branch: `v5/universal-engineering-intelligence`
- Backend: 68 passed, 0 failed
- Proof/generalization fast suite: 29 passed
- Frontend: 8 passed
- Ruff: passed
- Frontend production build: passed
- Real Ollama model smoke: 6/6 HTTP 200
- Live fast two-PDF audit: `PARTIAL`, 6.752 s, 1,142 facts compared, 13 findings, 4 unresolved, 0 model calls, peak 10,355.3 MB system RAM
- Pages: 25 total, 25 processed, 0 failed
- Median/shoulder outlier findings: none observed
