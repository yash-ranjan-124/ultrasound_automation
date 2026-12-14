import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from medvision.application.commands import StartTrackingCommand
from medvision.application.dto import TrackingRunDTO
from medvision.application.services import StartTrackingService
from medvision.domain.entities import TrackingRun
from medvision.domain.enums import JobStatus, StudyType
from medvision.domain.exceptions import (
    InvalidTrackingStudyError,
    StudyNotFoundError,
    TrackingRunNotFoundError,
    TrackingSessionNotFoundError,
)

TERMINAL_STATUSES = {
    JobStatus.COMPLETED,
    JobStatus.FAILED,
    JobStatus.CANCELLED,
}


@dataclass
class TrackingJobService:
    """Runs tracking jobs on a bounded worker pool instead of the request thread.

    Jobs are submitted as PENDING runs and execute on one of at most
    `max_workers` worker threads. Progress snapshots are persisted after every
    frame so run state can be polled or streamed. Cancellation is cooperative:
    a shared event is checked between frames and the run ends CANCELLED with
    its partial history preserved.
    """

    blocking: StartTrackingService
    max_workers: int = 2
    max_pending: int = 16
    id_factory: Callable[[], UUID] = uuid4
    clock: Callable[[], datetime] = lambda: datetime.now(UTC)

    _cancel_events: dict[UUID, threading.Event] = field(
        default_factory=dict, init=False, repr=False
    )
    _futures: dict[UUID, Future[None]] = field(default_factory=dict, init=False, repr=False)
    _executor: ThreadPoolExecutor = field(init=False, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)

    def __post_init__(self) -> None:
        self._executor = ThreadPoolExecutor(
            max_workers=self.max_workers,
            thread_name_prefix="medvision-tracking",
        )

    @property
    def pending_count(self) -> int:
        with self._lock:
            return len(self._futures)

    def submit(self, command: StartTrackingCommand) -> TrackingRunDTO:
        session = self.blocking.sessions.get_by_id(command.session_id)
        if session is None:
            raise TrackingSessionNotFoundError(command.session_id)
        study = self.blocking.studies.get_by_id(session.study_id)
        if study is None:
            raise StudyNotFoundError(session.study_id)
        if study.study_type is not StudyType.VIDEO:
            raise InvalidTrackingStudyError("Tracking requires a video imaging study")

        with self._lock:
            if len(self._futures) >= self.max_pending:
                from medvision.domain.exceptions import TrackingQueueFullError

                raise TrackingQueueFullError(
                    f"Tracking queue is full ({self.max_pending} pending jobs)"
                )

            run = TrackingRun(
                id=command.run_id or self.id_factory(),
                session_id=command.session_id,
                tracker_name=command.tracker_name,
                start_frame=command.start_frame,
                status=JobStatus.PENDING,
                observations=(),
                created_at=self.clock(),
            )
            self.blocking.runs.save(run)
            command = StartTrackingCommand(
                session_id=command.session_id,
                tracker_name=command.tracker_name,
                start_frame=command.start_frame,
                initial_bounding_box=command.initial_bounding_box,
                initial_source=command.initial_source,
                run_id=run.id,
            )

            self._cancel_events[run.id] = threading.Event()
            future = self._executor.submit(self._worker, command)
            self._futures[run.id] = future
        return TrackingRunDTO.from_entity(run)

    def cancel(self, run_id: UUID) -> TrackingRunDTO:
        with self._lock:
            run = self.blocking.runs.get_by_id(run_id)
            if run is None:
                raise TrackingRunNotFoundError(run_id)
            if run.status in TERMINAL_STATUSES:
                return TrackingRunDTO.from_entity(run)

            event = self._cancel_events.get(run_id)
            if event is not None:
                event.set()

            pending = self.blocking.runs.get_by_id(run_id)
            if pending is not None and pending.status is JobStatus.PENDING:
                from dataclasses import replace

                cancelled = replace(
                    pending,
                    status=JobStatus.CANCELLED,
                    completed_at=self.clock(),
                )
                self.blocking.runs.save(cancelled)
                return TrackingRunDTO.from_entity(cancelled)
        return TrackingRunDTO.from_entity(run)

    def shutdown(self, wait: bool = True) -> None:
        with self._lock:
            for event in self._cancel_events.values():
                event.set()
        self._executor.shutdown(wait=wait)

    def _worker(self, command: StartTrackingCommand) -> None:
        run_id = command.run_id
        assert run_id is not None
        event = self._cancel_events.get(run_id)
        should_cancel = event.is_set if event is not None else (lambda: False)
        try:
            self.blocking.execute(
                command,
                should_cancel=should_cancel,
                on_progress=self.blocking.runs.save,
            )
        except Exception as exc:
            # The blocking service persists FAILED snapshots for failures after
            # run creation. Failures before that (e.g. an unsupported tracker)
            # leave our PENDING placeholder: mark it FAILED here.
            existing = self.blocking.runs.get_by_id(run_id)
            if existing is not None and existing.status not in TERMINAL_STATUSES:
                from dataclasses import replace

                failed = replace(
                    existing,
                    status=JobStatus.FAILED,
                    completed_at=self.clock(),
                    error_message=str(exc)[:512],
                )
                self.blocking.runs.save(failed)
        finally:
            with self._lock:
                self._futures.pop(run_id, None)
                self._cancel_events.pop(run_id, None)
