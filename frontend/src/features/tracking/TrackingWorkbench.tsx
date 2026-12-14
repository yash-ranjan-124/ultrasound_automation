import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Crosshair, GitBranch, OctagonX, RotateCw, ScanEye } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import {
  cancelTrackingRun,
  createTrackingSession,
  getTrackingRun,
  listTrackingRuns,
  listTrackingSessions,
  startTrackingRun,
  videoUrl,
} from '../../api/tracking';
import type { TrackingRun } from '../../api/tracking';
import { frameAtTime } from '../../lib/frames';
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
  const queryClient = useQueryClient();
  const metadata = useMemo(() => readVideoMetadata(study.metadata), [study.metadata]);
  const player = useVideoPlayer(metadata);

  const [roi, setRoi] = useState<SelectedRoi | null>(null);
  const [roiNotice, setRoiNotice] = useState<string | null>(null);
  const [trackerName, setTrackerName] = useState<string>('CSRT');
  const [runs, setRuns] = useState<TrackingRun[]>([]);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [correctionArmed, setCorrectionArmed] = useState(false);
  const sessionIdRef = useRef<string | null>(null);

  const getTime = useCallback(() => player.videoRef.current?.currentTime ?? 0, [player.videoRef]);

  const sessionsQuery = useQuery({
    queryKey: ['tracking-sessions', studyId],
    queryFn: () => listTrackingSessions(studyId),
    enabled: study.study_type === 'VIDEO',
  });
  const loadedSessionId = sessionsQuery.data?.length
    ? sessionsQuery.data[sessionsQuery.data.length - 1].id
    : null;

  const runsQuery = useQuery({
    queryKey: ['tracking-runs', loadedSessionId],
    queryFn: () => listTrackingRuns(loadedSessionId!),
    enabled: Boolean(loadedSessionId),
  });

  useEffect(() => {
    if (loadedSessionId && !sessionIdRef.current) {
      sessionIdRef.current = loadedSessionId;
    }
  }, [loadedSessionId]);

  useEffect(() => {
    const persisted = runsQuery.data;
    if (!persisted?.length) {
      return;
    }
    setRuns((previous) => {
      const merged = new Map<string, TrackingRun>();
      for (const item of persisted) {
        merged.set(item.id, item);
      }
      for (const item of previous) {
        merged.set(item.id, item);
      }
      return Array.from(merged.values());
    });
    setActiveRunId((current) => current ?? persisted[persisted.length - 1].id);
  }, [runsQuery.data]);

  const videoSize = metadata.width && metadata.height
    ? { width: metadata.width, height: metadata.height }
    : null;

  const mutation = useMutation({
    mutationFn: async ({ correction }: { correction: boolean }) => {
      if (!roi) {
        throw new Error('Select a region of interest before starting a tracking run.');
      }
      if (!sessionIdRef.current) {
        const session = await createTrackingSession(studyId);
        sessionIdRef.current = session.id;
      }
      return startTrackingRun(sessionIdRef.current, {
        tracker_name: trackerName,
        start_frame: roi.frame,
        initial_bounding_box: roi.rect,
        ...(correction ? { initial_source: 'MANUAL_CORRECTION' as const } : {}),
      });
    },
  });

  const handleRoiSelected = useCallback((rect: NormalizedRect) => {
    const currentFrame = frameAtTime(getTime(), metadata.fps, metadata.frameCount);
    const selected = { rect, frame: currentFrame };
    setRoi(selected);
    setRoiNotice(null);
    if (correctionArmed && runs.length > 0) {
      setCorrectionArmed(false);
      mutation.mutate({ correction: true });
    }
  }, [correctionArmed, getTime, metadata.fps, metadata.frameCount, runs.length, mutation]);

  const handleInvalidRoi = useCallback(() => {
    setRoiNotice('The selected region is too small. Draw a larger rectangle over the target.');
  }, []);

  const handleDrawStart = useCallback(() => {
    player.pause();
  }, [player]);

  useEffect(() => {
    if (mutation.data) {
      setRuns((previous) => [
        ...previous.filter((item) => item.id !== mutation.data!.id),
        mutation.data!,
      ]);
      setActiveRunId(mutation.data.id);
    }
  }, [mutation.data]);

  // Poll the active run until it reaches a terminal state.
  const activeRunQuery = useQuery({
    queryKey: ['tracking-run', activeRunId],
    queryFn: ({ signal }) => {
      if (!activeRunId) {
        throw new Error('No active run.');
      }
      return getTrackingRun(activeRunId, signal);
    },
    enabled: Boolean(activeRunId),
    refetchInterval: (query) => (
      query.state.data && ['PENDING', 'RUNNING'].includes(query.state.data.status) ? 400 : false
    ),
  });

  useEffect(() => {
    const refreshed = activeRunQuery.data;
    if (refreshed) {
      setRuns((previous) => {
        const index = previous.findIndex((item) => item.id === refreshed.id);
        if (index === -1 || previous[index] === refreshed) {
          return previous;
        }
        const next = [...previous];
        next[index] = refreshed;
        return next;
      });
    }
  }, [activeRunQuery.data]);

  const cancelMutation = useMutation({
    mutationFn: () => {
      if (!activeRunId) {
        throw new Error('No active run to cancel.');
      }
      return cancelTrackingRun(activeRunId);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['tracking-run', activeRunId] });
    },
  });

  const handleStartRun = () => {
    if (roi) {
      mutation.mutate({ correction: false });
    }
  };

  const activeRun = runs.find((item) => item.id === activeRunId) ?? runs[runs.length - 1] ?? null;
  const runPending = mutation.isPending;
  const runObservations = activeRun?.observations ?? [];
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

        {runs.length > 0 && (
          <section className="tracking-panel" aria-label="Run history and correction">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="tracking-panel-heading">Runs in this session ({runs.length})</h2>
              <button
                type="button"
                className={`study-button ${correctionArmed ? '' : 'secondary'}`}
                onClick={() => setCorrectionArmed((armed) => !armed)}
                disabled={runPending}
                aria-pressed={correctionArmed}
              >
                <GitBranch size={14} aria-hidden="true" />
                {correctionArmed ? 'Drawing correction ROI…' : 'Correct from current frame'}
              </button>
            </div>
            {correctionArmed && (
              <p className="tracking-hint">
                Pause on the frame to fix, then draw the corrected box. A new run starts from that
                frame with manual-correction provenance; the original run is preserved unchanged.
              </p>
            )}
            <ul className="tracking-run-list">
              {runs.map((item) => (
                <li key={item.id} className="tracking-run-item">
                  <label className="tracking-run-select">
                    <input
                      type="radio"
                      name="active-run"
                      checked={activeRun?.id === item.id}
                      onChange={() => setActiveRunId(item.id)}
                    />
                    <span className="mono text-[11px]">
                      Run {item.id.slice(0, 8)} · {item.tracker_name} · frame {item.start_frame} ·{' '}
                      {item.observations.length} obs · {item.observations[0]?.source === 'MANUAL_CORRECTION' ? 'correction' : 'initial'}
                    </span>
                  </label>
                  <span className={`tracking-status tracking-status-${item.status.toLowerCase()}`}>
                    {item.status}
                  </span>
                </li>
              ))}
            </ul>
            <p className="tracking-hint">
              Original and corrected trajectories stay in the same session for comparison.
              Select a run to overlay its trajectory during playback.
            </p>
          </section>
        )}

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

        {activeRun && (
          <section className="tracking-panel" aria-label="Tracking run result">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="tracking-panel-heading">Run {activeRun.id.slice(0, 8)}</h2>
              <span className={`tracking-status tracking-status-${activeRun.status.toLowerCase()}`}>
                {activeRun.status}
              </span>
            </div>
            <p className="mono text-[11px] text-[#5f756b]">
              {activeRun.tracker_name} from frame {activeRun.start_frame} · {activeRun.observations.length} observation{activeRun.observations.length === 1 ? '' : 's'}
            </p>
            {(activeRun.status === 'PENDING' || activeRun.status === 'RUNNING') && (
              <div className="tracking-rois">
                <p className="tracking-hint" aria-live="polite">
                  Tracking is executing in the background. Progress is saved after every frame.
                </p>
                <button
                  type="button"
                  className="study-button study-delete"
                  onClick={() => cancelMutation.mutate()}
                  disabled={cancelMutation.isPending}
                >
                  <OctagonX size={14} aria-hidden="true" />
                  {cancelMutation.isPending ? 'Cancelling…' : 'Cancel run'}
                </button>
              </div>
            )}
            {activeRun.status === 'CANCELLED' && (
              <p className="tracking-hint">
                Run cancelled. Observations recorded before cancellation are preserved above.
              </p>
            )}
            {activeRun.status === 'FAILED' && (
              <p className="tracking-warning" role="alert">
                {activeRun.error_message ?? 'The tracker stopped before completing the video.'}
                {activeRun.observations.length > 0 && ' Partial history up to the failure point is preserved and shown.'}
              </p>
            )}
            {activeRun.status === 'COMPLETED' && (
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
