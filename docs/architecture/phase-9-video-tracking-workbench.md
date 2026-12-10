# Phase 9 — Browser Video Tracking Workbench

## Goal

Complete the primary end-to-end research workflow in the browser:
upload a video study (API) → open the viewer → play/pause/seek → draw a ROI →
run CSRT/KCF tracking → visualize the returned observations.

## Video streaming

`GET /api/v1/studies/{study_id}/video` serves the stored media for browser
playback with single byte-range support:

- `200` with the full body when no `Range` header is present.
- `206 Partial Content` with `Content-Range` for bounded, open-ended
  (`bytes=N-`), and suffix (`bytes=-N`) ranges; range ends are clamped to the
  file size.
- `416` with `Content-Range: bytes */{total}` for unsatisfiable, inverted,
  malformed, or multi-range requests.
- Zero-byte media answers `200` with `Content-Length: 0`; zero-byte range
  requests answer `416`.
- The stored file is streamed in 1 MiB chunks and always closed, including on
  the `416` and error paths.

Media types: `.mp4` → `video/mp4`, everything else → `video/x-msvideo`.
Responses carry `Cache-Control: private, no-store` and
`X-Content-Type-Options: nosniff` because study media is potentially
sensitive research data.

Storage keys come from the study record — never from request input — so the
existing traversal guard in `LocalFileStorageAdapter` remains the single
validation path.

The route resolves playback through `StudyCatalogService.get_video_playback()`,
an application use case returning an internal `VideoPlaybackDTO`. The public
`StudyDTO` deliberately does not expose `storage_key`, and non-video studies
raise `VideoPlaybackNotSupportedError` (mapped to `400
VIDEO_PLAYBACK_NOT_SUPPORTED`).

## Frontend architecture

```
TrackingWorkbench (route /studies/:studyId/track)
  ├── useVideoPlayer()        playback state, one source of truth
  ├── VideoViewer             <video> + play/pause/seek/frame controls
  │     ├── TrackingOverlay   draws observations, rAF-aligned with playback
  │     └── RoiCanvas         pointer rectangle selection
  └── tracking API client     typed fetch wrapper with error envelopes
```

- `src/lib/roi.ts` — pure geometry: letterbox-aware content-rect mapping,
  drag normalization (any direction, out-of-bounds clamped), minimum-size
  rejection, and the inverse mapping for drawing.
- `src/lib/frames.ts` — timestamp ↔ frame conversion and exact-match
  observation lookup; missing observations render nothing rather than an
  extrapolated box.
- `src/lib/video-metadata.ts` — defensive numeric reads of the study's
  technical metadata.
- `useVideoPlayer` owns all media-element state; `RoiCanvas` pauses playback
  when drawing starts and reports a normalized rectangle paired with the
  paused frame number.
- The run flow chains `createTrackingSession` → `startTrackingRun` in one
  TanStack Query mutation; the button and tracker inputs are disabled while
  the mutation is pending to prevent duplicate submissions.

## Corrections and provenance

Observation sources from the backend (`MANUAL_INITIALIZATION`,
`AUTO_TRACKED`, `MANUAL_CORRECTION`, `RETRACKED`) are preserved as received.
Manual correction and retracking UI is planned for Phase 10; this phase only
starts runs from a manual initialization.

## Limitations

- Tracking runs synchronously inside the request; long videos block the
  request thread (Phase 12 introduces background jobs).
- Browser codec support decides playability; AVI commonly fails to decode and
  the viewer explains the failure rather than transcoding.
- There is no upload UI yet; studies are registered through the API (Phase 11).
