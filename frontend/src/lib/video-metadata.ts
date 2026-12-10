/** Safely reads technical video metadata from an opaque study metadata record. */
export interface VideoMetadata {
  fps: number | null;
  frameCount: number | null;
  width: number | null;
  height: number | null;
}

function readPositiveNumber(value: unknown): number | null {
  if (typeof value === 'number' && Number.isFinite(value) && value > 0) {
    return value;
  }
  return null;
}

export function readVideoMetadata(metadata: Record<string, unknown> | undefined): VideoMetadata {
  const source = metadata ?? {};
  return {
    fps: readPositiveNumber(source.fps),
    frameCount: readPositiveNumber(source.frame_count),
    width: readPositiveNumber(source.width),
    height: readPositiveNumber(source.height),
  };
}
