"""
SahanaGov — Module 5: Official `.gov.lk` Flat PDF Form Stamping & Packet Builder
1. Stamps citizen-verified details onto real official `.gov.lk` PDF forms stored
   in `official_forms/` (currently DRP Form "B" / DRP 1,7,8 for NIC applications)
   using ReportLab + pypdf, producing a FLAT, non-editable, print-ready PDF.
2. Falls back to a clean print-ready summary packet for services whose official
   PDF template has not been added to `official_forms/` yet.
"""

from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path
from typing import Any

from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OFFICIAL_FORMS_DIR = Path(__file__).resolve().parent / "official_forms"

FORM_TEMPLATES: dict[str, dict[str, str]] = {
    "nic_drp_1_7_8": {
        "filename": "nic_application_drp_1_7_8.pdf",
        "title": 'DRP Form "B" — Application for a National Identity Card (DRP 1,7,8)',
        "source": "https://drp.gov.lk/en/assets/formats/application.pdf",
    },
    "timber_cutting_permit": {
        "filename": "Timber_cutting_Permit.pdf",
        "title": "KTN/ADM/FORM-11 — Application to Fell Jack / Breadfruit / Palmyra / Coconut Trees",
        "source": "Divisional Secretariat (Felling of Trees Control Act, Amendment No. 01 of 2000)",
    },
    "mta6_mta8": {
        "filename": "mta6_mta8_blank.pdf",
        "title": "DMT Form MTA 6 & MTA 8 — Motor Vehicle Ownership Transfer",
        "source": "Department of Motor Traffic (DMT) Sri Lanka",
    },
}


def get_official_form_path(template_id: str) -> Path | None:
    """Return path to the official backend PDF template if installed."""
    meta = FORM_TEMPLATES.get(template_id)
    if not meta:
        return None
    path = OFFICIAL_FORMS_DIR / meta["filename"]
    return path if path.exists() else None


def _draw_boxed_text(
    c: canvas.Canvas,
    text: str,
    start_x: float,
    y: float,
    cell_width: float = 17.0,
    max_cells: int = 21,
    font_size: float = 10.5,
) -> None:
    """Stamp uppercase characters cleanly one character per grid box."""
    clean = " ".join(str(text or "").strip().upper().split())
    if not clean:
        return
    c.setFont("Helvetica-Bold", font_size)
    c.setFillColor(colors.HexColor("#0F172A"))
    for idx, ch in enumerate(clean[:max_cells]):
        cx = start_x + idx * cell_width + (cell_width / 2.0)
        c.drawCentredString(cx, y, ch)


def _draw_boxed_multiline(
    c: canvas.Canvas,
    text: str,
    start_x: float,
    row_ys: list[float],
    cell_width: float = 17.0,
    max_cells: int = 22,
    font_size: float = 10.5,
) -> None:
    """Stamp longer text across multiple stacked character-grid rows."""
    clean = " ".join(str(text or "").strip().upper().split())
    if not clean:
        return
    for row_idx, y in enumerate(row_ys):
        chunk = clean[row_idx * max_cells : (row_idx + 1) * max_cells]
        if not chunk:
            break
        _draw_boxed_text(
            c,
            chunk,
            start_x=start_x,
            y=y,
            cell_width=cell_width,
            max_cells=max_cells,
            font_size=font_size,
        )


def _draw_check(c: canvas.Canvas, x: float, y: float) -> None:
    """Stamp a clear X mark inside a checkbox."""
    c.setFont("Helvetica-Bold", 12)
    c.setFillColor(colors.HexColor("#0F172A"))
    c.drawCentredString(x, y, "X")


def fill_nic_drp_form_pdf(details: dict[str, Any]) -> bytes:
    """
    Stamp confirmed applicant details onto the official DRP Form "B" (DRP 1,7,8)
    PDF stored in `official_forms/nic_application_drp_1_7_8.pdf` and return
    a FLAT, non-editable, print-ready PDF byte stream.
    """
    template_path = get_official_form_path("nic_drp_1_7_8")
    if not template_path:
        raise FileNotFoundError(
            "Official DRP Form B template not found in official_forms/nic_application_drp_1_7_8.pdf"
        )

    reader = PdfReader(str(template_path))
    writer = PdfWriter()

    # Build transparent ReportLab overlays for Pages 1, 2, and 3
    overlay_buf = io.BytesIO()
    page_w = float(reader.pages[0].mediabox.width)
    page_h = float(reader.pages[0].mediabox.height)
    c = canvas.Canvas(overlay_buf, pagesize=(page_w, page_h))

    # ---------------- PAGE 1 ----------------
    c.setFont("Helvetica-Bold", 9.5)
    c.setFillColor(colors.HexColor("#0F172A"))
    district = str(details.get("district", "")).strip().upper()
    ds_div = str(details.get("ds_division", "")).strip().upper()
    gn_div = str(details.get("gn_division", "")).strip().upper()

    if district:
        c.drawString(52, 594, district[:22])
    if ds_div:
        c.drawString(190, 594, ds_div[:22])
    if gn_div:
        c.drawString(332, 594, gn_div[:24])

    # Box 2 — Name in Full (English Block Letters, 22 cells, x=200..574, 17pt/cell)
    _draw_boxed_multiline(
        c,
        details.get("family_name", ""),
        start_x=200.0,
        row_ys=[269.0, 252.0, 235.0],
        cell_width=17.0,
        max_cells=22,
    )
    _draw_boxed_multiline(
        c,
        details.get("given_name", ""),
        start_x=200.0,
        row_ys=[216.0, 199.0],
        cell_width=17.0,
        max_cells=22,
    )
    _draw_boxed_text(
        c,
        details.get("surname", ""),
        start_x=200.0,
        y=179.0,
        cell_width=17.0,
        max_cells=22,
    )
    c.showPage()

    # ---------------- PAGE 2 ----------------
    sex = str(details.get("sex", "")).strip().lower()
    if sex == "female":
        _draw_check(c, 249.5, 804.0)
    elif sex == "male":
        _draw_check(c, 363.5, 804.0)

    civil = str(details.get("civil_status", "")).strip().lower()
    if civil == "married":
        _draw_check(c, 242.5, 770.0)
    elif civil == "single":
        _draw_check(c, 356.5, 770.0)
    elif civil == "widowed":
        _draw_check(c, 436.5, 770.0)
    elif civil == "divorced":
        _draw_check(c, 549.5, 770.0)

    # Field 6 — Profession / Occupation
    occ = str(details.get("occupation", "")).strip().upper()
    if occ:
        c.setFont("Helvetica-Bold", 10)
        c.drawString(214, 731, occ[:48])

    # Field 7.1 — Date of Birth (YYYYMMDD, 8 cells, x=60..196)
    dob_digits = "".join(ch for ch in str(details.get("dob_yyyymmdd", "")) if ch.isdigit())
    _draw_boxed_text(c, dob_digits, start_x=60.0, y=662.0, cell_width=17.0, max_cells=8)

    # Field 7.2 — Birth Certificate No (19 cells, x=248..571)
    _draw_boxed_text(
        c,
        details.get("birth_cert_no", ""),
        start_x=248.0,
        y=662.0,
        cell_width=17.0,
        max_cells=19,
    )

    # Field 7.3, 7.4, 7.5 — Place of Birth, Division, District (21 cells, x=213..570)
    _draw_boxed_text(c, details.get("place_of_birth", ""), start_x=213.0, y=635.0, cell_width=17.0, max_cells=21)
    _draw_boxed_text(c, details.get("birth_division", ""), start_x=213.0, y=606.0, cell_width=17.0, max_cells=21)
    _draw_boxed_text(c, details.get("birth_district", ""), start_x=213.0, y=577.0, cell_width=17.0, max_cells=21)

    # Field 8.1 — Permanent Address (21 cells, x=213..570)
    house_no = details.get("house_no", "")
    street = details.get("street", "")
    city = details.get("city", "")
    postal_code = details.get("postal_code", "")

    _draw_boxed_text(c, house_no, start_x=213.0, y=385.0, cell_width=17.0, max_cells=21)
    _draw_boxed_text(c, street, start_x=213.0, y=294.0, cell_width=17.0, max_cells=21)
    _draw_boxed_text(c, city, start_x=213.0, y=252.0, cell_width=17.0, max_cells=21)
    _draw_boxed_text(c, postal_code, start_x=213.0, y=231.0, cell_width=17.0, max_cells=21)

    # Field 8.2 — Postal Address (mirrors Permanent Address if same_postal=True)
    if details.get("same_postal", True):
        _draw_boxed_text(c, house_no, start_x=213.0, y=183.0, cell_width=17.0, max_cells=21)
        _draw_boxed_text(c, street, start_x=213.0, y=93.0, cell_width=17.0, max_cells=21)
        _draw_boxed_text(c, city, start_x=213.0, y=51.0, cell_width=17.0, max_cells=21)
        _draw_boxed_text(c, postal_code, start_x=213.0, y=30.0, cell_width=17.0, max_cells=21)
    c.showPage()

    # ---------------- PAGE 3 ----------------
    app_reason = str(details.get("nic_reason", "")).strip().lower()
    if "lost" in app_reason:
        _draw_check(c, 278.5, 658.0)
    elif "amend" in app_reason or "change" in app_reason:
        _draw_check(c, 553.5, 658.0)
    elif "renew" in app_reason:
        _draw_check(c, 278.5, 616.0)
    elif "damage" in app_reason:
        _draw_check(c, 553.5, 616.0)

    # Field 10.5 — Lost or last obtained NIC number (12 cells, x=364..568)
    old_nic = str(details.get("nic", "")).strip().upper()
    if old_nic and "new" not in app_reason:
        _draw_boxed_text(c, old_nic, start_x=364.0, y=577.0, cell_width=17.0, max_cells=12)

    # Field 11.1 — Mobile Telephone No (10 cells, x=365..535)
    phone_digits = "".join(ch for ch in str(details.get("phone", "")) if ch.isdigit())
    if phone_digits.startswith("94") and len(phone_digits) == 11:
        phone_digits = "0" + phone_digits[2:]
    _draw_boxed_text(c, phone_digits, start_x=365.0, y=368.0, cell_width=17.0, max_cells=10)

    # Field 11.2 — Email
    email = str(details.get("email", "")).strip()
    if email:
        c.setFont("Helvetica", 10)
        c.drawString(128, 332, email[:58])
    c.showPage()

    c.save()
    overlay_buf.seek(0)
    overlay_reader = PdfReader(overlay_buf)

    # Merge overlays onto the official template pages using pypdf 7+ clone_from API (flat, non-editable output)
    writer = PdfWriter(clone_from=str(template_path))
    for idx in range(min(len(writer.pages), len(overlay_reader.pages))):
        writer.pages[idx].merge_page(overlay_reader.pages[idx])

    out_buf = io.BytesIO()
    writer.write(out_buf)
    return out_buf.getvalue()


def _split_vehicle_no(vehicle_no: str) -> tuple[str, str, str]:
    """Split e.g. 'WP CAB-4521' into ('WP', 'CAB', '4521') for MTA 6 boxes."""
    tokens = [t for t in str(vehicle_no or "").upper().replace("-", " ").split() if t]
    if len(tokens) >= 3:
        return tokens[0][:3], tokens[1][:3], tokens[2][:4]
    if len(tokens) == 2:
        # e.g. 'CAB 4521' or 'WP 1234'
        if tokens[0].isalpha() and tokens[1].isdigit():
            return "", tokens[0][:3], tokens[1][:4]
        return tokens[0][:3], "", tokens[1][:4]
    if len(tokens) == 1:
        return "", "", tokens[0][:4]
    return "", "", ""


def _draw_variable_row_text(
    c: canvas.Canvas,
    text: str,
    rows: list[tuple[float, float, int]],
    cell_width: float = 18.0,
    font_size: float = 10.5,
) -> None:
    """Stamp text across rows where each row has its own (start_x, y, max_cells)."""
    clean = " ".join(str(text or "").strip().upper().split())
    if not clean:
        return
    pos = 0
    for start_x, y, max_cells in rows:
        if pos >= len(clean):
            break
        chunk = clean[pos : pos + max_cells]
        pos += max_cells
        _draw_boxed_text(
            c,
            chunk,
            start_x=start_x,
            y=y,
            cell_width=cell_width,
            max_cells=max_cells,
            font_size=font_size,
        )


def fill_mta6_mta8_pdf(details: dict[str, Any]) -> bytes:
    """
    Stamp citizen-verified details directly onto the official DMT Form MTA 6 & MTA 8
    PDF stored in `official_forms/mta6_mta8_blank.pdf` (Pages 1, 3, and 4) and return
    a FLAT, non-editable, print-ready PDF with blank hand-signature boxes preserved.
    """
    template_path = get_official_form_path("mta6_mta8")
    if not template_path:
        raise FileNotFoundError(
            "Official MTA 6 & MTA 8 template not found in official_forms/mta6_mta8_blank.pdf"
        )

    # Parse transfer date (YYYY-MM-DD)
    raw_date = str(details.get("date_of_transfer") or "").strip()
    if len(raw_date) == 10 and raw_date[4] == "-" and raw_date[7] == "-":
        yyyy, mm_str, dd_str = raw_date[:4], raw_date[5:7], raw_date[8:10]
    else:
        now = datetime.now()
        yyyy, mm_str, dd_str = now.strftime("%Y"), now.strftime("%m"), now.strftime("%d")

    veh_no = str(details.get("vehicle_no") or "").strip().upper()
    v_prov, v_letters, v_digits = _split_vehicle_no(veh_no)

    transferor_name = str(details.get("transferor_name") or "").strip()
    transferor_addr = str(details.get("transferor_address") or "").strip()
    transferor_nic = "".join(ch for ch in str(details.get("transferor_nic") or "").upper() if ch.isalnum())

    transferee_name = str(details.get("transferee_name") or "").strip()
    transferee_addr = str(details.get("transferee_address") or "").strip()
    transferee_city = str(details.get("transferee_city") or "").strip()
    transferee_nic = "".join(ch for ch in str(details.get("transferee_nic") or "").upper() if ch.isalnum())

    purpose = str(details.get("vehicle_purpose") or "Private").strip().lower()
    ds_div = str(details.get("divisional_secretariat") or "").strip()
    district = str(details.get("district") or "").strip()

    overlay_buf = io.BytesIO()
    c = canvas.Canvas(overlay_buf, pagesize=(595.22, 842.0))

    # ---------------- PAGE 1 (MTA 6) ----------------
    # Date of Transfer: Date (2), Month (2), Year (4)
    _draw_boxed_text(c, dd_str, start_x=306.0, y=578.9, cell_width=18.0, max_cells=2)
    _draw_boxed_text(c, mm_str, start_x=383.22, y=578.9, cell_width=18.0, max_cells=2)
    _draw_boxed_text(c, yyyy, start_x=459.0, y=578.9, cell_width=18.0, max_cells=4)

    # 1. Name of Transferor (25 cells) & Address of Transferor (2 x 25 cells)
    _draw_boxed_text(c, transferor_name, start_x=81.0, y=554.9, cell_width=18.0, max_cells=25)
    _draw_boxed_multiline(c, transferor_addr, start_x=81.0, row_ys=[518.0, 495.5], cell_width=18.0, max_cells=25)

    # Motor Vehicle No. (Province 3, Letters 3, Digits 4)
    _draw_boxed_text(c, v_prov, start_x=291.72, y=451.2, cell_width=18.0, max_cells=3)
    _draw_boxed_text(c, v_letters, start_x=372.72, y=451.2, cell_width=18.0, max_cells=3)
    _draw_boxed_text(c, v_digits, start_x=448.5, y=451.2, cell_width=18.0, max_cells=4)

    # Name of Transferee (25 cells), Address of Transferee (2 x 25), City (24)
    _draw_boxed_text(c, transferee_name, start_x=81.0, y=424.3, cell_width=18.0, max_cells=25)
    _draw_boxed_multiline(c, transferee_addr, start_x=81.0, row_ys=[379.3, 356.8], cell_width=18.0, max_cells=25)
    _draw_boxed_text(c, transferee_city, start_x=99.0, y=314.7, cell_width=18.0, max_cells=24)

    # Transferor & Transferee NIC boxes (10 boxes = 180pt; fit 12-digit NIC cleanly if >10 chars)
    t_or_w = 15.0 if len(transferor_nic) > 10 else 18.0
    _draw_boxed_text(c, transferor_nic, start_x=27.0, y=206.2, cell_width=t_or_w, max_cells=12, font_size=9.5 if t_or_w < 18 else 10.5)
    t_ee_w = 15.0 if len(transferee_nic) > 10 else 18.0
    _draw_boxed_text(c, transferee_nic, start_x=45.0, y=62.9, cell_width=t_ee_w, max_cells=12, font_size=9.5 if t_ee_w < 18 else 10.5)
    c.showPage()

    # ---------------- PAGE 2 (Sinhala/Tamil Translation — Blank) ----------------
    c.showPage()

    # ---------------- PAGE 3 (MTA 8) ----------------
    # Consequent on a transfer from (name of the transferor)
    _draw_variable_row_text(
        c,
        transferor_name,
        rows=[(279.0, 417.5, 14), (27.0, 392.7, 28)],
        cell_width=18.0,
    )
    # 1. (Name of the transferee)
    _draw_variable_row_text(
        c,
        transferee_name,
        rows=[(153.0, 366.5, 21), (27.0, 340.2, 28), (27.0, 313.2, 28)],
        cell_width=18.0,
    )
    # Of (address of the transferee)
    _draw_variable_row_text(
        c,
        transferee_addr,
        rows=[(171.0, 287.0, 20), (27.0, 261.5, 28), (27.0, 234.5, 28)],
        cell_width=18.0,
    )
    # City
    _draw_boxed_text(c, transferee_city, start_x=63.0, y=209.7, cell_width=18.0, max_cells=26)

    # Motor Vehicle No (10 cells)
    compact_veh = "".join(ch for ch in veh_no if ch.isalnum() or ch == "-")
    _draw_boxed_text(c, compact_veh, start_x=351.72, y=186.4, cell_width=18.0, max_cells=10)

    # I. Purpose: Commercial (x=387.0) vs Private (x=477.0)
    if "comm" in purpose:
        _draw_check(c, 387.0, 122.8)
    else:
        _draw_check(c, 477.0, 122.8)

    # II. Licensing Authority: Divisional Secretariat & District (14 cells each)
    _draw_boxed_text(c, ds_div, start_x=277.5, y=60.7, cell_width=18.0, max_cells=14)
    _draw_boxed_text(c, district, start_x=277.5, y=37.4, cell_width=18.0, max_cells=14)
    c.showPage()

    # ---------------- PAGE 4 (MTA 8 Continued — Date of Coming into Possession) ----------------
    _draw_boxed_text(c, dd_str, start_x=225.0, y=792.4, cell_width=18.0, max_cells=2)
    _draw_boxed_text(c, mm_str, start_x=306.0, y=792.4, cell_width=18.0, max_cells=2)
    _draw_boxed_text(c, yyyy, start_x=387.0, y=792.4, cell_width=18.0, max_cells=4)
    c.showPage()

    c.save()
    overlay_buf.seek(0)
    overlay_reader = PdfReader(overlay_buf)

    writer = PdfWriter(clone_from=str(template_path))
    for idx in range(min(len(writer.pages), len(overlay_reader.pages))):
        writer.pages[idx].merge_page(overlay_reader.pages[idx])

    out_buf = io.BytesIO()
    writer.write(out_buf)
    return out_buf.getvalue()


_TIMBER_REASON_COORDS: dict[str, tuple[float, float]] = {
    "public_development": (236.0, 444.0),
    "hazardous": (417.0, 444.0),
    "house_construction": (249.0, 432.0),
    "court_order": (540.0, 432.0),
    "naturally_dead": (272.0, 420.0),
    "non_yielding": (417.0, 420.0),
    "ceb_directive": (338.0, 408.0),
}


def fill_timber_cutting_permit_pdf(details: dict[str, Any]) -> bytes:
    """
    Stamp citizen-verified details onto Page 1 of the official KTN/ADM/FORM-11
    Timber Cutting Permit PDF stored in `official_forms/Timber_cutting_Permit.pdf`.
    Pages 2 & 3 (GN Report / Timber Committee) are preserved untouched for officials.
    """
    template_path = get_official_form_path("timber_cutting_permit")
    if not template_path:
        raise FileNotFoundError(
            "Official Timber Cutting Permit template not found in official_forms/Timber_cutting_Permit.pdf"
        )

    overlay_buf = io.BytesIO()
    c = canvas.Canvas(overlay_buf, pagesize=(612.0, 1008.0))
    text_color = colors.HexColor("#0F172A")

    def draw_text(x: float, y: float, val: Any, max_len: int = 62, size: float = 9.5) -> None:
        s = " ".join(str(val or "").strip().split())
        if not s:
            return
        c.setFont("Helvetica", size)
        c.setFillColor(text_color)
        c.drawString(x, y, s[:max_len])

    # Fields 1–7: Applicant & Land Identification
    draw_text(175.0, 900.0, details.get("applicant_name"), max_len=58)
    draw_text(175.0, 875.0, details.get("applicant_address"), max_len=62)
    draw_text(175.0, 850.0, details.get("phone"), max_len=24)
    draw_text(175.0, 825.0, details.get("gn_division"), max_len=52)
    draw_text(180.0, 800.0, details.get("deed_no_date"), max_len=52)
    draw_text(175.0, 774.0, details.get("ownership_type"), max_len=48)
    draw_text(175.0, 746.0, details.get("land_name"), max_len=52)

    # Field 8: Extent of land (Acres / Roods / Perches)
    draw_text(222.0, 719.0, details.get("extent_acres"), max_len=8)
    draw_text(305.0, 719.0, details.get("extent_roods"), max_len=8)
    draw_text(415.0, 719.0, details.get("extent_perches"), max_len=8)

    # Field 9: Survey Plan No & Date + Lot No
    draw_text(175.0, 694.0, details.get("plan_no_date"), max_len=22)
    draw_text(378.0, 694.0, details.get("lot_no"), max_len=16)

    # Field 10: Boundaries (North, South, East, West)
    draw_text(122.0, 669.0, details.get("boundary_north"), max_len=24)
    draw_text(320.0, 669.0, details.get("boundary_south"), max_len=24)
    draw_text(122.0, 644.0, details.get("boundary_east"), max_len=24)
    draw_text(320.0, 644.0, details.get("boundary_west"), max_len=24)

    # Field 11: Existing trees on land (Jack, Breadfruit, Coconut, Female Palmyra)
    draw_text(105.0, 593.0, details.get("existing_jack"), max_len=6)
    draw_text(195.0, 593.0, details.get("existing_breadfruit"), max_len=6)
    draw_text(300.0, 593.0, details.get("existing_coconut"), max_len=6)
    draw_text(440.0, 593.0, details.get("existing_palmyra"), max_len=6)

    # Field 12: Number of trees requested to fell
    draw_text(222.0, 568.0, details.get("trees_to_fell_count"), max_len=10)

    # Field 13: Tree Details Table (up to 2 rows)
    row_ys = [512.0, 501.0]
    trees = details.get("tree_rows") or []
    for idx, row in enumerate(trees[:2]):
        ry = row_ys[idx]
        draw_text(65.0, ry, row.get("no", str(idx + 1)), max_len=4, size=8.5)
        draw_text(115.0, ry, row.get("species", ""), max_len=16, size=8.5)
        draw_text(215.0, ry, row.get("height_ft", ""), max_len=10, size=8.5)
        draw_text(295.0, ry, row.get("girth_ft", ""), max_len=14, size=8.5)
        draw_text(415.0, ry, row.get("yield_status", ""), max_len=20, size=8.5)

    # Field 14: Reason for felling checkboxes
    reasons = details.get("felling_reasons") or []
    for key in reasons:
        coords = _TIMBER_REASON_COORDS.get(key)
        if coords:
            _draw_check(c, coords[0], coords[1])

    # Fields 15, 15.1, 16: Prior felling & replanting
    draw_text(390.0, 383.0, details.get("previously_felled"), max_len=16)
    draw_text(175.0, 358.0, details.get("previously_felled_count"), max_len=14)
    draw_text(390.0, 333.0, details.get("replanted_count"), max_len=16)

    # Field 17: Directions from DS Office to Land (multi-line inside box)
    directions = " ".join(str(details.get("directions") or "").strip().split())
    if directions:
        line_len = 82
        for line_idx in range(5):
            chunk = directions[line_idx * line_len : (line_idx + 1) * line_len].strip()
            if not chunk:
                break
            draw_text(58.0, 264.0 - line_idx * 16.0, chunk, max_len=line_len, size=9.0)

    # Date at bottom left (signature left blank for wet-ink signing)
    draw_text(70.0, 93.0, details.get("application_date") or datetime.now().strftime("%Y-%m-%d"), max_len=18)

    c.showPage()
    c.save()
    overlay_buf.seek(0)
    overlay_reader = PdfReader(overlay_buf)

    writer = PdfWriter(clone_from=str(template_path))
    writer.pages[0].merge_page(overlay_reader.pages[0])

    out_buf = io.BytesIO()
    writer.write(out_buf)
    return out_buf.getvalue()


def _split_vehicle_no(vehicle_no: str) -> tuple[str, str, str]:
    """Split e.g. 'WP CAB-4521' into ('WP', 'CAB', '4521') for MTA 6 boxes."""
    tokens = [t for t in str(vehicle_no or "").upper().replace("-", " ").split() if t]
    if len(tokens) >= 3:
        return tokens[0][:3], tokens[1][:3], tokens[2][:4]
    if len(tokens) == 2:
        # e.g. 'CAB 4521' or 'WP 1234'
        if tokens[0].isalpha() and tokens[1].isdigit():
            return "", tokens[0][:3], tokens[1][:4]
        return tokens[0][:3], "", tokens[1][:4]
    if len(tokens) == 1:
        return "", "", tokens[0][:4]
    return "", "", ""


def _draw_variable_row_text(
    c: canvas.Canvas,
    text: str,
    rows: list[tuple[float, float, int]],
    cell_width: float = 18.0,
    font_size: float = 10.5,
) -> None:
    """Stamp text across rows where each row has its own (start_x, y, max_cells)."""
    clean = " ".join(str(text or "").strip().upper().split())
    if not clean:
        return
    pos = 0
    for start_x, y, max_cells in rows:
        if pos >= len(clean):
            break
        chunk = clean[pos : pos + max_cells]
        pos += max_cells
        _draw_boxed_text(
            c,
            chunk,
            start_x=start_x,
            y=y,
            cell_width=cell_width,
            max_cells=max_cells,
            font_size=font_size,
        )


def fill_mta6_mta8_pdf(details: dict[str, Any]) -> bytes:
    """
    Stamp citizen-verified details directly onto the official DMT Form MTA 6 & MTA 8
    PDF stored in `official_forms/mta6_mta8_blank.pdf` (Pages 1, 3, and 4) and return
    a FLAT, non-editable, print-ready PDF with blank hand-signature boxes preserved.
    """
    template_path = get_official_form_path("mta6_mta8")
    if not template_path:
        raise FileNotFoundError(
            "Official MTA 6 & MTA 8 template not found in official_forms/mta6_mta8_blank.pdf"
        )

    # Parse transfer date (YYYY-MM-DD)
    raw_date = str(details.get("date_of_transfer") or "").strip()
    if len(raw_date) == 10 and raw_date[4] == "-" and raw_date[7] == "-":
        yyyy, mm_str, dd_str = raw_date[:4], raw_date[5:7], raw_date[8:10]
    else:
        now = datetime.now()
        yyyy, mm_str, dd_str = now.strftime("%Y"), now.strftime("%m"), now.strftime("%d")

    veh_no = str(details.get("vehicle_no") or "").strip().upper()
    v_prov, v_letters, v_digits = _split_vehicle_no(veh_no)

    transferor_name = str(details.get("transferor_name") or "").strip()
    transferor_addr = str(details.get("transferor_address") or "").strip()
    transferor_nic = "".join(ch for ch in str(details.get("transferor_nic") or "").upper() if ch.isalnum())

    transferee_name = str(details.get("transferee_name") or "").strip()
    transferee_addr = str(details.get("transferee_address") or "").strip()
    transferee_city = str(details.get("transferee_city") or "").strip()
    transferee_nic = "".join(ch for ch in str(details.get("transferee_nic") or "").upper() if ch.isalnum())

    purpose = str(details.get("vehicle_purpose") or "Private").strip().lower()
    ds_div = str(details.get("divisional_secretariat") or "").strip()
    district = str(details.get("district") or "").strip()

    overlay_buf = io.BytesIO()
    c = canvas.Canvas(overlay_buf, pagesize=(595.22, 842.0))

    # ---------------- PAGE 1 (MTA 6) ----------------
    # Date of Transfer: Date (2), Month (2), Year (4)
    _draw_boxed_text(c, dd_str, start_x=306.0, y=578.9, cell_width=18.0, max_cells=2)
    _draw_boxed_text(c, mm_str, start_x=383.22, y=578.9, cell_width=18.0, max_cells=2)
    _draw_boxed_text(c, yyyy, start_x=459.0, y=578.9, cell_width=18.0, max_cells=4)

    # 1. Name of Transferor (25 cells) & Address of Transferor (2 x 25 cells)
    _draw_boxed_text(c, transferor_name, start_x=81.0, y=554.9, cell_width=18.0, max_cells=25)
    _draw_boxed_multiline(c, transferor_addr, start_x=81.0, row_ys=[518.0, 495.5], cell_width=18.0, max_cells=25)

    # Motor Vehicle No. (Province 3, Letters 3, Digits 4)
    _draw_boxed_text(c, v_prov, start_x=291.72, y=451.2, cell_width=18.0, max_cells=3)
    _draw_boxed_text(c, v_letters, start_x=372.72, y=451.2, cell_width=18.0, max_cells=3)
    _draw_boxed_text(c, v_digits, start_x=448.5, y=451.2, cell_width=18.0, max_cells=4)

    # Name of Transferee (25 cells), Address of Transferee (2 x 25), City (24)
    _draw_boxed_text(c, transferee_name, start_x=81.0, y=424.3, cell_width=18.0, max_cells=25)
    _draw_boxed_multiline(c, transferee_addr, start_x=81.0, row_ys=[379.3, 356.8], cell_width=18.0, max_cells=25)
    _draw_boxed_text(c, transferee_city, start_x=99.0, y=314.7, cell_width=18.0, max_cells=24)

    # Transferor & Transferee NIC boxes (10 boxes = 180pt; fit 12-digit NIC cleanly if >10 chars)
    t_or_w = 15.0 if len(transferor_nic) > 10 else 18.0
    _draw_boxed_text(c, transferor_nic, start_x=27.0, y=206.2, cell_width=t_or_w, max_cells=12, font_size=9.5 if t_or_w < 18 else 10.5)
    t_ee_w = 15.0 if len(transferee_nic) > 10 else 18.0
    _draw_boxed_text(c, transferee_nic, start_x=45.0, y=62.9, cell_width=t_ee_w, max_cells=12, font_size=9.5 if t_ee_w < 18 else 10.5)
    c.showPage()

    # ---------------- PAGE 2 (Sinhala/Tamil Translation — Blank) ----------------
    c.showPage()

    # ---------------- PAGE 3 (MTA 8) ----------------
    # Consequent on a transfer from (name of the transferor)
    _draw_variable_row_text(
        c,
        transferor_name,
        rows=[(279.0, 417.5, 14), (27.0, 392.7, 28)],
        cell_width=18.0,
    )
    # 1. (Name of the transferee)
    _draw_variable_row_text(
        c,
        transferee_name,
        rows=[(153.0, 366.5, 21), (27.0, 340.2, 28), (27.0, 313.2, 28)],
        cell_width=18.0,
    )
    # Of (address of the transferee)
    _draw_variable_row_text(
        c,
        transferee_addr,
        rows=[(171.0, 287.0, 20), (27.0, 261.5, 28), (27.0, 234.5, 28)],
        cell_width=18.0,
    )
    # City
    _draw_boxed_text(c, transferee_city, start_x=63.0, y=209.7, cell_width=18.0, max_cells=26)

    # Motor Vehicle No (10 cells)
    compact_veh = "".join(ch for ch in veh_no if ch.isalnum() or ch == "-")
    _draw_boxed_text(c, compact_veh, start_x=351.72, y=186.4, cell_width=18.0, max_cells=10)

    # I. Purpose: Commercial (x=387.0) vs Private (x=477.0)
    if "comm" in purpose:
        _draw_check(c, 387.0, 122.8)
    else:
        _draw_check(c, 477.0, 122.8)

    # II. Licensing Authority: Divisional Secretariat & District (14 cells each)
    _draw_boxed_text(c, ds_div, start_x=277.5, y=60.7, cell_width=18.0, max_cells=14)
    _draw_boxed_text(c, district, start_x=277.5, y=37.4, cell_width=18.0, max_cells=14)
    c.showPage()

    # ---------------- PAGE 4 (MTA 8 Continued — Date of Coming into Possession) ----------------
    _draw_boxed_text(c, dd_str, start_x=225.0, y=792.4, cell_width=18.0, max_cells=2)
    _draw_boxed_text(c, mm_str, start_x=306.0, y=792.4, cell_width=18.0, max_cells=2)
    _draw_boxed_text(c, yyyy, start_x=387.0, y=792.4, cell_width=18.0, max_cells=4)
    c.showPage()

    c.save()
    overlay_buf.seek(0)
    overlay_reader = PdfReader(overlay_buf)

    writer = PdfWriter(clone_from=str(template_path))
    for idx in range(min(len(writer.pages), len(overlay_reader.pages))):
        writer.pages[idx].merge_page(overlay_reader.pages[idx])

    out_buf = io.BytesIO()
    writer.write(out_buf)
    return out_buf.getvalue()


def _safe(value: Any, fallback: str = "Not provided") -> str:
    text = str(value).strip() if value is not None else ""
    if not text:
        return fallback
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def generate_application_pdf(
    service_name: str,
    citizen_details: dict[str, Any],
    verified_docs: list[dict[str, Any]],
    case_data: dict[str, Any] | None = None,
) -> bytes:
    """
    Fallback print-ready A4 application summary PDF for services whose official
    .gov.lk PDF template has not yet been mapped in `official_forms/`.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"Serve Lanka Application Summary - {service_name}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "GovTitle",
        parent=styles["Heading1"],
        fontSize=15,
        leading=19,
        textColor=colors.HexColor("#0F2C59"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "GovSubtitle",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#475569"),
        spaceAfter=8,
    )
    section_style = ParagraphStyle(
        "SectionHeader",
        parent=styles["Heading2"],
        fontSize=11.5,
        leading=15,
        textColor=colors.HexColor("#0F2C59"),
        spaceBefore=10,
        spaceAfter=5,
    )
    body_style = ParagraphStyle(
        "BodyTextClean",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#1E293B"),
    )
    footer_style = ParagraphStyle(
        "FooterStyle",
        parent=styles["Normal"],
        fontSize=8,
        leading=11,
        textColor=colors.HexColor("#64748B"),
    )

    story: list[Any] = []
    story.append(Paragraph("DEMOCRATIC SOCIALIST REPUBLIC OF SRI LANKA", subtitle_style))
    story.append(Paragraph(f"Citizen Application Packet: {_safe(service_name, 'Government Service')}", title_style))
    story.append(
        Paragraph(
            f"Prepared via Serve Lanka | Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            subtitle_style,
        )
    )
    story.append(HRFlowable(width="100%", thickness=1.2, color=colors.HexColor("#0F2C59")))
    story.append(Spacer(1, 6))

    story.append(Paragraph("1. Applicant Details", section_style))
    applicant_rows = [
        ["Full Name", _safe(citizen_details.get("full_name"))],
        ["National Identity Card (NIC)", _safe(citizen_details.get("nic"))],
        ["Contact Phone", _safe(citizen_details.get("phone"))],
        ["Residential Address", _safe(citizen_details.get("address"))],
        ["Grama Niladhari (GN) Division", _safe(citizen_details.get("gn_division"))],
        ["Divisional Secretariat (DS)", _safe(citizen_details.get("ds_division"))],
        ["Purpose / Request Details", _safe(citizen_details.get("purpose"))],
    ]
    applicant_table = Table(applicant_rows, colWidths=[58 * mm, 116 * mm])
    applicant_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#0F2C59")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(applicant_table)

    if case_data:
        office_sequence = case_data.get("office_sequence") or []
        if office_sequence:
            story.append(Paragraph("2. Recommended Office Sequence", section_style))
            for idx, step in enumerate(office_sequence, start=1):
                story.append(Paragraph(f"{idx}. {_safe(step)}", body_style))
                story.append(Spacer(1, 2))

    story.append(Spacer(1, 14))
    story.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#CBD5E1")))
    story.append(Spacer(1, 4))
    story.append(
        Paragraph(
            "Privacy & Disclaimer: Generated locally in RAM with Zero-Retention (PDPA 2027 aligned). "
            "Bring original unredacted documents to the Grama Niladhari / Divisional Secretariat for official verification.",
            footer_style,
        )
    )

    doc.build(story)
    return buffer.getvalue()


def generate_paper_form_guide_pdf(
    form_title: str,
    service_name: str,
    filled_boxes: list[dict[str, Any]],
    office_use_boxes: list[str] | None = None,
    tips: list[str] | None = None,
) -> bytes:
    """
    Generate a clean, print-ready A4 cheat-sheet PDF from the citizen's editable
    Blank Paper Form Guide (preserving every user-edited value locally in RAM).
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"Serve Lanka Filled Form Guide - {form_title}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "PaperGuideTitle",
        parent=styles["Heading1"],
        fontSize=14.5,
        leading=18,
        textColor=colors.HexColor("#0F2C59"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "PaperGuideSub",
        parent=styles["Normal"],
        fontSize=9.2,
        leading=13,
        textColor=colors.HexColor("#475569"),
        spaceAfter=6,
    )
    section_style = ParagraphStyle(
        "PaperGuideSec",
        parent=styles["Heading2"],
        fontSize=11,
        leading=14,
        textColor=colors.HexColor("#0F2C59"),
        spaceBefore=10,
        spaceAfter=5,
    )
    cell_bold = ParagraphStyle(
        "PaperCellBold",
        parent=styles["Normal"],
        fontSize=9,
        leading=12.5,
        textColor=colors.HexColor("#1E293B"),
    )
    cell_text = ParagraphStyle(
        "PaperCellText",
        parent=styles["Normal"],
        fontSize=9,
        leading=12.5,
        textColor=colors.HexColor("#334155"),
    )
    footer_style = ParagraphStyle(
        "PaperFooter",
        parent=styles["Normal"],
        fontSize=8,
        leading=11,
        textColor=colors.HexColor("#64748B"),
    )

    story: list[Any] = []
    story.append(Paragraph("SERVE LANKA — PERSONALIZED PAPER FORM FILLING GUIDE", subtitle_style))
    story.append(Paragraph(_safe(form_title, "Paper Form Guide"), title_style))
    story.append(
        Paragraph(
            f"Service: {_safe(service_name, 'Government Service')} | Prepared: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            subtitle_style,
        )
    )
    story.append(HRFlowable(width="100%", thickness=1.2, color=colors.HexColor("#0F2C59")))
    story.append(Spacer(1, 8))

    rows: list[list[Any]] = [
        [
            Paragraph("<b>Box</b>", cell_bold),
            Paragraph("<b>Field</b>", cell_bold),
            Paragraph("<b>What to Write (Your Editable Entries)</b>", cell_bold),
        ]
    ]
    for item in filled_boxes:
        b_num = _safe(item.get("box_number"), "-")
        b_lbl = _safe(item.get("field_label"), "Field")
        if item.get("leave_blank"):
            val_para = Paragraph("<b>LEAVE BLANK (For Office Use Only)</b>", cell_text)
        else:
            user_val = str(item.get("value") or "").strip()
            guide_txt = str(item.get("what_to_write") or "").strip()
            if user_val:
                val_para = Paragraph(
                    f"<b>{_safe(user_val)}</b><br/><font color='#64748B' size='8'>{_safe(guide_txt, '')}</font>",
                    cell_text,
                )
            else:
                val_para = Paragraph(
                    f"<font color='#64748B'>{_safe(guide_txt, 'Fill manually on paper form')}</font>",
                    cell_text,
                )
        rows.append([Paragraph(f"<b>{b_num}</b>", cell_bold), Paragraph(b_lbl, cell_text), val_para])

    table = Table(rows, colWidths=[16 * mm, 54 * mm, 108 * mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EBF5FF")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0F2C59")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(table)

    if office_use_boxes:
        story.append(Paragraph("Do Not Fill (Office Use Only)", section_style))
        story.append(Paragraph(_safe(", ".join(office_use_boxes)), cell_text))

    if tips:
        story.append(Paragraph("Counter Tips", section_style))
        for tip in tips:
            story.append(Paragraph(f"• {_safe(tip)}", cell_text))
            story.append(Spacer(1, 2))

    story.append(Spacer(1, 12))
    story.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#CBD5E1")))
    story.append(Spacer(1, 4))
    story.append(
        Paragraph(
            "Generated privately in browser/local RAM (Zero-Retention PDPA aligned). "
            "Copy these verified entries onto the official paper form using a black or blue pen.",
            footer_style,
        )
    )
    doc.build(story)
    return buffer.getvalue()
