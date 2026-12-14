from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import numpy as np
from fastapi.testclient import TestClient
from nibabel import Nifti1Image
from PIL import Image

from medvision.config import Settings
from medvision.domain.entities import ImagingStudy
from medvision.domain.enums import StudyModality, StudyType
from medvision.infrastructure.persistence import InMemoryStudyRepository
from medvision.main import create_app

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def make_nifti_volume(shape: tuple[int, int, int] = (8, 6, 4)) -> bytes:
    data = np.zeros(shape, dtype=np.float32)
    data[2:6, 1:4, :] = 120.0
    return Nifti1Image(data, affine=np.eye(4)).to_bytes()


def make_client(tmp_path: Path) -> tuple[TestClient, InMemoryStudyRepository]:
    studies = InMemoryStudyRepository()
    app = create_app(Settings(storage_root=tmp_path / "storage"), repository=studies)
    return TestClient(app), studies


def register(
    studies,
    tmp_path: Path,
    *,
    study_type: StudyType,
    modality: StudyModality,
    filename: str,
    content: bytes,
) -> ImagingStudy:
    study = ImagingStudy(
        id=uuid4(),
        filename=filename,
        study_type=study_type,
        modality=modality,
        storage_key=f"studies/{filename.replace('.', '-')}/source",
        created_at=NOW,
        metadata={},
    )
    target = tmp_path / "storage" / study.storage_key
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    studies.save(study)
    return study


def test_use_cases_are_listed_with_research_metadata(tmp_path: Path) -> None:
    client, _ = make_client(tmp_path)

    response = client.get("/api/v1/use-cases")

    assert response.status_code == 200
    use_cases = {item["id"]: item for item in response.json()}
    assert set(use_cases) == {
        "ultrasound-object-tracking",
        "mri-brain-segmentation",
        "ct-lung-candidates",
    }
    assert use_cases["ct-lung-candidates"]["task_type"] == "DETECTION"
    assert "expert review" in use_cases["ultrasound-object-tracking"]["intended_use"]


def test_models_are_listed_with_manifests(tmp_path: Path) -> None:
    client, _ = make_client(tmp_path)

    response = client.get("/api/v1/models")
    assert response.status_code == 200
    models = {item["model_id"]: item for item in response.json()}
    assert models["mock-mri-brain-seg"]["output_type"] == "binary-mask"
    assert models["mock-ct-lung-candidates"]["supported_modalities"] == ["CT"]

    single = client.get("/api/v1/models/mock-mri-brain-seg")
    assert single.status_code == 200
    unknown = client.get("/api/v1/models/does-not-exist")
    assert unknown.status_code == 404


def test_validator_reports_actionable_incompatibility(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = register(
        studies,
        tmp_path,
        study_type=StudyType.NIFTI,
        modality=StudyModality.MRI,
        filename="brain.nii",
        content=make_nifti_volume(),
    )

    incompatible = client.post(
        "/api/v1/models/mock-ct-lung-candidates/validate", json={"study_id": str(study.id)}
    )
    assert incompatible.status_code == 200
    body = incompatible.json()
    assert body["compatible"] is False
    assert any("modality" in reason for reason in body["reasons"])

    compatible = client.post(
        "/api/v1/models/mock-mri-brain-seg/validate", json={"study_id": str(study.id)}
    )
    assert compatible.json() == {"compatible": True, "reasons": []}


def test_mock_inference_produces_deterministic_mask(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = register(
        studies,
        tmp_path,
        study_type=StudyType.NIFTI,
        modality=StudyModality.MRI,
        filename="brain.nii",
        content=make_nifti_volume(),
    )

    first = client.post("/api/v1/models/mock-mri-brain-seg/infer", json={"study_id": str(study.id)})
    assert first.status_code == 200
    run = first.json()
    assert run["status"] == "COMPLETED"
    assert run["model_hash"] == "bundled-mock"
    assert 0 < run["result"]["mask_coverage"] < 1

    mask = client.get(f"/api/v1/inference-runs/{run['id']}/mask")
    assert mask.status_code == 200
    assert mask.headers["content-type"] == "image/png"
    image = Image.open(BytesIO(mask.content))
    assert image.format == "PNG"

    stored = client.get(f"/api/v1/inference-runs/{run['id']}")
    assert stored.json()["id"] == run["id"]

    second = client.post(
        "/api/v1/models/mock-mri-brain-seg/infer", json={"study_id": str(study.id)}
    )
    assert second.json()["result"]["mask_coverage"] == run["result"]["mask_coverage"]


def test_inference_rejects_incompatible_study_with_reasons(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = register(
        studies,
        tmp_path,
        study_type=StudyType.NIFTI,
        modality=StudyModality.MRI,
        filename="brain.nii",
        content=make_nifti_volume(),
    )

    response = client.post(
        "/api/v1/models/mock-ct-lung-candidates/infer", json={"study_id": str(study.id)}
    )
    assert response.status_code == 200
    run = response.json()
    assert run["status"] == "FAILED"
    assert "modality" in run["error_details"]


def test_ct_dicom_reports_incompatibility_consistently(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = register(
        studies,
        tmp_path,
        study_type=StudyType.DICOM,
        modality=StudyModality.CT,
        filename="lung.dcm",
        content=b"synthetic-dicom",
    )

    validation = client.post(
        "/api/v1/models/mock-ct-lung-candidates/validate",
        json={"study_id": str(study.id)},
    )
    assert validation.status_code == 200
    assert validation.json()["compatible"] is False
    assert any("DICOM" in reason for reason in validation.json()["reasons"])

    inference = client.post(
        "/api/v1/models/mock-ct-lung-candidates/infer",
        json={"study_id": str(study.id)},
    )
    assert inference.status_code == 200
    assert inference.json()["status"] == "FAILED"
    assert "DICOM" in inference.json()["error_details"]


def test_deleting_study_removes_stored_inference_masks(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = register(
        studies,
        tmp_path,
        study_type=StudyType.NIFTI,
        modality=StudyModality.MRI,
        filename="brain.nii",
        content=make_nifti_volume(),
    )

    infer = client.post("/api/v1/models/mock-mri-brain-seg/infer", json={"study_id": str(study.id)})
    assert infer.status_code == 200
    run_id = infer.json()["id"]
    mask_path = tmp_path / "storage" / "inference" / run_id / "mask.png"
    assert mask_path.is_file()

    deleted = client.delete(f"/api/v1/studies/{study.id}")
    assert deleted.status_code == 204
    assert not mask_path.exists()
    assert client.get(f"/api/v1/inference-runs/{run_id}").status_code == 404
