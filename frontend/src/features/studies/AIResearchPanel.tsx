import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { BrainCircuit, ShieldQuestion } from 'lucide-react';

interface ModelSummary {
  model_id: string;
  display_name: string;
  version: string;
  supported_modalities: string[];
  output_type: string;
  intended_use: string;
}

interface CompatibilityResponse {
  compatible: boolean;
  reasons: string[];
}

interface InferenceRunResponse {
  id: string;
  status: string;
  model_id: string;
  result: Record<string, unknown> | null;
  error_details: string | null;
}

async function requestJson<T>(path: string, method: 'GET' | 'POST', body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: { Accept: 'application/json', ...(body ? { 'Content-Type': 'application/json' } : {}) },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null) as { error?: { message?: string } } | null;
    throw new Error(payload?.error?.message ?? `Request returned ${response.status}`);
  }
  return response.json() as Promise<T>;
}

/**
 * Research panel for MRI/CT studies: pick a registered model, check
 * compatibility against the study, and run deterministic mock inference.
 */
export function AIResearchPanel({ studyId, modality }: { studyId: string; modality: string }) {
  const [selectedModel, setSelectedModel] = useState<string | null>(null);
  const [inferenceRun, setInferenceRun] = useState<InferenceRunResponse | null>(null);

  const modelsQuery = useQuery({
    queryKey: ['ai-models'],
    queryFn: () => requestJson<ModelSummary[]>('/api/v1/models', 'GET'),
  });

  const models = (modelsQuery.data ?? []).filter((model) =>
    model.supported_modalities.includes(modality),
  );

  const validateMutation = useMutation({
    mutationFn: () => {
      if (!selectedModel) {
        throw new Error('Select a model first.');
      }
      return requestJson<CompatibilityResponse>(
        `/api/v1/models/${encodeURIComponent(selectedModel)}/validate`,
        'POST',
        { study_id: studyId },
      );
    },
  });

  const inferMutation = useMutation({
    mutationFn: () => {
      if (!selectedModel) {
        throw new Error('Select a model first.');
      }
      return requestJson<InferenceRunResponse>(
        `/api/v1/models/${encodeURIComponent(selectedModel)}/infer`,
        'POST',
        { study_id: studyId },
      );
    },
    onSuccess: (run) => setInferenceRun(run),
  });

  return (
    <section className="tracking-panel" aria-label="AI research experiments">
      <h2 className="tracking-panel-heading">Model experiments</h2>
      <p className="tracking-hint">
        Registered research models for {modality} studies. Compatibility is validated before
        inference; available adapters are deterministic research mocks, and every output requires
        expert review.
      </p>

      {modelsQuery.isLoading && <p className="tracking-hint">Loading model registry…</p>}
      {modelsQuery.isError && (
        <p className="tracking-warning" role="alert">The model registry is unavailable.</p>
      )}
      {modelsQuery.isSuccess && models.length === 0 && (
        <p className="tracking-hint">No registered models support this study's modality yet.</p>
      )}

      {models.length > 0 && (
        <div className="tracking-trackers">
          {models.map((model) => (
            <label
              key={model.model_id}
              className={`tracker-option ${selectedModel === model.model_id ? 'tracker-option-active' : ''}`}
            >
              <input
                type="radio"
                name="ai-model"
                value={model.model_id}
                checked={selectedModel === model.model_id}
                onChange={() => {
                  setSelectedModel(model.model_id);
                  setInferenceRun(null);
                }}
              />
              <span>
                <span className="mono text-[12px] font-semibold text-[#173d37]">
                  {model.model_id} v{model.version}
                </span>
                <span className="block text-[11px] text-[#71837b]">{model.intended_use}</span>
              </span>
            </label>
          ))}
        </div>
      )}

      {models.length > 0 && (
        <div className="study-upload-row">
          <button
            type="button"
            className="study-button secondary"
            disabled={!selectedModel || validateMutation.isPending}
            onClick={() => validateMutation.mutate()}
          >
            <ShieldQuestion size={14} aria-hidden="true" /> Check compatibility
          </button>
          <button
            type="button"
            className="study-button"
            disabled={!selectedModel || inferMutation.isPending}
            onClick={() => inferMutation.mutate()}
          >
            <BrainCircuit size={14} aria-hidden="true" />
            {inferMutation.isPending ? 'Running…' : 'Run inference'}
          </button>
        </div>
      )}

      {validateMutation.data && (
        <div
          className={validateMutation.data.compatible ? 'tracking-hint' : 'tracking-warning'}
          role="status"
        >
          {validateMutation.data.compatible
            ? 'Compatible: this study matches the model manifest.'
            : `Incompatible: ${validateMutation.data.reasons.join(' ')}`}
        </div>
      )}

      {inferMutation.isError && (
        <p className="tracking-warning" role="alert">
          {inferMutation.error instanceof Error ? inferMutation.error.message : 'Inference failed.'}
        </p>
      )}

      {inferenceRun && (
        <div className="tracking-panel" style={{ marginTop: 14 }} aria-label="Inference result">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="tracking-panel-heading">Inference run {inferenceRun.id.slice(0, 8)}</h2>
            <span className={`tracking-status tracking-status-${inferenceRun.status.toLowerCase()}`}>
              {inferenceRun.status}
            </span>
          </div>
          {inferenceRun.status === 'COMPLETED' && inferenceRun.result && (
            <>
              <p className="mono text-[11px] text-[#5f756b]">
                mask coverage {String(inferenceRun.result.mask_coverage ?? '—')} · threshold{' '}
                {String(inferenceRun.result.threshold ?? '—')}
              </p>
              <img
                src={`/api/v1/inference-runs/${inferenceRun.id}/mask`}
                alt="Research segmentation mask from deterministic mock inference"
                className="viewer-image"
                style={{ marginTop: 10 }}
              />
            </>
          )}
          {inferenceRun.status === 'FAILED' && (
            <p className="tracking-warning" role="alert">{inferenceRun.error_details}</p>
          )}
          <p className="tracking-hint">
            Experimental research prediction from a deterministic mock adapter. Not a clinical
            measurement or diagnosis.
          </p>
        </div>
      )}
    </section>
  );
}
