import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import type { Study } from '../../types/study';
import { StudyDetailPage } from './StudyDetailPage';

const mriStudy: Study = {
  id: 'mv-2026-041',
  filename: 'brain-volume.nii.gz',
  study_type: 'NIFTI',
  modality: 'MRI',
  created_at: '2026-12-01T10:00:00Z',
  metadata: { shape: [8, 6, 12] },
};

const models = [
  {
    model_id: 'mock-mri-brain-seg',
    display_name: 'Deterministic MRI brain segmentation',
    version: '1.0.0',
    supported_modalities: ['MRI'],
    output_type: 'binary-mask',
    intended_use: 'Educational segmentation experiments.',
  },
];

function renderDetail() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/studies/mv-2026-041']}>
        <Routes>
          <Route path="/studies/:studyId" element={<StudyDetailPage />} />
          <Route path="/studies" element={<div>studies</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('AI research panel', () => {
  it('lists compatible models, validates, and runs deterministic inference', async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url === '/api/v1/models') {
        return Promise.resolve({ ok: true, json: async () => models });
      }
      if (url === '/api/v1/models/mock-mri-brain-seg/validate' && init?.method === 'POST') {
        return Promise.resolve({
          ok: true,
          json: async () => ({ compatible: true, reasons: [] }),
        });
      }
      if (url === '/api/v1/models/mock-mri-brain-seg/infer' && init?.method === 'POST') {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            id: 'run-1234',
            status: 'COMPLETED',
            model_id: 'mock-mri-brain-seg',
            result: { mask_coverage: 0.231, threshold: 42.5, storage_key: 'inference/run-1234/mask.png' },
            error_details: null,
          }),
        });
      }
      if (url.startsWith('/api/v1/studies/') && url.includes('/frames')) {
        return Promise.resolve({
          ok: true,
          headers: new Headers({ 'Content-Type': 'image/png', 'X-Frame-Count': '12' }),
          blob: async () => new Blob([new Uint8Array([137])], { type: 'image/png' }),
          json: async () => ({}),
        });
      }
      return Promise.resolve({ ok: true, json: async () => mriStudy });
    });
    vi.stubGlobal('fetch', fetchMock);
    renderDetail();

    const radio = await screen.findByRole('radio', { name: /mock-mri-brain-seg/ });
    expect(radio).toBeInTheDocument();
    fireEvent.click(radio);

    fireEvent.click(screen.getByRole('button', { name: /Check compatibility/ }));
    await new Promise((resolve) => setTimeout(resolve, 60));
    expect(screen.getByText(/Compatible: this study matches/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Run inference/ }));
    await new Promise((resolve) => setTimeout(resolve, 60));
    expect(screen.getByText(/Inference run run-1234/)).toBeInTheDocument();
    expect(screen.getByText(/mask coverage 0.231/)).toBeInTheDocument();
    expect(screen.getByAltText(/Research segmentation mask/)).toBeInTheDocument();
    expect(screen.getByText(/not a clinical/i)).toBeInTheDocument();
  });

  it('reports incompatible models with actionable reasons', async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url === '/api/v1/models') {
        return Promise.resolve({ ok: true, json: async () => models });
      }
      if (url.endsWith('/validate') && init?.method === 'POST') {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            compatible: false,
            reasons: ['Model expects modality CT but the study is MRI.'],
          }),
        });
      }
      if (url.startsWith('/api/v1/studies/') && url.includes('/frames')) {
        return Promise.resolve({
          ok: true,
          headers: new Headers({ 'X-Frame-Count': '12' }),
          blob: async () => new Blob([new Uint8Array([137])], { type: 'image/png' }),
          json: async () => ({}),
        });
      }
      return Promise.resolve({ ok: true, json: async () => mriStudy });
    });
    vi.stubGlobal('fetch', fetchMock);
    renderDetail();

    fireEvent.click(await screen.findByRole('radio', { name: /mock-mri-brain-seg/ }));
    fireEvent.click(screen.getByRole('button', { name: /Check compatibility/ }));
    await new Promise((resolve) => setTimeout(resolve, 60));
    expect(screen.getByText(/Incompatible: Model expects modality CT/)).toBeInTheDocument();
  });
});
