"""Upload checks. Nothing from the browser is trusted except the bytes themselves."""
from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from PIL import Image, UnidentifiedImageError

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 20
MAX_IMAGE_PIXELS = 40_000_000
ALLOWED_EXTENSIONS = {".pdf": "pdf", ".jpg": "jpg", ".jpeg": "jpg", ".png": "png"}


class UploadError(Exception):
    """Carries a user-friendly message only."""


@dataclass(frozen=True)
class ValidFile:
    kind: str       # pdf | jpg | png
    filename: str   # safe display name
    size: int
    sha256: str
    pages: int


def _sniff(data: bytes):
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    return None


def safe_filename(name: str, kind: str) -> str:
    base = Path(str(name or "").replace("\\", "/")).name
    stem = re.sub(r"[^\w\- ]+", "_", Path(base).stem, flags=re.UNICODE).strip(" ._")[:80] or "document"
    return f"{stem}.{kind}"


def _check_pdf(data: bytes) -> int:
    try:
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass or doc.is_encrypted:
                raise UploadError("This PDF is password-protected. Please remove the password and upload it again.")
            count = doc.page_count
    except UploadError:
        raise
    except Exception:
        raise UploadError("This PDF could not be opened. It may be damaged.") from None
    if count < 1:
        raise UploadError("This PDF has no pages.")
    if count > MAX_PDF_PAGES:
        raise UploadError(f"This PDF has {count} pages. The limit is {MAX_PDF_PAGES} pages.")
    return count


def _check_image(data: bytes) -> None:
    try:
        with Image.open(io.BytesIO(data)) as img:
            width, height = img.size
            if width * height > MAX_IMAGE_PIXELS:
                raise UploadError("This image is too large. Please upload a smaller or lower-resolution photo.")
            img.verify()
    except UploadError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError):
        raise UploadError("This image could not be read. It may be damaged.") from None


def validate_upload(name: str, data: bytes) -> ValidFile:
    if not data:
        raise UploadError("The file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise UploadError("The file is larger than 5 MB. Please upload a smaller file.")
    extension = Path(str(name or "")).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise UploadError("Only PDF, JPG, JPEG and PNG files are supported.")
    kind = _sniff(data)
    if kind is None or kind != ALLOWED_EXTENSIONS[extension]:
        raise UploadError("The file content does not match its file type. Please upload a genuine PDF, JPG or PNG.")
    pages = _check_pdf(data) if kind == "pdf" else 1
    if kind != "pdf":
        _check_image(data)
    return ValidFile(kind, safe_filename(name, kind), len(data), hashlib.sha256(data).hexdigest(), pages)