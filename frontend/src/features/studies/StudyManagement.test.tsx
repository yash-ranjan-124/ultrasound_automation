import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { StudiesPage } from './StudiesPage';
import { StudyDetailPage } from './StudyDetailPage';

const study = {
  id: 'mv-2025-041',
  filename: 'cardiac-cycle-07.dcm',
  study_type: 'DICOM' as const,
  modality: 'ULTRASOUND' as const,
  created_at: '2025-02-10T09:30:00Z',
  metadata: { rows: 640 },
};

function renderRoute(initialEntry: string) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/studies" element={<StudiesPage />} />
          <Route path="/studies/:studyId" element={<StudyDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function makeXhr(status: number, response: unknown) {
  const xhr = {
    open: vi.fn(),
    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    send: vi.fn((_form: FormData) => {
      xhr.status = status;
      xhr.response = response;
      xhr.onload?.();
    }),
    upload: { onprogress: null as ((event: ProgressEvent) => void) | null },
    responseType: 'json',
    status: 0,
    response: null as unknown,
    onload: null as (() => void) | null,
    onerror: null as (() => void) | null,
  };
  return xhr;
}

beforeEach(() => {
  window.confirm = vi.fn(() => true);
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('study upload panel', () => {
  it('uploads a chosen file with the declared modality', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValue({ ok: true, json: async () => [] });
    vi.stubGlobal('fetch', fetchMock);

    const xhrMock = makeXhr(201, study);
    vi.stubGlobal('XMLHttpRequest', vi.fn(() => xhrMock));

    renderRoute('/studies');

    const input = screen.getByLabelText(/Imaging file/) as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(['x'], 'scan.dcm')] } });
    fireEvent.change(screen.getByDisplayValue('ULTRASOUND'), { target: { value: 'MRI' } });
    fireEvent.click(screen.getByRole('button', { name: 'Upload study' }));

    expect(await screen.findByText(/Study registered successfully/)).toBeInTheDocument();
    expect(xhrMock.open).toHaveBeenCalledWith('POST', '/api/v1/studies');
    const sentForm = xhrMock.send.mock.calls[0]![0] as FormData;
    expect(sentForm.get('modality')).toBe('MRI');
  });

  it('keeps the upload disabled until a file is chosen', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => [] }));
    renderRoute('/studies');

    await screen.findByText('Registered studies');
    expect(screen.getByRole('button', { name: 'Upload study' })).toBeDisabled();
  });

  it('reports upload errors with the server message', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => [] }));
    const xhrMock = makeXhr(400, { error: { message: 'The uploaded file type is not supported.' } });
    vi.stubGlobal('XMLHttpRequest', vi.fn(() => xhrMock));

    renderRoute('/studies');

    const input = screen.getByLabelText(/Imaging file/) as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(['x'], 'notes.txt')] } });
    fireEvent.click(screen.getByRole('button', { name: 'Upload study' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/not supported/);
  });
});

describe('study deletion', () => {
  it('deletes a study after confirmation and returns to the registry', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => study })
      .mockResolvedValueOnce({ ok: true, status: 204, json: async () => null });
    vi.stubGlobal('fetch', fetchMock);
    renderRoute('/studies/mv-2025-041');

    fireEvent.click(await screen.findByRole('button', { name: /Delete study/ }));

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/studies/mv-2025-041',
      expect.objectContaining({ method: 'DELETE' }),
    ));
    expect(window.confirm).toHaveBeenCalled();
  });

  it('does not call delete when confirmation is dismissed', async () => {
    window.confirm = vi.fn(() => false);
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      headers: new Headers({ 'Content-Type': 'image/png', 'X-Frame-Count': '1' }),
      blob: async () => new Blob([new Uint8Array([137, 80])], { type: 'image/png' }),
      json: async () => ({}),
    });
    vi.stubGlobal('fetch', fetchMock);
    renderRoute('/studies/mv-2025-041');

    fireEvent.click(await screen.findByRole('button', { name: /Delete study/ }));

    const deleteCalls = fetchMock.mock.calls.filter(
      ([, init]) => (init as RequestInit | undefined)?.method === 'DELETE',
    );
    expect(deleteCalls).toHaveLength(0);
  });
});
