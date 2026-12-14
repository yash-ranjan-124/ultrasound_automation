from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from medvision.config import Settings
from medvision.domain.entities import ImagingStudy
from medvision.domain.enums import StudyModality, StudyType
from medvision.domain.exceptions import UnsupportedTrackerError
from medvision.domain.value_objects import BoundingBox, TrackingResult, VideoFrame, VideoMetadata
from medvision.infrastructure.persistence import (
    InMemoryStudyRepository,
    InMemoryTrackingRunRepository,
    InMemoryTrackingSessionRepository,
)
from medvision.main import create_app

NOW = datetime(2026, 1, 1, tzinfo=UTC)


class FakeReader:
    def open(self, storage_key: str, filename: str) -> None:
        assert storage_key
        assert filename

    def get_metadata(self) -> VideoMetadata:
        return VideoMetadata(100, 100, 10.0, 3, 0.3)

    def read_frame(self, frame_number: int) -> VideoFrame:
        return VideoFrame(frame_number, 100, 100, object())

    def iter_frames(self, start_frame: int = 0) -> Iterator[VideoFrame]:
        for frame_number in range(start_frame, 3):
            yield VideoFrame(frame_number, 100, 100, object())

    def close(self) -> None:
        return None


class FakeReaderFactory:
    def create(self) -> FakeReader:
        return FakeReader()


class FakeTracker:
    @property
    def name(self) -> str:
        return "FAKE"

    def initialize(self, frame: VideoFrame, bounding_box: BoundingBox) -> None:
        assert frame.frame_number >= 0
        assert bounding_box.width > 0

    def track(self, frame: VideoFrame) -> TrackingResult:
        return TrackingResult(True, BoundingBox(0.1, 0.1, 0.2, 0.2))

    def reset(self) -> None:
        return None


class FakeTrackerFactory:
    def create(self, name: str) -> FakeTracker:
        if name.strip().upper() != "FAKE":
            raise UnsupportedTrackerError(name)
        return FakeTracker()


def make_client(tmp_path):
    studies = InMemoryStudyRepository()
    sessions = InMemoryTrackingSessionRepository()
    runs = InMemoryTrackingRunRepository()
    app = create_app(
        Settings(storage_root=tmp_path / "storage"),
        repository=studies,
        tracking_sessions=sessions,
        tracking_runs=runs,
        video_reader_factory=FakeReaderFactory(),
        tracker_factory=FakeTrackerFactory(),
    )
    return TestClient(app), studies


def add_video(studies: InMemoryStudyRepository) -> ImagingStudy:
    study = ImagingStudy(
        id=uuid4(),
        filename="synthetic.avi",
        study_type=StudyType.VIDEO,
        modality=StudyModality.ULTRASOUND,
        storage_key="studies/demo/source.avi",
        created_at=NOW,
        metadata={},
    )
    studies.save(study)
    return study


def wait_for_terminal_run(client, run_id: str, attempts: int = 100) -> dict:
    """Polls the run resource until it reaches a terminal state."""
    import time

    for _ in range(attempts):
        run = client.get(f"/api/v1/tracking-runs/{run_id}").json()
        if run["status"] in {"COMPLETED", "FAILED", "CANCELLED"}:
            return run
        time.sleep(0.02)
    raise AssertionError(f"Run {run_id} never reached a terminal state")


def test_tracking_session_and_run_api_flow(tmp_path) -> None:
    client, studies = make_client(tmp_path)
    study = add_video(studies)

    create_session = client.post(f"/api/v1/studies/{study.id}/tracking-sessions")
    assert create_session.status_code == 201
    session = create_session.json()
    assert session["study_id"] == str(study.id)

    assert client.get(f"/api/v1/studies/{study.id}/tracking-sessions").json() == [session]
    assert client.get(f"/api/v1/tracking-sessions/{session['id']}").json() == session

    start = client.post(
        f"/api/v1/tracking-sessions/{session['id']}/runs",
        json={
            "tracker_name": "FAKE",
            "start_frame": 0,
            "initial_bounding_box": {
                "x": 0.1,
                "y": 0.1,
                "width": 0.2,
                "height": 0.2,
            },
        },
    )
    assert start.status_code == 202
    accepted = start.json()
    assert accepted["status"] == "PENDING"
    assert accepted["observations"] == []

    run = wait_for_terminal_run(client, accepted["id"])
    assert run["status"] == "COMPLETED"
    assert [item["frame_number"] for item in run["observations"]] == [0, 1, 2]

    assert client.get(f"/api/v1/tracking-sessions/{session['id']}/runs").json() == [run]
    assert client.get(f"/api/v1/tracking-runs/{run['id']}").json() == run


def test_create_tracking_session_rejects_non_video_study(tmp_path) -> None:
    client, studies = make_client(tmp_path)
    study = ImagingStudy(
        id=uuid4(),
        filename="brain.nii.gz",
        study_type=StudyType.NIFTI,
        modality=StudyModality.MRI,
        storage_key="studies/demo/source.nii.gz",
        created_at=NOW,
        metadata={},
    )
    studies.save(study)

    response = client.post(f"/api/v1/studies/{study.id}/tracking-sessions")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_TRACKING_STUDY"


def test_tracking_api_returns_stable_not_found_errors(tmp_path) -> None:
    client, _ = make_client(tmp_path)

    session_response = client.get(f"/api/v1/tracking-sessions/{uuid4()}")
    run_response = client.get(f"/api/v1/tracking-runs/{uuid4()}")

    assert session_response.status_code == 404
    assert session_response.json()["error"]["code"] == "TRACKING_SESSION_NOT_FOUND"
    assert run_response.status_code == 404
    assert run_response.json()["error"]["code"] == "TRACKING_RUN_NOT_FOUND"

    missing_session_run = client.post(
        f"/api/v1/tracking-sessions/{uuid4()}/runs",
        json={
            "tracker_name": "FAKE",
            "start_frame": 0,
            "initial_bounding_box": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2},
        },
    )
    assert missing_session_run.status_code == 404
    assert missing_session_run.json()["error"]["code"] == "TRACKING_SESSION_NOT_FOUND"


def test_tracking_queue_full_returns_503_error_envelope(tmp_path) -> None:
    from medvision.domain.exceptions import TrackingQueueFullError

    client, studies = make_client(tmp_path)
    study = add_video(studies)
    session = client.post(f"/api/v1/studies/{study.id}/tracking-sessions").json()

    class FullQueueService:
        def submit(self, _command):
            raise TrackingQueueFullError("Tracking queue is full")

    client.app.state.tracking_job_service = FullQueueService()
    response = client.post(
        f"/api/v1/tracking-sessions/{session['id']}/runs",
        json={
            "tracker_name": "FAKE",
            "start_frame": 0,
            "initial_bounding_box": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2},
        },
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "TRACKING_QUEUE_FULL"


def test_tracking_api_rejects_unsupported_tracker(tmp_path) -> None:
    client, studies = make_client(tmp_path)
    study = add_video(studies)
    session = client.post(f"/api/v1/studies/{study.id}/tracking-sessions").json()

    response = client.post(
        f"/api/v1/tracking-sessions/{session['id']}/runs",
        json={
            "tracker_name": "MOSSE",
            "start_frame": 0,
            "initial_bounding_box": {
                "x": 0.1,
                "y": 0.1,
                "width": 0.2,
                "height": 0.2,
            },
        },
    )

    # Unsupported trackers now fail asynchronously: the job is accepted, then
    # the worker persists a FAILED run with the tracker error.
    assert response.status_code == 202
    failed = wait_for_terminal_run(client, response.json()["id"])
    assert failed["status"] == "FAILED"
    assert "MOSSE" in (failed["error_message"] or "")


def test_tracking_run_can_be_cancelled_while_pending(tmp_path) -> None:
    client, studies = make_client(tmp_path)
    study = add_video(studies)
    session = client.post(f"/api/v1/studies/{study.id}/tracking-sessions").json()

    started = client.post(
        f"/api/v1/tracking-sessions/{session['id']}/runs",
        json={
            "tracker_name": "FAKE",
            "start_frame": 0,
            "initial_bounding_box": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2},
        },
    )
    assert started.status_code == 202
    run_id = started.json()["id"]

    cancelled = client.post(f"/api/v1/tracking-runs/{run_id}/cancel")
    assert cancelled.status_code == 200
    terminal = wait_for_terminal_run(client, run_id)
    assert terminal["status"] in {"CANCELLED", "COMPLETED"}
    if terminal["status"] == "CANCELLED":
        assert terminal["error_message"] is None


def test_tracking_run_streams_sse_events_until_terminal(tmp_path) -> None:
    client, studies = make_client(tmp_path)
    study = add_video(studies)
    session = client.post(f"/api/v1/studies/{study.id}/tracking-sessions").json()
    started = client.post(
        f"/api/v1/tracking-sessions/{session['id']}/runs",
        json={
            "tracker_name": "FAKE",
            "start_frame": 0,
            "initial_bounding_box": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2},
        },
    )
    assert started.status_code == 202
    run_id = started.json()["id"]
    wait_for_terminal_run(client, run_id)

    with client.stream("GET", f"/api/v1/tracking-runs/{run_id}/events") as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        body = "".join(chunk for chunk in response.iter_text())
    assert "event: run" in body
    assert "event: done" in body
    assert '"status":"COMPLETED"' in body.replace(" ", "")


def test_tracking_api_validates_bounding_box_shape(tmp_path) -> None:
    client, studies = make_client(tmp_path)
    study = add_video(studies)
    session = client.post(f"/api/v1/studies/{study.id}/tracking-sessions").json()

    response = client.post(
        f"/api/v1/tracking-sessions/{session['id']}/runs",
        json={
            "tracker_name": "FAKE",
            "start_frame": 0,
            "initial_bounding_box": {
                "x": 0.9,
                "y": 0.1,
                "width": 0.2,
                "height": 0.2,
            },
        },
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_BOUNDING_BOX"


def test_tracking_api_rejects_forged_auto_observation_source(tmp_path) -> None:
    client, studies = make_client(tmp_path)
    study = add_video(studies)
    session = client.post(f"/api/v1/studies/{study.id}/tracking-sessions").json()

    response = client.post(
        f"/api/v1/tracking-sessions/{session['id']}/runs",
        json={
            "tracker_name": "FAKE",
            "start_frame": 0,
            "initial_source": "AUTO_TRACKED",
            "initial_bounding_box": {
                "x": 0.1,
                "y": 0.1,
                "width": 0.2,
                "height": 0.2,
            },
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_tracking_session_list_rejects_unknown_study(tmp_path) -> None:
    client, _ = make_client(tmp_path)

    response = client.get(f"/api/v1/studies/{uuid4()}/tracking-sessions")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "STUDY_NOT_FOUND"


def test_evaluate_run_against_ground_truth(tmp_path) -> None:
    client, studies = make_client(tmp_path)
    study = add_video(studies)
    session = client.post(f"/api/v1/studies/{study.id}/tracking-sessions").json()
    started = client.post(
        f"/api/v1/tracking-sessions/{session['id']}/runs",
        json={
            "tracker_name": "FAKE",
            "start_frame": 0,
            "initial_bounding_box": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2},
        },
    )
    run = wait_for_terminal_run(client, started.json()["id"])
    assert run["status"] == "COMPLETED"

    evaluation = client.post(
        f"/api/v1/tracking-runs/{run['id']}/evaluate",
        json={
            "ground_truth": [
                {
                    "frame_number": 0,
                    "bounding_box": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2},
                },
                {
                    "frame_number": 1,
                    "bounding_box": {"x": 0.9, "y": 0.9, "width": 0.05, "height": 0.05},
                },
            ],
            "iou_threshold": 0.5,
        },
    )

    assert evaluation.status_code == 200
    body = evaluation.json()
    assert body["matched_frames"] == 2
    assert body["iou"] == pytest.approx(0.5)
    assert body["precision"] == pytest.approx(1 / 3)
    assert body["recall"] == pytest.approx(0.5)
    assert body["ground_truth_frames"] == 2
    assert body["predicted_frames"] == 3


def test_export_run_as_csv_and_json(tmp_path) -> None:
    client, studies = make_client(tmp_path)
    study = add_video(studies)
    session = client.post(f"/api/v1/studies/{study.id}/tracking-sessions").json()
    started = client.post(
        f"/api/v1/tracking-sessions/{session['id']}/runs",
        json={
            "tracker_name": "FAKE",
            "start_frame": 0,
            "initial_bounding_box": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2},
        },
    )
    run = wait_for_terminal_run(client, started.json()["id"])

    csv_export = client.get(f"/api/v1/tracking-runs/{run['id']}/export")
    assert csv_export.status_code == 200
    assert csv_export.headers["content-type"].startswith("text/csv")
    assert "attachment" in csv_export.headers["content-disposition"]
    lines = csv_export.text.strip().splitlines()
    assert lines[0] == "frame_number,x,y,width,height,source,confidence"
    assert len(lines) == 4
    assert "MANUAL_INITIALIZATION" in lines[1]
    assert "AUTO_TRACKED" in lines[2]

    json_export = client.get(f"/api/v1/tracking-runs/{run['id']}/export?export_format=json")
    assert json_export.status_code == 200
    payload = json_export.json()
    assert payload["manifest"]["tracker_name"] == "FAKE"
    assert payload["manifest"]["observation_count"] == 3
    assert "not suitable for diagnosis" in payload["manifest"]["disclaimer"]
    assert len(payload["observations"]) == 3
    assert payload["observations"][0]["bounding_box"]["x"] == 0.1
