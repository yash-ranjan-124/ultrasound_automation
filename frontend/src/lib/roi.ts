export interface Size {
  width: number;
  height: number;
}

export interface Point {
  x: number;
  y: number;
}

/** Visible video content rect inside a letterboxed element (object-fit: contain). */
export interface ContentRect {
  /** Offset from the element's top-left corner to the content's top-left corner. */
  offsetX: number;
  offsetY: number;
  width: number;
  height: number;
  /** Rendered pixels per source video pixel. */
  scale: number;
}

export interface NormalizedRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** ROIs smaller than this fraction of the video dimensions are rejected. */
export const MIN_ROI_FRACTION = 0.01;

/**
 * Computes the displayed content rectangle of a video rendered with
 * `object-fit: contain` inside an element of `elementSize`, given the video's
 * natural pixel dimensions. This is what canvas coordinates must be mapped
 * against - not the outer element box, which includes letterboxing.
 */
export function videoContentRect(elementSize: Size, videoSize: Size): ContentRect {
  if (videoSize.width <= 0 || videoSize.height <= 0
    || elementSize.width <= 0 || elementSize.height <= 0) {
    return { offsetX: 0, offsetY: 0, width: 0, height: 0, scale: 0 };
  }
  const scale = Math.min(
    elementSize.width / videoSize.width,
    elementSize.height / videoSize.height,
  );
  const width = videoSize.width * scale;
  const height = videoSize.height * scale;
  return {
    offsetX: (elementSize.width - width) / 2,
    offsetY: (elementSize.height - height) / 2,
    width,
    height,
    scale,
  };
}

/**
 * Converts two pointer positions (in element pixel coordinates) into a
 * normalized [0..1] rectangle inside the video content, supporting drags in
 * any direction and clamping out-of-bounds pointers to the content area.
 * Returns null when the resulting rectangle is too small to be a usable ROI.
 */
export function normalizeDrag(
  start: Point,
  end: Point,
  content: ContentRect,
  minFraction: number = MIN_ROI_FRACTION,
): NormalizedRect | null {
  const left = Math.min(start.x, end.x);
  const right = Math.max(start.x, end.x);
  const top = Math.min(start.y, end.y);
  const bottom = Math.max(start.y, end.y);

  if (content.width <= 0 || content.height <= 0) {
    return null;
  }

  const clampedLeft = clamp(left, content.offsetX, content.offsetX + content.width);
  const clampedRight = clamp(right, content.offsetX, content.offsetX + content.width);
  const clampedTop = clamp(top, content.offsetY, content.offsetY + content.height);
  const clampedBottom = clamp(bottom, content.offsetY, content.offsetY + content.height);

  const width = clampedRight - clampedLeft;
  const height = clampedBottom - clampedTop;

  if (width / content.width < minFraction || height / content.height < minFraction) {
    return null;
  }

  return {
    x: (clampedLeft - content.offsetX) / content.width,
    y: (clampedTop - content.offsetY) / content.height,
    width: width / content.width,
    height: height / content.height,
  };
}

/**
 * Maps a normalized rectangle back to element pixel coordinates so it can be
 * drawn on an overlay canvas covering the video element.
 */
export function denormalizeRect(rect: NormalizedRect, content: ContentRect): {
  x: number;
  y: number;
  width: number;
  height: number;
} {
  return {
    x: content.offsetX + rect.x * content.width,
    y: content.offsetY + rect.y * content.height,
    width: rect.width * content.width,
    height: rect.height * content.height,
  };
}

function clamp(value: number, minimum: number, maximum: number): number {
  return Math.min(Math.max(value, minimum), maximum);
}
