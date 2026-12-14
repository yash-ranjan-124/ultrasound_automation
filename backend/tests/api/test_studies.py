from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image

from medvision.config import Settings
from medvision.infrastructure.persistence import InMemoryStudyRepository
from medvision.main import create_app


def png_bytes() -> bytes:
    image = Image.new("RGB", (7, 5), color=(10, 20, 30))
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def client_for(tmp_path) -> TestClient:
    return TestClient(
        create_app(
            Settings(storage_root=tmp_path / "storage"),
            repository=InMemoryStudyRepository(),
        )
    )


def test_create_list_and_get_image_study(tmp_path) -> None:
    client = client_for(tmp_path)
    response = client.post(
        "/api/v1/studies",
        data={"modality": "MRI"},
        files={"file": ("synthetic.png", png_bytes(), "image/png")},
    )

    assert response.status_code == 201
    study = response.json()
    assert study["filename"] == "synthetic.png"
    assert study["study_type"] == "IMAGE"
    assert study["modality"] == "MRI"
    assert study["metadata"] == {"width": 7, "height": 5}
    assert "storage_key" not in study
    assert "path" not in study

    assert client.get("/api/v1/studies").json() == [study]
    assert client.get(f"/api/v1/studies/{study['id']}").json() == study


def test_unsupported_file_has_standard_error_and_is_not_stored(tmp_path) -> None:
    client = client_for(tmp_path)
    response = client.post(
        "/api/v1/studies",
        data={"modality": "UNKNOWN"},
        files={"file": ("payload.exe", b"not a study", "application/octet-stream")},
    )

    assert response.status_code == 400
    assert response.json() == {
        "error": {
            "code": "UNSUPPORTED_STUDY_TYPE",
            "message": "The uploaded file type is not supported.",
            "details": {},
        }
    }
    assert list((tmp_path / "storage").rglob("source*")) == []


def test_invalid_modality_is_rejected_with_error_envelope(tmp_path) -> None:
    response = client_for(tmp_path).post(
        "/api/v1/studies",
        data={"modality": "BRAIN"},
        files={"file": ("synthetic.png", png_bytes(), "image/png")},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_invalid_image_cleans_up_storage_and_is_not_listed(tmp_path) -> None:
    client = client_for(tmp_path)
    response = client.post(
        "/api/v1/studies",
        data={"modality": "UNKNOWN"},
        files={"file": ("broken.png", b"not really png", "image/png")},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_STUDY_FILE"
    assert client.get("/api/v1/studies").json() == []
    assert list((tmp_path / "storage").rglob("source*")) == []


def test_unknown_study_has_standard_404_error(tmp_path) -> None:
    response = client_for(tmp_path).get(f"/api/v1/studies/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "STUDY_NOT_FOUND"


def test_delete_study_removes_record_and_stored_file(tmp_path) -> None:
    client = client_for(tmp_path)
    response = client.post(
        "/api/v1/studies",
        files={"file": ("scan.png", BytesIO(png_bytes()), "image/png")},
        data={"modality": "ULTRASOUND"},
    )
    study_id = response.json()["id"]
    stored = next((tmp_path / "storage").rglob("*"))
    assert stored.exists()

    deleted = client.delete(f"/api/v1/studies/{study_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/studies/{study_id}").status_code == 404
    assert not stored.exists()

    again = client.delete(f"/api/v1/studies/{study_id}")
    assert again.status_code == 404


def test_annotation_revision_history_is_auditable(tmp_path) -> None:
    client = client_for(tmp_path)
    study = client.post(
        "/api/v1/studies",
        files={"file": ("scan.png", BytesIO(png_bytes()), "image/png")},
        data={"modality": "ULTRASOUND"},
    ).json()

    first = client.post(
        f"/api/v1/studies/{study['id']}/annotations",
        json={
            "frame_number": 0,
            "bounding_box": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2},
            "label": "review",
            "author": "researcher-1",
        },
    )
    assert first.status_code == 201
    original = first.json()

    corrected = client.post(
        f"/api/v1/studies/{study['id']}/annotations",
        json={
            "frame_number": 0,
            "bounding_box": {"x": 0.12, "y": 0.12, "width": 0.2, "height": 0.2},
            "label": "correction",
            "author": "researcher-1",
            "supersedes": original["id"],
        },
    )
    assert corrected.status_code == 201
    revision = corrected.json()
    assert revision["supersedes"] == original["id"]

    history = client.get(f"/api/v1/studies/{study['id']}/annotations").json()
    assert [item["id"] for item in history] == [original["id"], revision["id"]]

    bad = client.post(
        f"/api/v1/studies/{study['id']}/annotations",
        json={
            "frame_number": 0,
            "bounding_box": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2},
            "supersedes": "00000000-0000-0000-0000-000000000000",
        },
    )
    assert bad.status_code == 422

    missing_study = client.post(
        f"/api/v1/studies/{uuid4()}/annotations",
        json={
            "frame_number": 0,
            "bounding_box": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2},
        },
    )
    assert missing_study.status_code == 404


def test_upload_rejects_files_over_the_size_limit(tmp_path) -> None:
    client = TestClient(
        create_app(
            Settings(storage_root=tmp_path / "storage", max_upload_bytes=1024),
            repository=InMemoryStudyRepository(),
        )
    )

    response = client.post(
        "/api/v1/studies",
        files={"file": ("big.png", BytesIO(b"\x89PNG" + b"0" * 4096), "image/png")},
        data={"modality": "ULTRASOUND"},
    )

    assert response.status_code == 413
    assert "size limit" in response.json()["error"]["message"]


def test_uploads_are_rate_limited_per_client(tmp_path) -> None:
    client = TestClient(
        create_app(
            Settings(storage_root=tmp_path / "storage", upload_rate_per_minute=2),
            repository=InMemoryStudyRepository(),
        )
    )

    first = client.post(
        "/api/v1/studies",
        files={"file": ("a.png", BytesIO(png_bytes()), "image/png")},
        data={"modality": "ULTRASOUND"},
    )
    second = client.post(
        "/api/v1/studies",
        files={"file": ("b.png", BytesIO(png_bytes()), "image/png")},
        data={"modality": "ULTRASOUND"},
    )
    third = client.post(
        "/api/v1/studies",
        files={"file": ("c.png", BytesIO(png_bytes()), "image/png")},
        data={"modality": "ULTRASOUND"},
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert third.status_code == 429
