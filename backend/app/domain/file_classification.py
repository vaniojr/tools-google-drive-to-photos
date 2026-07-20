"""File compatibility classification for inventory (05-modelo-dados.md SS15,
09-google-api.md SS51-53/77). Metadata-only: Drive-reported mimeType,
filename extension and size — no download or content-signature check, since
that requires bytes the inventory phase never fetches (Phase 6's job, once
files are actually downloaded for upload).

RAW photo formats are documented only as "Some RAW formats" (09-google-api.md
SS51), without an exhaustive list. Rather than guess which ones Google Photos
actually accepts, recognized RAW extensions are routed to
`manual_review_required` instead of `supported_photo` — this is the one
place this module does not fully trust the documented format list, and it
is deliberately conservative about it.
"""

PHOTO_EXTENSIONS = frozenset(
    {"avif", "bmp", "gif", "heic", "ico", "jpg", "jpeg", "png", "tiff", "tif", "webp"}
)
VIDEO_EXTENSIONS = frozenset(
    {
        "3gp",
        "3g2",
        "asf",
        "avi",
        "divx",
        "m2t",
        "m2ts",
        "m4v",
        "mkv",
        "mmv",
        "mod",
        "mov",
        "mp4",
        "mpg",
        "mpeg",
        "mts",
        "tod",
        "wmv",
    }
)
# Documented only as "Some RAW formats" with no exhaustive list — see the
# module docstring for why these map to manual_review_required.
RAW_EXTENSIONS = frozenset({"cr2", "cr3", "nef", "arw", "dng", "orf", "raf", "rw2"})

MAX_PHOTO_BYTES = 200 * 1024 * 1024
MAX_VIDEO_BYTES = 20 * 1024 * 1024 * 1024

GOOGLE_NATIVE_MIME_PREFIX = "application/vnd.google-apps."


def _extract_extension(file_name: str) -> str:
    if "." not in file_name:
        return ""
    return file_name.rsplit(".", 1)[1].lower()


def _mime_family(mime_type: str) -> str:
    if mime_type.startswith("image/"):
        return "image"
    if mime_type.startswith("video/"):
        return "video"
    return "other"


def classify_file(
    *, file_name: str, mime_type: str | None, size_bytes: int | None, can_download: bool
) -> str:
    """Returns one of the documented `compatibility_status` values."""
    if not can_download:
        return "permission_denied"
    if mime_type is None or size_bytes is None:
        return "missing_metadata"
    if size_bytes == 0:
        return "manual_review_required"
    if mime_type.startswith(GOOGLE_NATIVE_MIME_PREFIX):
        return "unsupported_mime_type"

    extension = _extract_extension(file_name)
    family = _mime_family(mime_type)

    if extension in RAW_EXTENSIONS:
        return "manual_review_required"

    if extension in PHOTO_EXTENSIONS:
        # Must match "image", not just fail to match "other" — a video MIME
        # type paired with a photo extension is exactly as inconsistent as
        # an unrelated one (09-google-api.md SS77).
        if family != "image":
            return "unsupported_mime_type"
        return "file_too_large" if size_bytes > MAX_PHOTO_BYTES else "supported_photo"

    if extension in VIDEO_EXTENSIONS:
        if family != "video":
            return "unsupported_mime_type"
        return "file_too_large" if size_bytes > MAX_VIDEO_BYTES else "supported_video"

    # Unrecognized or missing extension: fall back to the reported MIME
    # family rather than reject outright (08-testes.md "missing extension").
    if family == "image":
        return "file_too_large" if size_bytes > MAX_PHOTO_BYTES else "supported_photo"
    if family == "video":
        return "file_too_large" if size_bytes > MAX_VIDEO_BYTES else "supported_video"
    return "unsupported_extension"
