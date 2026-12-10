<p align="center">
  <img src="assets/welcome_header.png" alt="Serve Lanka" width="100%" />
</p>

# Serve Lanka (`SERVE ලංකා`)

**Prepare your Sri Lankan government visit without rejections.**

In Sri Lanka, completing an everyday government task often means taking a full day off work — only to be turned away at the counter because of a missing Grama Niladhari stamp, an outdated bank statement, an expired Revenue Licence, or a legal rule most citizens never hear about until it is too late. Official circulars are scattered, technical, and often unavailable in the citizen's preferred language.

**Serve Lanka** helps everyday citizens understand the exact rules, office order, required documents, regional authority contacts, and official forms they need — **before they ever leave home** — in **Sinhala, Tamil, or English** (via text or voice).

---

## Adaptive Citizen Workflows

Depending on what the citizen asks, Serve Lanka automatically routes the request into the right preparation flow:

### 1. Legal Guidance Only — *Boundary Wall Rule (UDA Section 57(2))*
- Leads with a plain-language **Short Answer** plus clear **Not Allowed** and **What You Need to Do** checklists.
- Cites the exact **UDA Planning & Development Regulations, Section 57(2)** (solid blind wall rule, setback openings, and rainwater drainage).
- Includes an illustrated **Visual Setback Diagram** explaining how the rule works at a glance.
- Lets citizens select their **District & Divisional Secretariat** to view verified phone numbers for their local Municipal Council / Urban Council / Pradeshiya Sabha, Divisional Secretariat, District Secretariat, UDA Head Office, and `1919`.

### 2. Guided Checklist, Document Verification & Counter Paper Flow — *Income Certificate*
- Maps out the exact **Office Order** (Grama Niladhari → Divisional Secretariat), **Citizen Charter estimated timeline**, and **Rules to Know**.
- Provides an interactive **Counter Readiness Document Checklist** (with a WhatsApp-ready copy option) and verified **Regional Authority Contacts**.
- **Step 2 — Private Document Verification:** Checks uploaded supporting documents (JPG, PNG, or PDF up to 20 MB) for outdated dates and missing stamps/certifications — after automatically blacking out personal IDs on-device first.
- Includes a quiet **Optional Blank Paper Form Helper** for counter-only paper forms when citizens want box-by-box explanations and "For Office Use Only" warnings.

### 3. Full Official Form Auto-Fill — *Motor Vehicle Transfer (MTA 6 & 8), Cutting of Jackfruit Trees & NIC*
- **Motor Vehicle Ownership Transfer (DMT Form MTA 6 & MTA 8):** Surfaces the **14-day transfer deadline**, **Rs. 100/day late fine**, One-Day vs. Normal service options, and required documents. Verifies uploaded CR Books, Buyer NICs, and Revenue Licences (flagging expired licences in red), then privately merges verified details on-device to stamp the official **Form MTA 6 (Seller)** and **Form MTA 8 (Buyer)** PDFs ready to preview, download, print, and sign.
- **Cutting of Jackfruit Trees (`KTN/ADM/FORM-11`):** Highlights protected-tree rules and statutory penalties under the **Felling of Trees (Control) (Amendment) Act, No. 1 of 2000** (Rs. 5,000–50,000 fine / imprisonment / forfeiture), verifies land deeds and NICs (catching uncertified copies), and stamps the official **KTN/ADM/FORM-11** permit PDF while preserving Pages 2 & 3 blank for the Grama Niladhari and Timber Committee.
- **National Identity Card (`DRP Form B / DRP 1,7,8`):** Stamps citizen-verified details into the official character-grid DRP application PDF.
- **Instant Print-Ready PDF Preview Modal:** Displays all filled pages in a clean scrollable modal right away alongside a single **Download Print-Ready PDF** button.

---

## Key Features

- **Trilingual Text & Voice Support (Sinhala, Tamil & English):**
  - Full UI and guidance translation when switching between **English**, **සිංහල (Sinhala)**, and **தமிழ் (Tamil)**.
  - Automatic language routing for text and voice input: **Sinhala / Singlish → Sinhala**, **Tamil / Tanglish → Tamil**, and **English → English**.
- **Privacy by Design (Zero Server Storage · PDPA Aligned):**
  - Before any uploaded document image is checked with AI, `pii_scrubber.py` runs locally on the device (`EasyOCR` + Regex + `Pillow`) to black out NIC numbers, phone numbers, names, and account numbers.
  - Redacted personal details stay strictly in temporary local memory (RAM) and are merged back locally only when stamping the citizen's print-ready PDF.
  - Session save/resume uses browser `localStorage` only, with a one-click **Clear & Delete Data** wipe.
- **Verified Sri Lankan Authorities Directory (`official_contacts.json`):**
  - Covers all **25 District Secretariats**, **51 Divisional Secretariats**, **35 Municipal Councils / Urban Councils / Pradeshiya Sabhas**, plus **UDA**, **DMT**, **DRP**, and the 24/7 trilingual **1919 Government Information Center** — sourced directly from official `.gov.lk` portals (no AI-guessed numbers and no GPS tracking).
- **Grounded Strictly in Official Circulars:**
  - Responses are grounded in official Sri Lankan Acts, regulations, and Citizen Charters stored in `official_pdfs/`, with honest disclaimers if a query falls outside loaded documents.

---

## Architecture & Project Structure

```text
sahana-gov/
├── app.py                   # Streamlit UI (Landing Page, Law View, Guided Workspace, PDF Modal & Loader)
├── ai_engine.py             # Gemini intent routing, RAG over official_pdfs/, voice transcription & Vision verification
├── pii_scrubber.py          # Local-first PDPA PII redactor (pypdfium2 + EasyOCR + Regex + Pillow)
├── pdf_generator.py         # Official .gov.lk flat PDF form stamper (MTA 6/8, KTN/ADM/FORM-11, DRP Form B)
├── official_contacts.json   # Verified .gov.lk contact directory (national + 25 districts + DS & local councils)
├── styles.css               # Responsive civic UI theme & component styling
├── assets/                  # Serve Lanka header banner & visual assets
├── official_pdfs/           # Official Sri Lankan Acts, circulars & Citizen Charters used for grounding
├── official_forms/          # Blank official .gov.lk PDF templates stamped in memory
├── mock_docs/               # Sample test documents for demos (valid, expired & uncertified cases)
├── .streamlit/config.toml   # Upload size limit (20 MB) & theme config
├── requirements.txt         # Python dependencies
└── .env.example             # Environment variable template
```

### Official Grounding Circulars (`official_pdfs/`)
1. `uda_regulations.pdf` — UDA Planning & Development Regulations (Section 57(2) Blind Wall rule)
2. `dmt_vehicle_transfer_instructions.pdf` — Department of Motor Traffic Ownership Transfer Guidelines (MTA 6 & MTA 8)
3. `felling_trees_act.pdf` — Felling of Trees (Control) Act (Cap 284 / No. 9 of 1951)
4. `felling_trees_amendment_2000.pdf` — Felling of Trees (Control) (Amendment) Act, No. 1 of 2000
5. `income_cert_guidelines.pdf` & `income_cert_form.pdf` — Divisional Secretariat Income Certificate Guidelines & Form
6. `citizen_charter.pdf` — Colombo Divisional Secretariat & Grama Niladhari Citizen Charter
7. `nic_guidelines.pdf` — Department for Registration of Persons (DRP) NIC Guidelines
8. `business_registration_guidelines.pdf` — Business Name Registration Guidelines
9. `timber_transport_permit.pdf` — Timber Transport Permit Guidelines

### Official Stampable Form Templates (`official_forms/`)
- `mta6_mta8_blank.pdf` — DMT Form MTA 6 & MTA 8 (Motor Vehicle Ownership Transfer)
- `Timber_cutting_Permit.pdf` — KTN/ADM/FORM-11 (Protected Tree Felling Permit)
- `nic_application_drp_1_7_8.pdf` — DRP Form "B" (National Identity Card Application)

---

## Quick Start (macOS / Linux)

### 1. Clone the repository
```bash
git clone https://github.com/VirulRK/sahana-gov.git
cd sahana-gov
```

### 2. Create a virtual environment & install dependencies
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Configure environment variables
Copy `.env.example` to `.env` and add your Gemini API key:
```bash
cp .env.example .env
```
```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.8-flash
GEMINI_FALLBACK_MODELS=gemini-3.5-flash-lite,gemini-3.5-flash
```
*(Optional: set `GEMINI_VISION_MODEL` in `.env` to route document verification to a specific Gemini Vision model.)*

### 4. Run Serve Lanka
```bash
streamlit run app.py
```
Open http://localhost:8501 in your browser.

---

## Demo Test Documents (`mock_docs/`)

The `mock_docs/` folder includes synthetic Sri Lankan documents for testing document verification and auto-fill end-to-end without real citizen data:
- **Motor Vehicle Transfer:** `mock_cr_book.png`, `mock_buyer_nic.png`, `mock_revenue_licence_expired.png` *(triggers red expired warning)*, `mock_revenue_licence_valid.png`
- **Cutting of Jackfruit Trees:** `mock_nic.png`, `mock_deed_uncertified.png` *(triggers missing GN certification warning)*
- **Income Certificate:** `mock_nic.png`, `mock_br_cert.png`, `mock_bank_outdated.png` *(triggers outdated 3-month statement warning)*, `mock_gn_certi.jpeg`
