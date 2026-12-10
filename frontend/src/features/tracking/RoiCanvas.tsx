import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import type { PointerEvent as ReactPointerEvent } from 'react';
import {
  denormalizeRect,
  normalizeDrag,
  videoContentRect,
} from '../../lib/roi';
import type { ContentRect, NormalizedRect, Point } from '../../lib/roi';
import type { Size } from '../../lib/roi';
import { useElementSize } from './use-element-size';

interface RoiCanvasProps {
  /** Natural pixel size of the video content, used to align the ROI with letterboxing. */
  videoSize: Size | null;
  /** Currently committed ROI, drawn as a dashed guide. */
  committedRoi: NormalizedRect | null;
  /** Disabled while a tracking run executes. */
  disabled?: boolean;
  onDrawStart?: () => void;
  onRoiSelected: (roi: NormalizedRect) => void;
  onInvalidRoi?: () => void;
}

interface DragState {
  start: Point;
  current: Point;
}

/**
 * Transparent canvas above the video for drawing a rectangular region of
 * interest. Pointer coordinates are converted into normalized video
 * coordinates using the letterbox-aware content rect, so the selection maps to
 * the actual displayed pixels rather than the outer element box.
 */
export function RoiCanvas({
  videoSize,
  committedRoi,
  disabled = false,
  onDrawStart,
  onRoiSelected,
  onInvalidRoi,
}: RoiCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const dragRef = useRef<DragState | null>(null);
  const [preview, setPreview] = useState<DragState | null>(null);
  const elementSize = useElementSize(canvasRef);

  const contentRect: ContentRect = useMemo(
    () => (videoSize
      ? videoContentRect(elementSize, videoSize)
      : { offsetX: 0, offsetY: 0, width: 0, height: 0, scale: 0 }),
    [elementSize, videoSize],
  );

  const pointFromEvent = useCallback(
    (event: ReactPointerEvent<HTMLCanvasElement>): Point => {
      const bounds = event.currentTarget.getBoundingClientRect();
      return {
        x: event.clientX - bounds.left,
        y: event.clientY - bounds.top,
      };
    },
    [],
  );

  const handlePointerDown = useCallback(
    (event: ReactPointerEvent<HTMLCanvasElement>) => {
      if (disabled) {
        return;
      }
      if (typeof event.pointerId === 'number') {
        event.currentTarget.setPointerCapture?.(event.pointerId);
      }
      onDrawStart?.();
      const start = pointFromEvent(event);
      dragRef.current = { start, current: start };
      setPreview({ start, current: start });
    },
    [disabled, onDrawStart, pointFromEvent],
  );

  const handlePointerMove = useCallback(
    (event: ReactPointerEvent<HTMLCanvasElement>) => {
      if (!dragRef.current) {
        return;
      }
      const current = pointFromEvent(event);
      dragRef.current = { ...dragRef.current, current };
      setPreview(dragRef.current);
    },
    [pointFromEvent],
  );

  const handlePointerUp = useCallback(
    (event: ReactPointerEvent<HTMLCanvasElement>) => {
      const drag = dragRef.current;
      dragRef.current = null;
      setPreview(null);
      if (!drag) {
        return;
      }
      const end = pointFromEvent(event);
      const roi = normalizeDrag(drag.start, end, contentRect);
      if (roi === null) {
        onInvalidRoi?.();
      } else {
        onRoiSelected(roi);
      }
    },
    [contentRect, onInvalidRoi, onRoiSelected, pointFromEvent],
  );

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) {
      return;
    }
    const context = canvas.getContext('2d');
    if (!context) {
      return;
    }
    const ratio = Math.max(1, window.devicePixelRatio || 1);
    canvas.width = Math.round(elementSize.width * ratio);
    canvas.height = Math.round(elementSize.height * ratio);
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.clearRect(0, 0, elementSize.width, elementSize.height);

    const strokeRect = (
      x: number,
      y: number,
      width: number,
      height: number,
      color: string,
      dashed: boolean,
    ) => {
      context.save();
      context.strokeStyle = color;
      context.lineWidth = 2;
      context.setLineDash(dashed ? [6, 4] : []);
      context.strokeRect(x, y, width, height);
      context.restore();
    };

    if (committedRoi && contentRect.width > 0) {
      const rect = denormalizeRect(committedRoi, contentRect);
      strokeRect(rect.x, rect.y, rect.width, rect.height, '#e8c53a', false);
    }

    if (preview) {
      const left = Math.min(preview.start.x, preview.current.x);
      const top = Math.min(preview.start.y, preview.current.y);
      const width = Math.abs(preview.current.x - preview.start.x);
      const height = Math.abs(preview.current.y - preview.start.y);
      strokeRect(left, top, width, height, '#e8c53a', true);
    }
  }, [committedRoi, contentRect, elementSize, preview]);

  return (
    <canvas
      ref={canvasRef}
      className="absolute inset-0 h-full w-full"
      style={{ touchAction: 'none', cursor: disabled ? 'default' : 'crosshair' }}
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onPointerCancel={handlePointerUp}
      aria-label="Region of interest selection overlay"
      role="img"
    />
  );
}
