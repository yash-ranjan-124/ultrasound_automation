from datetime import datetime
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict

from medvision.api.dependencies import get_inference_service
from medvision.application.services import InferenceService
from medvision.application.services.ai_registry import InferenceCommand
from medvision.domain.enums import AITaskType, StudyModality
from medvision.infrastructure.storage import LocalFileStorageAdapter


class UseCaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    task_type: AITaskType
    supported_modalities: list[StudyModality]
    anatomy: str
    description: str
    intended_use: str


class ModelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    model_id: str
    display_name: str
    version: str
    source_type: str
    framework: str
    task_type: str
    supported_modalities: list[StudyModality]
    anatomy: str
    input_dimensionality: str
    preprocessing_profile: str
    output_type: str
    intended_use: str


class ValidateRequest(BaseModel):
    study_id: UUID


class CompatibilityResponse(BaseModel):
    compatible: bool
    reasons: list[str]


class InferenceRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    study_id: UUID
    use_case_id: str
    model_id: str
    model_version: str
    preprocessing_version: str
    started_at: datetime | None
    completed_at: datetime | None
    status: str
    result: object
    error_details: str | None
    model_hash: str | None


router = APIRouter(prefix="/api/v1", tags=["ai"])


@router.get("/use-cases", response_model=list[UseCaseResponse])
def list_use_cases(
    service: Annotated[InferenceService, Depends(get_inference_service)],
) -> list[UseCaseResponse]:
    from medvision.application.services.ai_registry import USE_CASES

    return [UseCaseResponse.model_validate(item) for item in USE_CASES]


@router.get("/models", response_model=list[ModelResponse])
def list_models(
    service: Annotated[InferenceService, Depends(get_inference_service)],
) -> list[ModelResponse]:
    return [ModelResponse.model_validate(model) for model in service.models.list()]


@router.get("/models/{model_id}", response_model=ModelResponse)
def get_model(
    model_id: str,
    service: Annotated[InferenceService, Depends(get_inference_service)],
) -> ModelResponse:
    from fastapi import HTTPException

    model = service.models.get(model_id)
    if model is None:
        raise HTTPException(404, "Unknown model")
    return ModelResponse.model_validate(model)


@router.post("/models/{model_id}/validate", response_model=CompatibilityResponse)
def validate_model_compatibility(
    model_id: str,
    request: ValidateRequest,
    service: Annotated[InferenceService, Depends(get_inference_service)],
) -> CompatibilityResponse:
    finding = service.validate(model_id, request.study_id)
    return CompatibilityResponse(
        compatible=finding.compatible,
        reasons=list(finding.reasons),
    )


@router.post("/models/{model_id}/infer", response_model=InferenceRunResponse)
def run_inference(
    model_id: str,
    request: ValidateRequest,
    service: Annotated[InferenceService, Depends(get_inference_service)],
) -> InferenceRunResponse:
    """Runs deterministic mock inference. Experimental research output only."""
    _, run = service.execute(InferenceCommand(study_id=request.study_id, model_id=model_id))
    return InferenceRunResponse.model_validate(run)


@router.get("/inference-runs/{run_id}", response_model=InferenceRunResponse)
def get_inference_run(
    run_id: UUID,
    service: Annotated[InferenceService, Depends(get_inference_service)],
) -> InferenceRunResponse:
    return InferenceRunResponse.model_validate(service.get_run(run_id))


@router.get("/inference-runs/{run_id}/mask", response_model=None)
def get_inference_mask(
    run_id: UUID,
    request: Request,
    service: Annotated[InferenceService, Depends(get_inference_service)],
) -> Response:
    storage = cast(LocalFileStorageAdapter, request.app.state.storage)
    key = service.mask_storage_key(run_id)
    return Response(
        content=storage.read(key),
        media_type="image/png",
        headers={"Cache-Control": "private, no-store"},
    )
