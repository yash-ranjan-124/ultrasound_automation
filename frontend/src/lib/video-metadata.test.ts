import { describe, expect, it } from 'vitest';
import { readVideoMetadata } from './video-metadata';

describe('readVideoMetadata', () => {
  it('reads numeric video fields from study metadata', () => {
    expect(readVideoMetadata({
      fps: 29.97,
      frame_count: 450,
      width: 640,
      height: 480,
      duration_seconds: 15,
    })).toEqual({
      fps: 29.97,
      frameCount: 450,
      width: 640,
      height: 480,
    });
  });

  it('returns nulls when fps is absent or invalid', () => {
    expect(readVideoMetadata({ fps: null, frame_count: 10, width: 10, height: 10 }).fps).toBeNull();
    expect(readVideoMetadata({ fps: 0, frame_count: 10 }).fps).toBeNull();
    expect(readVideoMetadata({ fps: 'thirty' }).fps).toBeNull();
  });

  it('tolerates missing or non-object metadata', () => {
    expect(readVideoMetadata(undefined)).toEqual({
      fps: null,
      frameCount: null,
      width: null,
      height: null,
    });
  });
});
