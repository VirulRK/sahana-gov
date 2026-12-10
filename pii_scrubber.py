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
from PIL import Image, ImageDraw, ImageFont, ImageOps

# Cached EasyOCR reader singleton so model weights load only once per process
_OCR_READER: easyocr.Reader | None = None

# Keep high enough resolution so fine Sinhala/Tamil vowel modifiers (pilla/kombuwa) remain crisp
MAX_OCR_DIM = 2400

# Sri Lankan PII regex patterns (tolerant of spaces, hyphens, slashes, dots & parens)
OLD_NIC_PATTERN = re.compile(
    r"(?<!\d)\d{3}[\s\-./]?\d{3}[\s\-./]?\d{3}[\s\-./]?[vVxX](?![a-zA-Z0-9])"
)
NEW_NIC_PATTERN = re.compile(
    r"(?<!\d)(?:19|20)\d{2}(?:[\s\-./]?\d){8}(?!\d)|(?<!\d)\d{12}(?!\d)"
)
SL_PHONE_PATTERN = re.compile(
    r"(?<!\d)(?:\+?94|0094|0)[\s\-./(]*(?:7\d|[1-9]\d)[\s\-./)]*(?:\d[\s\-./]*){7}(?!\d)"
)
ACCOUNT_NO_PATTERN = re.compile(
    r"(?<!\d)\d{3,6}[\s\-]\d{3,6}[\s\-]\d{3,6}(?:[\s\-]\d{2,6})?(?!\d)"
)

_NAME_LABEL_PATTERN = re.compile(
    r"^(?:full\s*name|owner(?:'s)?\s*name|applicant(?:'s)?\s*name|account\s*(?:holder|name)|"
    r"name|owner|transferee|customer\s*name)\s*[:\-]?\s*$",
    re.IGNORECASE,
)
_NAME_INLINE_PATTERN = re.compile(
    r"^(?:full\s*name|owner(?:'s)?\s*name|applicant(?:'s)?\s*name|account\s*(?:holder|name)|"
    r"name|owner|transferee|customer\s*name)\s*[:\-]\s*(.+)$",
    re.IGNORECASE,
)
_ACCOUNT_LABEL_PATTERN = re.compile(
    r"^(?:account\s*(?:no|number|#)|a/c\s*(?:no|number)?|acc\s*(?:no|number)?)\s*[:\-]?\s*$",
    re.IGNORECASE,
)
_ACCOUNT_INLINE_PATTERN = re.compile(
    r"^(?:account\s*(?:no|number|#)|a/c\s*(?:no|number)?|acc\s*(?:no|number)?)\s*[:\-]\s*(.+)$",
    re.IGNORECASE,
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
        bitmap = page.render(scale=2.6)  # ~187 DPI so dense Sinhala/Tamil diacritics stay sharp
        pil_img = bitmap.to_pil().convert("RGB")
        page.close()
        pdf.close()
        return pil_img

    image = Image.open(io.BytesIO(file_bytes))
    image = ImageOps.exif_transpose(image).convert("RGB")
    if max(image.size) > MAX_OCR_DIM:
        image.thumbnail((MAX_OCR_DIM, MAX_OCR_DIM), Image.Resampling.LANCZOS)
    return image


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
        .replace("|", "1")
        .replace("S", "5")
        .replace("B", "8")
    )


def _detect_pii_in_text(text: str) -> tuple[list[str], list[str]]:
    """Return (matched_nics, matched_phones) found in a text span."""
    candidate = text.strip()
    if not candidate:
        return [], []

    variants = [candidate, _normalize_digits(candidate)]
    nics: list[str] = []
    phones: list[str] = []

    for variant in variants:
        for match in OLD_NIC_PATTERN.findall(variant):
            clean = re.sub(r"[\s\-./]+", "", match).upper()
            if len(clean) == 10 and clean[:-1].isdigit() and clean[-1] in ("V", "X"):
                if clean not in nics:
                    nics.append(clean)

        for match in NEW_NIC_PATTERN.findall(variant):
            clean = re.sub(r"[\s\-./]+", "", match)
            if len(clean) == 12 and clean.isdigit() and clean not in nics:
                nics.append(clean)

        for match in SL_PHONE_PATTERN.findall(variant):
            clean = re.sub(r"[\s\-./()]+", "", match)
            digits_only = clean.lstrip("+")
            if len(digits_only) in (10, 11, 13) and clean not in phones:
                phones.append(clean)

    return nics, phones


def _bbox_rect(bbox: Any) -> tuple[float, float, float, float]:
    xs = [float(pt[0]) for pt in bbox]
    ys = [float(pt[1]) for pt in bbox]
    return min(xs), min(ys), max(xs), max(ys)


def _group_boxes_into_lines(ocr_results: list[Any]) -> list[list[tuple[tuple[float, float, float, float], str]]]:
    """Group EasyOCR detections into horizontal reading lines sorted left-to-right."""
    items: list[tuple[tuple[float, float, float, float], str]] = []
    for bbox, text, _conf in ocr_results:
        clean_text = str(text or "").strip()
        if not clean_text:
            continue
        items.append((_bbox_rect(bbox), clean_text))

    items.sort(key=lambda it: ((it[0][1] + it[0][3]) / 2.0, it[0][0]))

    lines: list[list[tuple[tuple[float, float, float, float], str]]] = []
    for rect, text in items:
        y_center = (rect[1] + rect[3]) / 2.0
        box_h = max(8.0, rect[3] - rect[1])
        placed = False
        for line in lines:
            ref_rect = line[-1][0]
            ref_y_center = (ref_rect[1] + ref_rect[3]) / 2.0
            ref_h = max(8.0, ref_rect[3] - ref_rect[1])
            if abs(y_center - ref_y_center) <= 0.65 * max(box_h, ref_h):
                line.append((rect, text))
                placed = True
                break
        if not placed:
            lines.append([(rect, text)])

    for line in lines:
        line.sort(key=lambda it: it[0][0])
    return lines


def _draw_redaction_bar(
    draw: ImageDraw.ImageDraw,
    rect: tuple[int, int, int, int],
) -> None:
    """Draw a solid black redaction box with a subtle white REDACTED tag."""
    x0, y0, x1, y1 = rect
    draw.rectangle([x0, y0, x1, y1], fill=(0, 0, 0))
    box_w = x1 - x0
    box_h = y1 - y0
    if box_w >= 64 and box_h >= 16:
        try:
            font = ImageFont.load_default()
            label = "REDACTED"
            tb = draw.textbbox((0, 0), label, font=font)
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
            if tw + 8 <= box_w and th + 4 <= box_h:
                tx = x0 + (box_w - tw) // 2
                ty = y0 + (box_h - th) // 2
                draw.text((tx, ty), label, fill=(255, 255, 255), font=font)
        except Exception:
            pass


def redact_pii_locally(
    uploaded_bytes: bytes,
    filename: str = "document.jpg",
    page_index: int = 0,
) -> tuple[bytes, dict[str, Any]]:
    """
    Detect Sri Lankan NICs and phone numbers locally on an uploaded image or PDF
    using EasyOCR + Regex (including adjacent split-token line merging), draw solid
    black rectangles over their exact bounding boxes with Pillow, and return
    `(redacted_jpeg_bytes, detected_pii_dict)`.

    `detected_pii_dict` is kept strictly in local RAM for optional local PDF filling.
    """
    base_image = load_upload_as_pil_image(uploaded_bytes, filename=filename, page_index=page_index)
    redacted_image = base_image.copy()

    ocr_input = ImageOps.autocontrast(base_image, cutoff=1)

    reader = get_ocr_reader()
    image_np = np.array(ocr_input)
    ocr_results = reader.readtext(image_np)

    detected_nics: list[str] = []
    detected_phones: list[str] = []
    detected_accounts: list[str] = []
    detected_names: list[str] = []
    rects_to_mask: list[tuple[int, int, int, int]] = []

    img_w, img_h = redacted_image.size
    padding = 8

    def _add_rect(x0: float, y0: float, x1: float, y1: float) -> None:
        rx0 = max(0, int(x0) - padding)
        ry0 = max(0, int(y0) - padding)
        rx1 = min(img_w, int(x1) + padding)
        ry1 = min(img_h, int(y1) + padding)
        rect = (rx0, ry0, rx1, ry1)
        if rect not in rects_to_mask:
            rects_to_mask.append(rect)

    # Check both single OCR boxes AND sliding windows of 2..4 adjacent boxes on the same line
    # so split tokens like "077" + "123 4567" or "901234567" + "V" are always caught & masked.
    lines = _group_boxes_into_lines(ocr_results)
    for line in lines:
        n_boxes = len(line)
        matched_indices: set[int] = set()

        # Pass 1: single boxes
        for idx, (rect, text) in enumerate(line):
            nics, phones = _detect_pii_in_text(text)
            if nics or phones:
                matched_indices.add(idx)
                for n in nics:
                    if n not in detected_nics:
                        detected_nics.append(n)
                for p in phones:
                    if p not in detected_phones:
                        detected_phones.append(p)
                _add_rect(*rect)

        # Pass 2: adjacent multi-box windows (2 to 4 tokens on the same line)
        for start in range(n_boxes):
            for win_len in (2, 3, 4):
                end = start + win_len
                if end > n_boxes:
                    break
                if any(i in matched_indices for i in range(start, end)):
                    continue
                window_items = line[start:end]
                combined_text = " ".join(it[1] for it in window_items)
                nics, phones = _detect_pii_in_text(combined_text)
                if nics or phones:
                    for i in range(start, end):
                        matched_indices.add(i)
                    for n in nics:
                        if n not in detected_nics:
                            detected_nics.append(n)
                    for p in phones:
                        if p not in detected_phones:
                            detected_phones.append(p)
                    ux0 = min(it[0][0] for it in window_items)
                    uy0 = min(it[0][1] for it in window_items)
                    ux1 = max(it[0][2] for it in window_items)
                    uy1 = max(it[0][3] for it in window_items)
                    _add_rect(ux0, uy0, ux1, uy1)
                    break

        # Pass 3: standalone grouped account numbers (e.g. 0045-8821-9012)
        for idx, (rect, text) in enumerate(line):
            if idx in matched_indices:
                continue
            for acc in ACCOUNT_NO_PATTERN.findall(text):
                clean_acc = acc.strip()
                if clean_acc and clean_acc not in detected_accounts:
                    detected_accounts.append(clean_acc)
                matched_indices.add(idx)
                _add_rect(*rect)

    # Pass 4: label-based redaction for User/Owner/Account Names & Account Numbers
    # Handles both same-line ("Owner: K. L. G. Kamal Perera") and stacked ("Name:\nK. L. G. Kamal Perera")
    for line_idx, line in enumerate(lines):
        if not line:
            continue
        first_text = line[0][1].strip()
        full_line_text = " ".join(it[1].strip() for it in line).strip()

        # Case A: Single-token or prefix label with value in remaining boxes on the same line
        if len(line) >= 2 and (
            _NAME_LABEL_PATTERN.match(first_text) or _ACCOUNT_LABEL_PATTERN.match(first_text)
        ):
            is_acc = bool(_ACCOUNT_LABEL_PATTERN.match(first_text))
            val_items = line[1:]
            val_text = " ".join(it[1].strip() for it in val_items).strip()
            if val_text:
                target_list = detected_accounts if is_acc else detected_names
                if val_text not in target_list:
                    target_list.append(val_text)
                ux0 = min(it[0][0] for it in val_items)
                uy0 = min(it[0][1] for it in val_items)
                ux1 = max(it[0][2] for it in val_items)
                uy1 = max(it[0][3] for it in val_items)
                _add_rect(ux0, uy0, ux1, uy1)
            continue

        # Case B: OCR merged "Label: Value" into one box (or across the whole line)
        m_name = _NAME_INLINE_PATTERN.match(full_line_text)
        m_acc = _ACCOUNT_INLINE_PATTERN.match(full_line_text)
        if m_name or m_acc:
            val_text = (m_acc or m_name).group(1).strip()
            if val_text:
                target_list = detected_accounts if m_acc else detected_names
                if val_text not in target_list:
                    target_list.append(val_text)
                if len(line) >= 2:
                    val_items = line[1:]
                else:
                    # Mask the right portion of the single merged box after the colon
                    bx0, by0, bx1, by1 = line[0][0]
                    colon_pos = full_line_text.find(":")
                    ratio = (colon_pos + 1) / max(1, len(full_line_text)) if colon_pos != -1 else 0.35
                    split_x = bx0 + (bx1 - bx0) * min(0.6, max(0.2, ratio))
                    _add_rect(split_x, by0, bx1, by1)
                    continue
                ux0 = min(it[0][0] for it in val_items)
                uy0 = min(it[0][1] for it in val_items)
                ux1 = max(it[0][2] for it in val_items)
                uy1 = max(it[0][3] for it in val_items)
                _add_rect(ux0, uy0, ux1, uy1)
            continue

        # Case C: Label alone on this line, value on the very next line (e.g. NIC card layout)
        if (
            _NAME_LABEL_PATTERN.match(full_line_text) or _ACCOUNT_LABEL_PATTERN.match(full_line_text)
        ) and line_idx + 1 < len(lines):
            is_acc = bool(_ACCOUNT_LABEL_PATTERN.match(full_line_text))
            next_line = lines[line_idx + 1]
            next_text = " ".join(it[1].strip() for it in next_line).strip()
            if next_text and not _NAME_LABEL_PATTERN.match(next_text) and not _ACCOUNT_LABEL_PATTERN.match(next_text):
                target_list = detected_accounts if is_acc else detected_names
                if next_text not in target_list:
                    target_list.append(next_text)
                ux0 = min(it[0][0] for it in next_line)
                uy0 = min(it[0][1] for it in next_line)
                ux1 = max(it[0][2] for it in next_line)
                uy1 = max(it[0][3] for it in next_line)
                _add_rect(ux0, uy0, ux1, uy1)

    draw = ImageDraw.Draw(redacted_image)
    for rect in rects_to_mask:
        _draw_redaction_bar(draw, rect)

    output_buffer = io.BytesIO()
    redacted_image.save(output_buffer, format="JPEG", quality=94)
    redacted_bytes = output_buffer.getvalue()

    detected_pii = {
        "nics": detected_nics,
        "phones": detected_phones,
        "accounts": detected_accounts,
        "names": detected_names,
        "redacted_count": len(rects_to_mask),
    }
    return redacted_bytes, detected_pii
