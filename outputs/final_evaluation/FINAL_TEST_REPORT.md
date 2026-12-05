# InfraAudit-AI Final Test Report

## Evidence summary

- Code branch: `v5/universal-engineering-intelligence`
- HEAD: `a1ba5e9`
- Backend: 68/68 passed in 83.69 s
- Proof/generalization: 29/29 passed in 52.85 s
- Frontend: 8/8 passed
- Ruff: passed
- Production frontend build: passed
- Real model smoke: 6/6 HTTP 200
- Live real-pair audit: 25 pages, 1,142 comparisons, 13 findings, 4 unresolved, 6.752 s, 10,355.3 MB peak

No real-world precision/recall is reported without independent ground truth.

## NH-753B frozen pair rerun

- Original schedule + original drawing: PARTIAL, 1,433 facts compared, 21 findings.
- Original schedule + synthetic drawing: PARTIAL, 1,430 facts compared, 21 findings.
- Private run log: `outputs/final_evaluation/nh753b_pair_verification.log`.
