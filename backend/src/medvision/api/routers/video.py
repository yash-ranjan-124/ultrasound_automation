from collections.abc import Iterator
from typing import Annotated, BinaryIO, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import StreamingResponse

from medvision.api.dependencies import get_study_catalog_service
from medvision.application.services import StudyCatalogService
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
    source: BinaryIO | None = None
    try:
        source = storage.open(storage_key)
        source.seek(0, 2)
        total = source.tell()
        source.seek(0)
    except (OSError, StorageError):
        if source is not None:
            source.close()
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
        # An empty stored file is still a valid entity body: browsers expect a
        # 200 with an explicit zero length rather than 204, which players
        # surface as a decoding error.
        source.close()
        return Response(
            status_code=200,
            media_type=content_type,
            headers={
                "Accept-Ranges": "bytes",
                "Content-Length": "0",
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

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
    playback = catalog.get_video_playback(study_id)
    return video_response(storage, playback.storage_key, playback.filename, range_header)


router = APIRouter(prefix="/api/v1/studies", tags=["studies"])


@router.get("/{study_id}/video", response_model=None)
def stream_study_video(
    study_id: UUID,
    catalog: Annotated[StudyCatalogService, Depends(get_study_catalog_service)],
    request: Request,
    range_header: Annotated[str | None, Header(alias="Range")] = None,
) -> Response:
    storage = cast(StoragePort, request.app.state.storage)
    return get_video(study_id, catalog, storage, range_header)
