# MedVision AI Lab

A browser-based foundation for a medical-imaging **research and education** workstation. This project is **not intended for clinical diagnosis**. Model predictions, when implemented in later phases, must be treated as experimental outputs requiring expert review.

## Current phase: end-to-end research platform

MedVision AI Lab now covers the complete research workflow in the browser and API:

- **Study management** — upload MP4/AVI video, NIfTI volumes, single-file DICOM, and PNG/JPEG images with a declared modality (`POST /api/v1/studies`, or the upload panel on the studies page). Uploaded files are size-limited (`MAX_UPLOAD_BYTES`, default 512 MiB) and uploads are rate-limited per client (`UPLOAD_RATE_PER_MINUTE`, default 20). Studies can be deleted with stored-media cleanup.
- **Video tracking workbench** (`/studies/{id}/track`) — play/pause/seek with frame-accurate display, letterbox-aligned ROI drawing, CSRT/KCF runs on a bounded background worker pool, live progress, cooperative cancellation, and immutable correction runs that retrack from a corrected frame with `RETRACKED` provenance while preserving the original run's history.
- **Medical imaging viewers** — NIfTI slice rendering in axial/coronal/sagittal planes, DICOM display with rescale + window/level, and still-image rendering, all served as PNG frames from `GET /api/v1/studies/{id}/frames`.
- **AI research registry** — research use cases (`GET /api/v1/use-cases`) and model manifests (`GET /api/v1/models`) with a compatibility validator (`POST /api/v1/models/{id}/validate`) that returns actionable incompatibility reasons before any inference.
- **Deterministic mock inference** — `POST /api/v1/models/{id}/infer` runs bundled, reproducible adapters (no external weights, no remote code execution) that produce segmentation masks stored outside the database and viewable via `GET /api/v1/inference-runs/{id}/mask`.
- **Human-in-the-loop annotations** — append-only annotation records with supersession-based revision history (`/api/v1/studies/{id}/annotations`).
- **Evaluation** — IoU, Dice, precision/recall/F1 against supplied ground truth (`POST /api/v1/tracking-runs/{id}/evaluate`).
- **Exports** — tracking observations as CSV or JSON with a reproducibility manifest and research disclaimer (`GET /api/v1/tracking-runs/{id}/export`).

### Research-use disclaimers

All model outputs are experimental research predictions requiring expert review. Mock inference adapters are deterministic teaching tools, not clinical models. Single-file DICOM support is not full DICOM-series support. Nothing in this platform is a medical device or suitable for diagnosis.

### Not implemented yet

Background tracking jobs die with the process: runs interrupted by a restart stay in their last persisted state and require re-submission (documented limitation of the in-process executor). Inference history is in-memory and resets on restart. CT inference currently validates and reports reasons but only executes on NIfTI inputs. There is no authentication/authorization yet — do not upload private health data to a shared deployment. DICOM PHI review happens at upload metadata extraction (allowlisted technical fields), not full pixel-data scrubbing.

## Run on Replit

The configured workflows start the FastAPI backend on port 8000 and the Vite frontend on port 5000. Open the web preview to view the frontend. Its `/api` requests proxy to the backend.

Frontend setup from the repository root:

```sh
cd frontend && npm ci
```

In Replit, Python dependencies are managed from the project manifests. The Python package environment is shared with the imported root prototype, so use `uv run --locked --no-sync` rather than `uv sync` there; a sync from the backend can remove packages used only by the prototype. Outside Replit, use `uv sync --locked` in an isolated backend environment.

In separate terminals:

```sh
cd backend && uv run --locked --no-sync uvicorn medvision.main:app --host 0.0.0.0 --port 8000
cd frontend && npm run dev -- --host 0.0.0.0 --port 5000
```

`DATABASE_URL` must point to PostgreSQL. Apply the development migration with `cd backend && uv run --locked --no-sync alembic upgrade head` before using study endpoints. The Replit post-merge setup does this for development; Publish manages the production schema. Check API health at `GET /api/v1/health`.

## Checks

```sh
cd backend
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy src
uv run --locked pytest

cd ../frontend
npm run lint
npm run test
npm run build
```

## Imported prototype

The root-level Python files and sample videos are the original imported research prototype, **not** the browser application. Its original usage is:

```sh
python object_tracker.py --video us_bp.mp4 --tracker csrt --slow 1
```

Keys in the prototype: `s` select region, `n`/`p` next/previous frame after pausing, `q` quit, `c` cancel selector, Enter/Space play, `x` pause, `i`/`d` adjust speed, `t`/`y` change tracker.

See [architecture](docs/architecture/overview.md) and [ADR 001](docs/adr/0001-foundation.md).