"""Research AI use-case and model registries plus compatibility validation.

The registries are deliberately static and code-reviewed: no dynamic model
loading, no remote code execution. Mock inference adapters are deterministic
so experiments are reproducible without external dependencies.
"""

from dataclasses import dataclass
from uuid import UUID

from medvision.domain.entities import AIUseCase, ImagingStudy, ModelManifest
from medvision.domain.enums import AITaskType, StudyModality, StudyType

USE_CASES: tuple[AIUseCase, ...] = (
    AIUseCase(
        id="ultrasound-object-tracking",
        name="Ultrasound object tracking",
        task_type=AITaskType.TRACKING,
        supported_modalities=(StudyModality.ULTRASOUND,),
        anatomy="operator-defined region",
        description="Frame-to-frame ROI tracking with CSRT/KCF for dynamic ultrasound sequences.",
        intended_use="Research analysis of motion in ultrasound sequences; requires expert review.",
    ),
    AIUseCase(
        id="mri-brain-segmentation",
        name="Brain MRI segmentation",
        task_type=AITaskType.SEGMENTATION,
        supported_modalities=(StudyModality.MRI,),
        anatomy="brain",
        description="Volumetric segmentation of brain structures from MRI volumes.",
        intended_use=(
            "Educational and research segmentation experiments; not a clinical measurement."
        ),
    ),
    AIUseCase(
        id="ct-lung-candidates",
        name="Lung CT candidate detection",
        task_type=AITaskType.DETECTION,
        supported_modalities=(StudyModality.CT,),
        anatomy="lung",
        description="Localization of candidate regions of interest in lung CT studies.",
        intended_use="Research candidate localization; findings are not confirmed disease.",
    ),
)


MODELS: tuple[ModelManifest, ...] = (
    ModelManifest(
        model_id="mock-mri-brain-seg",
        display_name="Deterministic MRI brain segmentation (research mock)",
        version="1.0.0",
        source_type="bundled",
        framework="numpy",
        task_type="mri-brain-segmentation",
        supported_modalities=(StudyModality.MRI,),
        anatomy="brain",
        input_dimensionality="3D",
        preprocessing_profile="percentile-intensity-norm",
        output_type="binary-mask",
        intended_use="Deterministic threshold segmentation for pipeline research and education.",
    ),
    ModelManifest(
        model_id="mock-ct-lung-candidates",
        display_name="Deterministic CT lung candidate detector (research mock)",
        version="1.0.0",
        source_type="bundled",
        framework="numpy",
        task_type="ct-lung-candidates",
        supported_modalities=(StudyModality.CT,),
        anatomy="lung",
        input_dimensionality="3D",
        preprocessing_profile="hounsfield-window",
        output_type="candidate-regions",
        intended_use=(
            "Deterministic density-threshold candidates for pipeline research and education."
        ),
    ),
)


@dataclass(frozen=True)
class CompatibilityFinding:
    compatible: bool
    reasons: tuple[str, ...]


class AIUseCaseCatalog:
    def list(self) -> tuple[AIUseCase, ...]:
        return USE_CASES

    def get(self, use_case_id: str) -> AIUseCase | None:
        return next((item for item in USE_CASES if item.id == use_case_id), None)


class ModelRegistry:
    def list(self) -> tuple[ModelManifest, ...]:
        return MODELS

    def get(self, model_id: str) -> ModelManifest | None:
        return next((item for item in MODELS if item.model_id == model_id), None)


@dataclass
class ModelCompatibilityValidator:
    """Checks a study against a model manifest before inference."""

    models: ModelRegistry

    def validate(self, model_id: str, study: ImagingStudy) -> CompatibilityFinding:
        model = self.models.get(model_id)
        if model is None:
            return CompatibilityFinding(False, (f"Unknown model '{model_id}'.",))
        reasons: list[str] = []

        if model.supported_modalities and study.modality not in model.supported_modalities:
            supported = ", ".join(item.value for item in model.supported_modalities)
            reasons.append(
                f"Model expects modality {supported} but the study is {study.modality.value}."
            )
        if model.input_dimensionality == "3D" and study.study_type not in {
            StudyType.NIFTI,
            StudyType.DICOM,
        }:
            reasons.append(
                "Model expects a volumetric study (NIfTI or DICOM) but this study is "
                f"{study.study_type.value}."
            )
        if model.input_dimensionality == "2D" and study.study_type is not StudyType.IMAGE:
            reasons.append("Model expects a 2D image study.")
        if model.task_type == "mri-brain-segmentation" and study.study_type is not StudyType.NIFTI:
            reasons.append(
                "MRI segmentation runs on NIfTI volumes; DICOM series are not supported yet."
            )
        if model.task_type == "ct-lung-candidates" and study.study_type is not StudyType.NIFTI:
            reasons.append(
                "Lung CT candidate detection runs on NIfTI volumes; "
                "DICOM series are not supported yet."
            )
        if model.status.value not in {"EXPERIMENTAL", "RESEARCH_VALIDATED", "EXTERNALLY_VALIDATED"}:
            reasons.append(f"Model status is {model.status.value}; inference is disabled.")

        return CompatibilityFinding(len(reasons) == 0, tuple(reasons))


@dataclass
class InferenceCommand:
    study_id: UUID
    model_id: str


@dataclass
class InferenceResult:
    compatible: bool
    reasons: tuple[str, ...]
    run_id: UUID | None
    summary: dict[str, object] | None
