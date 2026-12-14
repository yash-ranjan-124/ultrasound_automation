from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from medvision.api.dependencies import get_annotation_service
from medvision.api.schemas import BoundingBoxSchema
from medvision.application.services.annotations import (
    AnnotationNotFoundError,
    AnnotationService,
    CreateAnnotationCommand,
)
from medvision.domain.value_objects import BoundingBox

router = APIRouter(prefix="/api/v1/studies", tags=["annotations"])


class CreateAnnotationRequest(BaseModel):
    frame_number: int = Field(ge=0)
    bounding_box: BoundingBoxSchema
    label: str = Field(default="review", min_length=1, max_length=100)
    author: str = Field(default="researcher", min_length=1, max_length=100)
    supersedes: UUID | None = None


class AnnotationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    study_id: UUID
    frame_number: int
    bounding_box: BoundingBoxSchema
    label: str
    author: str
    supersedes: UUID | None
    created_at: datetime


@router.post(
    "/{study_id}/annotations",
    response_model=AnnotationResponse,
    status_code=201,
)
def create_annotation(
    study_id: UUID,
    request: CreateAnnotationRequest,
    service: Annotated[AnnotationService, Depends(get_annotation_service)],
) -> AnnotationResponse:
    command = CreateAnnotationCommand(
        study_id=study_id,
        frame_number=request.frame_number,
        bounding_box=BoundingBox(
            request.bounding_box.x,
            request.bounding_box.y,
            request.bounding_box.width,
            request.bounding_box.height,
        ),
        label=request.label,
        author=request.author,
        supersedes=request.supersedes,
    )
    try:
        annotation = service.create(command)
    except AnnotationNotFoundError as exc:
        raise HTTPException(422, "Superseded annotation does not exist for this study") from exc
    return AnnotationResponse.model_validate(annotation)


@router.get("/{study_id}/annotations", response_model=list[AnnotationResponse])
def list_annotations(
    study_id: UUID,
    service: Annotated[AnnotationService, Depends(get_annotation_service)],
) -> list[AnnotationResponse]:
    return [AnnotationResponse.model_validate(item) for item in service.list_for_study(study_id)]
