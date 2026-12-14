from dataclasses import dataclass
from typing import BinaryIO
from uuid import UUID

from medvision.domain.exceptions import StudyNotFoundError
from medvision.domain.ports import (
    MedicalImageRenderer,
    StoragePort,
    StudyRepository,
)
from medvision.domain.value_objects import RenderedFrame


@dataclass(frozen=True)
class RenderStudyImageCommand:
    study_id: UUID
    slice_index: int
    plane: str
    window_center: float | None
    window_width: float | None


@dataclass
class RenderStudyImageService:
    """Renders a displayable frame from a stored NIfTI/DICOM/image study."""

    repository: StudyRepository
    storage: StoragePort
    renderer: MedicalImageRenderer

    def execute(self, command: RenderStudyImageCommand) -> RenderedFrame:
        study = self.repository.get_by_id(command.study_id)
        if study is None:
            raise StudyNotFoundError(command.study_id)
        content: BinaryIO = self.storage.open(study.storage_key)
        try:
            return self.renderer.render(
                study.study_type,
                content,
                study.filename,
                command.slice_index,
                command.plane,
                command.window_center,
                command.window_width,
            )
        finally:
            content.close()
