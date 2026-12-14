import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import type { Study } from '../../types/study';
import { TrackingWorkbench } from './TrackingWorkbench';

const videoStudy: Study = {
  id: 'mv-2026-009',
  filename: 'synthetic-ultrasound.mp4',
  study_type: 'VIDEO',
  modality: 'ULTRASOUND',
  created_at: '2026-12-01T10:00:00Z',
  metadata: { width: 320, height: 240, fps: 10, frame_count: 50, duration_seconds: 5 },
};

const session = { id: 'session-1', study_id: 'mv-2026-009', created_at: '2026-12-10T08:00:00Z' };

const completedRun = {
  id: '9c2f0b1a-1111-4222-8333-444455556666',
  session_id: 'session-1',
  tracker_name: 'CSRT',
  start_frame: 0,
  status: 'COMPLETED',
  observations: [
    { frame_number: 0, bounding_box: { x: 0.2, y: 0.2, width: 0.3, height: 0.3 }, source: 'MANUAL_INITIALIZATION', confidence: null },
    { frame_number: 1, bounding_box: { x: 0.21, y: 0.21, width: 0.3, height: 0.3 }, source: 'AUTO_TRACKED', confidence: null },
  ],
  created_at: '2026-12-10T08:00:01Z',
  completed_at: '2026-12-10T08:00:02Z',
  error_message: null,
};

function renderWorkbench(study: Study = videoStudy) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[`/studies/${study.id}/track`]}>
        <Routes>
          <Route path="/studies/:studyId/track" element={<TrackingWorkbench />} />
          <Route path="/studies" element={<div>studies</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

// jsdom has no PointerEvent implementation; a MouseEvent-based polyfill keeps
// pointer coordinates observable by React handlers under fireEvent.
class TestPointerEvent extends MouseEvent {
  public readonly pointerId: number;

  constructor(type: string, init: PointerEventInit = {}) {
    super(type, init);
    this.pointerId = init.pointerId ?? 0;
  }
}

function drawRoi(startX: number, startY: number, endX: number, endY: number) {
  const canvas = screen.getByRole('img', { name: 'Region of interest selection overlay' });
  const options = { clientX: startX, clientY: startY };
  fireEvent.pointerDown(canvas, options);
  fireEvent.pointerMove(canvas, { clientX: endX, clientY: endY });
  fireEvent.pointerUp(canvas, { clientX: endX, clientY: endY });
}

beforeEach(() => {
  vi.stubGlobal('PointerEvent', TestPointerEvent);
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string) => {
      if (url.endsWith('/tracking-sessions')) {
        return Promise.resolve({ ok: true, json: async () => [] });
      }
      return Promise.resolve({ ok: true, json: async () => videoStudy });
    }),
  );
  vi.spyOn(HTMLCanvasElement.prototype, 'getBoundingClientRect').mockReturnValue({
    x: 0, y: 0, width: 640, height: 480, top: 0, left: 0, bottom: 480, right: 640, toJSON: () => ({}),
  } as DOMRect);
  window.HTMLMediaElement.prototype.play = vi.fn().mockResolvedValue(undefined);
  window.HTMLMediaElement.prototype.pause = vi.fn();
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('tracking workbench', () => {
  it('renders video metadata from the study record', async () => {
    renderWorkbench();

    expect(await screen.findByText('synthetic-ultrasound.mp4')).toBeInTheDocument();
    expect(screen.getByText('320 × 240 px')).toBeInTheDocument();
    expect(screen.getByText('10.00 fps')).toBeInTheDocument();
    expect(screen.getByText('0 / 49')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Play video' })).toBeEnabled();
  });

  it('records a normalized ROI drawn on the selection canvas', async () => {
    renderWorkbench();
    await screen.findByText('synthetic-ultrasound.mp4');

    expect(screen.getByText('No ROI selected')).toBeInTheDocument();
    drawRoi(160, 120, 480, 360);

    expect(await screen.findByText(/ROI @ frame 0/)).toBeInTheDocument();
    expect(screen.getByText(/x 0.250 y 0.250 w 0.500 h 0.500/)).toBeInTheDocument();
    expect(screen.queryByText('No ROI selected')).not.toBeInTheDocument();
  });

  it('rejects a too-small ROI with guidance instead of selecting it', async () => {
    renderWorkbench();
    await screen.findByText('synthetic-ultrasound.mp4');

    drawRoi(300, 200, 305, 203);

    expect(await screen.findByText(/too small/)).toBeInTheDocument();
    expect(screen.getByText('No ROI selected')).toBeInTheDocument();
  });

  it('runs tracking after ROI selection and reports observations', async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url === '/api/v1/studies/mv-2026-009') {
        return Promise.resolve({ ok: true, json: async () => videoStudy });
      }
      if (url === '/api/v1/studies/mv-2026-009/tracking-sessions' && (!init?.method || init.method === 'GET')) {
        return Promise.resolve({ ok: true, json: async () => [] });
      }
      if (url === '/api/v1/studies/mv-2026-009/tracking-sessions' && init?.method === 'POST') {
        return Promise.resolve({ ok: true, json: async () => session });
      }
      if (url === '/api/v1/tracking-sessions/session-1/runs' && init?.method === 'POST') {
        return Promise.resolve({ ok: true, json: async () => completedRun });
      }
      if (url.startsWith('/api/v1/tracking-runs/')) {
        return Promise.resolve({ ok: true, json: async () => completedRun });
      }
      return Promise.reject(new Error(`unexpected request: ${url}`));
    });
    vi.stubGlobal('fetch', fetchMock);
    renderWorkbench();
    await screen.findByText('synthetic-ultrasound.mp4');

    drawRoi(160, 120, 480, 360);
    fireEvent.click(screen.getByRole('button', { name: /Start tracking run/ }));

    expect((await screen.findAllByText('COMPLETED')).length).toBeGreaterThan(0);
    expect(screen.getByText(/2 observations/)).toBeInTheDocument();

    const calls = fetchMock.mock.calls.map(([url, init]) => ({ url, init }));
    expect(calls[0].url).toBe('/api/v1/studies/mv-2026-009');
    expect(calls.some((c) => c.url === '/api/v1/studies/mv-2026-009/tracking-sessions' && c.init?.method === 'POST')).toBe(true);
    expect(calls.some((c) => c.url === '/api/v1/tracking-sessions/session-1/runs' && c.init?.method === 'POST' && c.init?.body === JSON.stringify({
      tracker_name: 'CSRT',
      start_frame: 0,
      initial_bounding_box: { x: 0.25, y: 0.25, width: 0.5, height: 0.5 },
    }))).toBe(true);
  });

  it('switches the tracker used for the run', async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url === '/api/v1/studies/mv-2026-009') {
        return Promise.resolve({ ok: true, json: async () => videoStudy });
      }
      if (url === '/api/v1/studies/mv-2026-009/tracking-sessions' && (!init?.method || init.method === 'GET')) {
        return Promise.resolve({ ok: true, json: async () => [] });
      }
      if (url === '/api/v1/studies/mv-2026-009/tracking-sessions' && init?.method === 'POST') {
        return Promise.resolve({ ok: true, json: async () => session });
      }
      if (url === '/api/v1/tracking-sessions/session-1/runs' && init?.method === 'POST') {
        return Promise.resolve({ ok: true, json: async () => completedRun });
      }
      if (url.startsWith('/api/v1/tracking-runs/')) {
        return Promise.resolve({ ok: true, json: async () => completedRun });
      }
      return Promise.reject(new Error(`unexpected request: ${url}`));
    });
    vi.stubGlobal('fetch', fetchMock);
    renderWorkbench();
    await screen.findByText('synthetic-ultrasound.mp4');

    fireEvent.click(screen.getByRole('radio', { name: /KCF/ }));
    drawRoi(160, 120, 480, 360);
    fireEvent.click(screen.getByRole('button', { name: /Start tracking run/ }));

    expect((await screen.findAllByText('COMPLETED')).length).toBeGreaterThan(0);
    const runCall = fetchMock.mock.calls.find(([url, init]) => url === '/api/v1/tracking-sessions/session-1/runs' && init?.method === 'POST');
    expect(runCall).toBeDefined();
    expect(JSON.parse(String(runCall![1]?.body)).tracker_name).toBe('KCF');
  });

  it('prevents duplicate submissions while a run is executing', async () => {
    let resolveRun: ((value: unknown) => void) | undefined;
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url === '/api/v1/studies/mv-2026-009') {
        return Promise.resolve({ ok: true, json: async () => videoStudy });
      }
      if (url === '/api/v1/studies/mv-2026-009/tracking-sessions' && (!init?.method || init.method === 'GET')) {
        return Promise.resolve({ ok: true, json: async () => [] });
      }
      if (url === '/api/v1/studies/mv-2026-009/tracking-sessions' && init?.method === 'POST') {
        return Promise.resolve({ ok: true, json: async () => session });
      }
      if (url === '/api/v1/tracking-sessions/session-1/runs' && init?.method === 'POST') {
        return new Promise((resolve) => { resolveRun = resolve; });
      }
      if (url.startsWith('/api/v1/tracking-runs/')) {
        return Promise.resolve({ ok: true, json: async () => completedRun });
      }
      return Promise.reject(new Error(`unexpected request: ${url}`));
    });
    vi.stubGlobal('fetch', fetchMock);
    renderWorkbench();
    await screen.findByText('synthetic-ultrasound.mp4');

    drawRoi(160, 120, 480, 360);
    const startButton = screen.getByRole('button', { name: /Start tracking run/ });
    fireEvent.click(startButton);

    await waitFor(() => expect(screen.getByText('Tracking…')).toBeInTheDocument());
    expect(startButton).toBeDisabled();
    expect(screen.getByRole('radio', { name: /CSRT/ })).toBeDisabled();

    resolveRun?.({ ok: true, json: async () => completedRun });
    expect((await screen.findAllByText('COMPLETED')).length).toBeGreaterThan(0);
    expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(3);
  });

  it('shows failure details and preserves partial history for a failed run', async () => {
    const failedRun = {
      ...completedRun,
      status: 'FAILED',
      error_message: 'Tracker lost the target after frame 1.',
      observations: completedRun.observations.slice(0, 1),
    };
    vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => {
      if (url === '/api/v1/studies/mv-2026-009') {
        return Promise.resolve({ ok: true, json: async () => videoStudy });
      }
      if (url === '/api/v1/studies/mv-2026-009/tracking-sessions' && (!init?.method || init.method === 'GET')) {
        return Promise.resolve({ ok: true, json: async () => [] });
      }
      if (url === '/api/v1/studies/mv-2026-009/tracking-sessions' && init?.method === 'POST') {
        return Promise.resolve({ ok: true, json: async () => session });
      }
      if (url === '/api/v1/tracking-sessions/session-1/runs' && init?.method === 'POST') {
        return Promise.resolve({ ok: true, json: async () => failedRun });
      }
      return Promise.resolve({ ok: true, json: async () => failedRun });
    }));
    renderWorkbench();
    await screen.findByText('synthetic-ultrasound.mp4');

    drawRoi(160, 120, 480, 360);
    fireEvent.click(screen.getByRole('button', { name: /Start tracking run/ }));

    expect((await screen.findAllByText('FAILED'))[0]).toBeInTheDocument();
    expect(screen.getByText(/Tracker lost the target after frame 1/)).toBeInTheDocument();
    expect(screen.getByText(/Partial history up to the failure point is preserved/)).toBeInTheDocument();
    expect(screen.getByText(/1 observation/)).toBeInTheDocument();
  });

  it('surfaces API errors with the server message', async () => {
    vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => {
      if (url === '/api/v1/studies/mv-2026-009') {
        return Promise.resolve({ ok: true, json: async () => videoStudy });
      }
      if (url === '/api/v1/studies/mv-2026-009/tracking-sessions' && (!init?.method || init.method === 'GET')) {
        return Promise.resolve({ ok: true, json: async () => [] });
      }
      return Promise.resolve({
        ok: false,
        status: 400,
        json: async () => ({
          error: { code: 'INVALID_BOUNDING_BOX', message: 'The supplied bounding box is outside normalized image bounds.' },
        }),
      });
    }));
    renderWorkbench();
    await screen.findByText('synthetic-ultrasound.mp4');

    drawRoi(160, 120, 480, 360);
    fireEvent.click(screen.getByRole('button', { name: /Start tracking run/ }));

    expect(await screen.findByRole('alert', { name: 'Tracking error' })).toBeInTheDocument();
    expect(screen.getByText(/outside normalized image bounds/)).toBeInTheDocument();
  });

  it('keeps the start control disabled until an ROI is selected', async () => {
    renderWorkbench();
    await screen.findByText('synthetic-ultrasound.mp4');

    const startButton = screen.getByRole('button', { name: /Start tracking run/ });
    expect(startButton).toBeDisabled();
    expect(screen.getByText('Select an ROI above to enable tracking.')).toBeInTheDocument();

    drawRoi(160, 120, 480, 360);
    await waitFor(() => expect(startButton).toBeEnabled());
  });

  it('starts an immutable correction run from the current frame', async () => {
    const correctedRun = {
      ...completedRun,
      id: 'aaaa1111-2222-4333-8444-555566667777',
      start_frame: 1,
      observations: [
        { frame_number: 1, bounding_box: { x: 0.3, y: 0.3, width: 0.3, height: 0.3 }, source: 'MANUAL_CORRECTION', confidence: null },
        { frame_number: 2, bounding_box: { x: 0.31, y: 0.31, width: 0.3, height: 0.3 }, source: 'RETRACKED', confidence: null },
      ],
    };
    const runPosts: unknown[][] = [];
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url === '/api/v1/studies/mv-2026-009') {
        return Promise.resolve({ ok: true, json: async () => videoStudy });
      }
      if (url === '/api/v1/studies/mv-2026-009/tracking-sessions' && (!init?.method || init.method === 'GET')) {
        return Promise.resolve({ ok: true, json: async () => [] });
      }
      if (url === '/api/v1/studies/mv-2026-009/tracking-sessions') {
        return Promise.resolve({ ok: true, json: async () => session });
      }
      if (url === '/api/v1/tracking-sessions/session-1/runs' && init?.method === 'POST') {
        runPosts.push(JSON.parse(String(init.body)));
        return Promise.resolve({ ok: true, json: async () => (runPosts.length === 1 ? completedRun : correctedRun) });
      }
      if (url.startsWith('/api/v1/tracking-runs/')) {
        return Promise.resolve({ ok: true, json: async () => completedRun });
      }
      return Promise.reject(new Error('unexpected request'));
    });
    vi.stubGlobal('fetch', fetchMock);
    renderWorkbench();
    await screen.findByText('synthetic-ultrasound.mp4');

    drawRoi(160, 120, 480, 360);
    fireEvent.click(screen.getByRole('button', { name: /Start tracking run/ }));
    await screen.findByText(/Runs in this session \(1\)/);

    fireEvent.click(screen.getByRole('button', { name: /Correct from current frame/ }));
    expect(screen.getByRole('button', { name: /Drawing correction ROI/ })).toHaveAttribute('aria-pressed', 'true');
    drawRoi(200, 140, 400, 340);

    expect(await screen.findByText(/Runs in this session \(2\)/)).toBeInTheDocument();
    expect(runPosts[1]).toMatchObject({
      tracker_name: 'CSRT',
      start_frame: 0,
      initial_source: 'MANUAL_CORRECTION',
    });
    expect(screen.getAllByText(/correction/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/· initial/).length).toBeGreaterThan(0);
  });

  it('polls a background run to completion and offers cancellation while running', async () => {
    const pendingRun = { ...completedRun, status: 'PENDING', observations: [] };
    const runningRun = { ...completedRun, status: 'RUNNING', observations: [completedRun.observations[0]] };
    let polls = 0;
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url === '/api/v1/studies/mv-2026-009') {
        return Promise.resolve({ ok: true, json: async () => videoStudy });
      }
      if (url === '/api/v1/studies/mv-2026-009/tracking-sessions' && (!init?.method || init.method === 'GET')) {
        return Promise.resolve({ ok: true, json: async () => [] });
      }
      if (url === '/api/v1/studies/mv-2026-009/tracking-sessions') {
        return Promise.resolve({ ok: true, json: async () => session });
      }
      if (url === '/api/v1/tracking-sessions/session-1/runs' && init?.method === 'POST') {
        return Promise.resolve({ ok: true, json: async () => pendingRun });
      }
      if (url.startsWith('/api/v1/tracking-runs/') && url.endsWith('/cancel')) {
        return Promise.resolve({ ok: true, json: async () => ({ ...completedRun, status: 'CANCELLED' }) });
      }
      if (url.startsWith('/api/v1/tracking-runs/')) {
        polls += 1;
        return Promise.resolve({ ok: true, json: async () => (polls === 1 ? runningRun : completedRun) });
      }
      return Promise.reject(new Error('unexpected request'));
    });
    vi.stubGlobal('fetch', fetchMock);
    renderWorkbench();
    await screen.findByText('synthetic-ultrasound.mp4');

    drawRoi(160, 120, 480, 360);
    fireEvent.click(screen.getByRole('button', { name: /Start tracking run/ }));
    // Let the background job start and the first poll land before asserting
    // (mutation, query mount, and first refetch all resolve asynchronously).
    await new Promise((resolve) => setTimeout(resolve, 120));

    expect(screen.getAllByText('RUNNING').length).toBeGreaterThan(0);
    expect(screen.getByRole('button', { name: /Cancel run/ })).toBeInTheDocument();
    expect(screen.getByText(/executing in the background/)).toBeInTheDocument();

    expect(await screen.findAllByText('COMPLETED')).not.toHaveLength(0);
    expect(screen.queryByRole('button', { name: /Cancel run/ })).not.toBeInTheDocument();
    expect(polls).toBeGreaterThanOrEqual(2);
  });

  it('blocks the workbench for non-video studies', async () => {
    const imageStudy = { ...videoStudy, study_type: 'IMAGE' as const };
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => imageStudy,
    }));
    renderWorkbench(imageStudy);

    expect(await screen.findByText('Video study required')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Start tracking run/ })).not.toBeInTheDocument();
  });

  it('shows a codec explanation when the video element fails to load', async () => {
    renderWorkbench();
    const video = await screen.findByLabelText('Study video playback');
    fireEvent(video, new Event('error'));

    expect(await screen.findByText(/cannot be played in your browser/i)).toBeInTheDocument();
  });

  it('restores persisted session and run history on mount', async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url === '/api/v1/studies/mv-2026-009') {
        return Promise.resolve({ ok: true, json: async () => videoStudy });
      }
      if (url === '/api/v1/studies/mv-2026-009/tracking-sessions') {
        return Promise.resolve({ ok: true, json: async () => [session] });
      }
      if (url === '/api/v1/tracking-sessions/session-1/runs') {
        return Promise.resolve({ ok: true, json: async () => [completedRun] });
      }
      if (url.startsWith('/api/v1/tracking-runs/')) {
        return Promise.resolve({ ok: true, json: async () => completedRun });
      }
      return Promise.reject(new Error(`unexpected request: ${url}`));
    });
    vi.stubGlobal('fetch', fetchMock);
    renderWorkbench();

    expect(await screen.findByText(/Runs in this session \(1\)/)).toBeInTheDocument();
    expect(screen.getAllByText('COMPLETED').length).toBeGreaterThan(0);
    expect(screen.getByText(/2 observations/)).toBeInTheDocument();
  });
});
