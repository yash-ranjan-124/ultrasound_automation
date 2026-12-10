from tempfile import SpooledTemporaryFile
from typing import Annotated, BinaryIO, cast
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import Response

from medvision.api.dependencies import (
    get_create_study_service,
    get_delete_study_service,
    get_settings,
    get_study_catalog_service,
)
from medvision.api.schemas import StudyResponse
from medvision.application.commands import CreateStudyCommand
from medvision.application.services import (
    CreateStudyService,
    DeleteStudyService,
    StudyCatalogService,
)
from medvision.config import Settings
from medvision.domain.enums import StudyModality
from medvision.domain.exceptions import MedVisionDomainError
from medvision.infrastructure.rate_limit import SlidingWindowRateLimiter

router = APIRouter(prefix="/api/v1/studies", tags=["studies"])
CHUNK_SIZE = 1024 * 1024
SPOOL_MEMORY_LIMIT = 8 * 1024 * 1024


class StudyTooLargeError(MedVisionDomainError):
    """Raised when an uploaded study exceeds the configured size limit."""


def get_upload_rate_limiter(request: Request) -> SlidingWindowRateLimiter:
    return cast(SlidingWindowRateLimiter, request.app.state.upload_rate_limiter)


def client_key(request: Request) -> str:
    client = request.client.host if request.client is not None else "unknown"
    return f"upload:{client}"


@router.post("", response_model=StudyResponse, status_code=status.HTTP_201_CREATED)
async def create_study(
    request: Request,
    file: Annotated[UploadFile, File()],
    modality: Annotated[StudyModality, Form()],
    service: Annotated[CreateStudyService, Depends(get_create_study_service)],
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_upload_rate_limiter)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StudyResponse:
    if not limiter.allow(client_key(request)):
        raise HTTPException(429, "Too many uploads; retry shortly.")
    if file.size is not None and file.size > settings.max_upload_bytes:
        raise HTTPException(413, "Uploaded study exceeds the size limit.")
    try:
        with SpooledTemporaryFile(max_size=SPOOL_MEMORY_LIMIT, mode="w+b") as content:
            written = 0
            while chunk := await file.read(CHUNK_SIZE):
                written += len(chunk)
                if written > settings.max_upload_bytes:
                    raise HTTPException(413, "Uploaded study exceeds the size limit.")
                content.write(chunk)
            content.seek(0)
            command = CreateStudyCommand(
                filename=file.filename or "",
                modality=modality,
                content_type=file.content_type,
                content=cast(BinaryIO, content),
            )
            study = service.execute(command)
        return StudyResponse.model_validate(study)
    finally:
        await file.close()


@router.get("", response_model=list[StudyResponse])
def list_studies(
    service: Annotated[StudyCatalogService, Depends(get_study_catalog_service)],
) -> list[StudyResponse]:
    return [StudyResponse.model_validate(study) for study in service.list()]


@router.get("/{study_id}", response_model=StudyResponse)
def get_study(
    study_id: UUID,
    service: Annotated[StudyCatalogService, Depends(get_study_catalog_service)],
) -> StudyResponse:
    return StudyResponse.model_validate(service.get(study_id))


@router.delete("/{study_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def delete_study(
    study_id: UUID,
    service: Annotated[DeleteStudyService, Depends(get_delete_study_service)],
) -> Response:
    service.execute(study_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
