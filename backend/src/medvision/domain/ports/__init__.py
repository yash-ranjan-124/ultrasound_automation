from collections.abc import Iterator
from typing import BinaryIO, Protocol
from uuid import UUID

from medvision.domain.entities import (
    ImagingStudy,
    ModelManifest,
    TrackingRun,
    TrackingSession,
)
from medvision.domain.enums import StudyType
from medvision.domain.value_objects import (
    BoundingBox,
    RenderedFrame,
    TrackingResult,
    VideoFrame,
    VideoMetadata,
)


class StoragePort(Protocol):
    def save(self, key: str, content: BinaryIO) -> None: ...

    def open(self, key: str) -> BinaryIO: ...

    def delete(self, key: str) -> None: ...

    def exists(self, key: str) -> bool: ...


class StudyRepository(Protocol):
    def save(self, study: ImagingStudy) -> None: ...

    def get_by_id(self, study_id: UUID) -> ImagingStudy | None: ...

    def list(self) -> list[ImagingStudy]: ...

    def delete(self, study_id: UUID) -> None: ...


class TrackingSessionRepository(Protocol):
    def save(self, session: TrackingSession) -> None: ...

    def get_by_id(self, session_id: UUID) -> TrackingSession | None: ...

    def list_by_study(self, study_id: UUID) -> list[TrackingSession]: ...


class TrackingRunRepository(Protocol):
    def save(self, run: TrackingRun) -> None: ...

    def get_by_id(self, run_id: UUID) -> TrackingRun | None: ...

    def list_by_session(self, session_id: UUID) -> list[TrackingRun]: ...


class StudyMetadataReader(Protocol):
    def extract(
        self,
        study_type: StudyType,
        content: BinaryIO,
        filename: str,
    ) -> dict[str, object]: ...


class VideoReaderPort(Protocol):
    def open(self, storage_key: str, filename: str) -> None: ...

    def get_metadata(self) -> VideoMetadata: ...

    def read_frame(self, frame_number: int) -> VideoFrame: ...

    def iter_frames(self, start_frame: int = 0) -> Iterator[VideoFrame]: ...

    def close(self) -> None: ...


class VideoReaderFactory(Protocol):
    def create(self) -> VideoReaderPort: ...


class MedicalImageRenderer(Protocol):
    """Renders a stored study as displayable PNG frames for research review."""

    def render(
        self,
        study_type: StudyType,
        content: BinaryIO,
        filename: str,
        slice_index: int,
        plane: str,
        window_center: float | None,
        window_width: float | None,
    ) -> RenderedFrame: ...


class MedicalImagingModel(Protocol):
    @property
    def metadata(self) -> ModelManifest: ...

    def validate_input(self, study: ImagingStudy) -> bool: ...

    def preprocess(self, study: ImagingStudy) -> object: ...

    def predict(self, model_input: object) -> object: ...

    def postprocess(self, prediction: object) -> object: ...


class ObjectTracker(Protocol):
    @property
    def name(self) -> str: ...

    def initialize(self, frame: VideoFrame, bounding_box: BoundingBox) -> None: ...

    def track(self, frame: VideoFrame) -> TrackingResult: ...

    def reset(self) -> None: ...


class TrackerFactory(Protocol):
    def create(self, name: str) -> ObjectTracker: ...
