import type { FrameObservation } from '../api/tracking';

/** Frame index for a media timestamp, clamped to the video's frame range. */
export function frameAtTime(
  currentTime: number,
  fps: number | null,
  frameCount: number | null,
): number {
  if (!Number.isFinite(currentTime) || currentTime < 0) {
    return 0;
  }
  const effectiveFps = fps && fps > 0 ? fps : null;
  if (effectiveFps === null) {
    return 0;
  }
  const frame = Math.floor(currentTime * effectiveFps);
  if (frameCount !== null && frameCount > 0) {
    return Math.min(frame, frameCount - 1);
  }
  return frame;
}

/** Media timestamp of a frame's display start. */
export function timeOfFrame(frame: number, fps: number | null): number {
  const effectiveFps = fps && fps > 0 ? fps : null;
  if (effectiveFps === null || frame < 0) {
    return 0;
  }
  return frame / effectiveFps;
}

/** Exact-match observation lookup for a frame; missing frames stay absent. */
export function findObservationForFrame(
  observations: FrameObservation[],
  frame: number,
): FrameObservation | undefined {
  return observations.find((observation) => observation.frame_number === frame);
}
