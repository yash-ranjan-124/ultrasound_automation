import { useCallback, useMemo, useRef, useState } from 'react';
import type { SyntheticEvent } from 'react';
import { frameAtTime } from '../../lib/frames';
import type { VideoMetadata } from '../../lib/video-metadata';

export interface VideoPlayer {
  videoRef: React.RefObject<HTMLVideoElement>;
  playing: boolean;
  /** Latest time reported by the element, updated at least on every timeupdate tick. */
  currentTime: number;
  duration: number;
  frame: number;
  error: boolean;
  togglePlay: () => void;
  pause: () => void;
  seekTo: (time: number) => void;
  handleEvent: (event: SyntheticEvent<HTMLVideoElement>) => void;
}

/**
 * Owns the media element state for the tracking workbench. The returned
 * `handleEvent` is attached to the <video> element for play, pause,
 * timeupdate, loadedmetadata and error events, keeping a single source of
 * truth for playback state outside of React's synthetic event system.
 */
export function useVideoPlayer(metadata: VideoMetadata): VideoPlayer {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [error, setError] = useState(false);

  const togglePlay = useCallback(() => {
    const video = videoRef.current;
    if (!video) {
      return;
    }
    if (video.paused || video.ended) {
      video.play().catch(() => setError(true));
    } else {
      video.pause();
    }
  }, []);

  const pause = useCallback(() => {
    videoRef.current?.pause();
  }, []);

  const seekTo = useCallback((time: number) => {
    const video = videoRef.current;
    if (!video || !Number.isFinite(time) || time < 0) {
      return;
    }
    const bounded = duration > 0 ? Math.min(time, duration) : time;
    video.currentTime = bounded;
    setCurrentTime(bounded);
  }, [duration]);

  const handleEvent = useCallback((event: SyntheticEvent<HTMLVideoElement>) => {
    const video = event.currentTarget;
    switch (event.type) {
      case 'play':
        setPlaying(true);
        break;
      case 'pause':
        setPlaying(false);
        break;
      case 'timeupdate':
      case 'seeked':
        setCurrentTime(video.currentTime);
        break;
      case 'loadedmetadata':
        setDuration(Number.isFinite(video.duration) ? video.duration : 0);
        setError(false);
        break;
      case 'error':
        setError(true);
        setPlaying(false);
        break;
      default:
        break;
    }
  }, []);

  const frame = frameAtTime(currentTime, metadata.fps, metadata.frameCount);

  return useMemo(
    () => ({
      videoRef,
      playing,
      currentTime,
      duration,
      frame,
      error,
      togglePlay,
      pause,
      seekTo,
      handleEvent,
    }),
    [playing, currentTime, duration, frame, error, togglePlay, pause, seekTo, handleEvent],
  );
}
