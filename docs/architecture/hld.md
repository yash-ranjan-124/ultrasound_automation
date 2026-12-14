# MedVision AI Lab — High-Level Design (HLD)

> [!IMPORTANT]
> **Research & Education Only:** MedVision AI Lab is a research and educational workstation. It is **not** a medical device, does not assert clinical diagnoses, and requires expert review of all experimental predictions.

---

## 1. Architectural Style & Core Principles

MedVision AI Lab is built as a **modular monolith** following **Clean / Hexagonal Architecture** (`api → application → domain ← infrastructure`) paired with a **React + TypeScript SPA** communicating over a versioned `/api/v1/` REST + SSE boundary.

![MedVision AI Lab High-Level Design Architecture](../assets/architecture-hld.svg)

### Dependency Rules

| Layer | Package | Responsibility | Allowed Imports |
|---|---|---|---|
| **Domain** | `medvision.domain` | Immutable entities (`ImagingStudy`, `TrackingSession`, `TrackingRun`, `FrameObservation`, `StudyAnnotation`, `ModelManifest`), normalized `BoundingBox` (`[0..1]`), evaluation metrics (`iou`, `dice`, `precision`, `recall`, `f1`), domain exceptions, and `Protocol` ports | Python stdlib only (**zero** FastAPI, Pydantic, SQLAlchemy, OpenCV, Pillow, or NumPy imports) |
| **Application** | `medvision.application` | Use-case services (`CreateStudyService`, `DeleteStudyService`, `TrackingJobService`, `StartTrackingService`, `RenderStudyImageService`, `InferenceService`, `AnnotationService`), commands, DTOs, static AI registries | `domain` (+ imaging libs in `InferenceService` mock adapter) |
| **API** | `medvision.api` | FastAPI routers under `/api/v1/`, Pydantic v2 request/response schemas, upload spooling, rate-limit check, exception-to-JSON error envelope mapping | `application`, `domain`, FastAPI/Pydantic |
| **Infrastructure** | `medvision.infrastructure` | Adapters implementing domain ports: SQLAlchemy 2 + `psycopg` repositories, in-memory fallback repositories, `LocalFileStorageAdapter`, `OpenCVVideoReader`, `OpenCVCSRTTracker` / `OpenCVKCFTracker`, `LocalStudyMetadataReader`, `PillowMedicalImageRenderer`, `SlidingWindowRateLimiter` | `domain`, external libraries (`sqlalchemy`, `cv2`, `nibabel`, `pydicom`, `PIL`) |

```mermaid
flowchart LR
  subgraph Client["Browser SPA (React 18 + Vite)"]
    UI["Pages & Workbenches<br/>Overview · Studies · Detail · Track"]
    TQ["TanStack Query + Fetch / XHR"]
    UI --> TQ
  end

  subgraph API["API Layer (/api/v1)"]
    R["FastAPI Routers<br/>studies · video · frames · tracking · ai · annotations · health"]
    ERR["Sanitized JSON Error Envelopes"]
  end

  subgraph App["Application Layer"]
    S["Study, Viewer, AI & Annotation Services"]
    POOL["TrackingJobService<br/>ThreadPoolExecutor (2 workers, 16 queue)"]
  end

  subgraph Domain["Domain Core (Pure Python)"]
    ENT["Entities & Value Objects<br/>BoundingBox [0..1] · Evaluation Metrics"]
    PORTS["Inward Protocol Ports"]
  end

  subgraph Infra["Infrastructure Adapters"]
    PG["SqlAlchemy*Repository<br/>(PostgreSQL / In-Memory Fallback)"]
    FS["LocalFileStorageAdapter<br/>(STORAGE_ROOT)"]
    CV["OpenCV 5.0<br/>VideoReader + CSRT/KCF (OpenCL off)"]
    IMG["nibabel · pydicom · Pillow"]
  end

  TQ -->|/api/v1/*| R
  R --> S
  R --> POOL
  S --> ENT
  S --> PORTS
  POOL --> ENT
  POOL --> PORTS
  PG -.implements.-> PORTS
  FS -.implements.-> PORTS
  CV -.implements.-> PORTS
  IMG -.implements.-> PORTS
```

---

## 2. Data Model & Persistence Architecture

Large binary medical files (MP4/AVI videos, NIfTI volumes, DICOM files, PNG/JPEG images, and generated segmentation masks) are **never stored inside PostgreSQL**. PostgreSQL holds relational metadata, tracking sessions, runs, and frame observations, while binaries reside under `STORAGE_ROOT` keyed by generated UUIDs.

```mermaid
erDiagram
  MEDVISION_STUDIES ||--o{ MEDVISION_TRACKING_SESSIONS : "has sessions (CASCADE)"
  MEDVISION_TRACKING_SESSIONS ||--o{ MEDVISION_TRACKING_RUNS : "contains runs (CASCADE)"
  MEDVISION_TRACKING_RUNS ||--o{ MEDVISION_FRAME_OBSERVATIONS : "records frames (CASCADE)"

  MEDVISION_STUDIES {
    uuid id PK
    text filename
    varchar study_type "VIDEO | DICOM | NIFTI | IMAGE"
    varchar modality "ULTRASOUND | MRI | CT | XRAY | UNKNOWN"
    text storage_key UK "studies/{study_id}/source.*"
    timestamptz created_at "indexed"
    json metadata "allowlisted technical metadata only"
  }

  MEDVISION_TRACKING_SESSIONS {
    uuid id PK
    uuid study_id FK
    timestamptz created_at
  }

  MEDVISION_TRACKING_RUNS {
    uuid id PK
    uuid session_id FK
    varchar tracker_name "CSRT | KCF"
    int start_frame
    varchar status "PENDING | RUNNING | COMPLETED | FAILED | CANCELLED"
    timestamptz created_at
    timestamptz completed_at
    text error_message
  }

  MEDVISION_FRAME_OBSERVATIONS {
    uuid run_id PK,FK
    int frame_number PK
    float x "normalized [0..1]"
    float y "normalized [0..1]"
    float width "normalized (0..1]"
    float height "normalized (0..1]"
    varchar source "MANUAL_INITIALIZATION | AUTO_TRACKED | MANUAL_CORRECTION | RETRACKED"
    float confidence "nullable (CSRT/KCF emit null)"
  }
```

### Persistence Behavior & Current Scope

- **Configured PostgreSQL (`DATABASE_URL`):** Uses SQLAlchemy 2 (`pool_pre_ping=True`) and `psycopg` v3 with Alembic migrations (`20261002_01`, `20261028_02`). Deleting a study cascades to sessions, runs, and observations, and `DeleteStudyService` deletes both the stored study source and any generated inference masks (`inference/{run_id}/mask.png`).
- **Local / Test Fallback:** When `DATABASE_URL` is unset, `create_app()` boots with thread-safe in-memory repositories (`InMemoryStudyRepository`, `InMemoryTrackingSessionRepository`, `InMemoryTrackingRunRepository`).
- **In-Memory Services:** `InferenceService` run records and `AnnotationService` audit records currently live in process memory and reset on server restart.

---

## 3. Core End-to-End Workflows

### 3.1 Study Ingestion & Allowlisted Metadata Extraction

1. Client uploads `multipart/form-data` (`file`, `modality`) to `POST /api/v1/studies`.
2. `SlidingWindowRateLimiter` checks per-client request count (`UPLOAD_RATE_PER_MINUTE`, default `20`, pruning expired client buckets).
3. Router streams the upload in `1 MiB` chunks into a `SpooledTemporaryFile` (`8 MiB` memory threshold) and aborts immediately with `413` if `MAX_UPLOAD_BYTES` (`512 MiB`) is exceeded.
4. `CreateStudyService` sanitizes the basename (`PurePosixPath`), resolves `StudyType` from extension allowlist, generates a UUID `storage_key` (`studies/{id}/source.*`), writes atomically via `LocalFileStorageAdapter`, and extracts technical metadata (`LocalStudyMetadataReader`).
5. For DICOM, only non-PHI technical tags (`Modality`, `Rows`, `Columns`, `NumberOfFrames`, sanitized `SeriesDescription`) are extracted. Failed persistence or invalid files trigger automatic storage rollback.

### 3.2 HTTP Byte-Range Video Streaming

`GET /api/v1/studies/{id}/video` resolves `VideoPlaybackDTO` internally (never exposing `storage_key` in public `StudyResponse`) and streams `1 MiB` chunks with `Cache-Control: private, no-store` and `X-Content-Type-Options: nosniff`:

- No `Range` header → `200 OK` with `Content-Length`
- Valid single range (`bytes=start-end`, `bytes=start-`, `bytes=-suffix`) → `206 Partial Content` + `Content-Range`
- Invalid, inverted, out-of-bounds, or multi-range → `416 Range Not Satisfiable` + `Content-Range: bytes */{total}`

### 3.3 Background Video Tracking & Immutable Correction Provenance

```mermaid
sequenceDiagram
  autonumber
  actor User
  participant UI as TrackingWorkbench (React)
  participant API as FastAPI (/api/v1)
  participant Pool as TrackingJobService (2 workers)
  participant CV as OpenCVVideoReader + CSRT/KCF
  participant DB as Repository (PG / Memory)

  User->>UI: Pause video, draw ROI on RoiCanvas
  UI->>API: POST /studies/{id}/tracking-sessions
  API->>DB: Save TrackingSession
  API-->>UI: 201 Created (session_id)

  User->>UI: Select CSRT/KCF & Start run
  UI->>API: POST /tracking-sessions/{session_id}/runs
  API->>DB: Validate session & video study; save PENDING run
  API->>Pool: Submit job (max 16 queued, else 503)
  API-->>UI: 202 Accepted (run_id, PENDING)

  loop Every frame (until end, lost target, or cancel)
    Pool->>CV: Read frame & tracker.update()
    CV-->>Pool: Clipped normalized BoundingBox [0..1]
    Pool->>DB: Persist RUNNING snapshot
  end

  alt Cancelled via POST /tracking-runs/{id}/cancel
    Pool->>DB: Save CANCELLED with partial observations
  else Lost target
    Pool->>DB: Save FAILED with partial observations
  else Completed
    Pool->>DB: Save COMPLETED
  end

  UI->>API: Poll GET /tracking-runs/{id} (400 ms) or SSE /events
  API-->>UI: Observations rendered on TrackingOverlay (rAF)

  Note over User,DB: Optional manual correction from frame k
  User->>UI: Arm correction & redraw ROI at frame k
  UI->>API: POST .../runs (initial_source=MANUAL_CORRECTION)
  Note over Pool,DB: Original run stays immutable; new run tags auto frames RETRACKED
```

### 3.4 Multi-Planar Imaging & Deterministic Mock Inference

1. **Viewer (`GET /api/v1/studies/{id}/frames`):** Renders NIfTI volumes along `axial`, `coronal`, or `sagittal` planes with radiological `np.rot90`, DICOM images with `RescaleSlope`/`RescaleIntercept`, and PNG/JPEG images as PNG bytes, with optional `window_center` / `window_width` (or `1%–99%` percentile normalization). Response headers carry `X-Frame-Count`, `X-Frame-Width`, and `X-Frame-Height`.
2. **AI Registry & Compatibility (`GET /api/v1/use-cases`, `GET /api/v1/models`, `POST /api/v1/models/{id}/validate`):** Validates modality, dimensionality, study format (`NIfTI` required for both `mock-mri-brain-seg` and `mock-ct-lung-candidates`), and model status before inference, returning human-readable incompatibility reasons.
3. **Deterministic Mock Inference (`POST /api/v1/models/{id}/infer`):** Bundled pure-NumPy threshold adapters execute without external weights or `pickle`/`trust_remote_code`, write binary masks to `inference/{run_id}/mask.png`, and serve them via `GET /api/v1/inference-runs/{id}/mask`.

---

## 4. Coordinate Space & Geometry Contract

Frontend and backend exchange **normalized `[0..1]` bounding boxes** (`x, y, width, height`) relative to the natural video frame dimensions:

- `RoiCanvas` maps pointer drag coordinates against `videoContentRect(elementSize, videoSize)` so `object-fit: contain` letterboxing bars never skew coordinates.
- `TrackingOverlay` renders backend observations via `requestAnimationFrame` synced to `video.currentTime` and exact frame lookup (`Math.floor(currentTime * fps)`). Missing frames render no box rather than extrapolating.
- `OpenCVCSRTTracker` and `OpenCVKCFTracker` disable OpenCV OpenCL (`cv2.ocl.setUseOpenCL(False)`) to prevent GPU kernel compilation stalls/OOM crashes, clamp pixel boxes inside frame dimensions, and clip out-of-frame tracker outputs back into `[0..1]`.

---

## 5. Security, Privacy & Operational Posture

| Area | Implemented Control | Current Limitation / Production Requirement |
|---|---|---|
| **Storage Safety** | `LocalFileStorageAdapter.resolve_path` blocks `..`, NUL bytes, absolute keys, and symlink escapes | Local disk only; production multi-node needs object storage |
| **Upload Hardening** | Streamed `MAX_UPLOAD_BYTES` (`413`), sliding-window rate limit (`429`), real decoder validation | Rate limiter is per-process and keyed by `request.client.host` |
| **PHI Hygiene** | Allowlisted DICOM metadata tags; `private, no-store` headers; zero PHI/payload logging | No pixel-data PHI scrubbing; **no auth/RBAC** — do not expose with real PHI |
| **Model Safety** | Static code-reviewed registries; deterministic bundled mock adapters only | Real ONNX/PyTorch adapters require separate weight-signing/sandboxing review |
| **Reliability** | Bounded `ThreadPoolExecutor(2, queue=16)` -> `503 TRACKING_QUEUE_FULL` | In-process jobs die on restart; per-frame DB snapshots are `O(N^2)` (`append` port recommended); SSE `/events` uses sync polling |

---

## 6. Related Documentation

- [System Overview](overview.md)
- [Screen Architecture & UI Guide](../screens.md)
- [Phases 10–25 Implementation Status](phases-10-25-status.md)
- [ADR 001: Keep Imported Prototype Separate](../adr/0001-foundation.md)
