"""Deterministic mock inference for research pipelines.

Adapters here never load external model weights: outputs are pure functions
of the input study, which keeps experiments reproducible and eliminates
remote-code-execution risk. Real model adapters are a future, separately
reviewed phase.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from typing import BinaryIO, cast
from uuid import UUID

import nibabel as nib
import numpy as np
from nibabel import Nifti1Image
from PIL import Image

from medvision.application.services.ai_registry import (
    CompatibilityFinding,
    InferenceCommand,
    ModelCompatibilityValidator,
    ModelRegistry,
)
from medvision.domain.entities import ImagingStudy, InferenceRun
from medvision.domain.enums import JobStatus, StudyType
from medvision.domain.exceptions import StudyNotFoundError
from medvision.domain.ports import StoragePort, StudyRepository


@dataclass
class InferenceService:
    models: ModelRegistry
    validator: ModelCompatibilityValidator
    repository: StudyRepository
    storage: StoragePort
    id_factory: Callable[[], UUID] = uuid.uuid4
    clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    runs: dict[UUID, InferenceRun] = field(default_factory=dict, init=False, repr=False)

    def list_runs(self) -> list[InferenceRun]:
        return sorted(
            self.runs.values(),
            key=lambda item: item.started_at or datetime.min.replace(tzinfo=UTC),
        )

    def get_run(self, run_id: UUID) -> InferenceRun:
        run = self.runs.get(run_id)
        if run is None:
            from medvision.domain.exceptions import TrackingRunNotFoundError

            raise TrackingRunNotFoundError(run_id)
        return run

    def validate(self, model_id: str, study_id: UUID) -> CompatibilityFinding:
        study = self._study(study_id)
        return self.validator.validate(model_id, study)

    def execute(self, command: InferenceCommand) -> tuple[CompatibilityFinding, InferenceRun]:
        study = self._study(command.study_id)
        finding = self.validator.validate(command.model_id, study)
        if not finding.compatible:
            return finding, InferenceRun(
                id=self.id_factory(),
                study_id=study.id,
                use_case_id=command.model_id,
                model_id=command.model_id,
                model_version="",
                preprocessing_version="",
                started_at=self.clock(),
                completed_at=self.clock(),
                status=JobStatus.FAILED,
                result={"reasons": list(finding.reasons)},
                error_details="; ".join(finding.reasons),
                model_hash=None,
            )

        model = self.models.get(command.model_id)
        manifest_version = model.version if model else ""
        run_id = self.id_factory()
        started = self.clock()
        summary, mask_png = self._run_mock(study, command.model_id)
        mask_key = f"inference/{run_id}/mask.png"
        self.storage.save(mask_key, BytesIO(mask_png))
        run = InferenceRun(
            id=run_id,
            study_id=study.id,
            use_case_id=command.model_id,
            model_id=command.model_id,
            model_version=manifest_version,
            preprocessing_version="percentile-intensity-norm",
            started_at=started,
            completed_at=self.clock(),
            status=JobStatus.COMPLETED,
            result={"storage_key": mask_key, **summary},
            error_details=None,
            model_hash="bundled-mock",
        )
        self.runs[run_id] = run
        return finding, run

    def mask_storage_key(self, run_id: UUID) -> str:
        run = self.get_run(run_id)
        result = run.result if isinstance(run.result, dict) else {}
        key = result.get("storage_key")
        if not isinstance(key, str):
            raise ValueError("This inference run has no stored mask")
        return key

    def delete_for_study(self, study_id: UUID) -> None:
        run_ids = [run_id for run_id, run in self.runs.items() if run.study_id == study_id]
        for run_id in run_ids:
            run = self.runs.pop(run_id)
            result = run.result if isinstance(run.result, dict) else {}
            key = result.get("storage_key")
            if isinstance(key, str) and self.storage.exists(key):
                self.storage.delete(key)

    def _study(self, study_id: UUID) -> ImagingStudy:
        study = self.repository.get_by_id(study_id)
        if study is None:
            raise StudyNotFoundError(study_id)
        return study

    def _run_mock(self, study: ImagingStudy, model_id: str) -> tuple[dict[str, object], bytes]:
        content: BinaryIO = self.storage.open(study.storage_key)
        suffix = (
            ".nii.gz" if study.filename.lower().endswith(".nii.gz") else Path(study.filename).suffix
        )
        temporary: Path | None = None
        try:
            with NamedTemporaryFile(suffix=suffix, delete=False) as target:
                temporary = Path(target.name)
                copyfileobj(content, target)
                target.flush()

            if study.study_type is StudyType.NIFTI:
                volume = np.asarray(
                    cast(Nifti1Image, nib.load(str(temporary))).dataobj, dtype=np.float64
                )
                if volume.ndim == 2:
                    volume = volume[..., np.newaxis]
                middle = np.rot90(np.take(volume, volume.shape[2] // 2, axis=2))
                plane = middle[..., 0] if middle.ndim == 3 else middle
                threshold = np.percentile(plane.astype(np.float64), 75)
                mask = plane.astype(np.float64) > threshold
                coverage = float(mask.mean())
                summary: dict[str, object] = {
                    "slice_index": int(volume.shape[2] // 2),
                    "mask_coverage": round(coverage, 6),
                    "threshold": float(threshold),
                    "candidate_regions": [],
                }
                return summary, _mask_png(mask)
            raise ValueError(f"Model {model_id} cannot process a {study.study_type.value} study")
        finally:
            content.close()
            if temporary is not None:
                temporary.unlink(missing_ok=True)


def _mask_png(mask: np.ndarray) -> bytes:
    display = mask.astype(np.uint8) * 255
    output = BytesIO()
    Image.fromarray(display).save(output, format="PNG")
    return output.getvalue()
