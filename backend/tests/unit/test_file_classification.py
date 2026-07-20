import pytest

from app.domain.file_classification import classify_file

pytestmark = pytest.mark.unit


def test_classifies_a_supported_photo() -> None:
    status = classify_file(
        file_name="beach.jpg", mime_type="image/jpeg", size_bytes=1_000_000, can_download=True
    )

    assert status == "supported_photo"


@pytest.mark.parametrize("extension", ["avif", "bmp", "gif", "heic", "ico", "png", "tiff", "webp"])
def test_classifies_every_documented_supported_photo_extension(extension: str) -> None:
    status = classify_file(
        file_name=f"photo.{extension}",
        mime_type="image/generic",
        size_bytes=1024,
        can_download=True,
    )

    assert status == "supported_photo"


def test_classifies_a_supported_video() -> None:
    status = classify_file(
        file_name="trip.mp4", mime_type="video/mp4", size_bytes=50_000_000, can_download=True
    )

    assert status == "supported_video"


@pytest.mark.parametrize(
    "extension", ["3gp", "3g2", "asf", "avi", "divx", "mkv", "mov", "mpg", "wmv"]
)
def test_classifies_every_documented_supported_video_extension(extension: str) -> None:
    status = classify_file(
        file_name=f"clip.{extension}", mime_type="video/generic", size_bytes=1024, can_download=True
    )

    assert status == "supported_video"


def test_rejects_an_unsupported_document_type() -> None:
    status = classify_file(
        file_name="notes.txt", mime_type="text/plain", size_bytes=100, can_download=True
    )

    assert status == "unsupported_extension"


def test_falls_back_to_mime_family_when_the_extension_is_missing() -> None:
    status = classify_file(
        file_name="IMG_1234", mime_type="image/jpeg", size_bytes=1024, can_download=True
    )

    assert status == "supported_photo"


def test_flags_a_misleading_extension_as_unsupported_mime_type() -> None:
    """.jpg filename + application/pdf MIME -> unsupported (09-google-api.md SS77)."""
    status = classify_file(
        file_name="fake.jpg", mime_type="application/pdf", size_bytes=1024, can_download=True
    )

    assert status == "unsupported_mime_type"


def test_flags_an_inconsistent_mime_type_between_photo_and_video() -> None:
    status = classify_file(
        file_name="clip.mp4", mime_type="image/jpeg", size_bytes=1024, can_download=True
    )

    assert status == "unsupported_mime_type"


def test_sends_a_zero_byte_file_to_manual_review() -> None:
    status = classify_file(
        file_name="empty.jpg", mime_type="image/jpeg", size_bytes=0, can_download=True
    )

    assert status == "manual_review_required"


def test_flags_missing_size_metadata() -> None:
    status = classify_file(
        file_name="photo.jpg", mime_type="image/jpeg", size_bytes=None, can_download=True
    )

    assert status == "missing_metadata"


def test_flags_missing_mime_type_metadata() -> None:
    status = classify_file(
        file_name="photo.jpg", mime_type=None, size_bytes=1024, can_download=True
    )

    assert status == "missing_metadata"


def test_flags_an_oversized_photo() -> None:
    status = classify_file(
        file_name="huge.jpg",
        mime_type="image/jpeg",
        size_bytes=201 * 1024 * 1024,
        can_download=True,
    )

    assert status == "file_too_large"


def test_flags_an_oversized_video() -> None:
    status = classify_file(
        file_name="huge.mp4",
        mime_type="video/mp4",
        size_bytes=21 * 1024 * 1024 * 1024,
        can_download=True,
    )

    assert status == "file_too_large"


def test_flags_permission_denied_regardless_of_an_otherwise_supported_type() -> None:
    status = classify_file(
        file_name="photo.jpg", mime_type="image/jpeg", size_bytes=1024, can_download=False
    )

    assert status == "permission_denied"


def test_flags_a_google_native_document_as_unsupported() -> None:
    status = classify_file(
        file_name="Untitled document",
        mime_type="application/vnd.google-apps.document",
        size_bytes=1024,
        can_download=True,
    )

    assert status == "unsupported_mime_type"


def test_extension_matching_is_case_insensitive() -> None:
    status = classify_file(
        file_name="PHOTO.JPG", mime_type="image/jpeg", size_bytes=1024, can_download=True
    )

    assert status == "supported_photo"


def test_handles_unicode_filenames_without_error() -> None:
    status = classify_file(
        file_name="旅行写真.jpg",
        mime_type="image/jpeg",
        size_bytes=1024,
        can_download=True,
    )

    assert status == "supported_photo"


def test_sends_an_unrecognized_raw_extension_to_manual_review() -> None:
    """RAW formats are documented only as "Some RAW formats" with no
    exhaustive list (09-google-api.md SS51) — deliberately not trusted as
    confidently supported."""
    status = classify_file(
        file_name="DSC001.cr2",
        mime_type="image/x-canon-cr2",
        size_bytes=20_000_000,
        can_download=True,
    )

    assert status == "manual_review_required"
