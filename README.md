<div align="center">

<img src="docs/assets/medvision-hero.jpg" alt="MedVision AI Lab — Ultrasound Tracking & Volumetric Medical Imaging Workbench" width="100%" />

# MedVision AI Lab

**A modular, browser-based medical imaging research & education workstation**  
*Ultrasound ROI tracking · Multi-planar NIfTI/DICOM review · Reproducible AI experiment pipelines*

<p>
  <img src="https://img.shields.io/badge/Python-3.12%2B-173d37?style=flat-square&logo=python&logoColor=d5eb80" alt="Python 3.12+" />
  <img src="https://img.shields.io/badge/FastAPI-0.115%2B-168b7a?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-18%20%2B%20TypeScript-173d37?style=flat-square&logo=react&logoColor=d5eb80" alt="React + TypeScript" />
  <img src="https://img.shields.io/badge/OpenCV-CSRT%20%2F%20KCF-168b7a?style=flat-square&logo=opencv&logoColor=white" alt="OpenCV CSRT/KCF" />
  <img src="https://img.shields.io/badge/PostgreSQL-SQLAlchemy%202-315e53?style=flat-square&logo=postgresql&logoColor=white" alt="PostgreSQL" />
  <img src="https://img.shields.io/badge/Purpose-Research%20%26%20Education%20Only-7c5d19?style=flat-square" alt="Research Only" />
</p>

[Screens](#-screens--ux-preview) · [High-Level Design](#-high-level-design-hld) · [Quick Start](#-quick-start) · [API Usage](#-api-usage-examples) · [Quality Checks](#-quality-checks) · [Full HLD](docs/architecture/hld.md)

</div>

---

> [!IMPORTANT]
> **Research & Educational Use Only:** MedVision AI Lab is **not** a medical device and is **not** intended for clinical diagnosis, treatment, or patient decision-making. All tracking trajectories and mock inference outputs are experimental predictions requiring expert review. Do **not** upload identifiable patient health information (PHI) to shared or unauthenticated deployments.

---

## ✨ What MedVision AI Lab Does

MedVision AI Lab pairs a **React + TypeScript** visual workbench with a **Clean-Architecture FastAPI** backend to make medical imaging experiments inspectable, reproducible, and auditable:

| Capability | Highlights | Key Endpoints / Routes |
|---|---|---|
| **Study Registry & Ingestion** | Upload MP4/AVI videos, NIfTI (`.nii`, `.nii.gz`) volumes, single-file DICOM (`.dcm`), and PNG/JPEG images with streamed size caps (`512 MiB`), sliding-window rate limits (`20/min`), allowlisted non-PHI metadata, and cascading cleanup on deletion | `POST /api/v1/studies` · `DELETE /api/v1/studies/{id}` · `/studies` |
| **Ultrasound Tracking Workbench** | Byte-range (`200`/`206`/`416`) video streaming, letterbox-aware ROI drawing in normalized `[0..1]` space, **CSRT** & **KCF** execution on a bounded worker pool, cooperative cancellation, live `requestAnimationFrame` overlay, and **immutable manual correction** with `RETRACKED` provenance | `/studies/{id}/track` · `POST /api/v1/tracking-sessions/{id}/runs` · `/events` |
| **Medical Image Review** | Server-rendered PNG slices across **axial**, **coronal**, and **sagittal** NIfTI planes, DICOM rescale + **Window Center / Width** adjustments, and still-image normalization | `GET /api/v1/studies/{id}/frames` · `/studies/{id}` |
| **AI Registry & Mock Inference** | Static, code-reviewed research use cases & model manifests, pre-inference compatibility validator, and deterministic bundled NumPy segmentation adapters (no external weights, no `pickle` / remote code execution) | `GET /api/v1/models` · `POST .../validate` · `POST .../infer` |
| **Annotations, Evaluation & Exports** | Append-only revision history (`supersedes`), pure-domain **IoU / Dice / Precision / Recall / F1** metrics against ground truth, and reproducible **CSV / JSON** trajectory exports with embedded research disclaimers | `/annotations` · `/evaluate` · `/export` |

---

## 🖥 Screens & UX Preview

Each screen follows a calm clinical-instrumentation design system with explicit research-only disclaimers and zero-PHI metadata tables. Full interactive walkthroughs are documented in **[docs/screens.md](docs/screens.md)**.

<table>
  <tr>
    <td width="50%">
      <strong>1. Overview & Live API Health (<code>/</code>)</strong><br/>
      <a href="docs/screens.md#1-overview--service-health-"><img src="docs/assets/screen-overview.svg" alt="Overview Screen" /></a>
      <sub>Live <code>/api/v1/health</code> status probe, research workflow map, and explicit safety disclaimers.</sub>
    </td>
    <td width="50%">
      <strong>2. Study Upload & Registry (<code>/studies</code>)</strong><br/>
      <a href="docs/screens.md#2-study-upload--registry-studies"><img src="docs/assets/screen-studies-registry.svg" alt="Study Registry Screen" /></a>
      <sub>XHR upload progress bar, modality selector, instant search, and modality filtering.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <strong>3. Video Tracking Workbench (<code>/studies/:id/track</code>)</strong><br/>
      <a href="docs/screens.md#3-video-tracking-workbench-studiesstudyidtrack"><img src="docs/assets/screen-tracking-workbench.svg" alt="Video Tracking Workbench Screen" /></a>
      <sub>Frame-accurate player, gold <code>RoiCanvas</code>, green <code>TrackingOverlay</code>, CSRT/KCF selection, and immutable correction history.</sub>
    </td>
    <td width="50%">
      <strong>4. Multi-Planar Viewer & AI Panel (<code>/studies/:id</code>)</strong><br/>
      <a href="docs/screens.md#4-study-detail-multi-planar-viewer--ai-experiments-studiesstudyid"><img src="docs/assets/screen-imaging-ai.svg" alt="Medical Image Viewer and AI Panel Screen" /></a>
      <sub>Axial/coronal/sagittal NIfTI slicing, CT window/level controls, compatibility checks, and segmentation masks.</sub>
    </td>
  </tr>
</table>

---

## 🏛 High-Level Design (HLD)

MedVision AI Lab is structured as a **modular monolith** with strict inward dependencies—keeping medical domain entities, normalized geometry, and evaluation math completely independent of web, ORM, and computer-vision frameworks:

![MedVision AI Lab High-Level Design](docs/assets/architecture-hld.svg)

```mermaid
flowchart LR
  API["API Layer<br/>FastAPI · Pydantic v2<br/>/api/v1/*"] --> APP["Application Layer<br/>Services · Commands · DTOs<br/>TrackingJobService Pool"]
  APP --> DOM["Domain Core (Pure Python)<br/>Entities · BoundingBox [0..1]<br/>Evaluation · Protocol Ports"]
  INF["Infrastructure Adapters<br/>SQLAlchemy 2 · LocalStorage<br/>OpenCV 5 · nibabel · pydicom"] -.implements.-> DOM
```

### How Key Subsystems Work Together

1. **Storage Separation:** Uploaded medical files and generated segmentation masks live on disk under `STORAGE_ROOT` (`studies/{id}/source.*`, `inference/{run_id}/mask.png`), guarded against path traversal and symlink escapes. PostgreSQL stores only relational study metadata, sessions, runs, and normalized observations.
2. **Background Tracking Pool:** Submitting a run (`POST .../runs`) validates the session and video study upfront, persists a `PENDING` run (`202 Accepted`), and dispatches execution to a bounded `ThreadPoolExecutor` (`2` workers, `16` queued max; overflow returns `503 TRACKING_QUEUE_FULL`). OpenCV OpenCL JIT is disabled inside tracker initialization for deterministic CPU execution.
3. **Immutable Correction Provenance:** Clicking **Correct from current frame** starts a new `TrackingRun` with `MANUAL_CORRECTION` on the anchor frame and `RETRACKED` on subsequent frames—preserving the original `AUTO_TRACKED` run unchanged for side-by-side comparison.

> Read the complete **[High-Level Design (docs/architecture/hld.md)](docs/architecture/hld.md)** for full ER diagrams, sequence diagrams, coordinate math, and scalability analysis.

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.12+** and [`uv`](https://docs.astral.sh/uv/)
- **Node.js 20+** and `npm`
- **PostgreSQL** *(optional for quick local exploration—when `DATABASE_URL` is unset, the backend boots with in-memory repositories; set `DATABASE_URL` for durable persistence across restarts)*

### 1. Start the Backend (Port `8000`)

```bash
cd backend
uv sync --locked

# Optional: enable PostgreSQL persistence
export DATABASE_URL="postgresql://postgres:postgres@localhost:5432/medvision"
uv run --locked --no-sync alembic upgrade head

# Start FastAPI server
uv run --locked --no-sync uvicorn medvision.main:app --host 127.0.0.1 --port 8000
```

> **Windows PowerShell note:** Use `$env:DATABASE_URL="..."` instead of `export`. If `uv` is shared with the root prototype environment (such as on Replit), pass `--no-sync` as noted in [docs/architecture/overview.md](docs/architecture/overview.md).

### 2. Start the Frontend (Port `5000`)

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5000
```

Open **[http://127.0.0.1:5000](http://127.0.0.1:5000)**. Vite automatically proxies all `/api/*` calls to `http://127.0.0.1:8000`.

### 3. Try the End-to-End Workflows in the Browser

1. **Ultrasound Tracking:** Navigate to **Browse studies** (`/studies`), upload the bundled sample [`us_bp.mp4`](us_bp.mp4) with modality `ULTRASOUND`, open **Open tracking workbench**, pause on a frame, drag a rectangular ROI over a vessel/structure, select **CSRT** or **KCF**, and click **Start tracking run**. Watch the green overlay track across frames, then try **Correct from current frame** to create an immutable retracked run.
2. **MRI Volumetric Review & Mock Inference:** Upload a synthetic/de-identified NIfTI MRI volume (`.nii` or `.nii.gz`) with modality `MRI`, open the study record, switch between `axial` / `coronal` / `sagittal` slices, then in **Model experiments** select `mock-mri-brain-seg`, click **Check compatibility**, and run **Run inference** to inspect the generated segmentation mask.

---

## 🔌 API Usage Examples

All endpoints are versioned under `/api/v1/` and return consistent JSON errors (`{"error": {"code", "message", "details"}}`).

<details>
<summary><strong>Expand curl examples for Upload, Tracking, Evaluation, Export & AI Inference</strong></summary>

```bash
# 1. Health check
curl http://127.0.0.1:8000/api/v1/health

# 2. Upload an ultrasound video study
STUDY_ID=$(curl -s -F "file=@us_bp.mp4" -F "modality=ULTRASOUND" \
  http://127.0.0.1:8000/api/v1/studies | python -c "import sys,json; print(json.load(sys.stdin)['id'])")

# 3. Create a tracking session and launch a CSRT run
SESSION_ID=$(curl -s -X POST "http://127.0.0.1:8000/api/v1/studies/${STUDY_ID}/tracking-sessions" \
  | python -c "import sys,json; print(json.load(sys.stdin)['id'])")

RUN_ID=$(curl -s -X POST "http://127.0.0.1:8000/api/v1/tracking-sessions/${SESSION_ID}/runs" \
  -H "Content-Type: application/json" \
  -d '{"tracker_name":"CSRT","start_frame":0,"initial_bounding_box":{"x":0.35,"y":0.35,"width":0.25,"height":0.25}}' \
  | python -c "import sys,json; print(json.load(sys.stdin)['id'])")

# 4. Poll run status or export results (CSV / JSON)
curl "http://127.0.0.1:8000/api/v1/tracking-runs/${RUN_ID}"
curl "http://127.0.0.1:8000/api/v1/tracking-runs/${RUN_ID}/export?export_format=json"

# 5. Validate compatibility & run deterministic MRI mock inference
curl -X POST "http://127.0.0.1:8000/api/v1/models/mock-mri-brain-seg/validate" \
  -H "Content-Type: application/json" -d "{\"study_id\":\"${MRI_STUDY_ID}\"}"

curl -X POST "http://127.0.0.1:8000/api/v1/models/mock-mri-brain-seg/infer" \
  -H "Content-Type: application/json" -d "{\"study_id\":\"${MRI_STUDY_ID}\"}"
```

</details>

---

## 🧪 Quality Checks

```bash
# Backend static analysis & test suite
cd backend
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy src
uv run --locked pytest -ra

# Frontend lint, unit/component tests & production build
cd ../frontend
npm run lint
npm run test
npm run build
```

---

## 📁 Project Structure & Reference Prototype

```text
├── backend/
│   ├── src/medvision/
│   │   ├── api/            # FastAPI /api/v1 routers, schemas, dependencies
│   │   ├── application/    # Use-case services, job pool, static AI registry
│   │   ├── domain/         # Pure entities, BoundingBox, evaluation, ports
│   │   └── infrastructure/ # SQLAlchemy 2, LocalStorage, OpenCV, nibabel/pydicom
│   ├── migrations/         # Alembic PostgreSQL schema migrations
│   └── tests/              # Unit, integration, and API tests
├── frontend/
│   └── src/                # React 18, TypeScript, TanStack Query, Tailwind CSS
├── docs/
│   ├── assets/             # Hero banner, HLD diagram, and screen architecture SVGs
│   ├── architecture/       # HLD, overview, phase specs & status
│   ├── adr/                # Architecture Decision Records
│   └── screens.md          # Visual screen-by-screen UI guide
└── object_tracker.py       # Legacy desktop prototype (retained as reference only)
```

<details>
<summary><strong>Legacy Desktop Prototype Usage (root scripts)</strong></summary>

The root-level Python scripts (`object_tracker.py`, `app.py`, etc.) and sample media (`us_bp.mp4`, `race.mp4`, `mri_case1_t1c.nii`) are retained as imported reference material and are **not** loaded by the FastAPI server:

```bash
python object_tracker.py --video us_bp.mp4 --tracker csrt --slow 1
```

Keyboard controls: `s` select ROI · `n`/`p` next/previous frame · `Enter`/`Space` play · `x` pause · `i`/`d` speed · `t`/`y` switch tracker · `c` cancel · `q` quit.

</details>

---

## ⚠ Current Scope & Known Limitations

- **Authentication & PHI:** No authentication or ownership enforcement is implemented yet—suitable for local or single-tenant synthetic/de-identified research only. DICOM PHI review happens via tag allowlisting at upload; raw pixel data is not scrubbed.
- **In-Process State:** Background tracking jobs live in an in-process `ThreadPoolExecutor` (restarts interrupt active jobs while keeping last persisted snapshots); `InferenceService` runs and `AnnotationService` records are stored in memory.
- **CT Workflow Scope:** `mock-ct-lung-candidates` validates and reports incompatibility on DICOM CT and executes deterministic mock candidate detection on NIfTI CT volumes only.

---

## 📚 Further Reading

- **[High-Level Design (HLD)](docs/architecture/hld.md)** — Full component topology, ER schema, sequence diagrams, and security/scalability analysis
- **[Screen Guide & UI Architecture](docs/screens.md)** — Annotated views of all four browser routes
- **[Architecture Overview](docs/architecture/overview.md)** — Clean architecture dependency contract
- **[Phases 10–25 Status](docs/architecture/phases-10-25-status.md)** — Detailed delivery log and known limitations
- **[ADR 001](docs/adr/0001-foundation.md)** — Separation of imported desktop prototype from the web application
