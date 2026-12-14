export interface NormalizedBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

export type ObservationSourceName =
  | 'MANUAL_INITIALIZATION'
  | 'AUTO_TRACKED'
  | 'MANUAL_CORRECTION'
  | 'RETRACKED';

export interface FrameObservation {
  frame_number: number;
  bounding_box: NormalizedBox;
  source: ObservationSourceName;
  confidence: number | null;
}

export interface TrackingSession {
  id: string;
  study_id: string;
  created_at: string;
}

export type TrackingRunStatus =
  | 'PENDING'
  | 'RUNNING'
  | 'COMPLETED'
  | 'FAILED'
  | 'CANCELLED';

export interface TrackingRun {
  id: string;
  session_id: string;
  tracker_name: string;
  start_frame: number;
  status: TrackingRunStatus;
  observations: FrameObservation[];
  created_at: string;
  completed_at: string | null;
  error_message: string | null;
}

export interface StartTrackingRunBody {
  tracker_name: string;
  start_frame: number;
  initial_bounding_box: NormalizedBox;
  initial_source?: 'MANUAL_INITIALIZATION' | 'MANUAL_CORRECTION';
}

interface ApiErrorEnvelope {
  error?: {
    message?: unknown;
  };
}

export class TrackingApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
    this.name = 'TrackingApiError';
  }
}

async function requestTrackingJson<T>(
  path: string,
  method: 'GET' | 'POST',
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: { Accept: 'application/json', ...(body ? { 'Content-Type': 'application/json' } : {}) },
    ...(body ? { body: JSON.stringify(body) } : {}),
    signal,
  });

  if (!response.ok) {
    const payload = await response.json().catch(() => undefined) as ApiErrorEnvelope | undefined;
    const message = typeof payload?.error?.message === 'string'
      ? payload.error.message
      : `Tracking request returned ${response.status}`;
    throw new TrackingApiError(message, response.status);
  }

  return response.json() as Promise<T>;
}

export const videoUrl = (studyId: string) =>
  `/api/v1/studies/${encodeURIComponent(studyId)}/video`;

export const createTrackingSession = (studyId: string) =>
  requestTrackingJson<TrackingSession>(
    `/api/v1/studies/${encodeURIComponent(studyId)}/tracking-sessions`,
    'POST',
  );

export const listTrackingSessions = (studyId: string) =>
  requestTrackingJson<TrackingSession[]>(
    `/api/v1/studies/${encodeURIComponent(studyId)}/tracking-sessions`,
    'GET',
  );

export const listTrackingRuns = (sessionId: string) =>
  requestTrackingJson<TrackingRun[]>(
    `/api/v1/tracking-sessions/${encodeURIComponent(sessionId)}/runs`,
    'GET',
  );

export const startTrackingRun = (sessionId: string, body: StartTrackingRunBody) =>
  requestTrackingJson<TrackingRun>(
    `/api/v1/tracking-sessions/${encodeURIComponent(sessionId)}/runs`,
    'POST',
    body,
  );

export const getTrackingRun = (runId: string, signal?: AbortSignal) =>
  requestTrackingJson<TrackingRun>(
    `/api/v1/tracking-runs/${encodeURIComponent(runId)}`,
    'GET',
    undefined,
    signal,
  );

export const cancelTrackingRun = (runId: string) =>
  requestTrackingJson<TrackingRun>(
    `/api/v1/tracking-runs/${encodeURIComponent(runId)}/cancel`,
    'POST',
  );
