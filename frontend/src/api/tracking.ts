export interface NormalizedBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface FrameObservation {
  frame_number: number;
  bounding_box: NormalizedBox;
  source: string;
  confidence: number | null;
}

export interface TrackingSession {
  id: string;
  study_id: string;
  created_at: string;
}

export interface TrackingRun {
  id: string;
  session_id: string;
  tracker_name: string;
  start_frame: number;
  status: 'RUNNING' | 'COMPLETED' | 'FAILED' | 'CANCELLED' | 'PENDING';
  observations: FrameObservation[];
  created_at: string;
  completed_at: string | null;
  error_message: string | null;
}

async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: { Accept: 'application/json', ...(body ? { 'Content-Type': 'application/json' } : {}) },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null) as { error?: { message?: string } } | null;
    throw new Error(payload?.error?.message ?? `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export const videoUrl = (studyId: string) =>
  `/api/v1/studies/${encodeURIComponent(studyId)}/video`;

export const createTrackingSession = (studyId: string) =>
  request<TrackingSession>(`/api/v1/studies/${encodeURIComponent(studyId)}/tracking-sessions`, 'POST');

export const listTrackingSessions = (studyId: string) =>
  request<TrackingSession[]>(`/api/v1/studies/${encodeURIComponent(studyId)}/tracking-sessions`);

export const listTrackingRuns = (sessionId: string) =>
  request<TrackingRun[]>(`/api/v1/tracking-sessions/${encodeURIComponent(sessionId)}/runs`);

export const startTrackingRun = (sessionId: string, body: {
  tracker_name: string;
  start_frame: number;
  initial_bounding_box: NormalizedBox;
}) => request<TrackingRun>(`/api/v1/tracking-sessions/${encodeURIComponent(sessionId)}/runs`, 'POST', body);
