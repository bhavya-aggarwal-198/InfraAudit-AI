# V5 Performance and Resource Report

## Live measured fast audit

- Documents: 2
- Pages: 25
- Terminal status: `PARTIAL`
- Wall clock: 6.752 s
- Facts compared: 1,142
- Findings: 13
- Unresolved: 4
- Ollama model calls: 0 in fast mode
- Peak system RAM record: 10,355.3 MB
- Cache disabled: controlled live run
- Unsupported checks: 0

## Live model smoke

The following model endpoints each returned HTTP 200 under JSON chat smoke tests:

- `qwen2.5:3b`
- `qwen2.5:7b`
- `qwen3.5:9b`
- `gemma3:4b`
- `qwen2.5vl:3b`
- `granite3.2-vision:2b`

A successful HTTP response proves endpoint availability and basic structured text capability only. It is not proof of engineering accuracy or vision capability.

## Bottleneck limitations

- No complete cold-cache versus warm-cache Deep audit comparison is claimed.
- No stage-level end-to-end extraction profiler was implemented in this pass.
- Live full-document vision and real Chief/reflective adjudication were not run in a controlled repeat.
- The 9B model smoke returned HTTP 200 but empty content in one earlier text smoke, so its structured adjudication remains limited by measured evidence.

## Implemented changes

- Median and shoulder quantity types are excluded from generic MAD analysis.
- Vision requests retain a five-minute Ollama keep-alive.
- Internal TCS width comparisons now include component and side scope.
- Backend terminal statuses now include `AUDITED`, `PARTIAL`, `UNSUPPORTED`, and `FAILED` contract vocabulary.
