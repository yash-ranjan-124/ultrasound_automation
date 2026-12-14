import { useEffect, useRef } from 'react';
import { denormalizeRect, videoContentRect } from '../../lib/roi';
import type { NormalizedRect, Size } from '../../lib/roi';
import { findObservationForFrame, frameAtTime } from '../../lib/frames';
import type { FrameObservation } from '../../api/tracking';
import { useElementSize } from './use-element-size';

interface TrackingOverlayProps {
  observations: FrameObservation[];
  videoSize: Size | null;
  fps: number | null;
  frameCount: number | null;
  /** Read directly from the media element so the overlay follows playback smoothly. */
  getTime: () => number;
  /** Called with the observation shown for the current frame, or null. */
  onActiveObservationChange?: (observation: FrameObservation | null) => void;
}

function boxesEqual(a: NormalizedRect | null, b: NormalizedRect | null): boolean {
  if (a === null || b === null) {
    return a === b;
  }
  return a.x === b.x && a.y === b.y && a.width === b.width && a.height === b.height;
}

/**
 * Display-only canvas that draws the observation recorded for the frame
 * currently shown by the video element. Missing observations render nothing
 * rather than extrapolating a position; a rAF loop keeps the box aligned with
 * playback because timeupdate events fire too coarsely for smooth motion.
 */
export function TrackingOverlay({
  observations,
  videoSize,
  fps,
  frameCount,
  getTime,
  onActiveObservationChange,
}: TrackingOverlayProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const elementSize = useElementSize(canvasRef);
  const lastBoxRef = useRef<NormalizedRect | null>(null);
  const lastFrameRef = useRef<number>(-1);

  useEffect(() => {
    let frameHandle = 0;

    const render = () => {
      frameHandle = requestAnimationFrame(render);
      const canvas = canvasRef.current;
      if (!canvas || !videoSize) {
        return;
      }
      const context = canvas.getContext('2d');
      if (!context) {
        return;
      }

      const frame = frameAtTime(getTime(), fps, frameCount);
      const observation = findObservationForFrame(observations, frame);

      if (boxesEqual(observation?.bounding_box ?? null, lastBoxRef.current) && frame === lastFrameRef.current) {
        return;
      }
      lastBoxRef.current = observation?.bounding_box ?? null;
      lastFrameRef.current = frame;
      onActiveObservationChange?.(observation ?? null);

      const ratio = Math.max(1, window.devicePixelRatio || 1);
      canvas.width = Math.round(elementSize.width * ratio);
      canvas.height = Math.round(elementSize.height * ratio);
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      context.clearRect(0, 0, elementSize.width, elementSize.height);

      if (!observation) {
        return;
      }
      const contentRect = videoContentRect(elementSize, videoSize);
      const rect = denormalizeRect(observation.bounding_box, contentRect);
      context.save();
      context.strokeStyle = '#3fd98a';
      context.lineWidth = 2;
      context.setLineDash([]);
      context.strokeRect(rect.x, rect.y, rect.width, rect.height);
      context.restore();
    };

    frameHandle = requestAnimationFrame(render);
    return () => cancelAnimationFrame(frameHandle);
  }, [observations, videoSize, fps, frameCount, getTime, elementSize, onActiveObservationChange]);

  return (
    <canvas
      ref={canvasRef}
      className="pointer-events-none absolute inset-0 h-full w-full"
      aria-hidden="true"
    />
  );
}
