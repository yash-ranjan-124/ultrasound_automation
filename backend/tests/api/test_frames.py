from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import numpy as np
from fastapi.testclient import TestClient
from nibabel import Nifti1Image
from PIL import Image
from pydicom import Dataset, FileDataset, dcmwrite

from medvision.config import Settings
from medvision.domain.entities import ImagingStudy
from medvision.domain.enums import StudyModality, StudyType
from medvision.infrastructure.persistence import InMemoryStudyRepository
from medvision.main import create_app

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def make_nifti_bytes(shape: tuple[int, int, int] = (6, 8, 4)) -> bytes:
    data = np.zeros(shape, dtype=np.float32)
    data[2:5, 3:6, :] = 42.0
    return Nifti1Image(data, affine=np.eye(4)).to_bytes()


def make_dicom_bytes(width: int = 16, height: int = 12) -> bytes:
    dataset = FileDataset("synthetic.dcm", {})
    dataset.PatientID = "SYNTHETIC-RESEARCH"
    dataset.PatientName = "Synthetic^Research"
    dataset.Modality = "CT"
    dataset.SOPClassUID = "1.2.840.10008.5.1.4.1.1.7"
    dataset.SOPInstanceUID = "1.2.826.0.1.3670085.1.1"
    file_meta = Dataset()
    file_meta.MediaStorageSOPClassUID = dataset.SOPClassUID
    file_meta.MediaStorageSOPInstanceUID = dataset.SOPInstanceUID
    file_meta.TransferSyntaxUID = "1.2.840.10008.1.2.1"
    dataset.file_meta = file_meta
    dataset.Rows = height
    dataset.Columns = width
    dataset.SamplesPerPixel = 1
    dataset.PhotometricInterpretation = "MONOCHROME2"
    dataset.BitsAllocated = 16
    dataset.BitsStored = 16
    dataset.HighBit = 15
    dataset.PixelRepresentation = 0
    dataset.RescaleSlope = "1.0"
    dataset.RescaleIntercept = "-1024"
    pixels = np.arange(height * width, dtype="<u2").reshape(height, width)
    dataset.PixelData = pixels.tobytes()
    buffer = BytesIO()
    dcmwrite(buffer, dataset, write_like_original=False)  # type: ignore[arg-type]
    return buffer.getvalue()


def make_client(tmp_path: Path) -> tuple[TestClient, InMemoryStudyRepository]:
    studies = InMemoryStudyRepository()
    app = create_app(
        Settings(storage_root=tmp_path / "storage"),
        repository=studies,
    )
    return TestClient(app), studies


def register_study(
    studies: InMemoryStudyRepository,
    tmp_path: Path,
    *,
    study_type: StudyType,
    filename: str,
    content: bytes,
    modality: StudyModality = StudyModality.CT,
) -> ImagingStudy:
    study = ImagingStudy(
        id=uuid4(),
        filename=filename,
        study_type=study_type,
        modality=modality,
        storage_key=f"studies/{study_id_stub(filename)}/source",
        created_at=NOW,
        metadata={},
    )
    target = tmp_path / "storage" / study.storage_key
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    studies.save(study)
    return study


def study_id_stub(filename: str) -> str:
    return filename.replace(".", "-").lower()


def test_nifti_axial_slice_renders_png_with_count_header(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = register_study(
        studies,
        tmp_path,
        study_type=StudyType.NIFTI,
        filename="volume.nii",
        content=make_nifti_bytes(),
    )

    response = client.get(
        f"/api/v1/studies/{study.id}/frames", params={"slice_index": 1, "plane": "axial"}
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.headers["x-frame-count"] == "4"
    image = Image.open(BytesIO(response.content))
    assert image.format == "PNG"
    assert image.size == (6, 8)


def test_nifti_planes_return_orthogonal_slices(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = register_study(
        studies,
        tmp_path,
        study_type=StudyType.NIFTI,
        filename="volume.nii",
        content=make_nifti_bytes((6, 8, 4)),
    )

    axial = client.get(f"/api/v1/studies/{study.id}/frames", params={"plane": "axial"})
    sagittal = client.get(f"/api/v1/studies/{study.id}/frames", params={"plane": "sagittal"})
    coronal = client.get(f"/api/v1/studies/{study.id}/frames", params={"plane": "coronal"})

    assert axial.headers["x-frame-count"] == "4"
    assert sagittal.headers["x-frame-count"] == "6"
    assert coronal.headers["x-frame-count"] == "8"
    assert axial.content != sagittal.content


def test_nifti_out_of_range_slice_returns_400(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = register_study(
        studies,
        tmp_path,
        study_type=StudyType.NIFTI,
        filename="volume.nii",
        content=make_nifti_bytes((6, 8, 4)),
    )

    response = client.get(f"/api/v1/studies/{study.id}/frames", params={"slice_index": 9})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_STUDY_FILE"


def test_dicom_renders_with_rescale_and_window(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = register_study(
        studies,
        tmp_path,
        study_type=StudyType.DICOM,
        filename="slice.dcm",
        content=make_dicom_bytes(),
    )

    default = client.get(f"/api/v1/studies/{study.id}/frames")
    windowed = client.get(
        f"/api/v1/studies/{study.id}/frames",
        params={"window_center": 100, "window_width": 50},
    )

    assert default.status_code == 200
    assert default.headers["x-frame-count"] == "1"
    assert default.headers["x-frame-width"] == "16"
    assert default.headers["x-frame-height"] == "12"
    assert windowed.status_code == 200
    assert default.content != windowed.content


def test_image_study_renders_single_frame(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    buffer = BytesIO()
    Image.new("RGB", (10, 7), color=(90, 120, 60)).save(buffer, format="PNG")
    study = register_study(
        studies,
        tmp_path,
        study_type=StudyType.IMAGE,
        filename="scan.png",
        content=buffer.getvalue(),
        modality=StudyModality.XRAY,
    )

    response = client.get(f"/api/v1/studies/{study.id}/frames")

    assert response.status_code == 200
    assert response.headers["x-frame-count"] == "1"
    image = Image.open(BytesIO(response.content))
    assert image.size == (10, 7)


def test_video_study_frames_are_rejected(tmp_path: Path) -> None:
    client, studies = make_client(tmp_path)
    study = register_study(
        studies,
        tmp_path,
        study_type=StudyType.VIDEO,
        filename="clip.mp4",
        content=b"\x00\x00",
        modality=StudyModality.ULTRASOUND,
    )

    response = client.get(f"/api/v1/studies/{study.id}/frames")

    assert response.status_code == 400


def test_unknown_study_returns_404(tmp_path: Path) -> None:
    client, _ = make_client(tmp_path)
    response = client.get(f"/api/v1/studies/{uuid4()}/frames")
    assert response.status_code == 404
