# Architecture Overview

MedVision AI Lab is a React/Vite browser client paired with a versioned FastAPI modular monolith. Backend dependencies strictly flow inward:

```text
api  ──▶  application  ──▶  domain  ◀──  infrastructure
```

- **`domain`**: Immutable entities (`ImagingStudy`, `TrackingSession`, `TrackingRun`, `FrameObservation`, `StudyAnnotation`, `ModelManifest`), normalized `BoundingBox` (`[0..1]`), evaluation metrics (`iou`, `dice`, `precision`, `recall`, `f1`), exceptions, and inward-facing `Protocol` ports. Zero framework imports.
- **`application`**: Orchestrates study ingestion/deletion, bounded background tracking (`TrackingJobService`), CSRT/KCF run execution (`StartTrackingService`), image rendering (`RenderStudyImageService`), compatibility validation & deterministic mock inference (`InferenceService`), and append-only annotation revisions (`AnnotationService`).
- **`api`**: Versioned `/api/v1/` FastAPI routers, Pydantic v2 validation schemas, chunked upload enforcement, rate limiting, and sanitized JSON error envelopes.
- **`infrastructure`**: PostgreSQL persistence via SQLAlchemy 2 + `psycopg` (with in-memory fallbacks when `DATABASE_URL` is unset), traversal-safe `LocalFileStorageAdapter`, `OpenCVVideoReader`, `OpenCVCSRTTracker` / `OpenCVKCFTracker`, and `LocalStudyMetadataReader` / `PillowMedicalImageRenderer` (`nibabel`, `pydicom`, `Pillow`).

The original desktop OpenCV/PyQt prototype scripts and sample videos remain at the repository root as reference material and are never loaded by the web server.

For full system diagrams, sequence flows, database ER schema, and security/scalability analysis, see the **[High-Level Design (HLD)](hld.md)** and **[Phases 10–25 Status](phases-10-25-status.md)**.
