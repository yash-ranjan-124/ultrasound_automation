from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from medvision.api.dependencies import get_tracking_catalog_service
from medvision.api.schemas import BoundingBoxSchema
from medvision.application.services import TrackingCatalogService
from medvision.domain.services.evaluation import evaluate_boxes
from medvision.domain.value_objects import BoundingBox


class GroundTruthItem(BaseModel):
    frame_number: int = Field(ge=0)
    bounding_box: BoundingBoxSchema


class EvaluateRunRequest(BaseModel):
    ground_truth: list[GroundTruthItem] = Field(min_length=1)
    iou_threshold: float = Field(default=0.5, gt=0, le=1)


class EvaluationResponse(BaseModel):
    iou: float
    dice: float
    precision: float
    recall: float
    f1: float
    matched_frames: int
    ground_truth_frames: int
    predicted_frames: int
    iou_threshold: float


def register_evaluation_and_export_routes(router: APIRouter) -> None:
    @router.post("/tracking-runs/{run_id}/evaluate", response_model=EvaluationResponse)
    def evaluate_tracking_run(
        run_id: UUID,
        request: EvaluateRunRequest,
        service: Annotated[TrackingCatalogService, Depends(get_tracking_catalog_service)],
    ) -> EvaluationResponse:
        run = service.get_run(run_id)
        predictions = {
            observation.frame_number: observation.bounding_box for observation in run.observations
        }
        ground_truth = {
            item.frame_number: BoundingBox(
                item.bounding_box.x,
                item.bounding_box.y,
                item.bounding_box.width,
                item.bounding_box.height,
            )
            for item in request.ground_truth
        }
        report = evaluate_boxes(predictions, ground_truth, request.iou_threshold)
        return EvaluationResponse(
            iou=report.iou,
            dice=report.dice,
            precision=report.precision,
            recall=report.recall,
            f1=report.f1,
            matched_frames=report.matched_frames,
            ground_truth_frames=report.ground_truth_frames,
            predicted_frames=report.predicted_frames,
            iou_threshold=request.iou_threshold,
        )

    @router.get("/tracking-runs/{run_id}/export", response_model=None)
    def export_tracking_run(
        run_id: UUID,
        service: Annotated[TrackingCatalogService, Depends(get_tracking_catalog_service)],
        export_format: Annotated[str, Query(pattern="^(csv|json)$")] = "csv",
    ) -> Response:
        run = service.get_run(run_id)
        manifest = {
            "run_id": str(run.id),
            "session_id": str(run.session_id),
            "tracker_name": run.tracker_name,
            "start_frame": run.start_frame,
            "status": run.status.value,
            "created_at": run.created_at.isoformat(),
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            "error_message": run.error_message,
            "observation_count": len(run.observations),
            "coordinate_space": "normalized [0..1] relative to frame dimensions",
            "provenance": {
                observation.frame_number: observation.source.value
                for observation in run.observations
            },
            "disclaimer": (
                "Experimental research output; not a clinical measurement and "
                "not suitable for diagnosis without expert review."
            ),
        }

        if export_format == "json":
            payload = {
                "manifest": manifest,
                "observations": [
                    {
                        "frame_number": observation.frame_number,
                        "bounding_box": {
                            "x": observation.bounding_box.x,
                            "y": observation.bounding_box.y,
                            "width": observation.bounding_box.width,
                            "height": observation.bounding_box.height,
                        },
                        "source": observation.source.value,
                        "confidence": observation.confidence,
                    }
                    for observation in run.observations
                ],
            }
            import json

            return Response(
                content=json.dumps(payload, indent=2),
                media_type="application/json",
                headers={
                    "Content-Disposition": f'attachment; filename="tracking-run-{run.id}.json"',
                },
            )

        lines = ["frame_number,x,y,width,height,source,confidence"]
        for observation in run.observations:
            box = observation.bounding_box
            confidence = "" if observation.confidence is None else str(observation.confidence)
            lines.append(
                f"{observation.frame_number},{box.x},{box.y},{box.width},{box.height},"
                f"{observation.source.value},{confidence}"
            )
        return Response(
            content="\n".join(lines) + "\n",
            media_type="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="tracking-run-{run.id}.csv"',
            },
        )
