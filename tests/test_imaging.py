import sys
from io import BytesIO
from types import ModuleType, SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from mirage.imaging import ImagingError, _raster_image, analyze_array, load_image_bytes


def _png_bytes(array: np.ndarray) -> bytes:
    buffer = BytesIO()
    Image.fromarray(array.astype(np.uint8)).save(buffer, format="PNG")
    return buffer.getvalue()


def test_analyze_array_reports_deterministic_statistics() -> None:
    pixels = np.array([[0, 1], [2, 3]], dtype=np.float64)
    result = analyze_array(pixels)

    assert result["shape"] == [2, 2]
    assert result["voxel_count"] == 4
    assert result["intensity_min"] == 0.0
    assert result["intensity_max"] == 3.0
    assert result["intensity_mean"] == 1.5
    assert result["finite_fraction"] == 1.0
    assert result["laplacian_variance"] >= 0.0


def test_constant_image_has_zero_entropy_and_sharpness() -> None:
    result = analyze_array(np.full((4, 4), 12, dtype=np.uint8))

    assert result["intensity_entropy_bits"] == 0.0
    assert result["laplacian_variance"] == 0.0
    assert result["gradient_magnitude_mean"] == 0.0


def test_non_finite_values_are_excluded_from_summary() -> None:
    result = analyze_array(np.array([[1.0, np.nan], [3.0, np.inf]]))

    assert result["finite_fraction"] == 0.5
    assert result["intensity_mean"] == 2.0


def test_rejects_empty_or_non_finite_arrays() -> None:
    with pytest.raises(ImagingError, match="empty"):
        load_image_bytes("image.png", b"", 100)
    with pytest.raises(ImagingError, match="no finite"):
        analyze_array(np.full((2, 2), np.nan))


def test_rejects_unsupported_dimensions() -> None:
    with pytest.raises(ImagingError, match="2D images and 3D volumes"):
        analyze_array(np.zeros((2, 2, 2, 2)))


def test_rejects_arrays_over_voxel_limit() -> None:
    with pytest.raises(ImagingError) as error:
        analyze_array(np.zeros((10, 10)), max_voxels=50)
    assert error.value.status_code == 413


def test_loads_png_and_computes_features() -> None:
    loaded = load_image_bytes("scan.png", _png_bytes(np.arange(16).reshape(4, 4)), 100)

    assert loaded.image_format == "PNG"
    assert loaded.pixels.shape == (4, 4)
    assert analyze_array(loaded.pixels)["voxel_count"] == 16


def test_rejects_malformed_raster_file() -> None:
    with pytest.raises(ImagingError) as error:
        load_image_bytes("image.png", b"not an image", 100)
    assert error.value.code == "unsupported_format"


def test_nifti_round_trip_when_optional_dependency_is_installed(tmp_path) -> None:
    nib = pytest.importorskip("nibabel")
    volume = np.arange(24, dtype=np.float32).reshape(2, 3, 4)
    path = tmp_path / "volume.nii"
    nib.save(nib.Nifti1Image(volume, np.eye(4)), path)

    loaded = load_image_bytes(path.name, path.read_bytes(), 100)
    assert loaded.image_format == "NIFTI"
    assert loaded.pixels.shape == (2, 3, 4)


def test_dicom_round_trip_when_optional_dependency_is_installed() -> None:
    pytest.importorskip("pydicom")
    from pydicom.dataset import FileDataset, FileMetaDataset
    from pydicom.uid import ExplicitVRLittleEndian, SecondaryCaptureImageStorage, generate_uid

    pixels = np.array([[1, 2], [3, 4]], dtype="<u2")
    file_meta = FileMetaDataset()
    file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    file_meta.MediaStorageSOPClassUID = SecondaryCaptureImageStorage
    file_meta.MediaStorageSOPInstanceUID = generate_uid()
    file_meta.ImplementationClassUID = generate_uid()
    dataset = FileDataset(None, {}, file_meta=file_meta, preamble=b"\0" * 128)
    dataset.SOPClassUID = SecondaryCaptureImageStorage
    dataset.SOPInstanceUID = file_meta.MediaStorageSOPInstanceUID
    dataset.Modality = "OT"
    dataset.Rows = 2
    dataset.Columns = 2
    dataset.SamplesPerPixel = 1
    dataset.PhotometricInterpretation = "MONOCHROME2"
    dataset.BitsAllocated = 16
    dataset.BitsStored = 16
    dataset.HighBit = 15
    dataset.PixelRepresentation = 0
    dataset.PixelData = pixels.tobytes()
    buffer = BytesIO()
    dataset.save_as(buffer, enforce_file_format=True)

    loaded = load_image_bytes("synthetic.dcm", buffer.getvalue(), 100)
    assert loaded.image_format == "DICOM"
    assert loaded.modality == "OT"
    assert loaded.pixels.tolist() == [[1.0, 2.0], [3.0, 4.0]]


def test_analyze_3d_volume_reports_shape_and_gradient() -> None:
    result = analyze_array(np.arange(24, dtype=np.float64).reshape(2, 3, 4))

    assert result["shape"] == [2, 3, 4]
    assert result["voxel_count"] == 24
    assert result["gradient_magnitude_mean"] > 0
    assert "laplacian_variance" not in result


def test_rejects_zero_sized_dimensions() -> None:
    with pytest.raises(ImagingError, match="invalid shape"):
        analyze_array(np.empty((0, 2)))


def test_rejects_corrupt_raster_with_valid_signature() -> None:
    with pytest.raises(ImagingError) as error:
        load_image_bytes("corrupt.png", b"\x89PNG\r\n\x1a\ncorrupt", 100)
    assert error.value.code == "invalid_image"


def test_rejects_extreme_pixel_intensities() -> None:
    with pytest.raises(ImagingError) as error:
        analyze_array(np.array([[1e308, -1e308]]))
    assert error.value.code == "intensity_out_of_range"


def test_rejects_malformed_nifti_when_optional_dependency_is_installed() -> None:
    pytest.importorskip("nibabel")
    with pytest.raises(ImagingError) as error:
        load_image_bytes("broken.nii", b"not a NIfTI image", 100)
    assert error.value.code == "invalid_nifti"


def test_rejects_malformed_dicom_when_optional_dependency_is_installed() -> None:
    pytest.importorskip("pydicom")
    with pytest.raises(ImagingError) as error:
        load_image_bytes("broken.dcm", b"not a DICOM image", 100)
    assert error.value.code == "invalid_dicom"


def test_loads_jpeg_and_tiff_raster_formats() -> None:
    pixels = np.arange(16, dtype=np.uint8).reshape(4, 4)
    for image_format, filename in (("JPEG", "scan.jpg"), ("TIFF", "scan.tiff")):
        buffer = BytesIO()
        Image.fromarray(pixels).save(buffer, format=image_format)
        loaded = load_image_bytes(filename, buffer.getvalue(), 100)
        assert loaded.image_format == image_format
        assert loaded.pixels.shape == (4, 4)


def test_dicom_decoder_interface_applies_rescale_and_modality(monkeypatch) -> None:
    pixels = np.array([[1, 2], [3, 4]], dtype=np.uint16)

    class Dataset:
        PixelData = b"pixel-data"
        pixel_array = pixels
        RescaleSlope = 2
        RescaleIntercept = -1
        Modality = "MR"

        def __contains__(self, name: str) -> bool:
            return name == "PixelData"

    header = SimpleNamespace(Rows=2, Columns=2, SamplesPerPixel=1, NumberOfFrames=1)
    module = ModuleType("pydicom")
    module.dcmread = (
        lambda _stream, stop_before_pixels=False: header if stop_before_pixels else Dataset()
    )
    monkeypatch.setitem(sys.modules, "pydicom", module)

    loaded = load_image_bytes("scan.dcm", b"synthetic-dicom", 100)

    assert loaded.image_format == "DICOM"
    assert loaded.modality == "MR"
    assert loaded.pixels.tolist() == [[1.0, 3.0], [5.0, 7.0]]


def test_dicom_missing_pixel_data_is_rejected(monkeypatch) -> None:
    class Dataset:
        pixel_array = np.zeros((2, 2))

        def __contains__(self, name: str) -> bool:
            return False

    header = SimpleNamespace(Rows=2, Columns=2, SamplesPerPixel=1)
    module = ModuleType("pydicom")
    module.dcmread = (
        lambda _stream, stop_before_pixels=False: header if stop_before_pixels else Dataset()
    )
    monkeypatch.setitem(sys.modules, "pydicom", module)

    with pytest.raises(ImagingError) as error:
        load_image_bytes("scan.dcm", b"synthetic-dicom", 100)
    assert error.value.code == "missing_pixel_data"


def test_nifti_decoder_interface_loads_volume(monkeypatch) -> None:
    volume = np.arange(8, dtype=np.float64).reshape(2, 2, 2)
    module = ModuleType("nibabel")
    module.load = lambda path: SimpleNamespace(shape=volume.shape, dataobj=volume)
    monkeypatch.setitem(sys.modules, "nibabel", module)

    loaded = load_image_bytes("volume.nii.gz", b"synthetic-nifti", 100)

    assert loaded.image_format == "NIFTI"
    assert loaded.pixels.shape == (2, 2, 2)


def test_optional_decoder_import_errors_are_reported(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "pydicom", None)
    with pytest.raises(ImagingError) as dicom_error:
        load_image_bytes("scan.dcm", b"synthetic-dicom", 100)
    assert dicom_error.value.status_code == 501

    monkeypatch.setitem(sys.modules, "nibabel", None)
    with pytest.raises(ImagingError) as nifti_error:
        load_image_bytes("scan.nii", b"synthetic-nifti", 100)
    assert nifti_error.value.status_code == 501


def test_raster_decoder_rejects_non_supported_pillow_format() -> None:
    buffer = BytesIO()
    Image.fromarray(np.zeros((2, 2), dtype=np.uint8)).save(buffer, format="GIF")

    with pytest.raises(ImagingError) as error:
        _raster_image(buffer.getvalue(), 100)
    assert error.value.code == "unsupported_format"


def test_raster_decoder_maps_decompression_bomb(monkeypatch) -> None:
    def raise_bomb(_payload):
        raise Image.DecompressionBombError("image is too large")

    monkeypatch.setattr(Image, "open", raise_bomb)
    with pytest.raises(ImagingError) as error:
        _raster_image(b"payload", 100)
    assert error.value.status_code == 413


def test_raster_decoder_maps_unexpected_decode_error(monkeypatch) -> None:
    def raise_error(_payload):
        raise OSError("decoder failed")

    monkeypatch.setattr(Image, "open", raise_error)
    with pytest.raises(ImagingError) as error:
        _raster_image(b"payload", 100)
    assert error.value.code == "invalid_image"


def test_singleton_axis_uses_gradient_along_available_axis() -> None:
    horizontal = analyze_array(np.array([[0.0, 1.0, 2.0, 3.0]]))
    vertical = analyze_array(np.array([[0.0], [1.0], [2.0], [3.0]]))

    assert horizontal["gradient_magnitude_mean"] == pytest.approx(1.0)
    assert vertical["gradient_magnitude_mean"] == pytest.approx(1.0)


def test_single_voxel_has_zero_gradient() -> None:
    result = analyze_array(np.array([[7.0]]))
    assert result["gradient_magnitude_mean"] == 0.0


def test_multiframe_tiff_is_loaded_as_a_three_dimensional_volume() -> None:
    frames = [
        Image.fromarray(np.full((3, 4), value, dtype=np.uint8))
        for value in (10, 20, 30)
    ]
    buffer = BytesIO()
    frames[0].save(buffer, format="TIFF", save_all=True, append_images=frames[1:])

    loaded = load_image_bytes("stack.tiff", buffer.getvalue(), 100)

    assert loaded.image_format == "TIFF"
    assert loaded.pixels.shape == (3, 3, 4)
    assert loaded.pixels[:, 0, 0].tolist() == [10.0, 20.0, 30.0]


def test_multiframe_tiff_obeys_total_voxel_limit() -> None:
    frames = [
        Image.fromarray(np.full((3, 4), value, dtype=np.uint8))
        for value in (10, 20, 30)
    ]
    buffer = BytesIO()
    frames[0].save(buffer, format="TIFF", save_all=True, append_images=frames[1:])

    with pytest.raises(ImagingError) as error:
        load_image_bytes("stack.tiff", buffer.getvalue(), 20)
    assert error.value.status_code == 413
