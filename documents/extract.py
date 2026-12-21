"""Reading text from uploads: PyMuPDF for real text, Tesseract OCR for scans and photos."""
from __future__ import annotations

import io
import logging
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Optional

import pymupdf
from PIL import Image, ImageOps

from core.config import get_settings

logger = logging.getLogger(__name__)

MIN_PAGE_TEXT_CHARS = 40
MAX_OCR_PAGES = 5
OCR_DPI = 200
OCR_TIMEOUT_SECONDS = 60
MAX_TEXT_CHARS = 60000
# Starting value: OCR confidence (0-100) below this is flagged for human review.
# Calibrate it with your own scans.
LOW_CONFIDENCE = 65.0

OCR_MISSING = (
    "OCR (Tesseract) is not available on this server, so scanned pages and photos could not be read. "
    "Install Tesseract (see the setup steps) or upload a PDF that contains real text."
)


@dataclass
class ExtractedText:
    text: str = ""
    method: str = "none"          # text | ocr | mixed | none
    pages: int = 0
    ocr_pages: int = 0
    confidence: Optional[float] = None
    warnings: list = field(default_factory=list)


def _tess():
    import pytesseract

    cmd = get_settings().tesseract_cmd
    if cmd:
        pytesseract.pytesseract.tesseract_cmd = cmd
    return pytesseract


@lru_cache(maxsize=1)
def ocr_available() -> bool:
    try:
        _tess().get_tesseract_version()
        return True
    except Exception:
        return False


def ocr_image(img: Image.Image) -> tuple[str, Optional[float]]:
    """Returns (text, mean word confidence 0-100)."""
    pt = _tess()
    img = ImageOps.exif_transpose(img).convert("L")
    width, height = img.size
    longest = max(width, height)
    if longest < 1200:
        img = img.resize((width * 2, height * 2), Image.Resampling.LANCZOS)
    elif longest > 3500:
        ratio = 3500 / longest
        img = img.resize((int(width * ratio), int(height * ratio)), Image.Resampling.LANCZOS)
    img = ImageOps.autocontrast(img)

    data = pt.image_to_data(img, lang="eng", config="--psm 3", output_type=pt.Output.DICT,
                            timeout=OCR_TIMEOUT_SECONDS)
    lines: dict = {}
    confidences: list[float] = []
    for i, word in enumerate(data["text"]):
        word = (word or "").strip()
        if not word:
            continue
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1.0
        if conf >= 0:
            confidences.append(conf)
        lines.setdefault((data["block_num"][i], data["par_num"][i], data["line_num"][i]), []).append(word)
    text = "\n".join(" ".join(words) for words in lines.values())
    return text, (sum(confidences) / len(confidences) if confidences else None)


def _from_image(data: bytes) -> ExtractedText:
    out = ExtractedText(pages=1)
    if not ocr_available():
        out.warnings.append(OCR_MISSING)
        return out
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.load()
            text, conf = ocr_image(img)
    except Exception as exc:
        logger.warning("Image OCR failed: %s", type(exc).__name__)
        out.warnings.append("The image could not be read by OCR.")
        return out
    out.text = text.strip()[:MAX_TEXT_CHARS]
    out.ocr_pages = 1
    out.confidence = conf
    out.method = "ocr" if out.text else "none"
    return out


def _from_pdf(data: bytes) -> ExtractedText:
    out = ExtractedText()
    parts: list[str] = []
    confidences: list[float] = []
    text_pages = ocr_pages = needing_ocr = 0
    ocr_ok = ocr_available()

    with pymupdf.open(stream=data, filetype="pdf") as doc:
        out.pages = doc.page_count
        for page in doc:
            text = page.get_text("text", sort=True).strip()
            if len(text) >= MIN_PAGE_TEXT_CHARS:
                parts.append(text)
                text_pages += 1
                continue
            needing_ocr += 1
            if not ocr_ok or ocr_pages >= MAX_OCR_PAGES:
                if text:
                    parts.append(text)  # keep the little text there is
                continue
            try:
                pix = page.get_pixmap(dpi=OCR_DPI, alpha=False)
                image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                page_text, conf = ocr_image(image)
            except Exception as exc:
                logger.warning("OCR failed on a page: %s", type(exc).__name__)
                continue
            ocr_pages += 1
            if page_text.strip():
                parts.append(page_text.strip())
            if conf is not None:
                confidences.append(conf)

    if needing_ocr and not ocr_ok:
        out.warnings.append(OCR_MISSING)
    elif needing_ocr > ocr_pages:
        out.warnings.append(
            f"{needing_ocr - ocr_pages} page(s) with little or no text could not be read by OCR "
            f"(limit {MAX_OCR_PAGES} pages). Please check the original."
        )
    out.text = "\n\n".join(parts)[:MAX_TEXT_CHARS]
    out.ocr_pages = ocr_pages
    out.confidence = sum(confidences) / len(confidences) if confidences else None
    if not out.text.strip():
        out.method = "none"
    elif text_pages and ocr_pages:
        out.method = "mixed"
    elif ocr_pages:
        out.method = "ocr"
    else:
        out.method = "text"
    return out


def extract(data: bytes, kind: str) -> ExtractedText:
    return _from_pdf(data) if kind == "pdf" else _from_image(data)