from io import BytesIO
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from typing import BinaryIO, cast

import nibabel as nib
import numpy as np
from nibabel import Nifti1Image
from PIL import Image
from pydicom import dcmread

from medvision.domain.enums import StudyType
from medvision.domain.exceptions import MetadataExtractionError
from medvision.domain.value_objects import RenderedFrame

PLANES = {"axial", "coronal", "sagittal"}


def _normalize_to_uint8(
    pixels: np.ndarray,
    window_center: float | None,
    window_width: float | None,
) -> np.ndarray:
    array = pixels.astype(np.float64)
    if array.size == 0:
        raise MetadataExtractionError("Cannot render an empty frame")
    if window_center is not None and window_width is not None and window_width > 0:
        low = window_center - window_width / 2
        high = window_center + window_width / 2
    else:
        # Percentile normalization keeps research review usable without
        # asserting any clinical windowing defaults.
        low, high = np.percentile(array, 1), np.percentile(array, 99)
    if high <= low:
        high = low + 1.0
    scaled = np.clip((array - low) / (high - low), 0, 1)
    return (scaled * 255).astype(np.uint8)


class PillowMedicalImageRenderer:
    """Renders NIfTI slices, DICOM images, and still images as PNG frames."""

    def render(
        self,
        study_type: StudyType,
        content: BinaryIO,
        filename: str,
        slice_index: int,
        plane: str,
        window_center: float | None,
        window_width: float | None,
    ) -> RenderedFrame:
        normalized_plane = plane.lower()
        if normalized_plane not in PLANES:
            raise MetadataExtractionError(f"Unsupported imaging plane: {plane}")
        suffix = (
            ".nii.gz" if filename.lower().endswith(".nii.gz") else Path(filename).suffix.lower()
        )
        temporary_path: Path | None = None
        try:
            with NamedTemporaryFile(suffix=suffix, delete=False) as temporary:
                temporary_path = Path(temporary.name)
                copyfileobj(content, temporary)
                temporary.flush()

            if study_type is StudyType.NIFTI:
                return self._render_nifti(
                    temporary_path, slice_index, normalized_plane, window_center, window_width
                )
            if study_type is StudyType.DICOM:
                return self._render_dicom(temporary_path, window_center, window_width)
            if study_type is StudyType.IMAGE:
                return self._render_image(temporary_path)
            raise MetadataExtractionError("Only NIfTI, DICOM, and image studies can be rendered")
        except MetadataExtractionError:
            raise
        except Exception as exc:
            raise MetadataExtractionError("Unable to render the requested frame") from exc
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    @staticmethod
    def _render_nifti(
        path: Path,
        slice_index: int,
        plane: str,
        window_center: float | None,
        window_width: float | None,
    ) -> RenderedFrame:
        volume = cast(Nifti1Image, nib.load(str(path)))
        data = np.asarray(volume.dataobj, dtype=np.float64)
        if data.ndim < 3:
            data = data[..., np.newaxis]
        axis = {"sagittal": 0, "coronal": 1, "axial": 2}[plane]
        slice_count = int(data.shape[axis])
        if not 0 <= slice_index < slice_count:
            raise MetadataExtractionError(
                f"Slice {slice_index} is outside the volume (0..{slice_count - 1})"
            )
        pixels = np.take(data, slice_index, axis=axis)
        if pixels.ndim == 3:
            # Multi-channel volumes: render the first component.
            pixels = pixels[..., 0]
        rotated = np.rot90(pixels)
        display = _normalize_to_uint8(rotated, window_center, window_width)
        output = BytesIO()
        Image.fromarray(display).save(output, format="PNG")
        return RenderedFrame(
            png_bytes=output.getvalue(),
            slice_count=slice_count,
            width=int(display.shape[1]),
            height=int(display.shape[0]),
        )

    @staticmethod
    def _render_dicom(
        path: Path,
        window_center: float | None,
        window_width: float | None,
    ) -> RenderedFrame:
        dataset = dcmread(str(path))
        pixels = dataset.pixel_array
        slope = float(getattr(dataset, "RescaleSlope", 1.0) or 1.0)
        intercept = float(getattr(dataset, "RescaleIntercept", 0.0) or 0.0)
        calibrated = pixels.astype(np.float64) * slope + intercept
        display = _normalize_to_uint8(calibrated, window_center, window_width)
        output = BytesIO()
        Image.fromarray(display).save(output, format="PNG")
        return RenderedFrame(
            png_bytes=output.getvalue(),
            slice_count=1,
            width=int(display.shape[1]),
            height=int(display.shape[0]),
        )

    @staticmethod
    def _render_image(path: Path) -> RenderedFrame:
        with Image.open(path) as image:
            normalized = image.convert("L")
            output = BytesIO()
            normalized.save(output, format="PNG")
            return RenderedFrame(
                png_bytes=output.getvalue(),
                slice_count=1,
                width=int(image.width),
                height=int(image.height),
            )
