import { Pause, Play, Rewind } from 'lucide-react';
import type { ReactNode } from 'react';
import type { VideoMetadata } from '../../lib/video-metadata';
import type { VideoPlayer } from './use-video-player';

interface VideoViewerProps {
  src: string;
  player: VideoPlayer;
  metadata: VideoMetadata;
  /** Overlay layers positioned above the video content (ROI canvas, tracking canvas). */
  children?: ReactNode;
}

function formatTime(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) {
    return '0:00';
  }
  const minutes = Math.floor(seconds / 60);
  const remainder = Math.floor(seconds % 60);
  return `${minutes}:${remainder.toString().padStart(2, '0')}`;
}

export function VideoViewer({ src, player, metadata, children }: VideoViewerProps) {
  const { videoRef, playing, currentTime, duration, frame, error, togglePlay, seekTo } = player;
  const loading = !error && duration === 0;
  const dimensionLabel = metadata.width && metadata.height
    ? `${metadata.width} × ${metadata.height} px`
    : 'Unknown dimensions';
  const fpsLabel = metadata.fps ? `${metadata.fps.toFixed(2)} fps` : 'FPS unknown';

  return (
    <div className="tracking-stage">
      <div
        className="relative overflow-hidden rounded-[4px] border border-[#cbd9ce] bg-black"
        style={metadata.width && metadata.height
          ? { aspectRatio: `${metadata.width} / ${metadata.height}` }
          : { aspectRatio: '16 / 9' }}
      >
        <video
          ref={videoRef}
          src={src}
          className="absolute inset-0 h-full w-full object-contain"
          playsInline
          preload="metadata"
          aria-label="Study video playback"
          onPlay={player.handleEvent}
          onPause={player.handleEvent}
          onTimeUpdate={player.handleEvent}
          onSeeked={player.handleEvent}
          onLoadedMetadata={player.handleEvent}
          onError={player.handleEvent}
        />
        {children}
        {loading && (
          <div className="absolute inset-0 grid place-items-center bg-[#10201c]/80" role="status">
            <p className="text-sm text-[#cfe3d6]">Loading video…</p>
          </div>
        )}
        {error && (
          <div className="absolute inset-0 grid place-items-center bg-[#20131399]" role="alert" style={{ background: 'rgba(32,19,19,0.9)' }}>
            <div className="max-w-[420px] px-6 text-center">
              <p className="text-sm font-semibold text-[#f0c9c9]">This video cannot be played in your browser</p>
              <p className="mt-2 text-[12px] leading-relaxed text-[#d8b3b3]">
                The browser could not decode this file. AVI studies commonly use codecs that browsers
                do not support; MP4 (H.264) is the recommended playback format.
              </p>
            </div>
          </div>
        )}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-3">
        <button
          type="button"
          className="tracking-icon-button"
          onClick={togglePlay}
          aria-label={playing ? 'Pause video' : 'Play video'}
          disabled={error}
        >
          {playing ? <Pause size={16} aria-hidden="true" /> : <Play size={16} aria-hidden="true" />}
        </button>
        <button
          type="button"
          className="tracking-icon-button"
          onClick={() => seekTo(0)}
          aria-label="Return to the first frame"
          disabled={error}
        >
          <Rewind size={16} aria-hidden="true" />
        </button>
        <input
          type="range"
          className="tracking-seek"
          min={0}
          max={duration || 0}
          step={0.01}
          value={Math.min(currentTime, duration || 0)}
          onChange={(event) => seekTo(Number(event.target.value))}
          aria-label="Seek position"
          disabled={error || duration === 0}
        />
        <span className="mono text-[11px] text-[#5f756b]" aria-live="polite">
          {formatTime(currentTime)} / {formatTime(duration)}
        </span>
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1 text-[11px] text-[#71837b]">
        <span>Frame <span className="mono text-[#315e53]">{frame}{metadata.frameCount ? ` / ${metadata.frameCount - 1}` : ''}</span></span>
        <span>{dimensionLabel}</span>
        <span>{fpsLabel}</span>
      </div>
    </div>
  );
}
