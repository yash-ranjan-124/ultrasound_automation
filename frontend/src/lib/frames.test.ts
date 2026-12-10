import { describe, expect, it } from 'vitest';
import type { FrameObservation } from '../api/tracking';
import { findObservationForFrame, frameAtTime, timeOfFrame } from './frames';

const observations: FrameObservation[] = [
  { frame_number: 0, bounding_box: { x: 0.1, y: 0.1, width: 0.2, height: 0.2 }, source: 'MANUAL_INITIALIZATION', confidence: null },
  { frame_number: 1, bounding_box: { x: 0.11, y: 0.11, width: 0.2, height: 0.2 }, source: 'AUTO_TRACKED', confidence: null },
  { frame_number: 3, bounding_box: { x: 0.13, y: 0.13, width: 0.2, height: 0.2 }, source: 'AUTO_TRACKED', confidence: null },
];

describe('frameAtTime', () => {
  it('maps timestamps to zero-based frame indices', () => {
    expect(frameAtTime(0, 30, 10)).toBe(0);
    expect(frameAtTime(0.05, 30, 10)).toBe(1);
    expect(frameAtTime(1, 30, null)).toBe(30);
  });

  it('clamps to the last frame of a finite video', () => {
    expect(frameAtTime(60, 30, 10)).toBe(9);
  });

  it('returns 0 without fps metadata rather than guessing', () => {
    expect(frameAtTime(1.5, null, 100)).toBe(0);
    expect(frameAtTime(1.5, 0, 100)).toBe(0);
  });

  it('guards against invalid timestamps', () => {
    expect(frameAtTime(-3, 30, 10)).toBe(0);
    expect(frameAtTime(Number.NaN, 30, 10)).toBe(0);
  });
});

describe('timeOfFrame', () => {
  it('converts frame numbers to media timestamps', () => {
    expect(timeOfFrame(15, 30)).toBeCloseTo(0.5);
    expect(timeOfFrame(0, 30)).toBe(0);
  });

  it('returns 0 without fps metadata', () => {
    expect(timeOfFrame(15, null)).toBe(0);
  });
});

describe('findObservationForFrame', () => {
  it('finds an exact frame match', () => {
    expect(findObservationForFrame(observations, 1)?.bounding_box.x).toBe(0.11);
  });

  it('returns undefined for missing frames instead of a neighbour', () => {
    expect(findObservationForFrame(observations, 2)).toBeUndefined();
    expect(findObservationForFrame(observations, 99)).toBeUndefined();
    expect(findObservationForFrame([], 0)).toBeUndefined();
  });
});
