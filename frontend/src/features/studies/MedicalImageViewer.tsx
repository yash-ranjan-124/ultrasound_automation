import { useCallback, useEffect, useRef, useState } from 'react';
import { RotateCw } from 'lucide-react';

const PLANES = ['axial', 'coronal', 'sagittal'] as const;
type Plane = (typeof PLANES)[number];

interface MedicalImageViewerProps {
  studyId: string;
  studyType: 'NIFTI' | 'DICOM' | 'IMAGE';
  modality: string;
}

function frameUrl(
  studyId: string,
  sliceIndex: number,
  plane: Plane,
  windowCenter: number | null,
  windowWidth: number | null,
) {
  const params = new URLSearchParams({ slice_index: String(sliceIndex), plane });
  if (windowCenter !== null && windowWidth !== null) {
    params.set('window_center', String(windowCenter));
    params.set('window_width', String(windowWidth));
  }
  return `/api/v1/studies/${encodeURIComponent(studyId)}/frames?${params.toString()}`;
}

/**
 * Displays NIfTI/DICOM/image studies as server-rendered PNG frames with
 * slice navigation, plane selection, and (for CT) window/level controls.
 */
export function MedicalImageViewer({ studyId, studyType, modality }: MedicalImageViewerProps) {
  const [plane, setPlane] = useState<Plane>('axial');
  const [sliceIndex, setSliceIndex] = useState(0);
  const [sliceCount, setSliceCount] = useState(1);
  const [windowCenter, setWindowCenter] = useState<number | null>(null);
  const [windowWidth, setWindowWidth] = useState<number | null>(null);
  const [imageSrc, setImageSrc] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const abortControllerRef = useRef<AbortController | null>(null);

  const loadFrame = useCallback(() => {
    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;
    const { signal } = controller;

    setLoading(true);
    setError(null);
    fetch(
      frameUrl(studyId, sliceIndex, plane, windowCenter, windowWidth),
      { signal, headers: { Accept: 'image/png' } },
    )
      .then(async (response) => {
        if (!response.ok) {
          const payload = await response.json().catch(() => null) as { error?: { message?: string } } | null;
          throw new Error(payload?.error?.message ?? `Frame request returned ${response.status}`);
        }
        const count = Number(response.headers.get('X-Frame-Count'));
        if (Number.isFinite(count) && count > 0) {
          setSliceCount(count);
        }
        return response.blob();
      })
      .then((blob) => {
        if (signal.aborted) {
          return;
        }
        setImageSrc((previous) => {
          if (previous) {
            URL.revokeObjectURL(previous);
          }
          return URL.createObjectURL(blob);
        });
      })
      .catch((cause: unknown) => {
        if (signal.aborted || (cause instanceof DOMException && cause.name === 'AbortError')) {
          return;
        }
        setError(cause instanceof Error ? cause.message : 'The frame could not be rendered.');
      })
      .finally(() => {
        if (!signal.aborted) {
          setLoading(false);
        }
      });
  }, [studyId, sliceIndex, plane, windowCenter, windowWidth]);

  useEffect(() => {
    loadFrame();
    return () => {
      abortControllerRef.current?.abort();
    };
  }, [loadFrame]);

  useEffect(() => () => {
    if (imageSrc) {
      URL.revokeObjectURL(imageSrc);
    }
  }, [imageSrc]);

  const isVolume = studyType === 'NIFTI';
  const showWindowControls = modality === 'CT';

  return (
    <section className="tracking-panel" aria-label="Medical image viewer">
      <h2 className="tracking-panel-heading">Image review</h2>
      <div className="viewer-frame">
        {imageSrc && !error && (
          <img
            src={imageSrc}
            alt={`Rendered ${plane} slice ${sliceIndex} of this ${studyType} study`}
            className="viewer-image"
          />
        )}
        {loading && !error && <p className="viewer-state" role="status">Rendering frame…</p>}
        {error && (
          <div className="viewer-state" role="alert">
            <p>{error}</p>
            <button
              type="button"
              className="study-button secondary"
              onClick={() => loadFrame()}
            >
              <RotateCw size={14} aria-hidden="true" /> Retry
            </button>
          </div>
        )}
      </div>

      <div className="viewer-controls">
        {isVolume && (
          <label className="viewer-plane">
            <span className="eyebrow">Plane</span>
            {PLANES.map((option) => (
              <button
                key={option}
                type="button"
                className={`study-button secondary ${plane === option ? 'study-button-active' : ''}`}
                aria-pressed={plane === option}
                onClick={() => {
                  setPlane(option);
                  setSliceIndex(0);
                }}
              >
                {option}
              </button>
            ))}
          </label>
        )}
        {sliceCount > 1 && (
          <label className="viewer-slice">
            <span className="eyebrow">Slice</span>
            <input
              type="range"
              min={0}
              max={sliceCount - 1}
              value={Math.min(sliceIndex, sliceCount - 1)}
              onChange={(event) => setSliceIndex(Number(event.target.value))}
              aria-label="Slice index"
            />
            <span className="mono text-[11px] text-[#315e53]">{sliceIndex} / {sliceCount - 1}</span>
          </label>
        )}
        {showWindowControls && (
          <div className="viewer-window">
            <label className="viewer-window-field">
              <span className="eyebrow">Center</span>
              <input
                type="number"
                value={windowCenter ?? ''}
                placeholder="auto"
                onChange={(event) => setWindowCenter(event.target.value === '' ? null : Number(event.target.value))}
                aria-label="Window center"
              />
            </label>
            <label className="viewer-window-field">
              <span className="eyebrow">Width</span>
              <input
                type="number"
                value={windowWidth ?? ''}
                placeholder="auto"
                onChange={(event) => setWindowWidth(event.target.value === '' ? null : Number(event.target.value))}
                aria-label="Window width"
              />
            </label>
          </div>
        )}
      </div>
      <p className="tracking-hint">
        Server-rendered research view. Single-file DICOM display is not full DICOM-series
        support; NIfTI orientation follows the stored affine with standard radiological
        rotation applied per slice.
      </p>
    </section>
  );
}
