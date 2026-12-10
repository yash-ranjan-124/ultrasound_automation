import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { Upload } from 'lucide-react';
import {
  STUDY_MODALITIES,
  uploadStudy,
} from '../../api/studies';
import type { StudyModalityName } from '../../api/studies';
import { studyQueryKeys } from '../../hooks/use-studies';

const ACCEPTED_SUFFIXES = ['.mp4', '.avi', '.nii', '.nii.gz', '.dcm', '.png', '.jpg', '.jpeg'];

export function StudyUploadPanel() {
  const queryClient = useQueryClient();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [modality, setModality] = useState<StudyModalityName>('ULTRASOUND');
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: async () => {
      if (!file) {
        throw new Error('Choose a file to upload.');
      }
      return uploadStudy(file, modality, setProgress);
    },
    onSuccess: async () => {
      setFile(null);
      setModality('ULTRASOUND');
      setError(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
      await queryClient.invalidateQueries({ queryKey: studyQueryKeys.all });
    },
    onError: (err: Error) => {
      setError(err instanceof Error ? err.message : 'The upload could not be completed.');
    },
    onSettled: () => setProgress(null),
  });

  const pending = mutation.isPending;

  return (
    <section className="tracking-panel" aria-label="Upload a study">
      <h2 className="tracking-panel-heading">Register a study</h2>
      <p className="tracking-hint">
        Upload an imaging file and declare its modality. MP4/AVI video, NIfTI volumes,
        single-file DICOM, and PNG/JPEG images are accepted. Use synthetic or de-identified
        research data only.
      </p>
      <div className="study-upload-row">
        <label className="study-upload-file">
          <span className="sr-only">Imaging file</span>
          <Upload size={14} aria-hidden="true" />
          <input
            ref={fileInputRef}
            type="file"
            accept={ACCEPTED_SUFFIXES.join(',')}
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null);
              setError(null);
            }}
            disabled={pending}
          />
          <span className="mono text-[11px] text-[#315e53]">
            {file ? file.name : 'No file chosen'}
          </span>
        </label>
        <label className="study-upload-modality">
          <span className="eyebrow">Modality</span>
          <select
            value={modality}
            onChange={(event) => setModality(event.target.value as StudyModalityName)}
            disabled={pending}
          >
            {STUDY_MODALITIES.map((option) => (
              <option key={option} value={option}>{option}</option>
            ))}
          </select>
        </label>
        <button
          type="button"
          className="study-button"
          disabled={!file || pending}
          onClick={() => mutation.mutate()}
        >
          {pending ? `Uploading ${Math.round((progress ?? 0) * 100)}%` : 'Upload study'}
        </button>
      </div>
      {pending && progress !== null && (
        <div
          className="study-upload-progress"
          role="progressbar"
          aria-valuenow={Math.round(progress * 100)}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div className="study-upload-progress-bar" style={{ width: `${Math.round(progress * 100)}%` }} />
        </div>
      )}
      {error && <p className="tracking-warning" role="alert">{error}</p>}
      {mutation.isSuccess && !pending && (
        <p className="tracking-hint" aria-live="polite">
          Study registered successfully.
        </p>
      )}
    </section>
  );
}
