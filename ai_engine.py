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

import datetime
import hashlib
import io
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types
from PIL import Image
from pypdf import PdfReader

load_dotenv()

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
VISION_MODEL_NAME = os.getenv("GEMINI_VISION_MODEL", "").strip()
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
    "eaves",
    "plan",
)

_TREE_KEYWORDS = (
    "tree",
    "trees",
    "timber",
    "kos",
    "jak",
    "jackfruit",
    "breadfruit",
    "palmyra",
    "coconut",
    "fell",
    "felling",
    "cutting",
    "kapanna",
    "gaha",
    "gas",
    "wood",
    "log",
)

_INCOME_KEYWORDS = (
    "income",
    "adayam",
    "adayama",
    "salary",
    "shop",
    "business",
    "samurdhi",
    "aswesuma",
)

_VEHICLE_KEYWORDS = (
    "vehicle",
    "car",
    "bike",
    "motorcycle",
    "van",
    "bus",
    "lorry",
    "ownership",
    "transfer",
    "mta",
    "dmt",
    "motor",
    "cr book",
    "revenue licence",
    "revenue license",
    "wahana",
    "vahanaya",
    "pawaranna",
)

_CORE_TEXT_PDFS = (
    "citizen_charter.pdf",
    "nic_guidelines.pdf",
    "business_registration_guidelines.pdf",
    "income_cert_guidelines.pdf",
    "timber_transport_permit.pdf",
    "felling_trees_act.pdf",
)

# Process-level + public disk caches so official PDFs are parsed once and public queries return instantly
CACHE_DIR = Path(__file__).resolve().parent / ".sahanagov_cache"
ANALYSIS_CACHE_FILE = CACHE_DIR / "analysis_cache.json"
SCANNED_PDF_TEXT_FILE = CACHE_DIR / "scanned_pdf_text.json"

_PDF_PAGES_CACHE: dict[str, list[str]] = {}


def _load_json_cache(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_json_cache(path: Path, data: dict[str, Any]) -> None:
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


_ANALYSIS_CACHE: dict[str, dict[str, Any]] = _load_json_cache(ANALYSIS_CACHE_FILE)
_SCANNED_PDF_TEXT_CACHE: dict[str, str] = _load_json_cache(SCANNED_PDF_TEXT_FILE)


def _get_scanned_pdf_text_or_part(client: genai.Client | None, pdf_path: Path) -> Any:
    """
    Return cached OCR text for a scanned official PDF (fast, ~2–4 KB).
    If not cached yet and `client` is available, transcribe the public official PDF once
    and persist its text in `.sahanagov_cache/scanned_pdf_text.json` for instant future runs.
    """
    key = pdf_path.name
    cached_txt = _SCANNED_PDF_TEXT_CACHE.get(key, "").strip()
    if cached_txt:
        return f"[{key}]\n{cached_txt}"

    raw_bytes = pdf_path.read_bytes()
    if client is not None:
        try:
            resp = _generate_with_retry_and_fallback(
                client=client,
                contents=[
                    "Extract ALL text, rules, fees, deadlines, penalties, and required documents from this "
                    "official Sri Lankan government PDF accurately in plain text. Return ONLY the extracted text.",
                    types.Part.from_bytes(data=raw_bytes, mime_type="application/pdf"),
                ],
                config=types.GenerateContentConfig(temperature=0.0),
            )
            extracted = (resp.text or "").strip()
            if extracted:
                _SCANNED_PDF_TEXT_CACHE[key] = extracted
                _save_json_cache(SCANNED_PDF_TEXT_FILE, _SCANNED_PDF_TEXT_CACHE)
                return f"[{key}]\n{extracted}"
        except Exception:
            pass

    return types.Part.from_bytes(data=raw_bytes, mime_type="application/pdf")


def _shrink_image_for_vision(image_bytes: bytes, max_dim: int = 2200, quality: int = 92) -> bytes:
    """Resize & compress redacted JPEG bytes while preserving fine Sinhala/Tamil diacritics."""
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        if max(img.size) > max_dim:
            img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, optimize=True)
        return buf.getvalue()
    except Exception:
        return image_bytes


def _get_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY is not set. Add it to your .env file before running Serve Lanka."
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


def _get_pdf_pages(pdf_path: Path) -> list[str]:
    """Extract and cache per-page text for a PDF once per process."""
    key = pdf_path.name
    if key not in _PDF_PAGES_CACHE:
        try:
            reader = PdfReader(pdf_path)
            _PDF_PAGES_CACHE[key] = [(pg.extract_text() or "").strip() for pg in reader.pages]
        except Exception:
            _PDF_PAGES_CACHE[key] = []
    return _PDF_PAGES_CACHE[key]


def _select_uda_excerpts(pdf_path: Path, user_text: str, max_pages: int = 8) -> str:
    """Return only the most relevant pages from the 163-page UDA Regulations PDF."""
    pages = _get_pdf_pages(pdf_path)
    if not pages:
        return ""

    tokens = {
        tok
        for tok in re.findall(r"[a-z0-9]{3,}", user_text.lower())
        if tok not in {"can", "the", "and", "for", "with", "that", "this", "from", "have"}
    }
    boost_terms = ("blind wall", "57(2)", "57 (2)", "boundary", "window", "setback", "light and ventilation")

    scored: list[tuple[int, int, str]] = []
    for idx, page_text in enumerate(pages, start=1):
        if not page_text:
            continue
        low = page_text.lower()
        score = sum(low.count(t) for t in tokens)
        score += sum(5 * low.count(b) for b in boost_terms)
        if score > 0:
            scored.append((score, idx, page_text))

    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen = sorted(scored[:max_pages], key=lambda item: item[1])
    if not chosen:
        chosen = [(0, i + 1, txt) for i, txt in enumerate(pages[:6]) if txt]

    return "\n\n".join(f"[uda_regulations.pdf — Page {idx}]\n{txt}" for _, idx, txt in chosen)


def _load_official_pdf_parts(
    client: genai.Client,
    user_text: str | None = None,
) -> list[Any]:
    """
    Build a compact, cached grounding payload from `official_pdfs/`:
    - Uses pre-extracted cached text for text-based PDFs (avoids re-uploading 2–5 MB of raw PDFs).
    - Retrieves only relevant pages from the 163-page UDA Gazette when UDA keywords appear.
    - Attaches scanned `felling_trees_amendment_2000.pdf` only when tree/timber keywords appear.
    """
    if not OFFICIAL_PDFS_DIR.exists():
        return []

    lowered = (user_text or "").lower()
    is_uda = any(kw in lowered for kw in _UDA_KEYWORDS)
    is_tree = any(kw in lowered for kw in _TREE_KEYWORDS)
    is_income = any(kw in lowered for kw in _INCOME_KEYWORDS)
    is_vehicle = any(kw in lowered for kw in _VEHICLE_KEYWORDS)

    text_blocks: list[str] = []
    parts: list[Any] = []

    if is_uda:
        uda_path = OFFICIAL_PDFS_DIR / "uda_regulations.pdf"
        if uda_path.exists():
            uda_excerpts = _select_uda_excerpts(uda_path, lowered)
            if uda_excerpts:
                text_blocks.append(uda_excerpts)
            else:
                parts.append(types.Part.from_bytes(data=uda_path.read_bytes(), mime_type="application/pdf"))

    for fname in _CORE_TEXT_PDFS:
        fpath = OFFICIAL_PDFS_DIR / fname
        if fpath.exists():
            joined = "\n\n".join(p for p in _get_pdf_pages(fpath) if p)
            if joined:
                text_blocks.append(f"[{fname}]\n{joined}")

    if is_income:
        inc_path = OFFICIAL_PDFS_DIR / "income_cert_form.pdf"
        if inc_path.exists():
            joined = "\n\n".join(p for p in _get_pdf_pages(inc_path) if p)
            if joined:
                text_blocks.append(f"[income_cert_form.pdf]\n{joined}")

    if is_tree:
        amend_path = OFFICIAL_PDFS_DIR / "felling_trees_amendment_2000.pdf"
        if amend_path.exists():
            res = _get_scanned_pdf_text_or_part(client, amend_path)
            if isinstance(res, str):
                text_blocks.append(res)
            else:
                parts.append(res)

    if is_vehicle:
        dmt_path = OFFICIAL_PDFS_DIR / "dmt_vehicle_transfer_instructions.pdf"
        if dmt_path.exists():
            res = _get_scanned_pdf_text_or_part(client, dmt_path)
            if isinstance(res, str):
                text_blocks.append(res)
            else:
                parts.append(res)

    if text_blocks:
        parts.insert(0, "OFFICIAL SRI LANKAN GROUNDING DOCUMENTS (EXTRACTED TEXT):\n\n" + "\n\n---\n\n".join(text_blocks))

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
    prefer_high_accuracy: bool = False,
) -> Any:
    """Call Gemini with automatic retry and failover (preferring full models before lite for Sinhala/Tamil Vision)."""
    candidates: list[str] = []
    if prefer_high_accuracy:
        non_lite = [m for m in FALLBACK_MODELS if "lite" not in m.lower()]
        lite = [m for m in FALLBACK_MODELS if "lite" in m.lower()]
        ordered = [VISION_MODEL_NAME, MODEL_NAME, *non_lite, *lite]
    else:
        ordered = [MODEL_NAME, *FALLBACK_MODELS]

    for m in ordered:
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
            "Transcribe this Sri Lankan citizen's casual voice recording accurately. "
            "Citizens often speak naturally in Sinhala, Tamil, English, Singlish, or Tanglish, "
            "and frequently code-switch mid-sentence (for example, mixing Sinhala or Tamil with English "
            "government terms like passport, NIC, ID, driving license, birth/marriage/death certificate, "
            "Grama Niladhari, Divisional Secretariat, Pradeshiya Sabha, UDA, Income Certificate, deed, "
            "business registration, timber permit, or Kos/Jackfruit). "
            "Keep English words in English script inside Sinhala/Tamil sentences rather than forcing "
            "everything into one script. Return ONLY the spoken text transcript with no commentary.",
            types.Part.from_bytes(data=audio_bytes, mime_type=clean_mime),
        ],
        config=types.GenerateContentConfig(temperature=0.0),
    )
    return (response.text or "").strip()


_SINGLISH_TOKENS = {
    "mage", "watte", "watta", "kos", "kapanna", "kapana", "ona", "one", "geyak", "hadanna",
    "adayam", "adayama", "sahathika", "sahathikaya", "wahana", "vahanaya", "pawaranna",
    "thappa", "biththi", "biththiya", "mata", "karanna", "ganna", "kiyanna", "puluwanda",
    "kohomada", "gaha", "gas", "balapathraya", "oppuwa", "grama", "niladhari", "pradeshiya",
}
_TANGLISH_TOKENS = {
    "enakku", "venum", "vendum", "eppadi", "panrathu", "pannurathu", "maram", "vetta",
    "vandi", "veedu", "suvar", "varumanam", "sanrithal", "sollunga", "mudiyuma",
    "illa", "irukku", "panna", "kedaikkum", "vaanga", "vaanganum", "pala",
}


def _infer_input_language_for_auto(text: str) -> str | None:
    """Detect Sinhala/Singlish -> 'Sinhala' or Tamil/Tanglish -> 'Tamil' from text."""
    raw = (text or "").strip()
    if not raw:
        return None
    if re.search(r"[\u0D80-\u0DFF]", raw):
        return "Sinhala"
    if re.search(r"[\u0B80-\u0BFF]", raw):
        return "Tamil"
    words = set(re.findall(r"[a-z]+", raw.lower()))
    if len(words & _SINGLISH_TOKENS) >= 2 or ({"kos", "gas"} <= words) or ({"adayam", "sahathika"} <= words):
        return "Sinhala"
    if len(words & _TANGLISH_TOKENS) >= 2:
        return "Tamil"
    return None


def _normalize_service_title(title: str, lang: str) -> str:
    """Keep service titles clean in the target language without mixed parenthetical translations."""
    clean = str(title or "").strip()
    if not clean:
        return clean
    if lang == "Sinhala" and re.search(r"[\u0D80-\u0DFF]", clean):
        # Strip trailing Latin-only parenthetical like "කොස් ගස් කැපීමේ බලපත්‍රය (Felling of Jak Trees)"
        stripped = re.sub(r"\s*\([A-Za-z0-9\s/&,.\-–—]+\)\s*$", "", clean).strip()
        if stripped and re.search(r"[\u0D80-\u0DFF]", stripped):
            clean = stripped
    elif lang == "Tamil" and re.search(r"[\u0B80-\u0BFF]", clean):
        stripped = re.sub(r"\s*\([A-Za-z0-9\s/&,.\-–—]+\)\s*$", "", clean).strip()
        if stripped and re.search(r"[\u0B80-\u0BFF]", stripped):
            clean = stripped
    elif lang == "English":
        # Strip Singlish/Tanglish parenthetical transliterations like "(Kos Gas Kapamine Permaluma)"
        low = clean.lower()
        if any(tok in low for tok in ("kos gas", "kapamine", "kapanna", "permaluma", "adayam", "wahana")):
            stripped = re.sub(r"\s*\([^)]*(?:kos|kap|adayam|wahana|gas)[^)]*\)\s*$", "", clean, flags=re.IGNORECASE).strip()
            if stripped:
                clean = stripped
    return clean


def analyze_citizen_request(
    user_text: str | None = None,
    audio_bytes: bytes | None = None,
    audio_mime_type: str = "audio/wav",
    preferred_language: str = "Auto",
    precomputed_transcript: str | None = None,
) -> dict[str, Any]:
    """
    Classify citizen intent and return grounded Sri Lankan legal rules,
    office sequence, and required document checklist as structured JSON.
    """
    if not (user_text and user_text.strip()) and not audio_bytes and not (precomputed_transcript and precomputed_transcript.strip()):
        raise ValueError("Please provide either a text question or a voice recording.")

    transcript = ""
    if precomputed_transcript is not None:
        transcript = precomputed_transcript.strip()
    elif audio_bytes:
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

    audio_sig = hashlib.sha256(audio_bytes).hexdigest()[:16] if audio_bytes else ""
    cache_key = f"v2|{preferred_language}|{combined_query.lower()}|{audio_sig}"
    if cache_key in _ANALYSIS_CACHE:
        cached = dict(_ANALYSIS_CACHE[cache_key])
        if transcript:
            cached["voice_transcript"] = transcript
        return cached

    client = _get_client()
    pdf_parts = _load_official_pdf_parts(client, user_text=combined_query)

    if preferred_language in ("Sinhala", "Tamil", "English"):
        effective_lang_mode = preferred_language
    else:
        effective_lang_mode = _infer_input_language_for_auto(combined_query) or "Auto"

    if effective_lang_mode == "Sinhala":
        lang_rule = (
            "MANDATORY OUTPUT LANGUAGE — SINHALA (සිංහල) ONLY: "
            "You MUST write `service_name`, `short_answer`, `short_answer_detail`, `not_allowed`, `what_to_do`, "
            "`law_summary`, `office_sequence`, `required_documents`, and `estimated_time` ENTIRELY in natural, everyday "
            "Sinhala Unicode script (සිංහල) — EVEN IF the user query or attached official PDFs are in English. "
            "Set `detected_language` to \"Sinhala\". "
            "NEVER return English sentences for Boundary Wall or any other service when Sinhala is requested. "
            "NEVER append English translations in parentheses to `service_name` (e.g., write \"කොස් ගස් කැපීමේ බලපත්‍රය\", NOT \"කොස් ගස් කැපීමේ බලපත්‍රය (Felling of Jak Trees)\")."
        )
    elif effective_lang_mode == "Tamil":
        lang_rule = (
            "MANDATORY OUTPUT LANGUAGE — TAMIL (தமிழ்) ONLY: "
            "You MUST write `service_name`, `short_answer`, `short_answer_detail`, `not_allowed`, `what_to_do`, "
            "`law_summary`, `office_sequence`, `required_documents`, and `estimated_time` ENTIRELY in natural, everyday "
            "Tamil Unicode script (தமிழ்) — EVEN IF the user query or attached official PDFs are in English. "
            "Set `detected_language` to \"Tamil\". "
            "NEVER leave `service_name` in English and NEVER append English translations in parentheses to `service_name` "
            "(e.g., write \"பலா மரம் வெட்டுவதற்கான அனுமதிப்பத்திரம்\", \"எல்லைச் சுவர் கட்டுமான விதிமுறைகள்\", \"வருமானச் சான்றிதழ் பெறுதல்\")."
        )
    elif effective_lang_mode == "English":
        lang_rule = (
            "MANDATORY OUTPUT LANGUAGE — CLEAN ENGLISH ONLY: "
            "Write `service_name`, `short_answer`, `short_answer_detail`, `not_allowed`, `what_to_do`, `law_summary`, "
            "`office_sequence`, `required_documents`, and `estimated_time` in clear, plain English. "
            "Set `detected_language` to \"English\". "
            "NEVER put Singlish or Tanglish phrases in `service_name` (for example, write \"Cutting of Jackfruit Trees\", NOT \"Cutting Jak Trees (Kos Gas Kapamine Permaluma)\")."
        )
    else:
        lang_rule = (
            "MANDATORY AUTO-LANGUAGE ROUTING RULE: "
            "Inspect the citizen's spoken or typed input language carefully (ignoring the language of attached official PDFs): "
            "(1) If the input is in Sinhala OR Singlish (Sinhala written in Latin letters), write ALL user-facing fields "
            "(`service_name`, `short_answer`, `short_answer_detail`, `not_allowed`, `what_to_do`, `law_summary`, "
            "`office_sequence`, `required_documents`, `estimated_time`) 100% in natural Sinhala Unicode script (සිංහල) "
            "with NO English parentheticals in `service_name`, and set `detected_language` to \"Sinhala\". "
            "(2) If the input is in Tamil OR Tanglish (Tamil written in Latin letters), write ALL user-facing fields "
            "100% in natural Tamil Unicode script (தமிழ்) with NO English parentheticals in `service_name`, and set `detected_language` to \"Tamil\". "
            "(3) In ALL other cases (English, etc.), write ALL user-facing fields in clean, plain English with NO Singlish/Tanglish words in `service_name` "
            "(e.g. \"Cutting of Jackfruit Trees\"), and set `detected_language` to \"English\"."
        )

    system_instruction = f"""
You are Serve Lanka, a zero-rejection Sri Lankan government preparation assistant for everyday citizens.
You understand Sinhala, Tamil, English, Singlish (Sinhala written in Latin script), and Tanglish (Tamil written in Latin script).

TOP PRIORITY LANGUAGE RULE:
{lang_rule}

CRITICAL GROUNDING & HONESTY RULES:
1. First check whether the citizen's request is covered by the attached official Sri Lankan PDFs:
   - UDA Planning & Development Regulations (`uda_regulations.pdf`): including the **Blind Wall rule (Section 57(2) / UDA Planning & Development Regulations)** — you CANNOT place windows, doors, or ventilation openings in a boundary/blind wall facing an adjoining neighbor's property without maintaining the required open setback / light-and-ventilation space (a blind wall on/near the boundary must be completely solid, and eaves/rainwater must not discharge onto the neighbor's land). Also covers setbacks and Development Permits.
   - Income Certificate guidelines & forms (Imbulpe DS / Thimbirigasyaya DS: GN recommendation first, then DS; proof of income such as Business Registration, 3 months tea leaf bills + land deed, or salary details).
   - Colombo Divisional Secretariat & Grama Niladhari Citizen Charter (50+ services including residency/character certificates, valuation certificates, NIC certification, business registration recommendations, birth/death/marriage certificates, timber transport permits, cutting jack trees, land licenses, etc.).
   - Felling of Trees (Control) Act (Cap 284 / No. 9 of 1951) AND Felling of Trees (Control) (Amendment) Act, No. 1 of 2000: Protected trees (Jak/Kos, Breadfruit, Female Palmyra) require a Divisional Secretary permit. ALWAYS cite the 2000 Amendment (Act No. 1 of 2000) penalty: fine of Rs. 5,000 to Rs. 50,000, or imprisonment of 6 months to 1 year, or both, plus forfeiture to the State.
   - National Identity Card (DRP) guidelines & fees (`nic_guidelines.pdf`), Business Name Registration (`business_registration_guidelines.pdf`), and Timber Transport Permits (`timber_transport_permit.pdf`).
   - Motor Vehicle Ownership Transfer (`dmt_vehicle_transfer_instructions.pdf`): Department of Motor Traffic (DMT) transfer rules using Form MTA 6 & MTA 8 — 14-day transfer deadline, Rs. 100/day late penalty, One-Day vs. Normal service at DMT/Divisional Secretariat, and required documents (MTA 6 & MTA 8, original CR book, valid Revenue Licence, Seller & Buyer NIC copies, and TIN requirement).
2. If the request IS covered by the attached PDFs:
   - Set `is_grounded_in_official_pdfs` = true.
   - Cite the exact Act, Section, Circular, or Citizen Charter item from the attached PDFs in `law_citation`.
   - For Boundary Wall / parapet wall / windows-facing-neighbor legal questions where no government form is needed, ALWAYS set `intent="law_only"`, `form_type="none"`, `form_template_id="generic"`, `office_sequence=[]`, and `required_documents=[]`, and clearly explain the UDA Section 57(2) Blind Wall rule in `law_summary`.
   - Whenever `intent="law_only"`, ALSO fill `short_answer` (a concise 5–10 word headline of the rule), `short_answer_detail` (one plain-language sentence explaining the rule for an everyday citizen), `not_allowed` (2–4 short plain items strictly prohibited by the regulation), and `what_to_do` (2–4 short plain items required to comply). Never invent distances, numbers, or rules that are not in the official text. For non-`law_only` intents, return empty strings/lists for those four fields.
   - For Income Certificate or counter-only GN/DS forms, set intent="docs_only" (or "both") and form_type="paper_only".
   - For Jackfruit/Kos tree felling permit or services with downloadable forms (NIC, Business Registration, Timber Transport, Vehicle Transfer MTA 6/8), set intent="both" (or "docs_only") and form_type="online_pdf".
   - Set `form_template_id` to `"nic_drp_1_7_8"` for NIC applications, `"timber_cutting_permit"` for Jack/Kos, Breadfruit, Female Palmyra, or Coconut tree felling permits, `"mta6_mta8"` for Motor Vehicle Ownership Transfer (MTA 6 / MTA 8), and `"generic"` for all other services.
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
                enum=["nic_drp_1_7_8", "timber_cutting_permit", "mta6_mta8", "generic"],
            ),
            "service_name": types.Schema(type=types.Type.STRING),
            "short_answer": types.Schema(type=types.Type.STRING),
            "short_answer_detail": types.Schema(type=types.Type.STRING),
            "not_allowed": types.Schema(
                type=types.Type.ARRAY,
                items=types.Schema(type=types.Type.STRING),
            ),
            "what_to_do": types.Schema(
                type=types.Type.ARRAY,
                items=types.Schema(type=types.Type.STRING),
            ),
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

    lang_reminder = (
        f"IMPORTANT: Respond 100% in {effective_lang_mode} script for EVERY user-facing field including `service_name` (no English parentheticals)."
        if effective_lang_mode in ("Sinhala", "Tamil")
        else (
            "IMPORTANT: Respond in clean English only (no Singlish/Tanglish terms in `service_name`)."
            if effective_lang_mode == "English"
            else "IMPORTANT: If the input is Sinhala or Singlish, respond 100% in Sinhala; if Tamil or Tanglish, respond 100% in Tamil; otherwise respond in clean English."
        )
    )
    contents: list[Any] = []
    contents.extend(pdf_parts)
    if audio_bytes:
        clean_mime = (audio_mime_type or "audio/wav").split(";")[0].strip() or "audio/wav"
        contents.append(types.Part.from_bytes(data=audio_bytes, mime_type=clean_mime))
        contents.append(
            "Analyze the citizen's attached voice recording against the attached official Sri Lankan documents. "
            "Use the voice recording itself as the primary source of truth—especially for casual, fast, or "
            "code-switched English/Sinhala/Tamil words (such as 'passport', 'NIC', 'deed', etc.) that the "
            "draft transcript below may have missed or misheard. Return structured JSON matching the schema.\n"
            f"{lang_reminder}\n\n"
            f"Draft transcript (for reference): {combined_query}"
        )
    else:
        contents.append(
            "Analyze the citizen's request below against the attached official Sri Lankan documents. "
            "Return structured JSON matching the schema.\n"
            f"{lang_reminder}\n\n"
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
    raw_det = str(result.get("detected_language") or "").strip().lower()
    if effective_lang_mode in ("Sinhala", "Tamil", "English"):
        final_lang = effective_lang_mode
    elif "sinhala" in raw_det or "singlish" in raw_det:
        final_lang = "Sinhala"
    elif "tamil" in raw_det or "tanglish" in raw_det:
        final_lang = "Tamil"
    else:
        final_lang = "English"
    result["detected_language"] = final_lang
    result["service_name"] = _normalize_service_title(result.get("service_name", ""), final_lang)
    if len(_ANALYSIS_CACHE) >= 64:
        _ANALYSIS_CACHE.clear()
    _ANALYSIS_CACHE[cache_key] = dict(result)
    # Persist ONLY text-only public law/guidance queries to disk (never audio or citizen docs)
    if not audio_bytes:
        text_only_cache = {k: v for k, v in _ANALYSIS_CACHE.items() if k.endswith("|")}
        _save_json_cache(ANALYSIS_CACHE_FILE, text_only_cache)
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
    today_str = datetime.date.today().strftime("%Y-%m-%d")

    lang_norm = (user_language or "English").strip().lower()
    if "sinhala" in lang_norm or "singlish" in lang_norm:
        effective_lang = "Sinhala"
    elif "tamil" in lang_norm or "tanglish" in lang_norm:
        effective_lang = "Tamil"
    else:
        effective_lang = "English"

    checklist_text = "\n".join(f"- {doc}" for doc in required_documents_list) or "- General supporting document"

    prompt = f"""
You are a strict Sri Lankan government counter-clerk document verifier helping a citizen avoid rejection.
Service: {service_name or "Sri Lankan Government Service"}
TODAY'S DATE: {today_str}
Output language: {effective_lang}

Required documents checklist:
{checklist_text}

STRICT COUNTER-CLERK VERIFICATION RULES:
1. **Strict Recency Check:** Always compare dates on bank statements, utility bills, or reports against TODAY'S DATE: {today_str}. If a requirement asks for the "immediately preceding 3 months" (or last 3 months) and the statement period ended more than 30 days before {today_str}, mark the document invalid and explain the exact outdated period vs. the required recent months in `status_reason` and `missing_elements`.
2. **Strict Visual Stamp & Signature Check:** Never mark a document valid just because it has printed text saying "Certified True Copy" or "Grama Niladhari Certification". Visually inspect the space below/around that label. If there is NO visible rubber stamp, official seal, or handwritten signature (i.e., the certification area is blank/empty), mark the document invalid and advise the citizen to get it certified by the Grama Niladhari before visiting the Divisional Secretariat.
3. **PDPA Redaction Exception:** Ignore solid black rectangular redaction bars over NIC numbers, phone numbers, account numbers, or names—those are intentional local PDPA privacy masks and must NOT cause rejection or be treated as missing information, damage, or tampering.
4. **Citizen-Friendly Wording & Consistent Language:**
   - Write `document_type`, `status_reason`, and ALL items in `missing_elements` in ONE consistent language: **{effective_lang}**. Never mix Singlish and English across fields.
   - Write `status_reason` and `missing_elements` for an everyday citizen. NEVER mention internal field names or code values like `is_valid`, `false`, `true`, or `JSON`.

Perform THREE steps on this redacted document image:
1. READ FIRST (CRITICAL FOR SINHALA & TAMIL DOCUMENTS):
   - Set `detected_document_language` to `"English"`, `"Sinhala"`, `"Tamil"`, or `"Bilingual / Mixed"`.
   - If the document contains Sinhala or Tamil script (printed or handwritten), carefully inspect every Sinhala vowel sign (pilla, kombuwa, ispilla, papilla, hal kirima) and Tamil vowel marker BEFORE filling any English field. Write the key field labels and verbatim text you read into `ocr_reading_notes` (keep it concise, 1–5 lines, never repeat redacted black bars). For pure English documents, `ocr_reading_notes` can be `""`.
   - Use this Sri Lankan Sinhala & Tamil label glossary when reading local documents:
     * සම්පූර්ණ නම / නම / අයදුම්කරුගේ නම / முழுப் பெயர் -> `full_name`, `family_name`, `given_name`, `surname`
     * ස්ත්‍රී / පුරුෂ භාවය (පුරුෂ = "Male", ස්ත්‍රී = "Female"; ஆண் = "Male", பெண் = "Female") -> `sex`
     * විවාහක / අවිවාහක භාවය (අවිවාහක = "Single", විවාහක = "Married", වැන්දඹු = "Widowed", දික්කසාද = "Divorced") -> `civil_status`
     * උපන් දිනය / பிறந்த திகதி -> `dob_yyyymmdd` (strictly 8 digits YYYYMMDD, e.g. 1995.05.14 or 14/05/1995 -> "19950514")
     * උපන් ස්ථානය / பிறந்த இடம் -> `place_of_birth`
     * රැකියාව / தொழில் -> `occupation`
     * ලිපිනය / ස්ථිර ලිපිනය / முகவரி -> `house_no`, `street`, `city`, `postal_code`, `district`, `transferee_address`
     * ප්‍රාදේශීය ලේකම් කොට්ඨාසය / ප්‍රා.ලේ. කොට්ඨාසය / பிரதேச செயலகம் -> `ds_division` and `divisional_secretariat`
     * ග්‍රාම නිලධාරී වසම / ග්‍රා.නි. වසම / கிராம அலுவலர் பிரிவு -> `gn_division`
     * දිස්ත්‍රික්කය / மாவட்டம் -> `district` (and `transferee_district` if buyer NIC)
     * ඔප්පු අංකය / දිනය -> `deed_no_date`
     * අයිතිය (සින්නක්කර = "Freehold (Sinnakkara)", හවුල් = "Shared (Hawul)", ස්වර්ණභූමි/ජයභූමි = "Swarnabhoomi / Jayabhoomi") -> `ownership_type`
     * ඉඩමේ නම -> `land_name`
     * ප්‍රමාණය (අක්කර / රූඩ් / පර්චස්) -> `extent_acres`, `extent_roods`, `extent_perches`
     * පිඹුරු අංකය / මැනුම් සැලැස්ම -> `plan_no_date`; කැබැලි අංකය / කොටස -> `lot_no`
     * මායිම් — උතුර / දකුණ / නැගෙනහිර / බටහිර -> `boundary_north`, `boundary_south`, `boundary_east`, `boundary_west`
     * වාහන අංකය / ලියාපදිංචි අංකය -> `vehicle_no`; ලියාපදිංචි අයිතිකරු -> `transferor_name`
   - Transliteration rules for Sinhala/Tamil -> English form fields:
     * If English text is already printed beside the Sinhala/Tamil text, ALWAYS copy the exact printed English spelling.
     * Otherwise, use standard Sri Lankan English place/administrative spellings (e.g., කොළඹ -> Colombo, මහනුවර -> Kandy, ගාල්ල -> Galle, ගම්පහ -> Gampaha, කළුතර -> Kalutara, මාතර -> Matara, කුරුණෑගල -> Kurunegala, රත්නපුර -> Ratnapura, අනුරාධපුර -> Anuradhapura, කඩුවෙල -> Kaduwela, මහරගම -> Maharagama, දෙහිවල -> Dehiwala, පාර -> Road, මාවත -> Mawatha, පටුමග -> Lane).
     * For Sinhala personal names & initials, transliterate faithfully syllable-by-syllable (e.g. කේ. ඒ. කමල් පෙරේරා -> K. A. Kamal Perera). Never invent, shorten, or guess unreadable letters.
     * Add the exact field key name (e.g. `"full_name"`, `"street"`, `"land_name"`, `"gn_division"`) to `low_confidence_fields` whenever a value was handwritten, blurry, faded, or transliterated from Sinhala/Tamil so the citizen knows to double-check its spelling before printing.

2. VERIFY: Identify the document type, enforce Rules 1–3 strictly to set `is_valid` (true only if it passes all checks), and list any missing official elements or recency failures.
3. EXTRACT NON-ID FIELDS (in clean English block text — copying printed English where present, otherwise accurately transliterated from Sinhala/Tamil) to auto-fill the citizen's official government application form:
   - full_name (applicant/person's full name as written, e.g. "K. A. Kamal Perera", if shown; else "")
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
   - vehicle_no (Vehicle Registration No if shown, e.g. "WP CAB-4521"; else "")
   - transferor_name (Current Registered Owner / Seller name if shown on CR or Revenue Licence; else "")
   - transferor_address (Transferor/Seller residential address if shown on CR; else "")
   - transferee_name (Buyer name if shown on Buyer NIC; else "")
   - transferee_address (Buyer full residential address if shown on Buyer NIC; else "")
   - transferee_city (Buyer city/town extracted from address, e.g. "Malabe"; else "")
   - transferee_district (Buyer residential district shown on Buyer NIC, e.g. "Colombo"; else "")
   - vehicle_purpose ("Private" or "Commercial" if shown on CR or Revenue Licence; else "")
   - licensing_authority (Licensing Authority / Province / District shown on CR or Revenue Licence; else "")
   - divisional_secretariat (Divisional Secretariat shown on NIC or Revenue Licence, e.g. "Kaduwela DS"; else "")
   - date_of_transfer (Date of transfer in YYYY-MM-DD if shown, else "{today_str}" when processing vehicle transfer documents, else "")
   - deed_no_date (Land Deed number and/or date if shown on a Land Deed, e.g. "No. 4521"; else "")
   - ownership_type ("Freehold (Sinnakkara)", "Shared (Hawul)", or "Swarnabhoomi / Jayabhoomi" if shown on a Land Deed; else "")
   - land_name (Name of the land / property if shown on a Land Deed or Survey Plan; else "")
   - extent_acres (Acres number if shown on a Land Deed or Survey Plan; else "")
   - extent_roods (Roods number if shown on a Land Deed or Survey Plan; else "")
   - extent_perches (Perches number if shown on a Land Deed or Survey Plan, e.g. "15.5"; else "")
   - plan_no_date (Survey Plan number and/or date if shown, e.g. "Plan No. 1184"; else "")
   - lot_no (Lot number if shown on a Land Deed or Survey Plan, e.g. "Lot 12"; else "")
   - boundary_north (North boundary if shown on a Land Deed or Survey Plan; else "")
   - boundary_south (South boundary if shown on a Land Deed or Survey Plan; else "")
   - boundary_east (East boundary if shown on a Land Deed or Survey Plan; else "")
   - boundary_west (West boundary if shown on a Land Deed or Survey Plan; else "")
Leave any field as an empty string "" if it is not clearly visible on the document. NEVER guess or invent values.

Return ONLY valid JSON matching the schema.
""".strip()

    extracted_fields_schema = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "full_name": types.Schema(type=types.Type.STRING),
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
            "vehicle_no": types.Schema(type=types.Type.STRING),
            "transferor_name": types.Schema(type=types.Type.STRING),
            "transferor_address": types.Schema(type=types.Type.STRING),
            "transferee_name": types.Schema(type=types.Type.STRING),
            "transferee_address": types.Schema(type=types.Type.STRING),
            "transferee_city": types.Schema(type=types.Type.STRING),
            "transferee_district": types.Schema(type=types.Type.STRING),
            "vehicle_purpose": types.Schema(type=types.Type.STRING),
            "licensing_authority": types.Schema(type=types.Type.STRING),
            "divisional_secretariat": types.Schema(type=types.Type.STRING),
            "date_of_transfer": types.Schema(type=types.Type.STRING),
            "deed_no_date": types.Schema(type=types.Type.STRING),
            "ownership_type": types.Schema(type=types.Type.STRING),
            "land_name": types.Schema(type=types.Type.STRING),
            "extent_acres": types.Schema(type=types.Type.STRING),
            "extent_roods": types.Schema(type=types.Type.STRING),
            "extent_perches": types.Schema(type=types.Type.STRING),
            "plan_no_date": types.Schema(type=types.Type.STRING),
            "lot_no": types.Schema(type=types.Type.STRING),
            "boundary_north": types.Schema(type=types.Type.STRING),
            "boundary_south": types.Schema(type=types.Type.STRING),
            "boundary_east": types.Schema(type=types.Type.STRING),
            "boundary_west": types.Schema(type=types.Type.STRING),
        },
        required=[
            "full_name",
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
            "vehicle_no",
            "transferor_name",
            "transferor_address",
            "transferee_name",
            "transferee_address",
            "transferee_city",
            "transferee_district",
            "vehicle_purpose",
            "licensing_authority",
            "divisional_secretariat",
            "date_of_transfer",
            "deed_no_date",
            "ownership_type",
            "land_name",
            "extent_acres",
            "extent_roods",
            "extent_perches",
            "plan_no_date",
            "lot_no",
            "boundary_north",
            "boundary_south",
            "boundary_east",
            "boundary_west",
        ],
    )

    response_schema = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "detected_document_language": types.Schema(
                type=types.Type.STRING,
                enum=["English", "Sinhala", "Tamil", "Bilingual / Mixed"],
            ),
            "ocr_reading_notes": types.Schema(type=types.Type.STRING),
            "document_type": types.Schema(type=types.Type.STRING),
            "is_valid": types.Schema(type=types.Type.BOOLEAN),
            "missing_items_or_warnings": types.Schema(
                type=types.Type.ARRAY,
                items=types.Schema(type=types.Type.STRING),
            ),
            "summary": types.Schema(type=types.Type.STRING),
            "extracted_fields": extracted_fields_schema,
            "low_confidence_fields": types.Schema(
                type=types.Type.ARRAY,
                items=types.Schema(type=types.Type.STRING),
            ),
        },
        required=[
            "detected_document_language",
            "ocr_reading_notes",
            "document_type",
            "is_valid",
            "missing_items_or_warnings",
            "summary",
            "extracted_fields",
            "low_confidence_fields",
        ],
    )

    lean_image_bytes = _shrink_image_for_vision(redacted_image_bytes)
    response = _generate_with_retry_and_fallback(
        client=client,
        contents=[
            prompt,
            types.Part.from_bytes(
                data=lean_image_bytes,
                mime_type="image/jpeg",
            ),
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=response_schema,
            temperature=0.0,
        ),
        prefer_high_accuracy=True,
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
3. For each box, set `mapped_field` to the matching semantic field key so the citizen's device can privately fill in known details locally without sending PII to the cloud:
   - Use one of: `"full_name"`, `"first_name"`, `"middle_name"`, `"last_name"`, `"nic"`, `"phone"`, `"email"`, `"dob"`, `"sex"`, `"civil_status"`, `"occupation"`, `"address_line_1"`, `"address_line_2"`, `"full_address"`, `"city"`, `"postal_code"`, `"district"`, `"ds_division"`, `"gn_division"`, `"deed_no_date"`, `"plan_no_date"`, `"lot_no"`, `"vehicle_no"`, or `"none"`.
   - Recognize Sinhala, Tamil, and bilingual labels accurately (for example: සම්පූර්ණ නම / නම / முழுப் பெயர் -> `"full_name"`; මුල් නම -> `"first_name"`; වාසගම -> `"last_name"`; ජාතික හැඳුනුම්පත් අංකය / ජා.හැ.අංකය / தேசிய அடையாள அட்டை -> `"nic"`; දුරකථන / ජංගම අංකය / தொலைபேசி -> `"phone"`; උපන් දිනය / பிறந்த திகதி -> `"dob"`; ස්ත්‍රී/පුරුෂ භාවය / பால் -> `"sex"`; විවාහක/අවිවාහක -> `"civil_status"`; රැකියාව / தொழில் -> `"occupation"`; ලිපිනය / ස්ථිර ලිපිනය / முகவரி -> `"full_address"` or `"address_line_1"`; නගරය / ගම -> `"city"`; දිස්ත්‍රික්කය / மாவட்டம் -> `"district"`; ප්‍රාදේශීය ලේකම් කොට්ඨාසය / ප්‍රා.ලේ. කොට්ඨාසය / பிரதேச செயலகம் -> `"ds_division"`; ග්‍රාම නිලධාරී වසම / ග්‍රා.නි. වසම / கிராம அலுவலர் பிரிவு -> `"gn_division"`; ඔප්පු අංකය -> `"deed_no_date"`; පිඹුරු අංකය -> `"plan_no_date"`; වාහන අංකය -> `"vehicle_no"`).
   - Always use `"none"` for office-use boxes or fields that do not correspond to one of those keys (such as Title/Mr/Mrs, Rural/Urban, signatures, or income amounts).
4. Clearly flag any boxes or sections that must be left blank ("For Office Use Only" / "Grama Niladhari Recommendation" / "Divisional Secretary Approval").
5. Add 2-3 short practical tips (e.g., use black/blue pen, bring originals for verification).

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
                        "mapped_field": types.Schema(
                            type=types.Type.STRING,
                            enum=[
                                "none",
                                "full_name",
                                "first_name",
                                "middle_name",
                                "last_name",
                                "nic",
                                "phone",
                                "email",
                                "dob",
                                "sex",
                                "civil_status",
                                "occupation",
                                "address_line_1",
                                "address_line_2",
                                "full_address",
                                "city",
                                "postal_code",
                                "district",
                                "ds_division",
                                "gn_division",
                                "deed_no_date",
                                "plan_no_date",
                                "lot_no",
                                "vehicle_no",
                            ],
                        ),
                    },
                    required=["box_number", "field_label", "what_to_write", "leave_blank", "mapped_field"],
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
            temperature=0.0,
        ),
        prefer_high_accuracy=True,
    )

    return _parse_json_response(response.text)
