# Implementation Changelog — Final Improvement Cycle

## Corrections

- Chief Auditor `REJECT_FINDING` decisions now reject candidate findings in the final evidence gate regardless of deterministic check presence.
- Document upload API now reads in bounded chunks and applies `MAX_UPLOAD_SIZE_MB` before/while ingesting, rather than loading an unbounded body first.
- Revision selection now has a natural revision key and is used by synchronous and background audit execution.
- Frontend project refresh now ignores stale responses and clears project-specific state after the latest request fails.
- Remaining frontend exception catch blocks now use the correct `err.message` variable.
- Live telemetry polling now includes QUEUED and PROCESSING audits.
- `PROCESSING` and `QUEUED` are included in the frontend running-audit state.

## Verification

- Backend suite remained green at 64 tests.
- Frontend suite remained green at 8 tests.
- Production frontend build passed.
- Python lint passed.
- Live backend and frontend servers started successfully.
- One real background demo audit completed with 4 findings.
