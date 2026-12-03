"""
SahanaGov — Module 1, 4 & 5 AI Engine
Uses the official `google-genai` SDK with `gemini-3.8-flash` (plus automatic
503/429 retry, `gemini-3.5-flash-lite` fallback, fast voice transcription,
and smart PDF sizing) for:
1. Grounded Intent Routing & Legal/Procedural RAG over `official_pdfs/`
2. Vision Verification of locally PII-redacted supporting documents
3. Blank Paper Form "Snap & Fill" counter guide generation
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
_FALLBACK_ENV = os.getenv(
    "GEMINI_FALLBACK_MODELS",
    "gemini-3.5-flash-lite,gemini-3.5-flash",
)
FALLBACK_MODELS = [m.strip() for m in _FALLBACK_ENV.split(",") if m.strip()]
OFFICIAL_PDFS_DIR = Path(__file__).resolve().parent / "official_pdfs"
MAX_INLINE_PDF_BYTES = 18 * 1024 * 1024  # 18 MB safe inline threshold

_UDA_KEYWORDS = (
    "wall",
    "boundary",
    "parapet",
    "blind",
    "window",
    "uda",
    "building",
    "setback",
    "thappa",
    "biththi",
    "construction",
)


def _get_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY is not set. Add it to your .env file before running SahanaGov."
        )
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=90_000),
    )


def get_loaded_pdf_names() -> list[str]:
    """Return sorted filenames of official PDFs available for grounding."""
    if not OFFICIAL_PDFS_DIR.exists():
        return []
    return sorted(p.name for p in OFFICIAL_PDFS_DIR.glob("*.pdf"))


def _select_relevant_pdfs(user_text: str | None) -> list[Path]:
    """
    Keep payloads lean to reduce latency, timeouts, and 503 load spikes:
    - For UDA/boundary-wall queries, attach ONLY `uda_regulations.pdf` so Gemini
      focuses cleanly on the 4.7 MB UDA Gazette without 8 unrelated PDFs.
    - For all other queries, attach the compact PDFs and skip `uda_regulations.pdf`.
    """
    if not OFFICIAL_PDFS_DIR.exists():
        return []

    all_pdfs = sorted(OFFICIAL_PDFS_DIR.glob("*.pdf"))
    if not user_text:
        return all_pdfs

    lowered = user_text.lower()
    include_uda = any(kw in lowered for kw in _UDA_KEYWORDS)
    if include_uda:
        uda_only = [p for p in all_pdfs if p.name == "uda_regulations.pdf"]
        if uda_only:
            return uda_only
    selected = [p for p in all_pdfs if p.name != "uda_regulations.pdf"]
    return selected or all_pdfs


def _load_official_pdf_parts(
    client: genai.Client,
    user_text: str | None = None,
) -> list[Any]:
    """Load selected official_pdfs/*.pdf as inline bytes (Zero-Retention) or File API fallback."""
    pdf_files = _select_relevant_pdfs(user_text=user_text)
    if not pdf_files:
        return []

    total_size = sum(p.stat().st_size for p in pdf_files)
    parts: list[Any] = []

    if total_size <= MAX_INLINE_PDF_BYTES:
        for pdf_path in pdf_files:
            parts.append(
                types.Part.from_bytes(
                    data=pdf_path.read_bytes(),
                    mime_type="application/pdf",
                )
            )
    else:
        for pdf_path in pdf_files:
            uploaded = client.files.upload(file=str(pdf_path))
            parts.append(uploaded)

    return parts


def _parse_json_response(raw_text: str) -> dict[str, Any]:
    """Safely parse JSON even if wrapped in markdown code fences."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return json.loads(cleaned)


def _generate_with_retry_and_fallback(
    client: genai.Client,
    contents: list[Any],
    config: types.GenerateContentConfig,
    retries_per_model: int = 2,
) -> Any:
    """Call Gemini with automatic retry and failover to gemini-3.5-flash-lite."""
    candidates: list[str] = []
    for m in [MODEL_NAME, *FALLBACK_MODELS]:
        if m and m not in candidates:
            candidates.append(m)

    errors: list[str] = []
    active_client = client
    for model_id in candidates:
        for attempt in range(retries_per_model):
            try:
                return active_client.models.generate_content(
                    model=model_id,
                    contents=contents,
                    config=config,
                )
            except Exception as exc:
                err_str = str(exc)
                is_not_found = "404" in err_str or "NOT_FOUND" in err_str
                is_socket_drop = any(
                    token in err_str
                    for token in (
                        "Broken pipe",
                        "Errno 32",
                        "ConnectionReset",
                        "Connection reset",
                        "RemoteProtocolError",
                        "Server disconnected",
                        "EOF",
                    )
                )
                is_transient = is_socket_drop or any(
                    token in err_str
                    for token in (
                        "503",
                        "UNAVAILABLE",
                        "429",
                        "RESOURCE_EXHAUSTED",
                        "overloaded",
                        "high demand",
                        "timed out",
                        "Timeout",
                        "DEADLINE_EXCEEDED",
                    )
                )
                if is_not_found:
                    errors.append(f"{model_id}: 404 Not Found")
                    break
                if is_socket_drop:
                    active_client = _get_client()
                if is_transient and attempt < retries_per_model - 1:
                    time.sleep(1.5)
                    continue
                if is_transient:
                    errors.append(f"{model_id}: busy/network ({err_str[:120]})")
                    break
                raise

    raise RuntimeError(
        "All configured Gemini models failed: " + " | ".join(errors)
    )


def transcribe_citizen_audio(
    audio_bytes: bytes,
    audio_mime_type: str = "audio/wav",
) -> str:
    """
    Fast, lightweight transcription of a citizen's voice recording (Sinhala,
    Tamil, English, Singlish, or Tanglish) without attaching large PDFs.
    """
    client = _get_client()
    # Normalize browser MIME types (e.g. "audio/webm;codecs=opus" -> "audio/webm")
    clean_mime = (audio_mime_type or "audio/wav").split(";")[0].strip() or "audio/wav"

    response = _generate_with_retry_and_fallback(
        client=client,
        contents=[
            "Transcribe this Sri Lankan citizen's voice recording accurately. "
            "It may be in Sinhala, Tamil, English, Singlish, or Tanglish. "
            "Return ONLY the spoken text transcript with no commentary.",
            types.Part.from_bytes(data=audio_bytes, mime_type=clean_mime),
        ],
        config=types.GenerateContentConfig(temperature=0.0),
    )
    return (response.text or "").strip()


def analyze_citizen_request(
    user_text: str | None = None,
    audio_bytes: bytes | None = None,
    audio_mime_type: str = "audio/wav",
    preferred_language: str = "Auto",
) -> dict[str, Any]:
    """
    Classify citizen intent and return grounded Sri Lankan legal rules,
    office sequence, and required document checklist as structured JSON.
    """
    if not (user_text and user_text.strip()) and not audio_bytes:
        raise ValueError("Please provide either a text question or a voice recording.")

    transcript = ""
    if audio_bytes:
        transcript = transcribe_citizen_audio(
            audio_bytes=audio_bytes,
            audio_mime_type=audio_mime_type,
        )

    combined_parts = []
    if user_text and user_text.strip():
        combined_parts.append(user_text.strip())
    if transcript:
        combined_parts.append(transcript)
    combined_query = "\n".join(combined_parts).strip()

    if not combined_query:
        raise ValueError("Could not detect clear speech in the recording. Please try speaking closer to the mic or typing.")

    client = _get_client()
    pdf_parts = _load_official_pdf_parts(client, user_text=combined_query)

    lang_rule = (
        "Respond in plain, friendly language matching the citizen's language (if Singlish/Tanglish, respond in clear English with helpful local terms like Grama Niladhari, Pradeshiya Sabha, Kos)."
        if preferred_language == "Auto"
        else f"IMPORTANT OUTPUT LANGUAGE: Write `service_name`, `law_summary`, `office_sequence`, `required_documents`, and `estimated_time` in clear, everyday **{preferred_language}** (keeping official Act names/numbers recognizable)."
    )

    system_instruction = f"""
You are SahanaGov, a zero-rejection Sri Lankan government preparation assistant for everyday citizens.
You understand Sinhala, Tamil, English, Singlish (Sinhala written in Latin script), and Tanglish (Tamil written in Latin script).

CRITICAL GROUNDING & HONESTY RULES:
1. First check whether the citizen's request is covered by the attached official Sri Lankan PDFs:
   - UDA Planning & Development Regulations (`uda_regulations.pdf`): including the **Blind Wall rule (Section 57(2) / UDA Planning & Development Regulations)** — you CANNOT place windows, doors, or ventilation openings in a boundary/blind wall facing an adjoining neighbor's property without maintaining the required open setback / light-and-ventilation space (a blind wall on/near the boundary must be completely solid, and eaves/rainwater must not discharge onto the neighbor's land). Also covers setbacks and Development Permits.
   - Income Certificate guidelines & forms (Imbulpe DS / Thimbirigasyaya DS: GN recommendation first, then DS; proof of income such as Business Registration, 3 months tea leaf bills + land deed, or salary details).
   - Colombo Divisional Secretariat & Grama Niladhari Citizen Charter (50+ services including residency/character certificates, valuation certificates, NIC certification, business registration recommendations, birth/death/marriage certificates, timber transport permits, cutting jack trees, land licenses, etc.).
   - Felling of Trees (Control) Act (Cap 284 / No. 9 of 1951) AND Felling of Trees (Control) (Amendment) Act, No. 1 of 2000: Protected trees (Jak/Kos, Breadfruit, Female Palmyra) require a Divisional Secretary permit. ALWAYS cite the 2000 Amendment (Act No. 1 of 2000) penalty: fine of Rs. 5,000 to Rs. 50,000, or imprisonment of 6 months to 1 year, or both, plus forfeiture to the State.
   - National Identity Card (DRP) guidelines & fees (`nic_guidelines.pdf`), Business Name Registration (`business_registration_guidelines.pdf`), and Timber Transport Permits (`timber_transport_permit.pdf`).
2. If the request IS covered by the attached PDFs:
   - Set `is_grounded_in_official_pdfs` = true.
   - Cite the exact Act, Section, Circular, or Citizen Charter item from the attached PDFs in `law_citation`.
   - For Boundary Wall / parapet wall / windows-facing-neighbor legal questions where no government form is needed, ALWAYS set `intent="law_only"`, `form_type="none"`, `form_template_id="generic"`, `office_sequence=[]`, and `required_documents=[]`, and clearly explain the UDA Section 57(2) Blind Wall rule in `law_summary`.
   - For Income Certificate or counter-only GN/DS forms, set intent="docs_only" (or "both") and form_type="paper_only".
   - For Jackfruit/Kos tree felling permit or services with downloadable forms (NIC, Business Registration, Timber Transport), set intent="both" (or "docs_only") and form_type="online_pdf".
   - Set `form_template_id` to `"nic_drp_1_7_8"` for NIC applications, `"timber_cutting_permit"` for Jack/Kos, Breadfruit, Female Palmyra, or Coconut tree felling permits, and `"generic"` for all other services.
3. If the request is a general Sri Lankan government issue NOT covered by the attached PDFs:
   - Set `is_grounded_in_official_pdfs` = false.
   - NEVER fabricate Act numbers, section numbers, or fines. Set `law_citation` to "Not in loaded official PDFs — general guidance only; verify with the relevant Sri Lankan authority."
   - Still provide helpful, accurate general Sri Lankan office sequence and typical required documents so the citizen isn't left stranded.
4. {lang_rule}
5. Return ONLY valid JSON matching the exact required schema.
""".strip()

    response_schema = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "detected_language": types.Schema(type=types.Type.STRING),
            "is_grounded_in_official_pdfs": types.Schema(type=types.Type.BOOLEAN),
            "intent": types.Schema(
                type=types.Type.STRING,
                enum=["law_only", "docs_only", "both"],
            ),
            "form_type": types.Schema(
                type=types.Type.STRING,
                enum=["online_pdf", "paper_only", "none"],
            ),
            "form_template_id": types.Schema(
                type=types.Type.STRING,
                enum=["nic_drp_1_7_8", "timber_cutting_permit", "generic"],
            ),
            "service_name": types.Schema(type=types.Type.STRING),
            "law_summary": types.Schema(type=types.Type.STRING),
            "law_citation": types.Schema(type=types.Type.STRING),
            "office_sequence": types.Schema(
                type=types.Type.ARRAY,
                items=types.Schema(type=types.Type.STRING),
            ),
            "required_documents": types.Schema(
                type=types.Type.ARRAY,
                items=types.Schema(type=types.Type.STRING),
            ),
            "estimated_time": types.Schema(type=types.Type.STRING),
        },
        required=[
            "detected_language",
            "is_grounded_in_official_pdfs",
            "intent",
            "form_type",
            "form_template_id",
            "service_name",
            "law_summary",
            "law_citation",
            "office_sequence",
            "required_documents",
            "estimated_time",
        ],
    )

    contents: list[Any] = []
    contents.extend(pdf_parts)
    contents.append(
        "Analyze the citizen's request below against the attached official Sri Lankan documents. "
        "Return structured JSON matching the schema.\n\n"
        f"Citizen request: {combined_query}"
    )

    response = _generate_with_retry_and_fallback(
        client=client,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=response_schema,
            temperature=0.1,
        ),
    )

    result = _parse_json_response(response.text)
    if transcript:
        result["voice_transcript"] = transcript
    return result


def verify_redacted_document(
    redacted_image_bytes: bytes,
    required_documents_list: list[str],
    service_name: str = "",
    user_language: str = "English",
) -> dict[str, Any]:
    """
    Inspect ONLY a locally PII-redacted document photo with Gemini Vision
    against the required checklist, flagging missing stamps/signatures AND
    extracting non-ID fields (Name, DOB, Address, District, DS/GN Division, etc.)
    to auto-fill the editable application form before printing.
    """
    client = _get_client()

    checklist_text = "\n".join(f"- {doc}" for doc in required_documents_list) or "- General supporting document"

    prompt = f"""
You are a Sri Lankan government front-desk document verifier helping a citizen avoid rejection.
Service: {service_name or "Sri Lankan Government Service"}
Preferred explanation language: {user_language}

Required documents checklist:
{checklist_text}

IMPORTANT PRIVACY NOTE:
Solid black boxes on this image are intentional local PDPA privacy redactions covering the citizen's NIC number or phone number. Do NOT treat black redaction boxes as missing information, damage, or tampering.

Perform TWO tasks on this redacted document image:
1. VERIFY: Identify the document type, whether it is valid, and list any missing official elements (e.g., missing Pradeshiya Sabha stamp, missing GN signature, uncertified copy, blurry text).
2. EXTRACT NON-ID FIELDS (in English block text if available, otherwise transliterated cleanly to English) to auto-fill the citizen's official government application form:
   - family_name (ancestral/family name if shown; else "")
   - given_name (first/middle names if shown; else "")
   - surname (last name / surname if shown; else "")
   - sex ("Male", "Female", or "")
   - civil_status ("Single", "Married", "Widowed", "Divorced", or "")
   - occupation (if shown; else "")
   - dob_yyyymmdd (8-digit YYYYMMDD date of birth if shown, e.g. "20020514"; else "")
   - birth_cert_no (Birth Certificate number if shown; else "")
   - place_of_birth (hospital/town of birth if shown; else "")
   - birth_division (birth registration division if shown; else "")
   - birth_district (birth district if shown; else "")
   - house_no (house number or name if shown; else "")
   - street (road/street/lane if shown; else "")
   - city (village/town/city if shown; else "")
   - postal_code (5-digit Sri Lankan postal code if shown; else "")
   - district (residential district if shown; else "")
   - ds_division (Divisional Secretariat division if shown; else "")
   - gn_division (Grama Niladhari division/number if shown; else "")
   - email (email address if shown; else "")
Leave any field as an empty string "" if it is not clearly visible on the document. NEVER guess or invent values.

Return ONLY valid JSON matching the schema.
""".strip()

    extracted_fields_schema = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "family_name": types.Schema(type=types.Type.STRING),
            "given_name": types.Schema(type=types.Type.STRING),
            "surname": types.Schema(type=types.Type.STRING),
            "sex": types.Schema(type=types.Type.STRING),
            "civil_status": types.Schema(type=types.Type.STRING),
            "occupation": types.Schema(type=types.Type.STRING),
            "dob_yyyymmdd": types.Schema(type=types.Type.STRING),
            "birth_cert_no": types.Schema(type=types.Type.STRING),
            "place_of_birth": types.Schema(type=types.Type.STRING),
            "birth_division": types.Schema(type=types.Type.STRING),
            "birth_district": types.Schema(type=types.Type.STRING),
            "house_no": types.Schema(type=types.Type.STRING),
            "street": types.Schema(type=types.Type.STRING),
            "city": types.Schema(type=types.Type.STRING),
            "postal_code": types.Schema(type=types.Type.STRING),
            "district": types.Schema(type=types.Type.STRING),
            "ds_division": types.Schema(type=types.Type.STRING),
            "gn_division": types.Schema(type=types.Type.STRING),
            "email": types.Schema(type=types.Type.STRING),
        },
        required=[
            "family_name",
            "given_name",
            "surname",
            "sex",
            "civil_status",
            "occupation",
            "dob_yyyymmdd",
            "birth_cert_no",
            "place_of_birth",
            "birth_division",
            "birth_district",
            "house_no",
            "street",
            "city",
            "postal_code",
            "district",
            "ds_division",
            "gn_division",
            "email",
        ],
    )

    response_schema = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "document_type": types.Schema(type=types.Type.STRING),
            "is_valid": types.Schema(type=types.Type.BOOLEAN),
            "missing_items_or_warnings": types.Schema(
                type=types.Type.ARRAY,
                items=types.Schema(type=types.Type.STRING),
            ),
            "summary": types.Schema(type=types.Type.STRING),
            "extracted_fields": extracted_fields_schema,
        },
        required=[
            "document_type",
            "is_valid",
            "missing_items_or_warnings",
            "summary",
            "extracted_fields",
        ],
    )

    response = _generate_with_retry_and_fallback(
        client=client,
        contents=[
            prompt,
            types.Part.from_bytes(
                data=redacted_image_bytes,
                mime_type="image/jpeg",
            ),
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=response_schema,
            temperature=0.1,
        ),
    )

    return _parse_json_response(response.text)


def generate_paper_form_guide(
    blank_form_image_bytes: bytes,
    user_language: str = "English",
    service_name: str = "",
) -> dict[str, Any]:
    """
    Decode a photo of a blank physical government form (Sinhala/Tamil/English)
    into a numbered, box-by-box filling cheat sheet for citizens at the counter.
    """
    client = _get_client()

    prompt = f"""
You are helping an everyday Sri Lankan citizen fill out a blank physical government paper form at a Grama Niladhari or Divisional Secretariat office.
Service context: {service_name or "Sri Lankan Public Service Form"}
Explanation language: {user_language} (use simple, clear everyday wording; if Singlish/Tanglish, use plain English with Sinhala/Tamil field references).

Examine every numbered field, line, and box in this blank form photo:
1. Identify the form title.
2. Provide a numbered, box-by-box guide explaining in plain language what the citizen should write on each line.
3. Clearly flag any boxes or sections that must be left blank ("For Office Use Only" / "Grama Niladhari Recommendation" / "Divisional Secretary Approval").
4. Add 2-3 short practical tips (e.g., use black/blue pen, bring originals for verification).

Return ONLY valid JSON matching the schema.
""".strip()

    response_schema = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "form_title": types.Schema(type=types.Type.STRING),
            "steps": types.Schema(
                type=types.Type.ARRAY,
                items=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "box_number": types.Schema(type=types.Type.STRING),
                        "field_label": types.Schema(type=types.Type.STRING),
                        "what_to_write": types.Schema(type=types.Type.STRING),
                        "leave_blank": types.Schema(type=types.Type.BOOLEAN),
                    },
                    required=["box_number", "field_label", "what_to_write", "leave_blank"],
                ),
            ),
            "office_use_boxes": types.Schema(
                type=types.Type.ARRAY,
                items=types.Schema(type=types.Type.STRING),
            ),
            "tips": types.Schema(
                type=types.Type.ARRAY,
                items=types.Schema(type=types.Type.STRING),
            ),
        },
        required=["form_title", "steps", "office_use_boxes", "tips"],
    )

    response = _generate_with_retry_and_fallback(
        client=client,
        contents=[
            prompt,
            types.Part.from_bytes(
                data=blank_form_image_bytes,
                mime_type="image/jpeg",
            ),
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=response_schema,
            temperature=0.1,
        ),
    )

    return _parse_json_response(response.text)
