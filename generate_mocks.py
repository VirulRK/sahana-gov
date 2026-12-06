"""
Generate 4 realistic, distinct PNG test documents in `mock_docs/`
for SahanaGov's local PII scrubber and Gemini Vision verification.
"""

from __future__ import annotations

import textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).resolve().parent / "mock_docs"


def _load_font(size: int, bold: bool = False, serif: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if serif:
        candidates = (
            ["timesbd.ttf", "C:/Windows/Fonts/timesbd.ttf", "georgiab.ttf", "DejaVuSerif-Bold.ttf"]
            if bold
            else ["times.ttf", "C:/Windows/Fonts/times.ttf", "georgia.ttf", "DejaVuSerif.ttf"]
        )
    else:
        candidates = (
            ["arialbd.ttf", "C:/Windows/Fonts/arialbd.ttf", "DejaVuSans-Bold.ttf"]
            if bold
            else ["arial.ttf", "C:/Windows/Fonts/arial.ttf", "DejaVuSans.ttf"]
        )
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def make_mock_nic() -> Path:
    """1. Landscape ID Card (1000x630) — PASS"""
    w, h = 1000, 630
    img = Image.new("RGB", (w, h), "#F0F6FC")
    draw = ImageDraw.Draw(img)

    # Card border & dark navy top header
    draw.rounded_rectangle([16, 16, w - 16, h - 16], radius=24, outline="#1E3A8A", width=4, fill="#F0F6FC")
    draw.rectangle([20, 20, w - 20, 118], fill="#0F172A")
    draw.text(
        (w // 2, 69),
        "NATIONAL IDENTITY CARD - SRI LANKA",
        fill="#FFFFFF",
        font=_load_font(28, bold=True),
        anchor="mm",
    )

    # Subtle accent stripe under header
    draw.rectangle([20, 118, w - 20, 128], fill="#D97706")

    # Left side: grey portrait silhouette box
    px1, py1, px2, py2 = 58, 168, 308, 498
    draw.rectangle([px1, py1, px2, py2], fill="#E2E8F0", outline="#94A3B8", width=3)
    cx = (px1 + px2) // 2
    # Head & shoulders silhouette
    draw.ellipse([cx - 48, py1 + 52, cx + 48, py1 + 148], fill="#94A3B8")
    draw.chord([cx - 86, py1 + 165, cx + 86, py2 + 40], start=180, end=360, fill="#94A3B8")

    # Right side: crisp printed fields (size 22-26 Arial for EasyOCR)
    f_lbl = _load_font(22, bold=True)
    f_val = _load_font(25, bold=False)
    f_nic = _load_font(28, bold=True)

    fields = [
        ("Name", "K. L. G. Kamal Perera", f_val),
        ("NIC No", "198812345678", f_nic),
        ("Date of Birth", "1988-05-14", f_val),
        ("Address", "No. 45, Temple Road, Malabe", f_val),
        ("Phone", "077-1234567", f_val),
    ]
    y = 175
    for label, value, val_font in fields:
        draw.text((348, y), f"{label}:", fill="#334155", font=f_lbl)
        draw.text((348, y + 28), value, fill="#000000", font=val_font)
        y += 82

    out = OUT_DIR / "mock_nic.png"
    img.save(out, format="PNG")
    return out


def make_mock_deed_uncertified() -> Path:
    """2. Portrait Legal Document (1000x1400) — FAIL (blank GN certification)"""
    w, h = 1000, 1400
    img = Image.new("RGB", (w, h), "#FFFDF7")
    draw = ImageDraw.Draw(img)

    # Formal legal margin rule
    draw.rectangle([50, 50, w - 50, h - 50], outline="#475569", width=2)
    draw.line([110, 50, 110, h - 50], fill="#CBD5E1", width=2)

    # Header
    draw.text(
        (w // 2, 125),
        "DEED OF TRANSFER — NO. 4521",
        fill="#0F172A",
        font=_load_font(34, bold=True, serif=True),
        anchor="mm",
    )
    draw.text(
        (w // 2, 175),
        "Land Registry, Colombo District",
        fill="#334155",
        font=_load_font(24, bold=False, serif=True),
        anchor="mm",
    )
    draw.line([140, 215, w - 90, 215], fill="#0F172A", width=2)

    # Formal legal body + crisp NIC line for EasyOCR
    f_body = _load_font(24, bold=False, serif=True)
    f_ocr = _load_font(24, bold=True, serif=False)

    paragraphs = [
        "THIS INDENTURE OF TRANSFER made and entered into at Colombo in the Democratic Socialist Republic of Sri Lanka, witnesseth that in consideration of the lawful transfer herein recorded, the Vendor doth hereby grant, convey, transfer, and assign unto:",
    ]
    y = 260
    for para in paragraphs:
        for line in textwrap.wrap(para, width=62):
            draw.text((140, y), line, fill="#111827", font=f_body)
            y += 38
        y += 18

    # Highlighted transferee & property block (crisp sans-serif for NIC)
    draw.rectangle([140, y, w - 90, y + 210], fill="#F8FAFC", outline="#94A3B8", width=2)
    draw.text((165, y + 24), "Transferee: K. L. G. Kamal Perera", fill="#000000", font=f_ocr)
    draw.text((165, y + 72), "NIC No: 198812345678", fill="#000000", font=f_ocr)
    draw.text((165, y + 120), "Property: Lot 12, Malabe (15.5 Perches, Clear Title)", fill="#000000", font=f_ocr)
    draw.text((165, y + 168), "Survey Plan: Plan No. 1184, Kaduwela Division", fill="#334155", font=_load_font(22))
    y += 250

    para2 = (
        "TO HAVE AND TO HOLD the said allotment of land together with all buildings, trees, "
        "rights, easements, and appurtenances thereunto belonging unto the said Transferee, "
        "his heirs, executors, administrators, and assigns forever free from all encumbrances."
    )
    for line in textwrap.wrap(para2, width=62):
        draw.text((140, y), line, fill="#111827", font=f_body)
        y += 38

    # Bottom Certification Area — intentionally EMPTY blank space (NO stamp, signature, or date)
    draw.line([140, 970, w - 90, 970], fill="#94A3B8", width=2)
    draw.text(
        (140, 1005),
        "Grama Niladhari Certification (Certified True Copy):",
        fill="#0F172A",
        font=_load_font(24, bold=True, serif=True),
    )
    # Intentionally left completely blank below this heading

    out = OUT_DIR / "mock_deed_uncertified.png"
    img.save(out, format="PNG")
    return out


def make_mock_br_cert() -> Path:
    """3. Portrait Official Certificate (1000x1400) — PASS (double border + circular blue seal)"""
    w, h = 1000, 1400
    img = Image.new("RGB", (w, h), "#FFFFFF")
    draw = ImageDraw.Draw(img)

    # Double decorative border
    draw.rectangle([36, 36, w - 36, h - 36], outline="#1E3A8A", width=6)
    draw.rectangle([52, 52, w - 52, h - 52], outline="#1E3A8A", width=2)

    # Centered official header & subtitle
    draw.text(
        (w // 2, 130),
        "PROVINCIAL REGISTRAR OF BUSINESS NAMES",
        fill="#0F172A",
        font=_load_font(28, bold=True),
        anchor="mm",
    )
    draw.text(
        (w // 2, 170),
        "— WESTERN PROVINCE —",
        fill="#1E3A8A",
        font=_load_font(24, bold=True),
        anchor="mm",
    )
    draw.line([140, 210, w - 140, 210], fill="#1E3A8A", width=3)

    draw.text(
        (w // 2, 265),
        "CERTIFICATE OF REGISTRATION OF A BUSINESS NAME",
        fill="#000000",
        font=_load_font(25, bold=True),
        anchor="mm",
    )
    draw.text(
        (w // 2, 310),
        "Issued under the Business Names Statute of the Western Province",
        fill="#475569",
        font=_load_font(20, bold=False),
        anchor="mm",
    )

    # Fields in crisp Arial 24-26 for EasyOCR
    f_lbl = _load_font(24, bold=True)
    f_val = _load_font(25, bold=False)
    rows = [
        ("Business Name", "Perera Hardware"),
        ("Reg No", "WP/COL/2021/4452"),
        ("Owner", "K. L. G. Kamal Perera"),
        ("Owner NIC", "198812345678"),
        ("Contact", "077-1234567"),
        ("Address", "No. 45, Temple Road, Malabe"),
    ]
    y = 400
    for label, value in rows:
        draw.text((120, y), f"{label}:", fill="#1E293B", font=f_lbl)
        draw.text((380, y), value, fill="#000000", font=f_val)
        draw.line([120, y + 48, w - 120, y + 48], fill="#E2E8F0", width=2)
        y += 88

    # Bottom right: circular blue rubber-stamp seal + scribble signature + date
    scx, scy, r = 735, 1110, 125
    stamp_blue = "#1D4ED8"
    draw.ellipse([scx - r, scy - r, scx + r, scy + r], outline=stamp_blue, width=5)
    draw.ellipse([scx - r + 10, scy - r + 10, scx + r - 10, scy + r - 10], outline=stamp_blue, width=2)

    f_stamp = _load_font(16, bold=True)
    draw.text((scx, scy - 52), "REGISTRAR OF", fill=stamp_blue, font=f_stamp, anchor="mm")
    draw.text((scx, scy - 30), "BUSINESS NAMES", fill=stamp_blue, font=f_stamp, anchor="mm")
    draw.text((scx, scy - 8), "WESTERN PROVINCE", fill=stamp_blue, font=f_stamp, anchor="mm")

    # Scribble signature line inside/across seal
    sig_pts = [
        (scx - 65, scy + 26),
        (scx - 42, scy + 12),
        (scx - 25, scy + 34),
        (scx - 5, scy + 16),
        (scx + 18, scy + 32),
        (scx + 45, scy + 18),
        (scx + 68, scy + 25),
    ]
    draw.line(sig_pts, fill="#0F172A", width=3)
    draw.line([scx - 75, scy + 42, scx + 75, scy + 42], fill=stamp_blue, width=2)
    draw.text((scx, scy + 66), "12/03/2021", fill=stamp_blue, font=_load_font(20, bold=True), anchor="mm")

    draw.text((120, 1270), "Issued at Colombo on 12/03/2021", fill="#334155", font=_load_font(22))

    out = OUT_DIR / "mock_br_cert.png"
    img.save(out, format="PNG")
    return out


def make_mock_bank_outdated() -> Path:
    """4. Portrait Modern Bank Statement (1000x1400) — FAIL (outdated period)"""
    w, h = 1000, 1400
    img = Image.new("RGB", (w, h), "#FFFFFF")
    draw = ImageDraw.Draw(img)

    # Corporate blue header
    draw.rectangle([0, 0, w, 150], fill="#0369A1")
    draw.text(
        (60, 75),
        "LANKA COMMERCIAL BANK — BUSINESS STATEMENT",
        fill="#FFFFFF",
        font=_load_font(28, bold=True),
        anchor="lm",
    )

    # Account metadata
    f_lbl = _load_font(22, bold=True)
    f_val = _load_font(23, bold=False)
    draw.text((60, 200), "Account Name:", fill="#334155", font=f_lbl)
    draw.text((250, 200), "Perera Hardware", fill="#000000", font=f_val)
    draw.text((60, 245), "Account No:", fill="#334155", font=f_lbl)
    draw.text((250, 245), "0045-8821-9012", fill="#000000", font=f_val)
    draw.text((60, 290), "Branch:", fill="#334155", font=f_lbl)
    draw.text((250, 290), "Malabe Commercial Branch", fill="#000000", font=f_val)

    # Prominent Statement Period box
    draw.rectangle([60, 355, w - 60, 425], fill="#E0F2FE", outline="#0284C7", width=3)
    draw.text(
        (w // 2, 390),
        "Statement Period: 01 March 2026 to 31 May 2026",
        fill="#0C4A6E",
        font=_load_font(26, bold=True),
        anchor="mm",
    )

    # 5-row Transaction Table
    cols = [60, 220, 520, 670, 815, 940]
    headers = ["Date", "Description", "Debit", "Credit", "Balance"]
    y = 480
    draw.rectangle([cols[0], y, cols[-1], y + 54], fill="#0F172A")
    f_th = _load_font(21, bold=True)
    for i, h_text in enumerate(headers):
        draw.text((cols[i] + 12, y + 27), h_text, fill="#FFFFFF", font=f_th, anchor="lm")

    rows = [
        ("2026-03-04", "Hardware Stock Purchase", "185,000.00", "-", "520,000.00"),
        ("2026-03-22", "POS Sales Settlement", "-", "310,500.00", "830,500.00"),
        ("2026-04-10", "Supplier Payment - Cement", "240,200.00", "-", "590,300.00"),
        ("2026-05-05", "Contractor Invoice #412", "-", "275,000.00", "865,300.00"),
        ("2026-05-26", "Utility & Shop Rent", "150,000.00", "-", "715,300.00"),
    ]
    f_td = _load_font(20, bold=False)
    y += 54
    for idx, row in enumerate(rows):
        bg = "#F8FAFC" if idx % 2 == 0 else "#FFFFFF"
        draw.rectangle([cols[0], y, cols[-1], y + 66], fill=bg, outline="#CBD5E1", width=1)
        for i, cell in enumerate(row):
            draw.text((cols[i] + 12, y + 33), cell, fill="#0F172A", font=f_td, anchor="lm")
        y += 66

    # Closing Balance summary box
    y += 45
    draw.rectangle([500, y, w - 60, y + 80], fill="#F1F5F9", outline="#0369A1", width=3)
    draw.text(
        (525, y + 40),
        "Closing Balance: LKR 715,300.00",
        fill="#0F172A",
        font=_load_font(25, bold=True),
        anchor="lm",
    )

    out = OUT_DIR / "mock_bank_outdated.png"
    img.save(out, format="PNG")
    return out


def make_mock_cr_book() -> Path:
    """5. Portrait CR Book (1000x1400) — PASS"""
    w, h = 1000, 1400
    img = Image.new("RGB", (w, h), "#F7FBF7")
    draw = ImageDraw.Draw(img)

    # Outer border & light green/cream official header
    draw.rectangle([34, 34, w - 34, h - 34], outline="#14532D", width=4)
    draw.rectangle([38, 38, w - 38, 175], fill="#DCFCE7", outline="#166534", width=2)
    draw.text(
        (w // 2, 82),
        "DEPARTMENT OF MOTOR TRAFFIC - SRI LANKA",
        fill="#14532D",
        font=_load_font(27, bold=True),
        anchor="mm",
    )
    draw.text(
        (w // 2, 130),
        "CERTIFICATE OF REGISTRATION OF MOTOR VEHICLE (CR)",
        fill="#0F172A",
        font=_load_font(22, bold=True),
        anchor="mm",
    )

    f_lbl = _load_font(22, bold=True)
    f_val = _load_font(24, bold=False)
    rows = [
        ("Registration No", "WP CAB-4521"),
        ("Vehicle Class", "Motor Car (Private)"),
        ("Make & Model", "Toyota Axio (2018)"),
        ("Chassis No", "NKE165-7148920"),
        ("Engine No", "1NZ-F482910"),
        ("Current Registered Owner", "R. M. Sunil Bandara"),
        ("Transferor NIC", "197925411234"),
        ("Transferor Address", "No. 18, Kandy Road, Kadawatha"),
        ("Licensing Authority", "Western Province — Gampaha District"),
        ("Absolute Ownership / Lease", "NIL (No Encumbrances)"),
    ]
    y = 225
    for label, value in rows:
        draw.text((80, y), f"{label}:", fill="#1E293B", font=f_lbl)
        draw.text((420, y), value, fill="#000000", font=f_val)
        draw.line([80, y + 42, w - 80, y + 42], fill="#D1FAE5", width=2)
        y += 78

    # Bottom right: blue circular official seal + signature scribble
    scx, scy, r = 740, 1175, 125
    seal_blue = "#1D4ED8"
    draw.ellipse([scx - r, scy - r, scx + r, scy + r], outline=seal_blue, width=5)
    draw.ellipse([scx - r + 10, scy - r + 10, scx + r - 10, scy + r - 10], outline=seal_blue, width=2)
    f_seal = _load_font(15, bold=True)
    draw.text((scx, scy - 52), "COMMISSIONER GENERAL", fill=seal_blue, font=f_seal, anchor="mm")
    draw.text((scx, scy - 30), "OF MOTOR TRAFFIC", fill=seal_blue, font=f_seal, anchor="mm")
    draw.text((scx, scy - 8), "SRI LANKA", fill=seal_blue, font=f_seal, anchor="mm")
    sig_pts = [
        (scx - 65, scy + 28),
        (scx - 40, scy + 12),
        (scx - 20, scy + 34),
        (scx + 5, scy + 15),
        (scx + 30, scy + 32),
        (scx + 62, scy + 20),
    ]
    draw.line(sig_pts, fill="#0F172A", width=3)
    draw.line([scx - 75, scy + 46, scx + 75, scy + 46], fill=seal_blue, width=2)

    out = OUT_DIR / "mock_cr_book.png"
    img.save(out, format="PNG")
    return out


def make_mock_buyer_nic() -> Path:
    """6. Landscape Buyer NIC (1000x630) — PASS"""
    w, h = 1000, 630
    img = Image.new("RGB", (w, h), "#F0F6FC")
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle([16, 16, w - 16, h - 16], radius=24, outline="#1E3A8A", width=4, fill="#F0F6FC")
    draw.rectangle([20, 20, w - 20, 112], fill="#0F172A")
    draw.text(
        (w // 2, 66),
        "NATIONAL IDENTITY CARD - SRI LANKA",
        fill="#FFFFFF",
        font=_load_font(28, bold=True),
        anchor="mm",
    )
    draw.rectangle([20, 112, w - 20, 120], fill="#D97706")

    px1, py1, px2, py2 = 58, 160, 308, 490
    draw.rectangle([px1, py1, px2, py2], fill="#E2E8F0", outline="#94A3B8", width=3)
    cx = (px1 + px2) // 2
    draw.ellipse([cx - 48, py1 + 52, cx + 48, py1 + 148], fill="#94A3B8")
    draw.chord([cx - 86, py1 + 165, cx + 86, py2 + 40], start=180, end=360, fill="#94A3B8")

    f_lbl = _load_font(20, bold=True)
    f_val = _load_font(23, bold=False)
    f_nic = _load_font(26, bold=True)
    fields = [
        ("Name", "K. L. G. Kamal Perera", f_val),
        ("NIC No", "198812345678", f_nic),
        ("Date of Birth", "1988-05-14", f_val),
        ("Address", "No. 45, Temple Road, Malabe", f_val),
        ("District / DS Division", "Colombo District (Kaduwela DS)", f_val),
        ("Phone", "077-1234567", f_val),
    ]
    y = 148
    for label, value, val_font in fields:
        draw.text((348, y), f"{label}:", fill="#334155", font=f_lbl)
        draw.text((348, y + 25), value, fill="#000000", font=val_font)
        y += 75

    out = OUT_DIR / "mock_buyer_nic.png"
    img.save(out, format="PNG")
    return out


def make_mock_revenue_licence(filename: str, valid_from: str, valid_until: str) -> Path:
    """7 & 8. Landscape Revenue Licence (1000x700) — PASS or FAIL"""
    w, h = 1000, 700
    img = Image.new("RGB", (w, h), "#FEFCE8")
    draw = ImageDraw.Draw(img)

    # Light yellow/tan official revenue licence border & header
    draw.rectangle([24, 24, w - 24, h - 24], outline="#A16207", width=6)
    draw.rectangle([38, 38, w - 38, h - 38], outline="#CA8A04", width=2)
    draw.rectangle([42, 42, w - 42, 130], fill="#FEF08A")
    draw.text(
        (w // 2, 86),
        "WESTERN PROVINCE MOTOR TRAFFIC DEPARTMENT — REVENUE LICENCE",
        fill="#713F12",
        font=_load_font(21, bold=True),
        anchor="mm",
    )

    f_lbl = _load_font(22, bold=True)
    f_val = _load_font(24, bold=False)
    rows = [
        ("Vehicle No", "WP CAB-4521"),
        ("Owner", "R. M. Sunil Bandara"),
        ("Purpose / Use", "Private"),
        ("Licensing Authority", "Divisional Secretariat - Kaduwela (Colombo District)"),
        ("Valid From", valid_from),
        ("Valid Until", valid_until),
    ]
    y = 165
    for label, value in rows:
        draw.text((75, y), f"{label}:", fill="#422006", font=f_lbl)
        draw.text((340, y), value, fill="#000000", font=f_val)
        draw.line([75, y + 38, w - 75, y + 38], fill="#FDE047", width=2)
        y += 66

    # Bottom right: blue stamp "PAID - WESTERN PROVINCE REVENUE AUTHORITY"
    draw.rectangle([500, 565, w - 65, 640], outline="#1D4ED8", width=4, fill="#EFF6FF")
    draw.text(
        (718, 602),
        "PAID - WESTERN PROVINCE REVENUE AUTHORITY",
        fill="#1D4ED8",
        font=_load_font(17, bold=True),
        anchor="mm",
    )

    out = OUT_DIR / filename
    img.save(out, format="PNG")
    return out


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    generated = [
        make_mock_nic(),
        make_mock_deed_uncertified(),
        make_mock_br_cert(),
        make_mock_bank_outdated(),
        make_mock_cr_book(),
        make_mock_buyer_nic(),
        make_mock_revenue_licence(
            "mock_revenue_licence_valid.png",
            valid_from="01 June 2026",
            valid_until="31 May 2027",
        ),
        make_mock_revenue_licence(
            "mock_revenue_licence_expired.png",
            valid_from="01 May 2025",
            valid_until="30 April 2026",
        ),
    ]
    for path in generated:
        print(f"Generated: {path}")


if __name__ == "__main__":
    main()
