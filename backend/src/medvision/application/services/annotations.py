"""Human-in-the-loop study annotations with auditable revision history.

Annotations are append-only: correcting one creates a new record that
supersedes the original, which is retained unchanged for audit.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from medvision.domain.entities import StudyAnnotation
from medvision.domain.exceptions import StudyNotFoundError
from medvision.domain.ports import StudyRepository
from medvision.domain.value_objects import BoundingBox


class AnnotationNotFoundError(Exception):
    """Raised when a referenced annotation does not exist."""


@dataclass(frozen=True)
class CreateAnnotationCommand:
    study_id: UUID
    frame_number: int
    bounding_box: BoundingBox
    label: str
    author: str
    supersedes: UUID | None


@dataclass
class AnnotationService:
    repository: StudyRepository
    id_factory: Callable[[], UUID] = uuid4
    clock: Callable[[], datetime] = lambda: datetime.now(UTC)

    def __post_init__(self) -> None:
        self._annotations: dict[UUID, StudyAnnotation] = {}
        self._lock = threading.Lock()

    def create(self, command: CreateAnnotationCommand) -> StudyAnnotation:
        if self.repository.get_by_id(command.study_id) is None:
            raise StudyNotFoundError(command.study_id)
        with self._lock:
            if command.supersedes is not None:
                previous = self._annotations.get(command.supersedes)
                if previous is None or previous.study_id != command.study_id:
                    raise AnnotationNotFoundError(command.supersedes)
            annotation = StudyAnnotation(
                id=self.id_factory(),
                study_id=command.study_id,
                frame_number=command.frame_number,
                bounding_box=command.bounding_box,
                label=command.label,
                author=command.author,
                supersedes=command.supersedes,
                created_at=self.clock(),
            )
            self._annotations[annotation.id] = annotation
        return annotation

    def list_for_study(self, study_id: UUID) -> list[StudyAnnotation]:
        with self._lock:
            return sorted(
                (item for item in self._annotations.values() if item.study_id == study_id),
                key=lambda item: (item.frame_number, item.created_at),
            )

    def delete_for_study(self, study_id: UUID) -> None:
        with self._lock:
            to_delete = [
                annotation_id
                for annotation_id, item in self._annotations.items()
                if item.study_id == study_id
            ]
            for annotation_id in to_delete:
                self._annotations.pop(annotation_id, None)
