import { useCallback, useMemo, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Crosshair, RotateCw, ScanEye } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import {
  createTrackingSession,
  startTrackingRun,
  videoUrl,
} from '../../api/tracking';
import type { NormalizedRect } from '../../lib/roi';
import { readVideoMetadata } from '../../lib/video-metadata';
import { useStudy } from '../../hooks/use-studies';
import { StudyLayout } from '../studies/StudyLayout';
import { RoiCanvas } from './RoiCanvas';
import { TrackingOverlay } from './TrackingOverlay';
import { VideoViewer } from './VideoViewer';
import { useVideoPlayer } from './use-video-player';

const TRACKERS = [
  { name: 'CSRT', description: 'Channel and Spatial Reliability Tracking - slower, more accurate' },
  { name: 'KCF', description: 'Kernelized Correlation Filters - faster, less accurate' },
] as const;

interface SelectedRoi {
  rect: NormalizedRect;
  frame: number;
}

export function TrackingWorkbench() {
  const { studyId } = useParams<{ studyId: string }>();
  const studyQuery = useStudy(studyId);

  if (studyQuery.isLoading) {
    return (
      <StudyLayout>
        <section className="study-main enter" aria-busy="true" aria-label="Loading tracking workbench">
          <div className="study-skeleton" style={{ height: 125 }} />
          <div className="study-skeleton" style={{ marginTop: 20, height: 320 }} />
        </section>
      </StudyLayout>
    );
  }

  if (studyQuery.isError || !studyQuery.data) {
    return (
      <StudyLayout>
        <section className="study-main enter">
          <div className="study-state" role="alert" style={{ marginTop: 28 }}>
            <h1>Study unavailable</h1>
            <p>The study service could not retrieve this record, so the tracking workbench cannot open.</p>
            <Link className="study-button secondary" to="/studies">Return to studies</Link>
          </div>
        </section>
      </StudyLayout>
    );
  }

  return <WorkbenchReady studyId={studyQuery.data.id} study={studyQuery.data} />;
}

interface WorkbenchReadyProps {
  studyId: string;
  study: NonNullable<ReturnType<typeof useStudy>['data']>;
}

function WorkbenchReady({ studyId, study }: WorkbenchReadyProps) {
  const metadata = useMemo(() => readVideoMetadata(study.metadata), [study.metadata]);
  const player = useVideoPlayer(metadata);

  const [roi, setRoi] = useState<SelectedRoi | null>(null);
  const [roiNotice, setRoiNotice] = useState<string | null>(null);
  const [trackerName, setTrackerName] = useState<string>('CSRT');

  const getTime = useCallback(() => player.videoRef.current?.currentTime ?? 0, [player.videoRef]);
  const handleActiveObservation = useCallback(() => undefined, []);

  const videoSize = metadata.width && metadata.height
    ? { width: metadata.width, height: metadata.height }
    : null;

  const mutation = useMutation({
    mutationFn: async () => {
      if (!roi) {
        throw new Error('Select a region of interest before starting a tracking run.');
      }
      const session = await createTrackingSession(studyId);
      return startTrackingRun(session.id, {
        tracker_name: trackerName,
        start_frame: roi.frame,
        initial_bounding_box: roi.rect,
      });
    },
  });

  const handleRoiSelected = useCallback((rect: NormalizedRect) => {
    setRoi({ rect, frame: player.frame });
    setRoiNotice(null);
  }, [player.frame]);

  const handleInvalidRoi = useCallback(() => {
    setRoiNotice('The selected region is too small. Draw a larger rectangle over the target.');
  }, []);

  const handleDrawStart = useCallback(() => {
    player.pause();
  }, [player]);

  const handleStartRun = () => {
    if (roi) {
      mutation.mutate();
    }
  };

  const run = mutation.data ?? null;
  const runPending = mutation.isPending;
  const runObservations = run?.observations ?? [];
  const startDisabled = !roi || runPending;

  if (study.study_type !== 'VIDEO') {
    return (
      <StudyLayout>
        <section className="study-main enter">
          <div className="study-state" role="alert" style={{ marginTop: 28 }}>
            <span className="study-state-icon"><Crosshair size={19} aria-hidden="true" /></span>
            <h1>Video study required</h1>
            <p>Tracking is available for video studies. This record is another format and cannot be tracked here.</p>
            <Link className="study-button secondary" to="/studies">Return to studies</Link>
          </div>
        </section>
      </StudyLayout>
    );
  }

  return (
    <StudyLayout>
      <article className="study-main enter">
        <div className="study-detail-top">
          <Link to="/studies" className="study-back">← All studies</Link>
          <span className="eyebrow text-[#71837b]">Tracking workbench / research preview</span>
        </div>

        <header className="study-detail-head">
          <div className="study-detail-file">
            <span className="study-file-mark" aria-hidden="true"><ScanEye size={20} strokeWidth={1.4} /></span>
            <div className="min-w-0">
              <p className="study-kicker eyebrow">Video tracking</p>
              <h1 className="study-detail-title">{study.filename}</h1>
              <p className="study-detail-id">Study ID · {studyId}</p>
            </div>
          </div>
        </header>

        <VideoViewer src={videoUrl(studyId)} player={player} metadata={metadata}>
          <TrackingOverlay
            observations={runObservations}
            videoSize={videoSize}
            fps={metadata.fps}
            frameCount={metadata.frameCount}
            getTime={getTime}
            onActiveObservationChange={handleActiveObservation}
          />
          <RoiCanvas
            videoSize={videoSize}
            committedRoi={roi?.rect ?? null}
            disabled={runPending}
            onDrawStart={handleDrawStart}
            onRoiSelected={handleRoiSelected}
            onInvalidRoi={handleInvalidRoi}
          />
        </VideoViewer>

        <section className="tracking-panel" aria-label="Region of interest">
          <h2 className="tracking-panel-heading">Region of interest</h2>
          <p className="tracking-hint">
            Pause the video on a clear frame, then drag a rectangle over the target.
            Coordinates are stored normalized relative to the video content.
          </p>
          {roi ? (
            <div className="tracking-rois">
              <p className="mono text-[11px] text-[#315e53]" aria-live="polite">
                ROI @ frame {roi.frame} · x {roi.rect.x.toFixed(3)} y {roi.rect.y.toFixed(3)} w {roi.rect.width.toFixed(3)} h {roi.rect.height.toFixed(3)}
              </p>
              <button type="button" className="study-button secondary" onClick={() => setRoi(null)}>
                Clear selection
              </button>
            </div>
          ) : (
            <p className="mono text-[11px] text-[#71837b]" aria-live="polite">No ROI selected</p>
          )}
          {roiNotice && <p className="tracking-warning" role="alert">{roiNotice}</p>}
        </section>

        <section className="tracking-panel" aria-label="Tracker selection">
          <h2 className="tracking-panel-heading">Tracker</h2>
          <fieldset className="tracking-trackers">
            <legend className="sr-only">Select a tracking algorithm</legend>
            {TRACKERS.map((tracker) => (
              <label key={tracker.name} className={`tracker-option ${trackerName === tracker.name ? 'tracker-option-active' : ''}`}>
                <input
                  type="radio"
                  name="tracker"
                  value={tracker.name}
                  checked={trackerName === tracker.name}
                  onChange={() => setTrackerName(tracker.name)}
                  disabled={runPending}
                />
                <span>
                  <span className="mono text-[12px] font-semibold text-[#173d37]">{tracker.name}</span>
                  <span className="block text-[11px] text-[#71837b]">{tracker.description}</span>
                </span>
              </label>
            ))}
          </fieldset>

          <button
            type="button"
            className="study-button"
            onClick={handleStartRun}
            disabled={startDisabled}
            aria-label="Start tracking run from the selected region"
          >
            {runPending ? 'Tracking…' : 'Start tracking run'}
          </button>
          {!roi && !runPending && (
            <p className="tracking-hint">Select an ROI above to enable tracking.</p>
          )}
        </section>

        {mutation.isError && (
          <section className="tracking-panel" role="alert" aria-label="Tracking error">
            <h2 className="tracking-panel-heading">Run failed</h2>
            <p className="tracking-warning">
              {mutation.error instanceof Error ? mutation.error.message : 'The tracking run could not be started.'}
            </p>
            <button type="button" className="study-button secondary" onClick={() => mutation.reset()}>
              <RotateCw size={14} aria-hidden="true" /> Dismiss
            </button>
          </section>
        )}

        {run && (
          <section className="tracking-panel" aria-label="Tracking run result">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="tracking-panel-heading">Run {run.id.slice(0, 8)}</h2>
              <span className={`tracking-status tracking-status-${run.status.toLowerCase()}`}>
                {run.status}
              </span>
            </div>
            <p className="mono text-[11px] text-[#5f756b]">
              {run.tracker_name} from frame {run.start_frame} · {run.observations.length} observation{run.observations.length === 1 ? '' : 's'}
            </p>
            {run.status === 'FAILED' && (
              <p className="tracking-warning" role="alert">
                {run.error_message ?? 'The tracker stopped before completing the video.'}
                {run.observations.length > 0 && ' Partial history up to the failure point is preserved and shown.'}
              </p>
            )}
            {run.status === 'COMPLETED' && (
              <p className="tracking-hint">
                Green rectangle follows the tracked observation for each frame during playback.
              </p>
            )}
          </section>
        )}

        <p className="tracking-disclaimer">
          Experimental research output for education only. Tracking results are algorithmic
          predictions, require expert review, and must not be used for diagnosis.
        </p>
      </article>
    </StudyLayout>
  );
}
