# Performance Report

- Historical warm fast audit: 6.986 s (documented report).
- V5 live fast audit: 6.752 s.
- 25 pages, 1,142 facts compared, 13 findings, 0 model calls.
- Peak RAM: 10,355.3 MB.
- Extraction, OCR, RAG, reflection, report and Chief durations were not separately persisted for this run.
- A speedup claim is not made because the records are not an identical cold-cache-to-cold-cache controlled pair.

## Frozen pair verification

- Both pair runs completed with `PARTIAL` status.
- Original pair: 1,433 facts compared, 21 findings.
- Synthetic pair: 1,430 facts compared, 21 findings.
- Stage durations were not independently persisted by the private script.
