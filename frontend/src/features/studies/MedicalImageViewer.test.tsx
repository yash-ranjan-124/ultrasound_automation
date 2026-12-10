import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import type { Study } from '../../types/study';
import { StudyDetailPage } from './StudyDetailPage';

const niftiStudy = {
  id: 'mv-2026-031',
  filename: 'brain-volume.nii.gz',
  study_type: 'NIFTI' as const,
  modality: 'MRI' as const,
  created_at: '2026-12-01T10:00:00Z',
  metadata: { shape: [8, 6, 12] },
};

const pngBlob = new Blob([new Uint8Array([137, 80, 78, 71])], { type: 'image/png' });

function renderDetail(study: Study) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[`/studies/${study.id}`]}>
        <Routes>
          <Route path="/studies/:studyId" element={<StudyDetailPage />} />
          <Route path="/studies" element={<div>studies</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function mockFrameResponse(headers: Record<string, string> = {}) {
  return {
    ok: true,
    headers: new Headers({ 'Content-Type': 'image/png', 'X-Frame-Count': '12', ...headers }),
    blob: async () => pngBlob,
    json: async () => ({}),
  };
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('medical image viewer', () => {
  it('renders the served PNG frame for a NIfTI study', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => niftiStudy })
      .mockResolvedValueOnce(mockFrameResponse());
    vi.stubGlobal('fetch', fetchMock);
    renderDetail(niftiStudy);

    const image = await screen.findByRole('img', { name: /axial slice 0/ });
    expect(image).toBeInTheDocument();
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/studies/mv-2026-031/frames?slice_index=0&plane=axial',
      expect.objectContaining({ headers: { Accept: 'image/png' } }),
    ));
  });

  it('offers plane switching and slice navigation for volumes', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => niftiStudy })
      .mockResolvedValue(mockFrameResponse());
    vi.stubGlobal('fetch', fetchMock);
    renderDetail(niftiStudy);

    await screen.findByRole('img', { name: /axial slice 0/ });

    fireEvent.click(screen.getByRole('button', { name: 'coronal' }));
    await screen.findByRole('img', { name: /coronal slice 0/ });
    expect(fetchMock).toHaveBeenLastCalledWith(
      '/api/v1/studies/mv-2026-031/frames?slice_index=0&plane=coronal',
      expect.any(Object),
    );

    fireEvent.change(screen.getByRole('slider', { name: 'Slice index' }), { target: { value: '5' } });
    await screen.findByRole('img', { name: /coronal slice 5/ });
  });

  it('shows window/level controls for CT studies', async () => {
    const ctStudy = { ...niftiStudy, id: 'mv-2026-032', modality: 'CT' as const, study_type: 'DICOM' as const, filename: 'chest.dcm' };
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ctStudy })
      .mockResolvedValue(mockFrameResponse());
    vi.stubGlobal('fetch', fetchMock);
    renderDetail(ctStudy);

    await screen.findByRole('img', { name: /axial slice 0/ });
    fireEvent.change(screen.getByLabelText('Window center'), { target: { value: '40' } });
    fireEvent.change(screen.getByLabelText('Window width'), { target: { value: '400' } });

    await waitFor(() => expect(fetchMock).toHaveBeenLastCalledWith(
      '/api/v1/studies/mv-2026-032/frames?slice_index=0&plane=axial&window_center=40&window_width=400',
      expect.any(Object),
    ));
  });

  it('reports rendering failures with a retry control', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => niftiStudy })
      .mockResolvedValueOnce({
        ok: false,
        status: 400,
        json: async () => ({ error: { message: 'Slice 99 is outside the volume (0..11)' } }),
      });
    vi.stubGlobal('fetch', fetchMock);
    renderDetail(niftiStudy);

    expect(await screen.findByRole('alert')).toHaveTextContent(/outside the volume/);
    expect(screen.getByRole('button', { name: /Retry/ })).toBeInTheDocument();
  });
});
