# Known Issues

## Critical

- Authentication and authorization are absent.
- Audit cancellation only updates status; it does not terminate worker or model inference immediately.
- Repeated findings are merged across audits, which can overwrite audit-specific identity.

## High

- Latest revision selection now uses revision numbers plus created time, but explicit supersession metadata is not persisted.
- Bundled standards are declarative summaries, not cryptographically authentic publication copies.
- G4-G9 consistency rules contain narrow text heuristics and may be advisory rather than confirmed defects.
- `/projects/demo` remains environment-capable and should not be enabled in a public deployment.

## Medium

- SSE emitter sequence state may reset after process/emitter recreation.
- Event persistence errors are currently swallowed.
- PDF evidence coordinate rendering needs browser-level geometry verification for rotations.
- Frontend chart pipeline status conflates skipped pipelines with queued state.
- Frontend project refresh races are guarded, but direct object routes still lack authorization.

## Verification limitations

- Real vision-image inference was not fully benchmarked.
- No real-world labelled holdout accuracy metrics are available.
- No external standards corpus or expert-approved ground truth was used.
