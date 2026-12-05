# Document-wise Results

## Live audited pair

- 25 pages processed
- Pipelines: consistency, geometry, completeness, compliance, anomaly
- All five pipelines executed
- 1,142 facts compared
- 13 findings
- 1 Critical, 7 Major, 0 Minor, 5 Advisory as counted from the persisted live finding summary
- 4 unresolved
- 0 model calls
- Terminal status: `PARTIAL`
- Audit ID: `ba66a397-96d9-4a24-b657-41a69281660a`

No independent real-document ground truth exists; precision, recall and F1 are NOT MEASURABLE.

## Frozen NH-753B pair verification

- Original schedule + original drawing: `PARTIAL`, 1,433 facts compared, 21 findings.
- Original schedule + synthetic drawing: `PARTIAL`, 1,430 facts compared, 21 findings.
- Executed in bounded local verification script: `data_private/verify_gates.py`.
- Full log: `outputs/final_evaluation/nh753b_pair_verification.log`.
- Findings include source-linked TCS and Trust-Gate observations; they are not independently confirmed engineering defects.
