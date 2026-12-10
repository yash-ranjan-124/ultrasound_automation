from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from medvision.config import Settings
from medvision.domain.entities import ImagingStudy
from medvision.domain.enums import StudyModality, StudyType
from medvision.infrastructure.persistence import (
    InMemoryStudyRepository,
    InMemoryTrackingRunRepository,
    InMemoryTrackingSessionRepository,
)
from medvision.main import create_app

NOW = datetime(2026, 1, 1, tzinfo=UTC)
PAYLOAD = bytes(range(256)) * 4  # 1024 deterministic bytes


def make_client(
    tmp_path: Path,
    *,
    content: bytes | None = PAYLOAD,
    filename: str = "demo.mp4",
    storage_key: str = "studies/demo/source.mp4",
) -> tuple[TestClient, InMemoryStudyRepository]:
    studies = InMemoryStudyRepository()
    storage_root = tmp_path / "storage"
    study = ImagingStudy(
        id=uuid4(),
        filename=filename,
        study_type=StudyType.VIDEO,
        modality=StudyModality.ULTRASOUND,
        storage_key=storage_key,
        created_at=NOW,
        metadata={},
    )
    studies.save(study)
    if content is not None:
        target = storage_root / Path(*storage_key.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    app = create_app(
        Settings(storage_root=storage_root),
        repository=studies,
        tracking_sessions=InMemoryTrackingSessionRepository(),
        tracking_runs=InMemoryTrackingRunRepository(),
    )
    return TestClient(app), studies


def test_stream_full_video(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = next(iter(studies.list()))
    response = client.get(f"/api/v1/studies/{study.id}/video")
    assert response.status_code == 200
    assert response.content == PAYLOAD
    assert response.headers["content-type"].startswith("video/mp4")
    assert response.headers["accept-ranges"] == "bytes"
    assert response.headers["content-length"] == str(len(PAYLOAD))
    assert response.headers["cache-control"] == "private, no-store"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_avi_study_streams_avi_media_type(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path, filename="demo.avi")
    study = next(iter(studies.list()))
    response = client.get(f"/api/v1/studies/{study.id}/video")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("video/x-msvideo")


def test_open_ended_range_returns_206_with_content_range(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = next(iter(studies.list()))
    response = client.get(f"/api/v1/studies/{study.id}/video", headers={"Range": "bytes=0-"})
    assert response.status_code == 206
    assert response.headers["content-range"] == f"bytes 0-{len(PAYLOAD) - 1}/{len(PAYLOAD)}"
    assert response.content == PAYLOAD


def test_bounded_range_returns_requested_slice(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = next(iter(studies.list()))
    response = client.get(f"/api/v1/studies/{study.id}/video", headers={"Range": "bytes=2-5"})
    assert response.status_code == 206
    assert response.content == PAYLOAD[2:6]
    assert response.headers["content-range"] == f"bytes 2-5/{len(PAYLOAD)}"
    assert response.headers["content-length"] == "4"


def test_range_end_clamped_to_file_size(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = next(iter(studies.list()))
    response = client.get(
        f"/api/v1/studies/{study.id}/video",
        headers={"Range": f"bytes=100-{len(PAYLOAD) + 100}"},
    )
    assert response.status_code == 206
    assert response.headers["content-range"] == f"bytes 100-{len(PAYLOAD) - 1}/{len(PAYLOAD)}"
    assert response.content == PAYLOAD[100:]


def test_suffix_range_returns_last_bytes(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = next(iter(studies.list()))
    response = client.get(f"/api/v1/studies/{study.id}/video", headers={"Range": "bytes=-3"})
    assert response.status_code == 206
    assert response.content == PAYLOAD[-3:]
    assert response.headers["content-range"] == (
        f"bytes {len(PAYLOAD) - 3}-{len(PAYLOAD) - 1}/{len(PAYLOAD)}"
    )


def test_suffix_range_larger_than_file_returns_whole_file(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = next(iter(studies.list()))
    response = client.get(
        f"/api/v1/studies/{study.id}/video",
        headers={"Range": f"bytes=-{len(PAYLOAD) * 10}"},
    )
    assert response.status_code == 206
    assert response.content == PAYLOAD


def test_range_starting_at_eof_returns_416(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = next(iter(studies.list()))
    response = client.get(
        f"/api/v1/studies/{study.id}/video",
        headers={"Range": f"bytes={len(PAYLOAD)}-"},
    )
    assert response.status_code == 416
    assert response.headers["content-range"] == f"bytes */{len(PAYLOAD)}"


def test_inverted_and_malformed_ranges_return_416(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = next(iter(studies.list()))
    for header in ("bytes=5-2", "bytes=abc", "bytes=-", "bytes=", "units=0-1", "bytes=1-2,4-5"):
        response = client.get(f"/api/v1/studies/{study.id}/video", headers={"Range": header})
        assert response.status_code == 416, header
        assert response.headers["content-range"] == f"bytes */{len(PAYLOAD)}"


def test_unknown_study_returns_404(tmp_path: Path) -> None:
    client, _ = make_client(tmp_path)
    response = client.get(f"/api/v1/studies/{uuid4()}/video")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "STUDY_NOT_FOUND"


def test_missing_stored_file_returns_404(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path, content=None)
    study = next(iter(studies.list()))
    response = client.get(f"/api/v1/studies/{study.id}/video")
    assert response.status_code == 404


def test_zero_byte_video_returns_200_empty_body(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path, content=b"")
    study = next(iter(studies.list()))
    response = client.get(f"/api/v1/studies/{study.id}/video")
    assert response.status_code == 200
    assert response.headers["content-length"] == "0"
    assert response.content == b""


def test_zero_byte_video_with_range_returns_416(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path, content=b"")
    study = next(iter(studies.list()))
    response = client.get(f"/api/v1/studies/{study.id}/video", headers={"Range": "bytes=0-"})
    assert response.status_code == 416
    assert response.headers["content-range"] == "bytes */0"


def test_non_video_study_returns_400(tmp_path: Path) -> None:
    studies = InMemoryStudyRepository()
    study = ImagingStudy(
        id=uuid4(),
        filename="scan.png",
        study_type=StudyType.IMAGE,
        modality=StudyModality.ULTRASOUND,
        storage_key="studies/demo/source.png",
        created_at=NOW,
        metadata={},
    )
    studies.save(study)
    app = create_app(
        Settings(storage_root=tmp_path / "storage"),
        repository=studies,
        tracking_sessions=InMemoryTrackingSessionRepository(),
        tracking_runs=InMemoryTrackingRunRepository(),
    )
    client = TestClient(app)
    response = client.get(f"/api/v1/studies/{study.id}/video")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VIDEO_PLAYBACK_NOT_SUPPORTED"
