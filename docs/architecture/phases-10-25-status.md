# Phases 10-25 — Implementation Status

## Delivered and tested

### Phase 10 — Manual correction & immutable retracking
- `StartTrackingService` marks automatic observations of a correction run as
  `RETRACKED`; the original run is never modified.
- Workbench supports "correct from current frame": drawing a new ROI arms a
  correction run with `MANUAL_CORRECTION` provenance, and the run list
  compares original vs corrected trajectories.

### Phase 11 — Study upload & management UI
- Upload panel with modality selection and XHR progress.
- `DELETE /api/v1/studies/{id}` removes the record and stored media.
- Delete workflow with confirmation on the study detail page.

### Phase 12 — Background tracking jobs
- `TrackingJobService` runs tracking on a bounded `ThreadPoolExecutor`
  (default 2 workers, 16 queued jobs; queue-full raises a domain error).
- `POST .../runs` returns `202` with a PENDING run; failures before run
  creation (e.g. unsupported tracker) are persisted as FAILED runs.
- Progress snapshots are saved after every frame.

### Phase 13 — SSE progress & cancellation
- `GET /api/v1/tracking-runs/{id}/events` streams run snapshots (250 ms
  cadence) until a terminal state.
- `POST /api/v1/tracking-runs/{id}/cancel` cooperatively cancels between
  frames; partial history is preserved with status CANCELLED.

### Phase 14 — Medical imaging viewers
- `GET /api/v1/studies/{id}/frames` renders NIfTI slices (axial/coronal/
  sagittal), DICOM (rescale + window/level), and still images as PNG with
  frame-count/dimension headers.
- Frontend viewer with plane switching, slice slider, CT window/level.

### Phase 15/16 — AI use-case & model registries
- Static, code-reviewed registries: three research use cases and two
  deterministic mock model manifests with full metadata.

### Phase 17 — Compatibility validator
- Validates modality, dimensionality, study type, and model status before
  inference; returns actionable reasons.

### Phase 18 — Pluggable inference adapters
- Deterministic bundled adapters only. No external weights, no
  `trust_remote_code`, no pickle execution — the security posture forbids
  arbitrary model code by default. Real ONNX/PyTorch adapters remain future
  work pending a separate security review.

### Phase 19 — MRI segmentation research workflow
- End-to-end: upload NIfTI → validate model → run inference → mask stored
  outside the DB → mask rendered in the study detail AI panel.

### Phase 20 — Lung CT research workflow (partial)
- CT use case + model manifest + validator with Hounsfield-window
  preprocessing profile. Inference execution currently handles NIfTI
  volumes only; DICOM CT inference reports incompatibility reasons.

### Phase 21 — Human-in-the-loop annotations
- Append-only annotation records with supersession audit trail
  (`/api/v1/studies/{id}/annotations`).

### Phase 22 — Experiment evaluation
- Pure domain metrics: IoU, Dice, precision/recall/F1 with configurable
  IoU threshold, exposed at `POST /api/v1/tracking-runs/{id}/evaluate`.

### Phase 23 — Exports
- CSV and JSON exports with reproducibility manifest and research
  disclaimer (`GET /api/v1/tracking-runs/{id}/export`).

### Phase 24 — Security & operational hardening
- Upload size limit (streamed enforcement, 413).
- Per-client sliding-window upload rate limit (429).
- Error envelopes sanitized; no patient identifiers in logs; stored media
  served with `Cache-Control: private, no-store` and `X-Content-Type-Options: nosniff`.

### Phase 25 — Portfolio readiness
- This document, README overhaul, and verified end-to-end flows.

## Known limitations

- In-process job executor: restarts interrupt RUNNING/PENDING runs (their
  last persisted state remains queryable); no durable requeue exists yet.
- Inference history is in-memory (resets on restart).
- No authentication/authorization — single-tenant research deployments only.
- DICOM pixel-data PHI is not scrubbed; metadata is allowlisted at extraction.
- Rate limiting is per-process, not distributed.
- CT DICOM inference is validator-only in this phase.
