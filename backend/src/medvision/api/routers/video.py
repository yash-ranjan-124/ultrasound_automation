from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from fastapi.responses import StreamingResponse

from medvision.api.dependencies import get_study_catalog_service
from medvision.application.services import StudyCatalogService
from medvision.domain.enums import StudyType
from medvision.domain.exceptions import StorageError
from medvision.domain.ports import StoragePort

CHUNK = 1024 * 1024


def video_response(
    storage: StoragePort,
    storage_key: str,
    filename: str,
    range_header: str | None,
) -> Response:
    content_type = "video/mp4" if filename.lower().endswith(".mp4") else "video/x-msvideo"
    try:
        source = storage.open(storage_key)
        source.seek(0, 2)
        total = source.tell()
        source.seek(0)
    except (OSError, StorageError):
        raise HTTPException(404, "Stored video is unavailable") from None

    start, end = 0, total - 1
    if range_header is not None:
        # Single byte range only. Multi-range requests are intentionally unsupported.
        try:
            unit, spec = range_header.split("=", 1)
            if unit.strip().lower() != "bytes" or "," in spec:
                raise ValueError
            left, right = spec.strip().split("-", 1)
            if not left and not right:
                raise ValueError
            if left:
                start = int(left)
                end = min(int(right), total - 1) if right else total - 1
            else:
                suffix = int(right)
                if suffix <= 0:
                    raise ValueError
                start = max(0, total - suffix)
                end = total - 1
            if start < 0 or start > end or start >= total:
                raise ValueError
        except ValueError:
            source.close()
            return Response(
                status_code=416,
                headers={"Content-Range": f"bytes */{total}", "Accept-Ranges": "bytes"},
            )
    if total == 0:
        source.close()
        return Response(status_code=204)

    length = end - start + 1
    source.seek(start)

    def chunks() -> Iterator[bytes]:
        remaining = length
        try:
            while remaining > 0:
                piece = source.read(min(CHUNK, remaining))
                if not piece:
                    break
                remaining -= len(piece)
                yield piece
        finally:
            source.close()

    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(length),
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    }
    if range_header is not None:
        headers["Content-Range"] = f"bytes {start}-{end}/{total}"
    return StreamingResponse(
        chunks(),
        status_code=206 if range_header is not None else 200,
        media_type=content_type,
        headers=headers,
    )


def get_video(
    study_id: UUID,
    catalog: StudyCatalogService,
    storage: StoragePort,
    range_header: str | None,
) -> Response:
    study = catalog.get(study_id)
    if study.study_type is not StudyType.VIDEO:
        raise HTTPException(400, "Only video studies support playback")
    return video_response(storage, study.storage_key, study.filename, range_header)


router = APIRouter(prefix="/api/v1/studies", tags=["studies"])


@router.get("/{study_id}/video", response_model=None)
def stream_study_video(
    study_id: UUID,
    catalog: Annotated[StudyCatalogService, Depends(get_study_catalog_service)],
    range_header: Annotated[str | None, Header(alias="Range")] = None,
) -> Response:
    # Storage adapter is injected by app wiring, not constructed from user input.
    return get_video(study_id, catalog, router_storage(), range_header)


def router_storage() -> StoragePort:
    raise RuntimeError("Video storage dependency was not configured")
