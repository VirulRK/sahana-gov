"""
SahanaGov — Module 3: Local-First PDPA PII Scrubber
Runs 100% locally (pypdfium2 + EasyOCR + Regex + Pillow) to mask Sri Lankan
NIC numbers and phone numbers on uploaded photos OR PDFs BEFORE any image
is sent to cloud Vision AI.
"""

from __future__ import annotations

import io
import re
from typing import Any

import easyocr
import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageOps

# Cached EasyOCR reader singleton so model weights load only once per process
_OCR_READER: easyocr.Reader | None = None

# Sri Lankan PII regex patterns
OLD_NIC_PATTERN = re.compile(r"\b\d{9}\s?[vVxX]\b")
NEW_NIC_PATTERN = re.compile(r"\b(?:19|20)\d{2}[\s\-]?\d{4}[\s\-]?\d{4}\b|\b\d{12}\b")
SL_PHONE_PATTERN = re.compile(
    r"(?:\+94|0094|94|0)[\s\-]?(?:7\d|[1-9]\d)(?:[\s\-]?\d){7}\b"
)


def get_ocr_reader() -> easyocr.Reader:
    """Lazily initialize and cache the English EasyOCR reader on CPU."""
    global _OCR_READER
    if _OCR_READER is None:
        _OCR_READER = easyocr.Reader(["en"], gpu=False)
    return _OCR_READER


def _is_pdf(file_bytes: bytes, filename: str = "") -> bool:
    return filename.lower().endswith(".pdf") or file_bytes.lstrip().startswith(b"%PDF-")


def get_upload_page_count(file_bytes: bytes, filename: str = "document.jpg") -> int:
    """Return total page count for an uploaded PDF, or 1 for an image."""
    if not _is_pdf(file_bytes, filename):
        return 1
    pdf = pdfium.PdfDocument(file_bytes)
    count = len(pdf)
    pdf.close()
    return max(1, count)


def load_upload_as_pil_image(
    file_bytes: bytes,
    filename: str = "document.jpg",
    page_index: int = 0,
) -> Image.Image:
    """
    Convert an uploaded JPG, PNG, or PDF (page `page_index`) into an upright
    RGB PIL Image strictly in local memory.
    """
    if _is_pdf(file_bytes, filename):
        pdf = pdfium.PdfDocument(file_bytes)
        if len(pdf) == 0:
            raise ValueError("Uploaded PDF has no pages.")
        safe_idx = min(max(0, page_index), len(pdf) - 1)
        page = pdf[safe_idx]
        bitmap = page.render(scale=2.2)  # ~158 DPI for crisp local OCR & Vision
        pil_img = bitmap.to_pil().convert("RGB")
        page.close()
        pdf.close()
        return pil_img

    image = Image.open(io.BytesIO(file_bytes))
    return ImageOps.exif_transpose(image).convert("RGB")


def render_upload_to_jpeg_bytes(
    file_bytes: bytes,
    filename: str = "document.jpg",
    page_index: int = 0,
) -> bytes:
    """Render an uploaded image or PDF page to JPEG bytes in memory."""
    img = load_upload_as_pil_image(file_bytes, filename=filename, page_index=page_index)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _normalize_digits(text: str) -> str:
    """Fix common OCR digit confusions inside candidate ID/phone tokens."""
    return (
        text.replace("O", "0")
        .replace("o", "0")
        .replace("I", "1")
        .replace("l", "1")
    )


def _detect_pii_in_text(text: str) -> tuple[list[str], list[str]]:
    """Return (matched_nics, matched_phones) found in a single OCR text span."""
    candidate = text.strip()
    if not candidate:
        return [], []

    variants = [candidate, _normalize_digits(candidate)]
    nics: list[str] = []
    phones: list[str] = []

    for variant in variants:
        for match in OLD_NIC_PATTERN.findall(variant):
            clean = re.sub(r"\s+", "", match).upper()
            if clean not in nics:
                nics.append(clean)

        for match in NEW_NIC_PATTERN.findall(variant):
            clean = re.sub(r"[\s\-]+", "", match)
            if len(clean) == 12 and clean not in nics:
                nics.append(clean)

        for match in SL_PHONE_PATTERN.findall(variant):
            clean = re.sub(r"[\s\-]+", "", match)
            if clean not in phones:
                phones.append(clean)

    return nics, phones


def redact_pii_locally(
    uploaded_bytes: bytes,
    filename: str = "document.jpg",
    page_index: int = 0,
) -> tuple[bytes, dict[str, Any]]:
    """
    Detect Sri Lankan NICs and phone numbers locally on an uploaded image or PDF
    using EasyOCR + Regex, draw solid black rectangles over their exact bounding
    boxes with Pillow, and return `(redacted_jpeg_bytes, detected_pii_dict)`.

    `detected_pii_dict` is kept strictly in local RAM for optional local PDF filling.
    """
    image = load_upload_as_pil_image(uploaded_bytes, filename=filename, page_index=page_index)

    # Run OCR on a contrast-boosted copy so phone photos of screens, printed PDFs,
    # and neat handwritten digits are detected more reliably
    ocr_input = ImageOps.autocontrast(image, cutoff=1)

    reader = get_ocr_reader()
    image_np = np.array(ocr_input)
    ocr_results = reader.readtext(image_np)

    draw = ImageDraw.Draw(image)
    detected_nics: list[str] = []
    detected_phones: list[str] = []
    redacted_boxes = 0

    img_w, img_h = image.size
    padding = 6

    for bbox, text, _confidence in ocr_results:
        nics, phones = _detect_pii_in_text(text)
        if not nics and not phones:
            continue

        for n in nics:
            if n not in detected_nics:
                detected_nics.append(n)
        for p in phones:
            if p not in detected_phones:
                detected_phones.append(p)

        xs = [point[0] for point in bbox]
        ys = [point[1] for point in bbox]
        x0 = max(0, int(min(xs)) - padding)
        y0 = max(0, int(min(ys)) - padding)
        x1 = min(img_w, int(max(xs)) + padding)
        y1 = min(img_h, int(max(ys)) + padding)

        draw.rectangle([x0, y0, x1, y1], fill=(0, 0, 0))
        redacted_boxes += 1

    output_buffer = io.BytesIO()
    image.save(output_buffer, format="JPEG", quality=92)
    redacted_bytes = output_buffer.getvalue()

    detected_pii = {
        "nics": detected_nics,
        "phones": detected_phones,
        "redacted_count": redacted_boxes,
    }
    return redacted_bytes, detected_pii
