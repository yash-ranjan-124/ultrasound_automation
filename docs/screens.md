# MedVision AI Lab — Screen Guide & UI Architecture

> [!NOTE]
> The diagrams below are faithful architectural screen maps reflecting the implemented React routes, layout tokens (`#edf2ec` paper, `#173d37` deep pine, `#d5eb80` lime, `#168b7a` teal), and controls in `frontend/src/`.

---

## 1. Overview & Service Health (`/`)

**Component:** `frontend/src/app/App.tsx`, `ServiceStatus.tsx`, `WorkflowCard.tsx`

![Overview Screen Diagram](assets/screen-overview.svg)

### Key Elements
- **Header & Navigation:** Brand mark, direct link to the Study Registry (`/studies`), and build status indicator.
- **Workspace Overview Panel:** Summary of the three research domains (`Ultrasound tracking`, `Brain MRI segmentation`, `Lung CT candidates`).
- **Live API Health Card (`ServiceStatus`):** Polls `GET /api/v1/health` and displays explicit online/offline states with a one-click **Retry** action when the backend is unreachable.
- **Research Disclaimer Footer:** Explicit notice that the workstation is for research and education only.

---

## 2. Study Upload & Registry (`/studies`)

**Component:** `frontend/src/features/studies/StudiesPage.tsx`, `StudyUploadPanel.tsx`

![Study Registry Screen Diagram](assets/screen-studies-registry.svg)

### User Flow
1. **Register a Study:** Choose a file (`.mp4`, `.avi`, `.nii`, `.nii.gz`, `.dcm`, `.png`, `.jpg`, `.jpeg`), select its clinical/research modality (`ULTRASOUND`, `MRI`, `CT`, `XRAY`, `UNKNOWN`), and upload with live XHR progress feedback.
2. **Search & Filter:** Filter studies client-side by filename, UUID, format, or modality.
3. **Inspect:** Click any row to open `/studies/{studyId}`.

---

## 3. Video Tracking Workbench (`/studies/:studyId/track`)

**Components:** `TrackingWorkbench.tsx`, `VideoViewer.tsx`, `RoiCanvas.tsx`, `TrackingOverlay.tsx`, `use-video-player.ts`

![Video Tracking Workbench Screen Diagram](assets/screen-tracking-workbench.svg)

### Interactive Controls & Coordinate Pipeline
- **Playback & Frame Seeking (`VideoViewer`):** Play/pause, rewind to frame `0`, continuous seek slider, live timestamp, and frame index readout (`frame / frameCount - 1`) plus natural dimensions and FPS. Unsupported browser codecs (common in AVI files) trigger an inline H.264 MP4 guidance alert.
- **Letterbox-Aligned ROI Drawing (`RoiCanvas`):** Dragging on the canvas automatically pauses playback and converts pointer coordinates relative to `videoContentRect(...)` into normalized `[0..1]` bounds (`x, y, width, height`), drawing a gold selection rectangle (`#e8c53a`).
- **Tracker Execution (`CSRT` / `KCF`):** Submitting starts a background job (`202 Accepted`), polls run state every `400 ms`, supports cooperative cancellation (`POST /api/v1/tracking-runs/{id}/cancel`), and preserves partial observations if cancelled or if the tracker loses the target.
- **Trajectory Overlay (`TrackingOverlay`):** A `requestAnimationFrame` loop draws the tracked green box (`#3fd98a`) strictly on frames that have a recorded observation.
- **Session Persistence & Manual Correction:** Existing sessions and runs are hydrated on mount so run history survives page reloads. Clicking **Correct from current frame** arms a new immutable run starting from the paused frame with `MANUAL_CORRECTION` / `RETRACKED` provenance while keeping earlier runs intact for side-by-side selection.

---

## 4. Study Detail, Multi-Planar Viewer & AI Experiments (`/studies/:studyId`)

**Components:** `StudyDetailPage.tsx`, `MedicalImageViewer.tsx`, `AIResearchPanel.tsx`

![Medical Image Viewer and AI Research Panel Screen Diagram](assets/screen-imaging-ai.svg)

### Capabilities
- **Technical Metadata & Deletion:** Displays allowlisted metadata fields (never patient identifiers) and offers study deletion (`DELETE /api/v1/studies/{id}`) with confirmation, removing both DB records and stored media/inference masks.
- **Multi-Planar Medical Image Viewer (`MedicalImageViewer`):** Renders NIfTI (`axial`, `coronal`, `sagittal` plane buttons + slice slider), single-file DICOM, and still images as server-rendered PNGs (`GET /api/v1/studies/{id}/frames`). When `modality === 'CT'`, exposes Window Center and Window Width controls.
- **AI Research Panel (`AIResearchPanel`):** Shown for NIfTI studies; filters registered models by study modality, runs compatibility validation (`POST /api/v1/models/{id}/validate`), executes deterministic mock inference (`POST /api/v1/models/{id}/infer`), and displays mask coverage metrics alongside the rendered segmentation mask (`/api/v1/inference-runs/{id}/mask`).
