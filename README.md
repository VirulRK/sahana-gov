# SahanaGov — Zero-Rejection Government Preparation Assistant

**DevFest Sri Lanka 2026 — Track 1: Government Digitalisation**  
100% Citizen-Only | Hybrid Local + Cloud AI | Zero-Retention Privacy (Jan 2027 PDPA Aligned)

## Architecture
- **Intent Router & Grounded RAG (`ai_engine.py`)**: Uses `google-genai` (`gemini-3.8-flash`) grounded strictly in official Sri Lankan Acts and public circulars in `official_pdfs/`.
- **Local-First PII Scrubber (`pii_scrubber.py`)**: Runs `easyocr` + Regex + `Pillow` locally to mask Sri Lankan NICs and phone numbers *before* any document image is sent to cloud Vision AI.
- **Adaptive Output (`pdf_generator.py` & `ai_engine.py`)**: Generates print-ready application summary PDFs locally in memory (`reportlab`) or decodes blank paper office forms into a numbered box-by-box filling guide.
- **Zero-Retention Persistence (`app.py`)**: Pause/resume progress strictly in browser `localStorage` (`streamlit-local-storage`) with one-tap session wipe.

## Quick Start (macOS / Linux)
```bash
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Official Grounding Documents (`official_pdfs/`)
1. `uda_regulations.pdf` — UDA Planning & Development Regulations (Section 57(2) Blind Wall rule)
2. `income_cert_form.pdf` — Divisional Secretariat Income Certificate Application Form
3. `income_cert_guidelines.pdf` — Imbulpe Divisional Secretariat Income Certificate Guidelines
4. `citizen_charter.pdf` — Colombo Divisional Secretariat Citizen Charter
5. `felling_trees_act.pdf` — Felling of Trees (Control) Act (Cap 284 / No. 9 of 1951)
6. `felling_trees_amendment_2000.pdf` — Felling of Trees (Control) (Amendment) Act, No. 1 of 2000
