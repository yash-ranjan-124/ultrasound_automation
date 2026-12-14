from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from medvision.api.dependencies import get_render_study_image_service
from medvision.application.services import RenderStudyImageCommand, RenderStudyImageService

router = APIRouter(prefix="/api/v1/studies", tags=["studies"])


@router.get("/{study_id}/frames", response_model=None)
def render_study_frame(
    study_id: UUID,
    service: Annotated[RenderStudyImageService, Depends(get_render_study_image_service)],
    slice_index: Annotated[int, Query(ge=0)] = 0,
    plane: Annotated[str, Query(pattern="^(axial|coronal|sagittal)$")] = "axial",
    window_center: Annotated[float | None, Query()] = None,
    window_width: Annotated[float | None, Query(gt=0)] = None,
) -> Response:
    frame = service.execute(
        RenderStudyImageCommand(
            study_id=study_id,
            slice_index=slice_index,
            plane=plane,
            window_center=window_center,
            window_width=window_width,
        )
    )
    return Response(
        content=frame.png_bytes,
        media_type="image/png",
        headers={
            "Cache-Control": "private, no-store",
            "X-Frame-Count": str(frame.slice_count),
            "X-Frame-Width": str(frame.width),
            "X-Frame-Height": str(frame.height),
        },
    )
