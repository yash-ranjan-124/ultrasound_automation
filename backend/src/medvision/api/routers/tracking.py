from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse

from medvision.api.dependencies import (
    get_create_tracking_session_service,
    get_tracking_catalog_service,
    get_tracking_job_service,
)
from medvision.api.schemas import (
    StartTrackingRequest,
    TrackingRunResponse,
    TrackingSessionResponse,
)
from medvision.application.commands import (
    CreateTrackingSessionCommand,
    StartTrackingCommand,
)
from medvision.application.services import (
    CreateTrackingSessionService,
    TrackingCatalogService,
    TrackingJobService,
)

router = APIRouter(prefix="/api/v1", tags=["tracking"])

from medvision.api.routers.tracking_evaluation import (  # noqa: E402
    register_evaluation_and_export_routes,
)

register_evaluation_and_export_routes(router)


@router.post(
    "/studies/{study_id}/tracking-sessions",
    response_model=TrackingSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_tracking_session(
    study_id: UUID,
    service: Annotated[
        CreateTrackingSessionService,
        Depends(get_create_tracking_session_service),
    ],
) -> TrackingSessionResponse:
    result = service.execute(CreateTrackingSessionCommand(study_id=study_id))
    return TrackingSessionResponse.model_validate(result)


@router.get(
    "/studies/{study_id}/tracking-sessions",
    response_model=list[TrackingSessionResponse],
)
def list_tracking_sessions(
    study_id: UUID,
    service: Annotated[TrackingCatalogService, Depends(get_tracking_catalog_service)],
) -> list[TrackingSessionResponse]:
    return [
        TrackingSessionResponse.model_validate(session)
        for session in service.list_sessions(study_id)
    ]


@router.get(
    "/tracking-sessions/{session_id}",
    response_model=TrackingSessionResponse,
)
def get_tracking_session(
    session_id: UUID,
    service: Annotated[TrackingCatalogService, Depends(get_tracking_catalog_service)],
) -> TrackingSessionResponse:
    return TrackingSessionResponse.model_validate(service.get_session(session_id))


@router.post(
    "/tracking-sessions/{session_id}/runs",
    response_model=TrackingRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_tracking_run(
    session_id: UUID,
    request: StartTrackingRequest,
    service: Annotated[TrackingJobService, Depends(get_tracking_job_service)],
) -> TrackingRunResponse:
    """Enqueue a tracking job; the returned PENDING run can be polled or streamed."""
    result = service.submit(
        StartTrackingCommand(
            session_id=session_id,
            tracker_name=request.tracker_name,
            start_frame=request.start_frame,
            initial_bounding_box=request.initial_bounding_box.to_domain(),
            initial_source=request.initial_source,
        )
    )
    return TrackingRunResponse.model_validate(result)


@router.post("/tracking-runs/{run_id}/cancel", response_model=TrackingRunResponse)
def cancel_tracking_run(
    run_id: UUID,
    service: Annotated[TrackingJobService, Depends(get_tracking_job_service)],
) -> TrackingRunResponse:
    return TrackingRunResponse.model_validate(service.cancel(run_id))


@router.get("/tracking-runs/{run_id}/events", response_model=None)
def stream_tracking_run_events(
    run_id: UUID,
    service: Annotated[TrackingCatalogService, Depends(get_tracking_catalog_service)],
) -> StreamingResponse:
    """Server-sent events with run snapshots until the run reaches a terminal state."""

    def event_stream() -> Iterator[str]:
        last_payload: str | None = None
        while True:
            run = service.get_run(run_id)
            payload = TrackingRunResponse.model_validate(run).model_dump_json()
            if payload != last_payload:
                last_payload = payload
                yield f"event: run\ndata: {payload}\n\n"
            if run.status in {"COMPLETED", "FAILED", "CANCELLED"}:
                yield "event: done\ndata: {}\n\n"
                return
            import time

            time.sleep(0.25)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get(
    "/tracking-sessions/{session_id}/runs",
    response_model=list[TrackingRunResponse],
)
def list_tracking_runs(
    session_id: UUID,
    service: Annotated[TrackingCatalogService, Depends(get_tracking_catalog_service)],
) -> list[TrackingRunResponse]:
    return [TrackingRunResponse.model_validate(run) for run in service.list_runs(session_id)]


@router.get(
    "/tracking-runs/{run_id}",
    response_model=TrackingRunResponse,
)
def get_tracking_run(
    run_id: UUID,
    service: Annotated[TrackingCatalogService, Depends(get_tracking_catalog_service)],
) -> TrackingRunResponse:
    return TrackingRunResponse.model_validate(service.get_run(run_id))
