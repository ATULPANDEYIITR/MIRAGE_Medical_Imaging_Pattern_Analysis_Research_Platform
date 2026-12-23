"""Safe image decoding and deterministic, non-diagnostic feature extraction."""

from __future__ import annotations

import math
import tempfile
import warnings
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps


@dataclass(frozen=True)
class ImagingError(Exception):
    """An expected imaging failure suitable for an API response."""

    code: str
    message: str
    status_code: int = 422

    def __str__(self) -> str:
        return self.message


@dataclass(frozen=True)
class LoadedImage:
    pixels: np.ndarray
    image_format: str
    modality: str | None = None


def _check_shape(shape: tuple[int, ...], max_voxels: int) -> None:
    if len(shape) not in (2, 3):
        raise ImagingError(
            "unsupported_dimensions",
            "Only 2D images and 3D volumes are supported.",
            415,
        )
    if any(int(length) <= 0 for length in shape):
        raise ImagingError("invalid_dimensions", "The image has an invalid shape.")
    voxel_count = math.prod(int(length) for length in shape)
    if voxel_count > max_voxels:
        raise ImagingError("image_too_large", "The image exceeds the configured voxel limit.", 413)


def _raster_image(payload: bytes, max_voxels: int) -> LoadedImage:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(payload)) as source:
                image_format = (source.format or "").upper()
                if image_format not in {"PNG", "JPEG", "TIFF"}:
                    raise ImagingError(
                        "unsupported_format",
                        "Only PNG, JPEG, and TIFF raster images are supported.",
                        415,
                    )
                width, height = source.size
                frame_count = int(getattr(source, "n_frames", 1))
                if frame_count < 1:
                    raise ImagingError("invalid_image", "The raster image has no frames.")
                image_shape = (
                    (height, width)
                    if frame_count == 1
                    else (frame_count, height, width)
                )
                _check_shape(image_shape, max_voxels)

                if frame_count == 1:
                    source.load()
                    oriented = ImageOps.exif_transpose(source)
                    pixels = np.asarray(oriented.convert("L"), dtype=np.float64)
                else:
                    pixels = np.empty(image_shape, dtype=np.float64)
                    for frame_index in range(frame_count):
                        source.seek(frame_index)
                        if source.size != (width, height):
                            raise ImagingError(
                                "inconsistent_frame_dimensions",
                                "All TIFF frames must have identical dimensions.",
                            )
                        source.load()
                        oriented = ImageOps.exif_transpose(source)
                        frame_pixels = np.asarray(oriented.convert("L"), dtype=np.uint8)
                        if frame_pixels.shape != (height, width):
                            raise ImagingError(
                                "inconsistent_frame_dimensions",
                                "All TIFF frames must have identical dimensions.",
                            )
                        pixels[frame_index] = frame_pixels
    except ImagingError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ImagingError(
            "image_too_large", "The raster image exceeds the safe decoding limit.", 413
        ) from None
    except Exception:
        raise ImagingError(
            "invalid_image", "The uploaded file is not a valid supported raster image."
        ) from None
    return LoadedImage(pixels=pixels, image_format=image_format)


def _dicom_image(payload: bytes, max_voxels: int) -> LoadedImage:
    try:
        import pydicom
    except ImportError:
        raise ImagingError(
            "dependency_missing",
            (
                "DICOM support is unavailable. Install the imaging dependencies "
                "listed in requirements.txt."
            ),
            501,
        ) from None

    try:
        header = pydicom.dcmread(BytesIO(payload), stop_before_pixels=True)
        if not hasattr(header, "Rows") or not hasattr(header, "Columns"):
            raise ImagingError(
                "invalid_dicom", "The DICOM object does not contain image dimensions."
            )
        rows = int(header.Rows)
        columns = int(header.Columns)
        frames = int(getattr(header, "NumberOfFrames", 1))
        if frames < 1:
            raise ImagingError("invalid_dicom", "The DICOM object has an invalid frame count.")
        _check_shape((frames, rows, columns) if frames > 1 else (rows, columns), max_voxels)
        if int(getattr(header, "SamplesPerPixel", 1)) != 1:
            raise ImagingError(
                "unsupported_pixel_layout",
                "Color or multi-sample DICOM pixel data is not supported.",
                415,
            )
        dataset = pydicom.dcmread(BytesIO(payload))
        if "PixelData" not in dataset:
            raise ImagingError(
                "missing_pixel_data", "The DICOM object does not contain image pixel data."
            )
        pixels = np.asarray(dataset.pixel_array, dtype=np.float64)
        slope = float(getattr(dataset, "RescaleSlope", 1.0))
        intercept = float(getattr(dataset, "RescaleIntercept", 0.0))
        pixels = pixels * slope + intercept
        modality_value = str(getattr(dataset, "Modality", "")).upper()
        modality = modality_value if modality_value.isalnum() and len(modality_value) <= 8 else None
        _check_shape(tuple(pixels.shape), max_voxels)
        return LoadedImage(pixels=pixels, image_format="DICOM", modality=modality)
    except ImagingError:
        raise
    except Exception:
        raise ImagingError(
            "invalid_dicom",
            (
                "The DICOM file is invalid or uses a transfer syntax that is not "
                "available in this installation."
            ),
        ) from None


def _nifti_image(payload: bytes, filename: str, max_voxels: int) -> LoadedImage:
    try:
        import nibabel as nib
    except ImportError:
        raise ImagingError(
            "dependency_missing",
            (
                "NIfTI support is unavailable. Install the imaging dependencies "
                "listed in requirements.txt."
            ),
            501,
        ) from None

    suffix = ".nii.gz" if filename.lower().endswith(".nii.gz") else ".nii"
    try:
        with tempfile.TemporaryDirectory(prefix="mirage-") as temporary_directory:
            temporary_path = Path(temporary_directory) / f"upload{suffix}"
            temporary_path.write_bytes(payload)
            image = nib.load(str(temporary_path))
            _check_shape(tuple(image.shape), max_voxels)
            pixels = np.asarray(image.dataobj, dtype=np.float64)
        return LoadedImage(pixels=pixels, image_format="NIFTI")
    except ImagingError:
        raise
    except Exception:
        raise ImagingError(
            "invalid_nifti", "The uploaded file is not a valid supported NIfTI image."
        ) from None


def load_image_bytes(filename: str, payload: bytes, max_voxels: int) -> LoadedImage:
    """Decode a supported image without retaining the original upload."""

    if not payload:
        raise ImagingError("empty_upload", "The uploaded file is empty.")

    safe_name = Path(filename or "").name.lower()
    if (
        payload.startswith(b"\x89PNG\r\n\x1a\n")
        or payload.startswith(b"\xff\xd8")
        or payload[:4] in {
            b"II*\x00",
            b"MM\x00*",
        }
    ):
        loaded = _raster_image(payload, max_voxels)
    elif payload[128:132] == b"DICM" or safe_name.endswith(".dcm"):
        loaded = _dicom_image(payload, max_voxels)
    elif safe_name.endswith((".nii", ".nii.gz")):
        loaded = _nifti_image(payload, safe_name, max_voxels)
    else:
        raise ImagingError(
            "unsupported_format",
            "Supported formats are PNG, JPEG, TIFF, DICOM (.dcm), and NIfTI (.nii/.nii.gz).",
            415,
        )
    _check_shape(tuple(loaded.pixels.shape), max_voxels)
    return loaded


def _laplacian_variance(image: np.ndarray) -> float:
    padded = np.pad(image, 1, mode="edge")
    center = padded[1:-1, 1:-1]
    laplacian = (
        padded[:-2, 1:-1]
        + padded[2:, 1:-1]
        + padded[1:-1, :-2]
        + padded[1:-1, 2:]
        - 4.0 * center
    )
    return float(np.var(laplacian))


def analyze_array(
    pixels: np.ndarray, max_voxels: int = 10_000_000
) -> dict[str, float | int | list[int]]:
    """Compute deterministic summary features; no diagnosis or classification is performed."""

    array = np.asarray(pixels, dtype=np.float64)
    _check_shape(tuple(array.shape), max_voxels)
    finite_mask = np.isfinite(array)
    finite_values = array[finite_mask]
    if finite_values.size == 0:
        raise ImagingError("no_finite_pixels", "The image contains no finite pixel values.")

    minimum = float(np.min(finite_values))
    maximum = float(np.max(finite_values))
    scale = max(abs(minimum), abs(maximum), 1.0)
    if scale > np.sqrt(np.finfo(np.float64).max) / 16.0:
        raise ImagingError(
            "intensity_out_of_range", "Pixel intensities exceed the safe numeric range."
        )

    normalized_values = finite_values / scale
    normalized_mean = float(np.mean(normalized_values))
    mean = normalized_mean * scale
    standard_deviation = float(np.std(normalized_values) * scale)
    histogram, _ = np.histogram(normalized_values, bins=64)
    probabilities = histogram[histogram > 0] / finite_values.size
    entropy = float(-np.sum(probabilities * np.log2(probabilities)))

    safe_array = np.where(finite_mask, array / scale, normalized_mean)
    gradient_squared = np.zeros_like(safe_array)
    gradient_axes = 0
    for axis, axis_length in enumerate(array.shape):
        if axis_length < 2:
            continue
        gradient_component = np.gradient(safe_array, axis=axis)
        np.square(gradient_component, out=gradient_component)
        np.add(gradient_squared, gradient_component, out=gradient_squared)
        gradient_axes += 1
    gradient_mean = (
        float(np.mean(np.sqrt(gradient_squared)) * scale)
        if gradient_axes
        else 0.0
    )

    result: dict[str, float | int | list[int]] = {
        "shape": [int(length) for length in array.shape],
        "voxel_count": int(array.size),
        "finite_fraction": float(finite_values.size / array.size),
        "intensity_min": minimum,
        "intensity_max": maximum,
        "intensity_mean": mean,
        "intensity_std": standard_deviation,
        "intensity_entropy_bits": entropy,
        "nonzero_fraction": float(np.count_nonzero(finite_values) / finite_values.size),
        "gradient_magnitude_mean": gradient_mean,
    }
    if array.ndim == 2:
        result["laplacian_variance"] = float(_laplacian_variance(safe_array) * scale * scale)
    return result
