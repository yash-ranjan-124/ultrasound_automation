import { describe, expect, it } from 'vitest';
import { denormalizeRect, MIN_ROI_FRACTION, normalizeDrag, videoContentRect } from './roi';

const content = videoContentRect(
  { width: 800, height: 400 },
  { width: 400, height: 400 },
);

describe('videoContentRect', () => {
  it('centers a 4:3 video inside a wider element with letterboxing', () => {
    const rect = videoContentRect({ width: 800, height: 400 }, { width: 400, height: 400 });
    expect(rect).toEqual({ offsetX: 200, offsetY: 0, width: 400, height: 400, scale: 1 });
  });

  it('pillarboxes a tall video inside a shorter element', () => {
    const rect = videoContentRect({ width: 400, height: 800 }, { width: 400, height: 400 });
    expect(rect).toEqual({ offsetX: 0, offsetY: 200, width: 400, height: 400, scale: 1 });
  });

  it('scales down a large video to fit the element', () => {
    const rect = videoContentRect({ width: 200, height: 200 }, { width: 1000, height: 500 });
    expect(rect.width).toBe(200);
    expect(rect.height).toBe(100);
    expect(rect.offsetX).toBe(0);
    expect(rect.offsetY).toBe(50);
  });

  it('returns a zero rect for degenerate dimensions', () => {
    expect(videoContentRect({ width: 0, height: 0 }, { width: 400, height: 400 }).width).toBe(0);
    expect(videoContentRect({ width: 400, height: 400 }, { width: 0, height: 400 }).scale).toBe(0);
  });
});

describe('normalizeDrag', () => {
  it('normalizes a left-to-right, top-to-bottom drag', () => {
    const rect = normalizeDrag({ x: 200, y: 0 }, { x: 400, y: 200 }, content);
    expect(rect).toEqual({ x: 0, y: 0, width: 0.5, height: 0.5 });
  });

  it('supports drawing from any direction (reverse drag)', () => {
    const rect = normalizeDrag({ x: 400, y: 200 }, { x: 200, y: 0 }, content);
    expect(rect).toEqual({ x: 0, y: 0, width: 0.5, height: 0.5 });
  });

  it('clamps out-of-bounds pointers to the video content area', () => {
    const rect = normalizeDrag({ x: 0, y: 0 }, { x: 900, y: 500 }, content);
    expect(rect).toEqual({ x: 0, y: 0, width: 1, height: 1 });
  });

  it('clamps a drag that starts inside the letterbox bars', () => {
    const rect = normalizeDrag({ x: 100, y: -20 }, { x: 300, y: 100 }, content);
    expect(rect).toEqual({ x: 0, y: 0, width: 0.25, height: 0.25 });
  });

  it('rejects regions smaller than the minimum fraction', () => {
    const tiny = normalizeDrag({ x: 210, y: 10 }, { x: 212, y: 12 }, content);
    expect(tiny).toBeNull();
  });

  it('rejects a simple click without movement', () => {
    expect(normalizeDrag({ x: 300, y: 200 }, { x: 300, y: 200 }, content)).toBeNull();
  });

  it('rejects a drag entirely inside the letterbox bars', () => {
    expect(normalizeDrag({ x: 50, y: 100 }, { x: 100, y: 150 }, content)).toBeNull();
  });

  it('rejects against a zero-sized content rect', () => {
    const zero = videoContentRect({ width: 0, height: 0 }, { width: 100, height: 100 });
    expect(normalizeDrag({ x: 0, y: 0 }, { x: 10, y: 10 }, zero)).toBeNull();
  });

  it('honors a custom minimum fraction', () => {
    const small = normalizeDrag({ x: 200, y: 0 }, { x: 210, y: 4 }, content, 0.05);
    expect(small).toBeNull();
    const medium = normalizeDrag({ x: 200, y: 0 }, { x: 300, y: 100 }, content, 0.05);
    expect(medium).toEqual({ x: 0, y: 0, width: 0.25, height: 0.25 });
  });

  it('exposes a non-trivial default minimum fraction', () => {
    expect(MIN_ROI_FRACTION).toBeGreaterThan(0);
    expect(MIN_ROI_FRACTION).toBeLessThan(0.1);
  });
});

describe('denormalizeRect', () => {
  it('round-trips through normalizeDrag', () => {
    const rect = normalizeDrag({ x: 250, y: 30 }, { x: 450, y: 230 }, content);
    const pixels = denormalizeRect(rect!, content);
    expect(pixels).toEqual({ x: 250, y: 30, width: 200, height: 200 });
  });
});
