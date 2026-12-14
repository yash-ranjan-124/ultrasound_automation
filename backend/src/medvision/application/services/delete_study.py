from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from medvision.domain.exceptions import StudyNotFoundError
from medvision.domain.ports import StoragePort, StudyRepository


@dataclass
class DeleteStudyService:
    """Removes a study record and its stored media.

    The stored binary is removed first; relational tracking records are
    cleaned up by their existing cascade rules. A missing binary is tolerated
    so an interrupted upload never blocks study deletion.
    """

    repository: StudyRepository
    storage: StoragePort
    cleanup_hooks: tuple[Callable[[UUID], None], ...] = ()

    def execute(self, study_id: UUID) -> None:
        study = self.repository.get_by_id(study_id)
        if study is None:
            raise StudyNotFoundError(study_id)
        if self.storage.exists(study.storage_key):
            self.storage.delete(study.storage_key)
        for hook in self.cleanup_hooks:
            hook(study_id)
        self.repository.delete(study_id)
