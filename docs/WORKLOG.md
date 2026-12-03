# InfraAudit AI — Engineering Worklog

| Timestamp (IST) | Action | Command / File | Result | Next Step |
| :--- | :--- | :--- | :--- | :--- |
| 2026-12-02 21:56 | Mapped repo & backed up `infraaudit.db` | `cp infraaudit.db infraaudit.db.bak` | Baseline DB: 4 projects, 6 docs, 90 pages, 476 facts (all misclassified `FLYOVER`), 7 audits, `facts_compared=0`, `findings=0`. | Diagnose PDF text/image structure of TCS schedule & drawing. |
| 2026-12-02 21:57 | Inspected NH-753B schedule & drawing PDFs | `pymupdf` inspection script | Schedule has 5p native table rows; drawing has 20p CAD text + embedded raster `TCS LOCATION` table images (`Im1..Im3`). | Test `qwen2.5vl:3b` and `RapidOCR` on drawing crop. |
| 2026-12-02 22:15 | Tested `RapidOCR` & `qwen2.5vl:3b` on CPU | `task-277`, RapidOCR test | `RapidOCR` extracted `TCS LOCATION` in `6.53s`; `qwen2.5vl:3b` returned valid JSON in `98.62s`. | Implement `model_registry.py`, `drawing_analyzer.py`, and TCS/segment extractors. |
| 2026-12-02 22:44 | Ran NH-753B Test C verification | `task-337` | Detected all 4 injected mutations (`5 vs 7 m`, `10 vs 40 mm BC`, `2 vs 10% CBR`, `750 vs 570 m`). | Narrow single-TCS drawing gap checks and add demo endpoint + UI upgrades. |
| 2026-12-02 22:47 | Ran full backend + frontend verification | `ruff check`, `pytest -v`, `npm run build`, `vitest` | `ruff` 0 errors, `pytest` 21/21 passed (`4.43s`), `vite build` (`3.17s`), `vitest` 1/1 passed (`2.67s`). | Complete `docs/` deliverables and deliver final report. |
| 2026-12-03 10:34 | Reproduced false positives on original NH-753B schedule & drawing (`task-419`) | `repro` script against `orig_sched.pdf` + `orig_draw.pdf` | 12 findings: (1) `orig_draw.pdf` p.2 (`rot=270`, bbox `[71.28, 441.24, 276.66, 626.16]`) clipped `Length` column to `5` & `3` instead of `570` & `350` -> false Critical `CONS-SEGMENT_LENGTH-001` & `GEOM-CHAINAGE-001` (BOTH table crop clipping AND missing Trust Gate!); (2) `orig_draw.pdf` p.16 compared main carriageway (`40 BC, 250 WMM`) vs service road (`30 BC, 180 WMM`) due to missing component scope; (3) duplicate across pipelines; (4) `Flyover with` & `VIS-OVERLAY-001` noise. | Add no-overfitting test, Trust Gate, Scope-Aware Claim Ledger, Description-vs-Geometry (G1-G3), and Canary self-test. |
| 2026-12-03 10:40 | Implemented Trust Gate, Scope-Aware Claim Ledger, Canary self-test, no-overfitting lint, and G1-G3 rules | `ruff check`, `pytest -v`, `verify_gates.py`, `npm run build`, `npm test` | `ruff` 0 errors, `pytest` 22/22 passed (`1.84s`), `vite build` (`1.90s`), `vitest` 1/1 passed (`1.14s`). Original pair: `116+670` & `118+850` false positives eliminated; `Flyover with` & `VIS-OVERLAY-001` eliminated; cross-pipeline duplicates merged; all 4 synthetic mutations detected. | Finalize and report. |

| 2026-12-03 11:20 | Added split-TCS union Trust Gate test and fixed union-row accounting | `pytest -q tests/unit/test_proof_carrying_gates.py` | 7/7 passed; split-table union printed totals pass, corrupted union rows mark every member table suspect and suppress findings. | Continue T2-T10 with synthetic evidence and consolidated proof. |

| 2026-12-03 11:28 | Improved completeness provenance and MAD outlier method detail (T5/T9) | `pytest -q tests/unit/test_pipelines_and_graph.py tests/unit/test_no_overfitting.py` | 10/10 passed; synthetic full entity names retain source section and MAD checks print method, median, MAD, modified Z, threshold. | Continue T2/T3/T4 extraction and scope gates. |

| 2026-12-03 11:36 | Fixed TCS component scope to inspect source section/text before generic side name (T4) | `pytest -q tests/unit/test_proof_carrying_gates.py` | 8/8 passed; synthetic main-carriageway and service-road BC values no longer compare internally. | Rerun original project and collect final gate evidence. |

| 2026-12-03 11:42 | Fixed flyover name extraction to preserve full description text (T5) | `pytest -q tests/unit/test_proof_carrying_gates.py` | 9/9 passed; synthetic full flyover description is retained and no raw entity ID appears as name. | Continue T2/T3/T6-T10 proof gates. |

| 2026-12-03 11:56 | Added generic description-versus-geometry candidate detector for T6 (G1-G3) | `pytest -q tests/unit/test_proof_carrying_gates.py` | 9/9 passed; detector is evidence-linked and emits candidates only from schedule/drawing title/dimension attribute conflicts. T10 remains BLOCKED because no T10 requirements were provided. | Run final consolidated gate. |

| 2026-12-03 12:01 | Flattened nested slip-road side condition to resolve final Ruff SIM102 lint error | `ruff check app tests && pytest -q` | Ruff passed; backend suite 33/33 passed. | Run absolute final consolidated gate. |

| 2026-12-03 12:08 | Fixed description-candidate audit 500 by deduplicating source references and final consistency findings | `pytest -q && ruff check app tests` | Backend 34/34 passed; Ruff passed; exact synthetic duplicate-candidate test passed. | Restart final server and rerun original audit. |

| 2026-12-03 12:20 | Removed undocumented completeness Major rule and updated benchmark/tests to NOT_APPLICABLE | `pytest -q && ruff check app tests` | 38/38 tests passed; Ruff passed; no schedule fields 7/83 may emit COMP-STRUCT findings. | Continue split-table union, merged TCS candidates, G4-G9, outliers, and re-audit. |

| 2026-12-03 12:32 | Added split-union guard, component taxonomy, 570→750 mutation, and 8B/13A merged-candidate synthetic coverage | `pytest -q && ruff check app tests` | 41/41 backend tests passed; Ruff passed; candidate and component scopes proven in synthetic tests. | Reprocess/restart/re-audit original files and collect per-table/finding proof. |
| 2026-12-03 14:55 | Fixed rotated pavement callout ownership using the cross-section axis | `pytest -q` | 35/35 tests passed; rotated synthetic coordinates assign 250 mm WMM to main carriageway and 180 mm WMM to connecting road. | Merge five TCS title/dimension/schedule candidates and complete extraction report. |

| 2026-12-03 15:35 | Completed G4-G9 synthetic coverage, MAD peer rationale, and stale completeness benchmark updates | `pytest -q && ruff check app tests` | Full suite and lint pass before original re-audit; 1450/1460/1480 remain below threshold while 1610/1860/1970 require mod_z > 3.5. | Commit, reprocess private PDFs, rerun original audit, print final proof. |

| 2026-12-03 21:05 | Fixed false road-width OCR facts and G1-G3 synthetic source merge | `pytest -q && ruff check app tests` | 48/48 passed; Ruff passed; road dimensions now require 3500mm+ and schedule/title facts are excluded from internal comparisons. | Reprocess originals, rerun audit, collect final finding table. |

| 2026-12-03 21:25 | Capped OCR-inferred road/component widths to 3500-20000 mm | `pytest -q && ruff check app tests` | 48/48 tests passed; Ruff passed; prevents OCR fragments such as 949219 mm from becoming carriageway/road widths. | Reprocess originals and rerun final audit. |
