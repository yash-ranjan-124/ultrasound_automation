from dataclasses import dataclass
from uuid import UUID

from medvision.application.dto import StudyDTO, VideoPlaybackDTO
from medvision.domain.enums import StudyType
from medvision.domain.exceptions import StudyNotFoundError, VideoPlaybackNotSupportedError
from medvision.domain.ports import StudyRepository


@dataclass
class StudyCatalogService:
    repository: StudyRepository

    def list(self) -> list[StudyDTO]:
        return [StudyDTO.from_entity(study) for study in self.repository.list()]

    def get(self, study_id: UUID) -> StudyDTO:
        study = self.repository.get_by_id(study_id)
        if study is None:
            raise StudyNotFoundError(study_id)
        return StudyDTO.from_entity(study)

    def get_video_playback(self, study_id: UUID) -> VideoPlaybackDTO:
        """Resolve the stored media location for browser playback of a video study."""
        study = self.repository.get_by_id(study_id)
        if study is None:
            raise StudyNotFoundError(study_id)
        if study.study_type is not StudyType.VIDEO:
            raise VideoPlaybackNotSupportedError(study_id)
        return VideoPlaybackDTO.from_entity(study)
