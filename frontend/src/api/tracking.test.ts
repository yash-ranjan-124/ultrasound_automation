import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  createTrackingSession,
  startTrackingRun,
  TrackingApiError,
  videoUrl,
} from './tracking';

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('tracking API client', () => {
  it('builds versioned study video URLs with encoded identifiers', () => {
    expect(videoUrl('mv-2025-041')).toBe('/api/v1/studies/mv-2025-041/video');
    expect(videoUrl('id/with spaces')).toBe('/api/v1/studies/id%2Fwith%20spaces/video');
  });

  it('creates a tracking session for a study', async () => {
    const session = { id: 'session-1', study_id: 'study-1', created_at: '2026-12-10T08:00:00Z' };
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => session,
    });
    vi.stubGlobal('fetch', fetchMock);

    await expect(createTrackingSession('study-1')).resolves.toEqual(session);
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/studies/study-1/tracking-sessions', {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
  });

  it('starts a run with the tracker, start frame, and normalized bounding box', async () => {
    const run = {
      id: 'run-1',
      session_id: 'session-1',
      tracker_name: 'CSRT',
      start_frame: 4,
      status: 'COMPLETED',
      observations: [],
      created_at: '2026-12-10T08:00:00Z',
      completed_at: '2026-12-10T08:00:02Z',
      error_message: null,
    };
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => run,
    });
    vi.stubGlobal('fetch', fetchMock);

    await expect(startTrackingRun('session-1', {
      tracker_name: 'CSRT',
      start_frame: 4,
      initial_bounding_box: { x: 0.2, y: 0.2, width: 0.3, height: 0.3 },
    })).resolves.toEqual(run);

    expect(fetchMock).toHaveBeenCalledWith('/api/v1/tracking-sessions/session-1/runs', {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify({
        tracker_name: 'CSRT',
        start_frame: 4,
        initial_bounding_box: { x: 0.2, y: 0.2, width: 0.3, height: 0.3 },
      }),
    });
  });

  it('reports the server error envelope message with the status', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false,
      status: 400,
      json: async () => ({
        error: { code: 'INVALID_BOUNDING_BOX', message: 'The supplied bounding box is outside normalized image bounds.' },
      }),
    }));

    await expect(startTrackingRun('session-1', {
      tracker_name: 'CSRT',
      start_frame: 0,
      initial_bounding_box: { x: 0.2, y: 0.2, width: 0.3, height: 0.3 },
    })).rejects.toMatchObject({
      name: 'TrackingApiError',
      status: 400,
      message: 'The supplied bounding box is outside normalized image bounds.',
    } satisfies Partial<TrackingApiError>);
  });

  it('falls back to a status-derived message when the payload has none', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false,
      status: 500,
      json: async () => ({}),
    }));

    await expect(createTrackingSession('study-1')).rejects.toThrow('Tracking request returned 500');
  });
});
