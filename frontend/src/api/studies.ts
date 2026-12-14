import type { Study } from '../types/study';

interface ApiErrorEnvelope {
  error?: {
    message?: unknown;
  };
}

export class StudyApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
    this.name = 'StudyApiError';
  }
}

async function requestStudyJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, {
    method: 'GET',
    headers: { Accept: 'application/json' },
    signal,
  });

  if (!response.ok) {
    const body = await response.json().catch(() => undefined) as ApiErrorEnvelope | undefined;
    const message = typeof body?.error?.message === 'string'
      ? body.error.message
      : `Study request returned ${response.status}`;
    throw new StudyApiError(message, response.status);
  }

  return response.json() as Promise<T>;
}

export function fetchStudies(signal?: AbortSignal): Promise<Study[]> {
  return requestStudyJson<Study[]>('/api/v1/studies', signal);
}

export function fetchStudy(studyId: string, signal?: AbortSignal): Promise<Study> {
  return requestStudyJson<Study>(`/api/v1/studies/${encodeURIComponent(studyId)}`, signal);
}

export const STUDY_MODALITIES = [
  'ULTRASOUND',
  'MRI',
  'CT',
  'XRAY',
  'UNKNOWN',
] as const;

export type StudyModalityName = (typeof STUDY_MODALITIES)[number];

export function uploadStudy(
  file: File,
  modality: StudyModalityName,
  onProgress?: (fraction: number) => void,
): Promise<Study> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append('file', file);
    form.append('modality', modality);
    const request = new XMLHttpRequest();
    request.open('POST', '/api/v1/studies');
    request.responseType = 'json';
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        onProgress?.(event.loaded / event.total);
      }
    };
    request.onload = () => {
      if (request.status >= 200 && request.status < 300) {
        resolve(request.response as Study);
      } else {
        const message = (request.response as ApiErrorEnvelope | null)?.error?.message;
        reject(new StudyApiError(
          typeof message === 'string' ? message : `Upload failed (${request.status})`,
          request.status,
        ));
      }
    };
    request.onerror = () => reject(new StudyApiError('Upload failed: network error', 0));
    request.send(form);
  });
}

export async function deleteStudy(studyId: string): Promise<void> {
  const response = await fetch(`/api/v1/studies/${encodeURIComponent(studyId)}`, {
    method: 'DELETE',
  });
  if (!response.ok) {
    const body = await response.json().catch(() => undefined) as ApiErrorEnvelope | undefined;
    const message = typeof body?.error?.message === 'string'
      ? body.error.message
      : `Delete returned ${response.status}`;
    throw new StudyApiError(message, response.status);
  }
}