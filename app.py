"""
SahanaGov — Zero-Rejection Government Preparation Assistant
DevFest Sri Lanka 2026 (Track 1: Government Digitalisation)
100% Citizen-Only | Hybrid Local + Cloud AI | Zero-Retention Privacy (PDPA 2027 Aligned)
"""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import datetime
import json
from typing import Any

import streamlit as st
from streamlit_local_storage import LocalStorage

from ai_engine import (
    analyze_citizen_request,
    generate_paper_form_guide,
    get_loaded_pdf_names,
    transcribe_citizen_audio,
    verify_redacted_document,
)
from pdf_generator import (
    FORM_TEMPLATES,
    fill_mta6_mta8_pdf,
    fill_nic_drp_form_pdf,
    fill_timber_cutting_permit_pdf,
    generate_application_pdf,
    get_official_form_path,
)
from pii_scrubber import (
    get_upload_page_count,
    redact_pii_locally,
    render_upload_to_jpeg_bytes,
)

LOCAL_STORAGE_KEY = "sahanagov_saved_case"
LANGUAGE_OPTIONS = ["Auto", "English", "Sinhala", "Tamil"]

_RAW_MIC_HTML = """
<div class="mic-bar">
  <button id="btn-start" type="button" class="mic-btn primary">🎙️ Speak (Raw Mic — No Cutouts)</button>
  <button id="btn-send" type="button" class="mic-btn send" hidden>⏹️ Send Voice</button>
  <button id="btn-cancel" type="button" class="mic-btn cancel" hidden>✕ Cancel</button>
  <span id="mic-status" class="mic-status">Best for casual Sinhala, Tamil, or mixed speech</span>
</div>
"""

_RAW_MIC_CSS = """
.mic-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding: 10px 14px;
  border-radius: 12px;
  background: rgba(148, 163, 184, 0.08);
  border: 1px solid rgba(148, 163, 184, 0.22);
  margin: 8px 0 12px 0;
  font-family: Inter, -apple-system, BlinkMacSystemFont, sans-serif;
}
.mic-btn {
  border: none;
  border-radius: 8px;
  padding: 8px 14px;
  font-size: 0.88rem;
  font-weight: 600;
  cursor: pointer;
  transition: opacity 0.15s ease;
}
.mic-btn:hover { opacity: 0.9; }
.mic-btn.primary { background: #0284c7; color: #ffffff; }
.mic-btn.send { background: #dc2626; color: #ffffff; }
.mic-btn.cancel { background: rgba(148, 163, 184, 0.22); color: inherit; }
.mic-btn[hidden] { display: none; }
.mic-status {
  font-size: 0.82rem;
  opacity: 0.82;
}
"""

_RAW_MIC_JS = """
export default function(component) {
  const { parentElement, setTriggerValue } = component;
  const startBtn = parentElement.querySelector('#btn-start');
  const sendBtn = parentElement.querySelector('#btn-send');
  const cancelBtn = parentElement.querySelector('#btn-cancel');
  const statusEl = parentElement.querySelector('#mic-status');
  if (!startBtn || startBtn.dataset.bound === '1') return;
  startBtn.dataset.bound = '1';

  let recorder = null;
  let stream = null;
  let chunks = [];
  let timer = null;
  let seconds = 0;

  const stopTracks = () => {
    if (timer) { clearInterval(timer); timer = null; }
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      stream = null;
    }
  };

  const resetUI = (msg) => {
    startBtn.hidden = false;
    sendBtn.hidden = true;
    cancelBtn.hidden = true;
    statusEl.textContent = msg || 'Best for casual Sinhala, Tamil, or mixed speech';
  };

  startBtn.onclick = async () => {
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          noiseSuppression: false,
          echoCancellation: false,
          autoGainControl: false
        }
      });
      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : (MediaRecorder.isTypeSupported('audio/webm') ? 'audio/webm' : '');
      recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      chunks = [];
      recorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) chunks.push(e.data);
      };
      recorder.start(250);
      seconds = 0;
      startBtn.hidden = true;
      sendBtn.hidden = false;
      cancelBtn.hidden = false;
      statusEl.textContent = '🔴 Recording (00:00) — speak naturally...';
      timer = setInterval(() => {
        seconds += 1;
        const mm = String(Math.floor(seconds / 60)).padStart(2, '0');
        const ss = String(seconds % 60).padStart(2, '0');
        statusEl.textContent = `🔴 Recording (${mm}:${ss}) — speak naturally...`;
      }, 1000);
    } catch (err) {
      stopTracks();
      resetUI('⚠️ Mic permission denied or unavailable.');
    }
  };

  sendBtn.onclick = () => {
    if (!recorder || recorder.state === 'inactive') return;
    sendBtn.disabled = true;
    statusEl.textContent = 'Sending audio...';
    recorder.onstop = () => {
      const actualMime = recorder.mimeType || 'audio/webm';
      const blob = new Blob(chunks, { type: actualMime });
      stopTracks();
      const reader = new FileReader();
      reader.onloadend = () => {
        sendBtn.disabled = false;
        resetUI('Best for casual Sinhala, Tamil, or mixed speech');
        setTriggerValue('audio_payload', { dataUrl: reader.result, mime: actualMime });
      };
      reader.readAsDataURL(blob);
    };
    recorder.stop();
  };

  cancelBtn.onclick = () => {
    if (recorder && recorder.state !== 'inactive') {
      recorder.onstop = () => {};
      recorder.stop();
    }
    chunks = [];
    stopTracks();
    resetUI('Cancelled — tap Speak to try again');
  };
}
"""

_RAW_MIC_COMPONENT = st.components.v2.component(
    "sahanagov_raw_mic",
    html=_RAW_MIC_HTML,
    css=_RAW_MIC_CSS,
    js=_RAW_MIC_JS,
)

st.set_page_config(
    page_title="SahanaGov — Zero-Rejection Government Assistant",
    page_icon="🏛️",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# Civic-tech design system: calm, trustworthy, dark & light mode native,
# consistent rounded corners, subtle translucent surfaces, clear hierarchy
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }
    .block-container {
        padding-top: 2rem;
        padding-bottom: 5rem;
        max-width: 780px;
    }

    /* Hero Header */
    .hero-wrap {
        padding: 18px 22px;
        border-radius: 14px;
        background: linear-gradient(135deg, rgba(15, 44, 89, 0.22), rgba(2, 132, 199, 0.10));
        border: 1px solid rgba(148, 163, 184, 0.22);
        margin-bottom: 1.25rem;
    }
    .hero-top {
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 8px;
        margin-bottom: 6px;
    }
    .hero-title {
        font-size: 1.75rem;
        font-weight: 700;
        letter-spacing: -0.02em;
        margin: 0;
        line-height: 1.2;
    }
    .hero-sub {
        font-size: 0.94rem;
        opacity: 0.82;
        margin: 4px 0 10px 0;
        line-height: 1.45;
    }
    .trust-row {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        align-items: center;
    }
    .trust-pill {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        font-size: 0.75rem;
        font-weight: 600;
        letter-spacing: 0.03em;
        padding: 4px 10px;
        border-radius: 999px;
        background: rgba(16, 185, 129, 0.14);
        color: #34d399;
        border: 1px solid rgba(16, 185, 129, 0.30);
    }
    .notice-pill {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        font-size: 0.75rem;
        font-weight: 500;
        padding: 4px 10px;
        border-radius: 999px;
        background: rgba(148, 163, 184, 0.12);
        border: 1px solid rgba(148, 163, 184, 0.22);
        opacity: 0.88;
    }

    /* Section Micro-Labels */
    .micro-label {
        font-size: 0.72rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        opacity: 0.65;
        margin-bottom: 6px;
    }

    /* Adaptive Surface Cards (Dark & Light Mode Safe) */
    .law-card {
        border-radius: 12px;
        padding: 18px 20px;
        margin-bottom: 1rem;
        background: rgba(245, 158, 11, 0.09);
        border: 1px solid rgba(245, 158, 11, 0.30);
        border-left: 4px solid #f59e0b;
    }
    .law-card h4, .docs-card h4 {
        margin: 0 0 8px 0;
        font-size: 1.05rem;
        font-weight: 600;
    }
    .law-card p {
        margin: 0 0 8px 0;
        line-height: 1.55;
        font-size: 0.94rem;
    }
    .citation-box {
        font-size: 0.84rem;
        padding: 8px 12px;
        border-radius: 8px;
        background: rgba(245, 158, 11, 0.10);
        border: 1px solid rgba(245, 158, 11, 0.22);
        margin-top: 8px;
    }
    .docs-card {
        border-radius: 12px;
        padding: 18px 20px;
        margin-bottom: 1rem;
        background: rgba(14, 165, 233, 0.08);
        border: 1px solid rgba(14, 165, 233, 0.26);
        border-left: 4px solid #0ea5e9;
    }

    /* Office Sequence Stepper */
    .step-item {
        display: flex;
        align-items: flex-start;
        gap: 12px;
        margin-bottom: 10px;
        line-height: 1.45;
        font-size: 0.93rem;
    }
    .step-num {
        flex-shrink: 0;
        width: 24px;
        height: 24px;
        border-radius: 999px;
        background: rgba(14, 165, 233, 0.20);
        border: 1px solid rgba(14, 165, 233, 0.45);
        display: inline-flex;
        align-items: center;
        justify-content: center;
        font-size: 0.78rem;
        font-weight: 700;
    }

    /* PDPA Privacy Badge */
    .pdpa-badge {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background: rgba(16, 185, 129, 0.15);
        color: #34d399;
        border: 1px solid rgba(16, 185, 129, 0.35);
        padding: 5px 12px;
        border-radius: 999px;
        font-size: 0.80rem;
        font-weight: 600;
        margin-bottom: 0.6rem;
    }

    div.stButton > button, div.stDownloadButton > button {
        border-radius: 10px !important;
        font-weight: 500 !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _init_session_state() -> None:
    defaults: dict[str, Any] = {
        "case_data": None,
        "user_query": "",
        "preferred_language": "Auto",
        "last_audio_bytes": None,
        "last_audio_mime": "audio/wav",
        "checked_docs": {},
        "ai_verified_doc_indices": [],
        "verified_docs": [],
        "local_pii_ram": {
            "nics": [],
            "phones": [],
            "names": [],
            "accounts": [],
            "transferor_nic": "",
            "transferee_nic": "",
            "transferor_name": "",
            "transferee_name": "",
        },
        "extracted_fields": {},
        "pending_redacted_docs": [],
        "paper_form_guide": None,
        "generated_pdf_bytes": None,
        "session_cleared_msg": False,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def _clear_all_session_data(local_storage: LocalStorage) -> None:
    for key in list(st.session_state.keys()):
        if key != "session_cleared_msg":
            del st.session_state[key]
    local_storage.deleteItem(LOCAL_STORAGE_KEY)
    st.session_state["session_cleared_msg"] = True


def _run_analysis(
    user_text: str | None = None,
    audio_bytes: bytes | None = None,
    audio_mime: str = "audio/wav",
) -> None:
    pref_lang = st.session_state.get("preferred_language", "Auto")
    live_box = st.empty()
    if audio_bytes:
        with live_box.container():
            st.audio(audio_bytes, format=audio_mime)
            transcript_slot = st.empty()
            transcript_slot.info("🎙️ **Listening and transcribing your voice recording...**")
            st.button(
                "⏹️ Stop & Re-record",
                key="stop_during_analysis",
                help="Wrong transcription? Click to cancel and try again.",
            )

    with st.status("Preparing your personalized guidance...", expanded=True) as status:
        try:
            transcript: str | None = None
            if audio_bytes:
                st.write("🎙️ Transcribing your voice recording...")
                transcript = transcribe_citizen_audio(
                    audio_bytes=audio_bytes,
                    audio_mime_type=audio_mime,
                )
                if transcript:
                    transcript_slot.info(f"🎙️ **Heard from voice:** {transcript}")
                else:
                    transcript_slot.warning("🎙️ Could not detect clear speech in the recording.")

            st.write("📚 Checking official Sri Lankan Acts, circulars, and Citizen Charters...")
            result = analyze_citizen_request(
                user_text=user_text,
                audio_bytes=audio_bytes,
                audio_mime_type=audio_mime,
                preferred_language=pref_lang,
                precomputed_transcript=transcript,
            )
            st.write("📋 Building your office sequence and readiness checklist...")
            st.session_state["user_query"] = (user_text or "").strip() or result.get("voice_transcript", "")
            st.session_state["last_audio_bytes"] = audio_bytes
            st.session_state["last_audio_mime"] = audio_mime
            st.session_state["case_data"] = result
            st.session_state["checked_docs"] = {}
            st.session_state["ai_verified_doc_indices"] = []
            for k in list(st.session_state.keys()):
                if k.startswith("chk_doc_"):
                    del st.session_state[k]
            st.session_state["verified_docs"] = []
            st.session_state["extracted_fields"] = {}
            st.session_state["pending_redacted_docs"] = []
            st.session_state["paper_form_guide"] = None
            st.session_state["generated_pdf_bytes"] = None
            st.session_state["active_tab"] = None
            live_box.empty()
            status.update(label="Guidance ready!", state="complete", expanded=False)
        except Exception as exc:
            status.update(label="Could not complete analysis", state="error", expanded=True)
            st.error(f"Could not analyze your request: {exc}")


def _auto_tick_matching_doc(verified_doc_type: str, required_docs: list[str]) -> None:
    """Automatically check off a matching checklist item when Gemini Vision passes a document."""
    doc_lower = verified_doc_type.lower()
    words = {w for w in doc_lower.replace("/", " ").split() if len(w) > 3}
    for idx, req in enumerate(required_docs):
        req_lower = req.lower()
        if any(w in req_lower for w in words):
            key_str = str(idx)
            st.session_state["checked_docs"][key_str] = True
            st.session_state[f"chk_doc_{idx}"] = True
            verified_indices = st.session_state.setdefault("ai_verified_doc_indices", [])
            if key_str not in verified_indices:
                verified_indices.append(key_str)
            break


def _build_whatsapp_checklist_text(case_data: dict[str, Any], checked_map: dict[str, bool]) -> str:
    service = case_data.get("service_name", "Government Service")
    steps = case_data.get("office_sequence") or []
    docs = case_data.get("required_documents") or []
    est = case_data.get("estimated_time", "")

    lines = [f"SahanaGov Checklist — {service}"]
    if est:
        lines.append(f"Estimated Time: {est}")
    if steps:
        lines.append("\nOffice Order:")
        for i, s in enumerate(steps, 1):
            lines.append(f"{i}. {s}")
    if docs:
        lines.append("\nDocuments to Bring:")
        for idx, d in enumerate(docs):
            mark = "[x]" if checked_map.get(str(idx)) else "[ ]"
            lines.append(f"{mark} {d}")
    return "\n".join(lines)


_init_session_state()
local_storage = LocalStorage()

# Sidebar: Grounded Sources & One-Tap Privacy Wipe
with st.sidebar:
    st.subheader("🛡️ Privacy & Sources")
    st.caption(
        "Zero-Retention Architecture: Uploaded photos and PDFs are scrubbed locally in RAM "
        "and never stored on any server. Saved cases stay strictly in your own browser."
    )
    loaded_pdfs = get_loaded_pdf_names()
    if loaded_pdfs:
        st.markdown(f"**Official PDFs Loaded ({len(loaded_pdfs)})**")
        for pdf_name in loaded_pdfs:
            st.write(f"• `{pdf_name}`")
    else:
        st.warning("No PDFs found in `official_pdfs/`.")

    st.divider()
    if st.button("🗑️ Wipe Session & Saved Data", type="primary", use_container_width=True, key="sidebar_clear"):
        _clear_all_session_data(local_storage)
        st.rerun()

# Clean Civic Hero Header
st.markdown(
    """
    <div class="hero-wrap">
        <div class="hero-top">
            <h1 class="hero-title">🏛️ SahanaGov</h1>
            <span class="trust-pill">🛡️ PDPA 2027 Zero-Retention</span>
        </div>
        <p class="hero-sub">
            Zero-Rejection Government Preparation Assistant for Sri Lanka — check laws, office order,
            and verify documents at home before visiting the counter.
        </p>
        <div class="trust-row">
            <span class="notice-pill">📄 Grounded in 9 official Sri Lankan circulars — not formal legal advice</span>
            <span class="notice-pill">🗣️ Sinhala · Tamil · English · Singlish</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

if st.session_state.get("session_cleared_msg"):
    st.success("All temporary session data and browser-saved progress have been wiped.")
    st.session_state["session_cleared_msg"] = False

# Module 6: Browser localStorage Resume Banner
saved_raw = local_storage.getItem(LOCAL_STORAGE_KEY)
if saved_raw and st.session_state["case_data"] is None:
    try:
        saved_payload = json.loads(saved_raw) if isinstance(saved_raw, str) else saved_raw
        saved_service = saved_payload.get("case_data", {}).get("service_name", "Saved Case")
        col_msg, col_btn = st.columns([3, 1.3])
        with col_msg:
            st.info(f"Welcome back! Resume your saved case on this device: **{saved_service}**")
        with col_btn:
            if st.button("Resume Case", type="primary", use_container_width=True):
                st.session_state["case_data"] = saved_payload.get("case_data")
                st.session_state["user_query"] = saved_payload.get("user_query", "")
                st.session_state["verified_docs"] = saved_payload.get("verified_docs", [])
                st.session_state["checked_docs"] = saved_payload.get("checked_docs", {})
                if saved_payload.get("preferred_language") in LANGUAGE_OPTIONS:
                    st.session_state["preferred_language"] = saved_payload["preferred_language"]
                st.rerun()
    except Exception:
        pass

# Feature 1: Output Language Switcher + Quick-Start Scenario Presets
top_label_col, lang_col = st.columns([2.2, 1.2])
with top_label_col:
    st.markdown(
        '<div class="micro-label" style="padding-top:10px;">Quick Demo Scenarios — or ask anything below</div>',
        unsafe_allow_html=True,
    )
with lang_col:
    selected_lang = st.selectbox(
        "Output Language",
        options=LANGUAGE_OPTIONS,
        index=LANGUAGE_OPTIONS.index(st.session_state.get("preferred_language", "Auto")),
        label_visibility="collapsed",
        help="Choose the language for your cards, checklist, and guides (Auto matches your input).",
    )
    st.session_state["preferred_language"] = selected_lang

demo_cols = st.columns(4)
if demo_cols[0].button("🧱 Boundary Wall Rule", use_container_width=True, help="UDA Section 57(2) Blind Wall law check"):
    _run_analysis(user_text="Can I build a boundary wall with windows facing my neighbor?")
if demo_cols[1].button("🏪 Income Certificate", use_container_width=True, help="Paper-only GN → DS workflow"):
    _run_analysis(user_text="I run a small shop and need an income certificate from the Divisional Secretariat.")
if demo_cols[2].button("🌳 Jackfruit Trees", use_container_width=True, help="Singlish full-stack demo with 2000 Amendment"):
    _run_analysis(user_text="Mage watte kos gas 4k kapanna ona geyak hadanna")
if demo_cols[3].button("🚗 Vehicle Transfer (MTA 6/8)", use_container_width=True, help="DMT Motor Vehicle Ownership Transfer (MTA 6 & MTA 8)"):
    _run_analysis(user_text="I just bought a used car and want to transfer ownership to my name.")

raw_mic_event = _RAW_MIC_COMPONENT(key="raw_mic_recorder")
raw_payload = (
    raw_mic_event.get("audio_payload")
    if hasattr(raw_mic_event, "get")
    else getattr(raw_mic_event, "audio_payload", None)
)
if isinstance(raw_payload, dict) and raw_payload.get("dataUrl"):
    data_url = raw_payload["dataUrl"]
    if "," in data_url:
        raw_audio_bytes = base64.b64decode(data_url.split(",", 1)[1])
        raw_audio_mime = raw_payload.get("mime") or "audio/webm"
        if raw_audio_bytes:
            _run_analysis(
                audio_bytes=raw_audio_bytes,
                audio_mime=raw_audio_mime,
            )

# Unified Text + Mic Bar (always accessible at the bottom)
prompt = st.chat_input(
    "Ask in Sinhala, Tamil, English, or Singlish — or tap the mic to speak...",
    accept_audio=True,
)

if prompt is not None:
    prompt_text = (prompt.text or "").strip() if hasattr(prompt, "text") else str(prompt).strip()
    prompt_audio = getattr(prompt, "audio", None)
    audio_bytes = prompt_audio.getvalue() if prompt_audio is not None else None
    audio_mime = (getattr(prompt_audio, "type", None) or "audio/wav") if prompt_audio is not None else "audio/wav"

    if prompt_text or audio_bytes:
        _run_analysis(
            user_text=prompt_text or None,
            audio_bytes=audio_bytes,
            audio_mime=audio_mime,
        )

# Render Dynamic Results
case_data: dict[str, Any] | None = st.session_state.get("case_data")

if case_data:
    intent = case_data.get("intent", "both")
    form_type = case_data.get("form_type", "none")
    service_name = case_data.get("service_name", "Government Service")
    detected_lang = case_data.get("detected_language", "English")
    output_lang = (
        detected_lang
        if st.session_state.get("preferred_language", "Auto") == "Auto"
        else st.session_state["preferred_language"]
    )
    is_grounded = case_data.get("is_grounded_in_official_pdfs", True)
    voice_transcript = case_data.get("voice_transcript", "")

    # Query / Voice Playback Echo
    if st.session_state.get("last_audio_bytes"):
        st.audio(
            st.session_state["last_audio_bytes"],
            format=st.session_state.get("last_audio_mime", "audio/wav"),
        )
    if voice_transcript:
        st.caption(f"🎙️ **Heard from voice:** {voice_transcript}")
    elif st.session_state.get("user_query"):
        st.caption(f"💬 **Your request:** {st.session_state['user_query']}")

    # Result Title & Grounding Trust Signal
    header_col, meta_col = st.columns([3, 1.4])
    with header_col:
        st.subheader(f"📋 {service_name}")
    with meta_col:
        if is_grounded:
            st.markdown(
                '<div style="text-align:right;padding-top:10px;"><span class="trust-pill">✅ Official PDF Grounded</span></div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div style="text-align:right;padding-top:10px;"><span class="notice-pill">ℹ️ General Guidance</span></div>',
                unsafe_allow_html=True,
            )

    if not is_grounded:
        st.warning(
            "This topic isn't inside the loaded official PDFs yet. No Act citations were invented — "
            "please confirm exact requirements with the relevant Sri Lankan office."
        )

    # Card 1: Rules & Laws Card (shown for "law_only" or "both")
    if intent in ("law_only", "both") and (case_data.get("law_summary") or case_data.get("law_citation")):
        law_summary = case_data.get("law_summary", "")
        law_citation = case_data.get("law_citation", "")
        st.markdown(
            f'<div class="law-card">'
            f"<h4>⚖️ Rules & Laws You Must Know</h4>"
            f"<p>{law_summary}</p>"
            f'<div class="citation-box"><strong>Official Citation:</strong> {law_citation}</div>'
            f"</div>",
            unsafe_allow_html=True,
        )

    # Card 2: Office Sequence, Functional Readiness Checklist & Action Tabs (shown for "docs_only" or "both")
    if intent in ("docs_only", "both"):
        office_sequence = case_data.get("office_sequence") or []
        required_docs = case_data.get("required_documents") or []
        estimated_time = case_data.get("estimated_time", "")

        steps_html = "".join(
            f'<div class="step-item"><span class="step-num">{i}</span><span>{step}</span></div>'
            for i, step in enumerate(office_sequence, start=1)
        )
        time_html = (
            f'<div style="margin-top:10px;font-size:0.86rem;opacity:0.88;">'
            f"<strong>⏱️ Citizen Charter Time:</strong> {estimated_time}</div>"
            if estimated_time
            else ""
        )
        st.markdown(
            f'<div class="docs-card">'
            f"<h4>🏢 Where to Go (Exact Office Sequence)</h4>"
            f"{steps_html}"
            f"{time_html}"
            f"</div>",
            unsafe_allow_html=True,
        )

        # Stateful Tabbed Workspace (persists across button clicks without jumping back to Tab 1)
        tab_labels = ["✅ Document Checklist", "🛡️ Verify Docs (PDPA-Safe)"]
        if form_type == "online_pdf":
            tab_labels.append("📄 Print-Ready PDF")
        elif form_type == "paper_only":
            tab_labels.append("📸 Blank Form Guide")

        if st.session_state.get("active_tab") not in tab_labels:
            st.session_state["active_tab"] = tab_labels[0]

        active_tab = st.segmented_control(
            "Workspace",
            options=tab_labels,
            key="active_tab",
            label_visibility="collapsed",
            width="stretch",
        )
        if active_tab not in tab_labels:
            active_tab = tab_labels[0]

        # TAB 1: Functional Readiness Checklist (Goal Gradient starts at 20%)
        if active_tab == tab_labels[0]:
            if required_docs:
                total_docs = len(required_docs)
                checked_count = 0
                ai_verified_set = set(st.session_state.get("ai_verified_doc_indices", []))
                for idx, doc_item in enumerate(required_docs):
                    chk_key = f"chk_doc_{idx}"
                    if chk_key not in st.session_state:
                        st.session_state[chk_key] = bool(st.session_state["checked_docs"].get(str(idx), False))
                    is_checked = st.checkbox(
                        doc_item,
                        key=chk_key,
                    )
                    st.session_state["checked_docs"][str(idx)] = is_checked
                    if str(idx) in ai_verified_set:
                        st.caption("↳ ✅ Auto-checked because our AI verified this document as valid (you can uncheck anytime).")
                    if is_checked:
                        checked_count += 1

                readiness_pct = round(100 * checked_count / total_docs)
                st.progress(readiness_pct / 100.0)
                if checked_count == total_docs:
                    st.success(
                        f"🎉 **{readiness_pct}% Ready!** All {total_docs} required documents are checked off. "
                        "Bring originals to the counter."
                    )
                else:
                    remaining = total_docs - checked_count
                    st.caption(
                        f"**Counter Readiness: {readiness_pct}%** — {checked_count} of {total_docs} documents ready "
                        f"({remaining} remaining). Tick items as you pack them, or verify them in the next tab to auto-check."
                    )

                with st.expander("📲 Copy WhatsApp-Ready Checklist (for family or communication shop)"):
                    st.code(
                        _build_whatsapp_checklist_text(case_data, st.session_state["checked_docs"]),
                        language=None,
                    )
            else:
                st.info("No supporting documents required for this step.")

        # TAB 2: Multi-File (Up to 5) + Multi-Page PDF Picker + Two-Step Privacy Gate
        elif active_tab == tab_labels[1]:
            MAX_VERIFY_FILES = 5
            st.caption(
                f"Upload up to **{MAX_VERIFY_FILES} supporting documents** at once (deed, house plan, NIC, business registration). "
                "Step 1 masks your NIC and phone locally so you can inspect the black REDACTED bars BEFORE Step 2 sends anything to AI."
            )

            uploaded_docs = st.file_uploader(
                f"Upload supporting documents (max {MAX_VERIFY_FILES} files — JPG, PNG, or PDF)",
                type=["jpg", "jpeg", "png", "pdf"],
                accept_multiple_files=True,
                key="doc_uploader",
            )

            selected_files = list(uploaded_docs or [])
            if len(selected_files) > MAX_VERIFY_FILES:
                st.warning(
                    f"You selected {len(selected_files)} files. Only the first **{MAX_VERIFY_FILES}** files will be processed at once."
                )
                selected_files = selected_files[:MAX_VERIFY_FILES]

            page_choices: dict[int, int] = {}
            if selected_files:
                for f_idx, up_file in enumerate(selected_files):
                    raw_b = up_file.getvalue()
                    n_pages = get_upload_page_count(raw_b, filename=up_file.name)
                    if n_pages > 1:
                        picked_p = st.number_input(
                            f"Select PDF page for `{up_file.name}` (1 – {n_pages})",
                            min_value=1,
                            max_value=n_pages,
                            value=1,
                            step=1,
                            key=f"doc_pdf_page_{f_idx}_{up_file.name}",
                        )
                        page_choices[f_idx] = int(picked_p) - 1
                    else:
                        page_choices[f_idx] = 0

                btn_label = (
                    f"1. Mask PII Locally ({len(selected_files)} File{'s' if len(selected_files) > 1 else ''} — Preview Only)"
                )
                # Step 1: Local-only PII redaction for all uploaded files (0 bytes sent to cloud)
                if st.button(btn_label, type="primary", use_container_width=True):
                    masked_batch: list[dict[str, Any]] = []
                    with st.status(
                        f"Running 100% on-device EasyOCR PII scrubber on {len(selected_files)} file(s)...",
                        expanded=True,
                    ) as mask_status:
                        for f_idx, up_file in enumerate(selected_files):
                            p_idx = page_choices.get(f_idx, 0)
                            st.write(f"Scanning locally and blacking out NIC & phone numbers on `{up_file.name}` (Page {p_idx + 1})...")
                            redacted_bytes, detected_pii = redact_pii_locally(
                                up_file.getvalue(),
                                filename=up_file.name,
                                page_index=p_idx,
                            )
                            for nic in detected_pii.get("nics", []):
                                if nic not in st.session_state["local_pii_ram"]["nics"]:
                                    st.session_state["local_pii_ram"]["nics"].append(nic)
                            for phone in detected_pii.get("phones", []):
                                if phone not in st.session_state["local_pii_ram"]["phones"]:
                                    st.session_state["local_pii_ram"]["phones"].append(phone)
                            for name_val in detected_pii.get("names", []):
                                if name_val not in st.session_state["local_pii_ram"].setdefault("names", []):
                                    st.session_state["local_pii_ram"]["names"].append(name_val)

                            # Tag Transferor vs. Transferee NIC/Name in local RAM by document role
                            fname_low = up_file.name.lower()
                            doc_nics = detected_pii.get("nics", [])
                            doc_names = detected_pii.get("names", [])
                            if any(k in fname_low for k in ("cr", "seller", "transferor", "registration")):
                                if doc_nics:
                                    st.session_state["local_pii_ram"]["transferor_nic"] = doc_nics[0]
                                if doc_names:
                                    st.session_state["local_pii_ram"]["transferor_name"] = doc_names[0]
                            elif any(k in fname_low for k in ("buyer", "transferee", "nic")):
                                if doc_nics:
                                    st.session_state["local_pii_ram"]["transferee_nic"] = doc_nics[0]
                                if doc_names:
                                    st.session_state["local_pii_ram"]["transferee_name"] = doc_names[0]

                            masked_batch.append(
                                {
                                    "source": f"{up_file.name} (Page {p_idx + 1})",
                                    "redacted_bytes": redacted_bytes,
                                    "redacted_count": detected_pii.get("redacted_count", 0),
                                    "sent_to_ai": False,
                                }
                            )

                        st.session_state["pending_redacted_docs"] = masked_batch
                        st.session_state["verified_docs"] = []
                        total_masked = sum(item["redacted_count"] for item in masked_batch)
                        mask_status.update(
                            label=f"Local PII masking complete ({total_masked} region(s) blacked out) — nothing sent to cloud yet!",
                            state="complete",
                            expanded=False,
                        )

            # Side-by-side Redacted Previews & Step 2 Confirmation + Results
            pending_docs: list[dict[str, Any]] = st.session_state.get("pending_redacted_docs", [])
            if pending_docs or st.session_state["verified_docs"]:
                prev_col, res_col = st.columns([1.05, 1.15], gap="medium")
                with prev_col:
                    if pending_docs:
                        st.markdown('<div class="micro-label">PDPA-Safe Redacted Previews (Sent to AI)</div>', unsafe_allow_html=True)
                        for d_idx, item in enumerate(pending_docs, start=1):
                            count = item.get("redacted_count", 0)
                            sent_flag = item.get("sent_to_ai", False)
                            if count > 0:
                                badge_text = (
                                    f"✅ {d_idx}. {count} PII region(s) masked — verified by AI"
                                    if sent_flag
                                    else f"🔒 {d_idx}. {count} PII region(s) masked locally — NOT sent yet"
                                )
                                st.markdown(f'<span class="pdpa-badge">{badge_text}</span>', unsafe_allow_html=True)
                            else:
                                st.warning(
                                    f"⚠️ **{d_idx}. {item['source']}** — 0 printed NIC/phone numbers auto-detected. "
                                    "Double-check the preview below before sending (handwritten IDs may not be auto-masked)."
                                )
                            st.image(
                                item["redacted_bytes"],
                                caption=f"PDPA-Safe Redacted Preview: {item['source']}",
                                use_container_width=True,
                            )

                        # Step 2: Explicit citizen confirmation before cloud Vision call
                        unverified_items = [it for it in pending_docs if not it.get("sent_to_ai")]
                        if unverified_items:
                            if st.button(
                                f"2. Confirm & Send {len(unverified_items)} Redacted Cop{'ies' if len(unverified_items) > 1 else 'y'} to Gemini Vision",
                                type="primary",
                                use_container_width=True,
                            ):
                                with st.status(
                                    f"Verifying {len(unverified_items)} redacted cop{'ies' if len(unverified_items) > 1 else 'y'} with Gemini Vision...",
                                    expanded=True,
                                ) as v_status:
                                    try:
                                        to_verify = [it for it in pending_docs if not it.get("sent_to_ai")]
                                        st.write(f"Checking {len(to_verify)} redacted document(s) in parallel...")

                                        def _verify_one(doc_item: dict[str, Any]) -> dict[str, Any]:
                                            res = verify_redacted_document(
                                                redacted_image_bytes=doc_item["redacted_bytes"],
                                                required_documents_list=required_docs,
                                                service_name=service_name,
                                                user_language=output_lang,
                                            )
                                            res["source_file"] = doc_item["source"]
                                            return res

                                        with ThreadPoolExecutor(max_workers=min(5, max(1, len(to_verify)))) as pool:
                                            batch_verified = list(pool.map(_verify_one, to_verify))

                                        for item, verification in zip(to_verify, batch_verified):
                                            new_fields = verification.get("extracted_fields") or {}
                                            for fk, fv in new_fields.items():
                                                if isinstance(fv, str) and fv.strip():
                                                    st.session_state["extracted_fields"][fk] = fv.strip()
                                            item["sent_to_ai"] = True
                                            if verification.get("is_valid"):
                                                _auto_tick_matching_doc(
                                                    verification.get("document_type", ""),
                                                    required_docs,
                                                )
                                        st.session_state["verified_docs"] = batch_verified
                                        v_status.update(label="Verification complete!", state="complete", expanded=False)
                                        st.rerun()
                                    except Exception as exc:
                                        v_status.update(label="Verification failed", state="error", expanded=True)
                                        st.error(f"Document verification failed: {exc}")

                with res_col:
                    if st.session_state["verified_docs"]:
                        st.markdown('<div class="micro-label">Verification Results</div>', unsafe_allow_html=True)
                        for idx, v in enumerate(st.session_state["verified_docs"], start=1):
                            src_label = f" ({v['source_file']})" if v.get("source_file") else ""
                            if v.get("is_valid"):
                                st.success(f"**{idx}. {v.get('document_type', 'Document')}{src_label} — PASS**\n\n{v.get('summary', '')}")
                            else:
                                warnings = v.get("missing_items_or_warnings") or []
                                warn_list = "\n".join(f"- {w}" for w in warnings)
                                st.warning(
                                    f"**{idx}. {v.get('document_type', 'Document')}{src_label} — ACTION NEEDED**\n\n"
                                    f"{v.get('summary', '')}\n\n{warn_list}"
                                )
                    elif pending_docs:
                        st.info(
                            "Inspect the black **REDACTED** bars on the left to make sure your NIC and phone numbers are hidden, "
                            "then click **2. Confirm & Send Redacted Copies to Gemini Vision**."
                        )

        # TAB 3: Adaptive Output (Official .gov.lk Flat PDF Stamping or Paper-Only Counter Guide)
        elif form_type == "online_pdf" and len(tab_labels) >= 3 and active_tab == tab_labels[2]:
                template_id = case_data.get("form_template_id", "generic")
                svc_lower = service_name.lower()
                if template_id == "generic" and any(k in svc_lower for k in ("nic", "identity card", "හැඳුනුම්පත", "அடையாள")):
                    template_id = "nic_drp_1_7_8"
                elif template_id == "generic" and any(
                    k in svc_lower for k in ("jack", "jak", "kos", "tree", "timber", "felling", "කොස්", "ගස්", "மரம்")
                ):
                    template_id = "timber_cutting_permit"
                elif template_id == "generic" and any(
                    k in svc_lower for k in ("vehicle", "motor", "transfer", "mta", "car", "ownership", "වාහන", "வாகன")
                ):
                    template_id = "mta6_mta8"

                official_form_path = get_official_form_path(template_id)
                ext = st.session_state.get("extracted_fields", {})
                default_nic = (st.session_state["local_pii_ram"]["nics"] or [""])[0]
                default_phone = (st.session_state["local_pii_ram"]["phones"] or [""])[0]

                if template_id == "nic_drp_1_7_8" and official_form_path:
                    meta = FORM_TEMPLATES["nic_drp_1_7_8"]
                    st.markdown(
                        f'<span class="pdpa-badge">📄 Official Backend Form Loaded: {meta["title"]}</span>',
                        unsafe_allow_html=True,
                    )
                    st.caption(
                        "Fields extracted locally (NIC/Phone) and via Gemini from your redacted supporting documents "
                        "are pre-filled below. Review or edit anything before stamping onto the official flat PDF."
                    )

                    with st.expander("👀 Preview Official Blank Form (Page 1)"):
                        blank_preview = render_upload_to_jpeg_bytes(
                            official_form_path.read_bytes(),
                            filename=official_form_path.name,
                            page_index=0,
                        )
                        st.image(blank_preview, caption=meta["title"], use_container_width=True)

                    sex_opts = ["", "Male", "Female"]
                    civil_opts = ["", "Single", "Married", "Widowed", "Divorced"]
                    reason_opts = [
                        "New NIC (First-Time Application)",
                        "Duplicate — Lost Identity Card",
                        "Amended — Make Changes to Identity Card",
                        "Renewal — Renew Validity Period",
                        "Duplicate — Damaged / Defaced / Illegible",
                    ]

                    default_sex = ext.get("sex", "") if ext.get("sex", "") in sex_opts else ""
                    default_civil = ext.get("civil_status", "") if ext.get("civil_status", "") in civil_opts else ""
                    q_lower = st.session_state.get("user_query", "").lower()
                    default_reason_idx = 1 if any(w in q_lower for w in ("lost", "නැති", "duplicate", "missing")) else 0

                    with st.form("nic_drp_official_form"):
                        st.markdown("**Official Header (Page 1)**")
                        h1, h2, h3 = st.columns(3)
                        with h1:
                            district = st.text_input("District", value=ext.get("district", ""))
                        with h2:
                            ds_div = st.text_input("D.S. Division", value=ext.get("ds_division", ""))
                        with h3:
                            gn_div = st.text_input("G.N. Number & Division", value=ext.get("gn_division", ""))

                        st.markdown("**Name in Full — English Block Letters (Page 1, Box 2)**")
                        n1, n2, n3 = st.columns(3)
                        with n1:
                            family_name = st.text_input("Family Name", value=ext.get("family_name", ""))
                        with n2:
                            given_name = st.text_input("Given Name(s)", value=ext.get("given_name", ""))
                        with n3:
                            surname = st.text_input("Surname", value=ext.get("surname", ""))

                        st.markdown("**Personal & Birth Details (Page 2, Boxes 4–7)**")
                        p1, p2, p3 = st.columns(3)
                        with p1:
                            sex = st.selectbox("Sex", sex_opts, index=sex_opts.index(default_sex))
                        with p2:
                            civil_status = st.selectbox("Civil Status", civil_opts, index=civil_opts.index(default_civil))
                        with p3:
                            occupation = st.text_input("Occupation", value=ext.get("occupation", ""))

                        b1, b2 = st.columns(2)
                        with b1:
                            dob_yyyymmdd = st.text_input("Date of Birth (YYYYMMDD)", value=ext.get("dob_yyyymmdd", ""), placeholder="e.g. 20020514")
                            place_of_birth = st.text_input("Place of Birth", value=ext.get("place_of_birth", ""))
                        with b2:
                            birth_cert_no = st.text_input("Birth Certificate No", value=ext.get("birth_cert_no", ""))
                            birth_district = st.text_input("Birth District", value=ext.get("birth_district", "") or ext.get("district", ""))
                        birth_division = st.text_input("Birth Registration Division", value=ext.get("birth_division", ""))

                        st.markdown("**Permanent & Postal Address (Page 2, Box 8)**")
                        a1, a2 = st.columns(2)
                        with a1:
                            house_no = st.text_input("House Name / Number", value=ext.get("house_no", ""))
                            city = st.text_input("Village / City", value=ext.get("city", ""))
                        with a2:
                            street = st.text_input("Road / Street / Lane", value=ext.get("street", ""))
                            postal_code = st.text_input("Postal Code", value=ext.get("postal_code", ""))
                        same_postal = st.checkbox("Postal address is the same as permanent address", value=True)

                        st.markdown("**Application Type & Contact Details (Page 3, Boxes 10–11)**")
                        nic_reason = st.selectbox("Application Type", reason_opts, index=default_reason_idx)
                        c1, c2, c3 = st.columns(3)
                        with c1:
                            nic_val = st.text_input("Previous / Lost NIC (if any)", value=default_nic)
                        with c2:
                            phone_val = st.text_input("Mobile Phone (10 digits)", value=default_phone)
                        with c3:
                            email_val = st.text_input("E-mail", value=ext.get("email", ""))

                        submitted_nic = st.form_submit_button(
                            "📄 Stamp Official DRP Form B (Flat Print-Ready PDF)",
                            type="primary",
                            use_container_width=True,
                        )

                    if submitted_nic:
                        nic_details = {
                            "district": district,
                            "ds_division": ds_div,
                            "gn_division": gn_div,
                            "family_name": family_name,
                            "given_name": given_name,
                            "surname": surname,
                            "sex": sex,
                            "civil_status": civil_status,
                            "occupation": occupation,
                            "dob_yyyymmdd": dob_yyyymmdd,
                            "birth_cert_no": birth_cert_no,
                            "place_of_birth": place_of_birth,
                            "birth_division": birth_division,
                            "birth_district": birth_district,
                            "house_no": house_no,
                            "street": street,
                            "city": city,
                            "postal_code": postal_code,
                            "same_postal": same_postal,
                            "nic_reason": nic_reason,
                            "nic": nic_val,
                            "phone": phone_val,
                            "email": email_val,
                        }
                        st.session_state["generated_pdf_bytes"] = fill_nic_drp_form_pdf(nic_details)
                        st.session_state["generated_pdf_name"] = "DRP_Form_B_NIC_Application_Filled.pdf"

                    if st.session_state.get("generated_pdf_bytes"):
                        st.success("Official DRP Form B stamped as a flat, non-editable print-ready PDF!")
                        with st.expander("👀 Preview Your Filled Official Form (Page 1 & Page 2)", expanded=True):
                            p_col1, p_col2 = st.columns(2)
                            with p_col1:
                                st.image(
                                    render_upload_to_jpeg_bytes(st.session_state["generated_pdf_bytes"], "filled.pdf", page_index=0),
                                    caption="Page 1 (Filled)",
                                    use_container_width=True,
                                )
                            with p_col2:
                                st.image(
                                    render_upload_to_jpeg_bytes(st.session_state["generated_pdf_bytes"], "filled.pdf", page_index=1),
                                    caption="Page 2 (Filled)",
                                    use_container_width=True,
                                )
                        st.download_button(
                            label="⬇️ Download Official Filled DRP Form B (Flat PDF)",
                            data=st.session_state["generated_pdf_bytes"],
                            file_name=st.session_state.get("generated_pdf_name", "DRP_Form_B_NIC_Application_Filled.pdf"),
                            mime="application/pdf",
                            use_container_width=True,
                        )
                elif template_id == "mta6_mta8" and official_form_path:
                    meta = FORM_TEMPLATES["mta6_mta8"]
                    st.markdown(
                        f'<span class="pdpa-badge">📄 Official Backend Form Loaded: {meta["title"]}</span>',
                        unsafe_allow_html=True,
                    )

                    ram = st.session_state.get("local_pii_ram", {})
                    ram_nics = ram.get("nics") or []
                    default_transferor_nic = ram.get("transferor_nic") or (ram_nics[0] if len(ram_nics) >= 2 else "")
                    default_transferee_nic = ram.get("transferee_nic") or (ram_nics[1] if len(ram_nics) >= 2 else (ram_nics[0] if ram_nics else ""))

                    prefill_mta = {
                        "vehicle_no": ext.get("vehicle_no", ""),
                        "vehicle_purpose": ext.get("vehicle_purpose", ""),
                        "licensing_authority": ext.get("licensing_authority", ""),
                        "date_of_transfer": ext.get("date_of_transfer") or datetime.date.today().strftime("%Y-%m-%d"),
                        "transferor_name": ext.get("transferor_name") or ram.get("transferor_name", ""),
                        "transferor_nic": default_transferor_nic,
                        "transferor_address": ext.get("transferor_address", ""),
                        "transferee_name": ext.get("transferee_name") or ram.get("transferee_name", ""),
                        "transferee_nic": default_transferee_nic,
                        "transferee_address": ext.get("transferee_address", ""),
                        "transferee_city": ext.get("transferee_city") or ext.get("city", ""),
                        "divisional_secretariat": ext.get("divisional_secretariat") or ext.get("ds_division", ""),
                        "district": ext.get("district", ""),
                    }
                    filled_count = sum(1 for v in prefill_mta.values() if str(v).strip())
                    total_count = len(prefill_mta)
                    st.info(
                        f"✨ **{filled_count}/{total_count} fields auto-filled** from your uploaded documents — "
                        "NICs merged strictly from local RAM without cloud exposure."
                    )

                    with st.expander("👀 Preview Official Blank DMT Form (Page 1)"):
                        blank_preview = render_upload_to_jpeg_bytes(
                            official_form_path.read_bytes(),
                            filename=official_form_path.name,
                            page_index=0,
                        )
                        st.image(blank_preview, caption=meta["title"], use_container_width=True)

                    with st.form("mta6_mta8_official_form"):
                        st.markdown("**1. Vehicle & Transfer Details**")
                        v1, v2 = st.columns(2)
                        with v1:
                            vehicle_no = st.text_input("Vehicle Registration No", value=prefill_mta["vehicle_no"], placeholder="e.g. WP CAB-4521")
                            licensing_authority = st.text_input("Licensing Authority", value=prefill_mta["licensing_authority"])
                        with v2:
                            vehicle_purpose = st.text_input("Vehicle Purpose (Private / Commercial)", value=prefill_mta["vehicle_purpose"] or "Private")
                            date_of_transfer = st.text_input("Date of Transfer (YYYY-MM-DD)", value=prefill_mta["date_of_transfer"])

                        st.markdown("**2. Transferor / Seller (Form MTA 6)**")
                        s1, s2 = st.columns(2)
                        with s1:
                            transferor_name = st.text_input("Transferor Full Name", value=prefill_mta["transferor_name"])
                        with s2:
                            transferor_nic = st.text_input("Transferor NIC (Merged Locally)", value=prefill_mta["transferor_nic"])
                        transferor_address = st.text_input("Transferor Address", value=prefill_mta["transferor_address"])

                        st.markdown("**3. Transferee / Buyer (Form MTA 8)**")
                        b1, b2 = st.columns(2)
                        with b1:
                            transferee_name = st.text_input("Transferee Full Name", value=prefill_mta["transferee_name"])
                            transferee_address = st.text_input("Transferee Address", value=prefill_mta["transferee_address"])
                            divisional_secretariat = st.text_input("Divisional Secretariat", value=prefill_mta["divisional_secretariat"])
                        with b2:
                            transferee_nic = st.text_input("Transferee NIC (Merged Locally)", value=prefill_mta["transferee_nic"])
                            transferee_city = st.text_input("Transferee City / Town", value=prefill_mta["transferee_city"])
                            district = st.text_input("District", value=prefill_mta["district"])

                        submitted_mta = st.form_submit_button(
                            "📄 Generate Print-Ready MTA 6 & MTA 8 Packet (PDF)",
                            type="primary",
                            use_container_width=True,
                        )

                    if submitted_mta:
                        mta_details = {
                            "vehicle_no": vehicle_no,
                            "vehicle_purpose": vehicle_purpose,
                            "licensing_authority": licensing_authority,
                            "date_of_transfer": date_of_transfer,
                            "transferor_name": transferor_name,
                            "transferor_nic": transferor_nic,
                            "transferor_address": transferor_address,
                            "transferee_name": transferee_name,
                            "transferee_nic": transferee_nic,
                            "transferee_address": transferee_address,
                            "transferee_city": transferee_city,
                            "divisional_secretariat": divisional_secretariat,
                            "district": district,
                        }
                        st.session_state["generated_pdf_bytes"] = fill_mta6_mta8_pdf(mta_details)
                        st.session_state["generated_pdf_name"] = "DMT_MTA6_MTA8_Vehicle_Transfer.pdf"

                    if st.session_state.get("generated_pdf_bytes"):
                        st.success("Official DMT Form MTA 6 & MTA 8 stamped as a flat, print-ready PDF!")
                        with st.expander("👀 Preview Your Filled Official Form (MTA 6 & MTA 8)", expanded=True):
                            m_col1, m_col2 = st.columns(2)
                            with m_col1:
                                st.image(
                                    render_upload_to_jpeg_bytes(st.session_state["generated_pdf_bytes"], "mta6_mta8.pdf", page_index=0),
                                    caption="Page 1 — Form MTA 6 (Filled)",
                                    use_container_width=True,
                                )
                            with m_col2:
                                st.image(
                                    render_upload_to_jpeg_bytes(st.session_state["generated_pdf_bytes"], "mta6_mta8.pdf", page_index=2),
                                    caption="Page 3 — Form MTA 8 (Filled)",
                                    use_container_width=True,
                                )
                        st.download_button(
                            label="⬇️ Download Print-Ready MTA 6 & MTA 8 Packet (PDF)",
                            data=st.session_state["generated_pdf_bytes"],
                            file_name=st.session_state.get("generated_pdf_name", "DMT_MTA6_MTA8_Vehicle_Transfer.pdf"),
                            mime="application/pdf",
                            use_container_width=True,
                        )
                elif template_id == "timber_cutting_permit" and official_form_path:
                    meta = FORM_TEMPLATES["timber_cutting_permit"]
                    st.markdown(
                        f'<span class="pdpa-badge">📄 Official Backend Form Loaded: {meta["title"]}</span>',
                        unsafe_allow_html=True,
                    )
                    st.caption(
                        "Fill or review your details in English/transliterated text below before stamping onto Page 1 "
                        "of the official KTN/ADM/FORM-11 PDF (Pages 2 & 3 remain blank for the Grama Niladhari & Timber Committee)."
                    )

                    with st.expander("👀 Preview Official Blank Form (Page 1)"):
                        blank_preview = render_upload_to_jpeg_bytes(
                            official_form_path.read_bytes(),
                            filename=official_form_path.name,
                            page_index=0,
                        )
                        st.image(blank_preview, caption=meta["title"], use_container_width=True)

                    default_name = " ".join(
                        p for p in [ext.get("family_name", ""), ext.get("given_name", ""), ext.get("surname", "")] if p
                    )
                    default_addr = ", ".join(
                        p for p in [ext.get("house_no", ""), ext.get("street", ""), ext.get("city", "")] if p
                    )

                    reason_labels = {
                        "hazardous": "2) Hazardous / Dangerous (අනතුරුදායක නිසා)",
                        "house_construction": "3) Building a House (නිවාසය තැනීමට)",
                        "naturally_dead": "5) Naturally Dead / Withered (මැරී ඇති නිසා)",
                        "non_yielding": "6) Non-Yielding (ඵල නොදරන නිසා)",
                        "ceb_directive": "7) CEB / Electricity Board Notice (විදුලිබල මණ්ඩල දැන්වීම)",
                        "public_development": "1) Public Development (පොදු සංවර්ධන)",
                        "court_order": "4) Court / Mediation Board Order (අධිකරණ තීරණය)",
                    }

                    with st.form("timber_cutting_official_form"):
                        st.markdown("**1–7. Applicant & Land Details**")
                        t_name = st.text_input("1. Applicant's Full Name", value=default_name)
                        t_addr = st.text_input("2. Applicant's Address", value=default_addr)
                        tc1, tc2 = st.columns(2)
                        with tc1:
                            t_phone = st.text_input("3. Telephone Number", value=default_phone)
                            t_deed = st.text_input("5. Land Deed No. & Date", value="")
                            t_land_name = st.text_input("7. Name of Land", value="")
                        with tc2:
                            t_gn = st.text_input("4. Grama Niladhari Division", value=ext.get("gn_division", ""))
                            t_own = st.selectbox(
                                "6. Land Ownership",
                                ["Freehold (Sinnakkara)", "Shared (Hawul)", "Swarnabhoomi / Jayabhoomi"],
                            )

                        st.markdown("**8–10. Land Extent, Survey Plan & Boundaries**")
                        ec1, ec2, ec3 = st.columns(3)
                        with ec1:
                            t_acres = st.text_input("8a. Acres", value="0")
                        with ec2:
                            t_roods = st.text_input("8b. Roods", value="0")
                        with ec3:
                            t_perches = st.text_input("8c. Perches", value="")
                        pc1, pc2 = st.columns(2)
                        with pc1:
                            t_plan = st.text_input("9a. Survey Plan No. & Date", value="")
                            t_north = st.text_input("10a. North Boundary", value="")
                            t_east = st.text_input("10c. East Boundary", value="")
                        with pc2:
                            t_lot = st.text_input("9b. Lot No.", value="")
                            t_south = st.text_input("10b. South Boundary", value="")
                            t_west = st.text_input("10d. West Boundary", value="")

                        st.markdown("**11–13. Existing Trees & Trees to Fell**")
                        tr1, tr2, tr3, tr4 = st.columns(4)
                        with tr1:
                            t_ex_jack = st.text_input("11. Jack (Kos)", value="")
                        with tr2:
                            t_ex_bread = st.text_input("11. Breadfruit (Del)", value="")
                        with tr3:
                            t_ex_coco = st.text_input("11. Coconut (Pol)", value="")
                        with tr4:
                            t_ex_palm = st.text_input("11. Female Palmyra", value="")

                        t_fell_count = st.text_input("12. Number of Trees Requested to Fell", value="1")

                        st.caption("13. Tree Details (Row 1 — primary tree)")
                        r1c1, r1c2, r1c3, r1c4 = st.columns(4)
                        with r1c1:
                            t1_species = st.text_input("Species", value="Jack (Kos)", key="t1_sp")
                        with r1c2:
                            t1_height = st.text_input("Height (ft)", value="", key="t1_ht")
                        with r1c3:
                            t1_girth = st.text_input("Girth (ft)", value="", key="t1_gr")
                        with r1c4:
                            t1_yield = st.text_input("Yield Status", value="Non-yielding", key="t1_yd")

                        with st.expander("Add 2nd Tree Row (Optional)"):
                            r2c1, r2c2, r2c3, r2c4 = st.columns(4)
                            with r2c1:
                                t2_species = st.text_input("Species", value="", key="t2_sp")
                            with r2c2:
                                t2_height = st.text_input("Height (ft)", value="", key="t2_ht")
                            with r2c3:
                                t2_girth = st.text_input("Girth (ft)", value="", key="t2_gr")
                            with r2c4:
                                t2_yield = st.text_input("Yield Status", value="", key="t2_yd")

                        st.markdown("**14–17. Reason, Prior Felling & Directions**")
                        t_reasons = st.multiselect(
                            "14. Reason(s) for Felling",
                            options=list(reason_labels.keys()),
                            default=["hazardous"],
                            format_func=lambda k: reason_labels[k],
                        )
                        pf1, pf2, pf3 = st.columns(3)
                        with pf1:
                            t_prev = st.selectbox("15. Previously Felled?", ["No", "Yes"])
                        with pf2:
                            t_prev_cnt = st.text_input("15.1. If Yes, How Many?", value="0")
                        with pf3:
                            t_replant = st.text_input("16. Replanted Same Species", value="")

                        t_directions = st.text_area(
                            "17. Short Directions from Divisional Secretariat to Land (with landmarks)",
                            value="",
                            height=80,
                        )
                        t_date = st.text_input("Application Date (YYYY-MM-DD)", value="")

                        submitted_timber = st.form_submit_button(
                            "📄 Stamp Official Timber Cutting Permit (Flat Print-Ready PDF)",
                            type="primary",
                            use_container_width=True,
                        )

                    if submitted_timber:
                        tree_rows = []
                        if t1_species.strip():
                            tree_rows.append(
                                {
                                    "no": "1",
                                    "species": t1_species,
                                    "height_ft": t1_height,
                                    "girth_ft": t1_girth,
                                    "yield_status": t1_yield,
                                }
                            )
                        if t2_species.strip():
                            tree_rows.append(
                                {
                                    "no": "2",
                                    "species": t2_species,
                                    "height_ft": t2_height,
                                    "girth_ft": t2_girth,
                                    "yield_status": t2_yield,
                                }
                            )

                        timber_details = {
                            "applicant_name": t_name,
                            "applicant_address": t_addr,
                            "phone": t_phone,
                            "gn_division": t_gn,
                            "deed_no_date": t_deed,
                            "ownership_type": t_own,
                            "land_name": t_land_name,
                            "extent_acres": t_acres,
                            "extent_roods": t_roods,
                            "extent_perches": t_perches,
                            "plan_no_date": t_plan,
                            "lot_no": t_lot,
                            "boundary_north": t_north,
                            "boundary_south": t_south,
                            "boundary_east": t_east,
                            "boundary_west": t_west,
                            "existing_jack": t_ex_jack,
                            "existing_breadfruit": t_ex_bread,
                            "existing_coconut": t_ex_coco,
                            "existing_palmyra": t_ex_palm,
                            "trees_to_fell_count": t_fell_count,
                            "tree_rows": tree_rows,
                            "felling_reasons": t_reasons,
                            "previously_felled": t_prev,
                            "previously_felled_count": t_prev_cnt,
                            "replanted_count": t_replant,
                            "directions": t_directions,
                            "application_date": t_date,
                        }
                        st.session_state["generated_pdf_bytes"] = fill_timber_cutting_permit_pdf(timber_details)
                        st.session_state["generated_pdf_name"] = "KTN_ADM_FORM_11_Timber_Cutting_Permit_Filled.pdf"

                    if st.session_state.get("generated_pdf_bytes"):
                        st.success("Official Timber Cutting Permit (KTN/ADM/FORM-11) stamped as a flat print-ready PDF!")
                        with st.expander("👀 Preview Your Filled Official Form (Page 1)", expanded=True):
                            st.image(
                                render_upload_to_jpeg_bytes(
                                    st.session_state["generated_pdf_bytes"], "filled_timber.pdf", page_index=0
                                ),
                                caption="Page 1 (Filled — Pages 2 & 3 preserved for GN & Timber Committee)",
                                use_container_width=True,
                            )
                        st.download_button(
                            label="⬇️ Download Official Filled Timber Cutting Permit (Flat PDF)",
                            data=st.session_state["generated_pdf_bytes"],
                            file_name=st.session_state.get(
                                "generated_pdf_name", "KTN_ADM_FORM_11_Timber_Cutting_Permit_Filled.pdf"
                            ),
                            mime="application/pdf",
                            use_container_width=True,
                        )
                else:
                    st.caption(
                        "Official `.gov.lk` PDF template for this specific service isn't mapped in `official_forms/` yet — "
                        "you can still generate a clean print-ready preparation summary below."
                    )
                    default_full_name = " ".join(
                        p for p in [ext.get("family_name", ""), ext.get("given_name", ""), ext.get("surname", "")] if p
                    )
                    default_addr = ", ".join(
                        p for p in [ext.get("house_no", ""), ext.get("street", ""), ext.get("city", "")] if p
                    )

                    with st.form("pdf_details_form"):
                        full_name = st.text_input("Full Name", value=default_full_name)
                        col_a, col_b = st.columns(2)
                        with col_a:
                            nic_val = st.text_input("NIC Number", value=default_nic)
                            gn_div = st.text_input("Grama Niladhari Division", value=ext.get("gn_division", ""))
                        with col_b:
                            phone_val = st.text_input("Phone Number", value=default_phone)
                            ds_div = st.text_input("Divisional Secretariat", value=ext.get("ds_division", ""))
                        address = st.text_input("Residential Address", value=default_addr)
                        purpose = st.text_area("Purpose / Request Details", value=f"Application for {service_name}", height=76)
                        submitted = st.form_submit_button("📄 Prepare Print-Ready PDF", type="primary", use_container_width=True)

                    if submitted:
                        citizen_details = {
                            "full_name": full_name,
                            "nic": nic_val,
                            "phone": phone_val,
                            "address": address,
                            "gn_division": gn_div,
                            "ds_division": ds_div,
                            "purpose": purpose,
                        }
                        st.session_state["generated_pdf_bytes"] = generate_application_pdf(
                            service_name=service_name,
                            citizen_details=citizen_details,
                            verified_docs=st.session_state["verified_docs"],
                            case_data=case_data,
                        )
                        st.session_state["generated_pdf_name"] = f"sahanagov_{service_name.lower().replace(' ', '_')}.pdf"

                    if st.session_state.get("generated_pdf_bytes"):
                        st.download_button(
                            label="⬇️ Download Print-Ready Application PDF",
                            data=st.session_state["generated_pdf_bytes"],
                            file_name=st.session_state.get("generated_pdf_name", "sahanagov_application.pdf"),
                            mime="application/pdf",
                            use_container_width=True,
                        )

        elif form_type == "paper_only" and len(tab_labels) >= 3 and active_tab == tab_labels[2]:
                st.caption(
                    "At the counter? Upload a photo or PDF of the blank physical form (no personal info) "
                    "to get a numbered box-by-box cheat sheet."
                )

                blank_form = st.file_uploader(
                    "Upload blank paper form (JPG, PNG, or PDF)",
                    type=["jpg", "jpeg", "png", "pdf"],
                    key="blank_form_uploader",
                )
                form_page_idx = 0
                if blank_form is not None:
                    raw_form_bytes = blank_form.getvalue()
                    form_pages = get_upload_page_count(raw_form_bytes, filename=blank_form.name)
                    if form_pages > 1:
                        selected_form_page = st.number_input(
                            f"Select blank form PDF page (1 – {form_pages})",
                            min_value=1,
                            max_value=form_pages,
                            value=1,
                            step=1,
                            key="blank_form_pdf_page",
                        )
                        form_page_idx = int(selected_form_page) - 1

                    if st.button("📸 Decode Blank Form Boxes", type="primary", use_container_width=True):
                        with st.status("Decoding blank paper form...", expanded=True) as f_status:
                            try:
                                form_img_bytes = render_upload_to_jpeg_bytes(
                                    raw_form_bytes,
                                    filename=blank_form.name,
                                    page_index=form_page_idx,
                                )
                                guide = generate_paper_form_guide(
                                    blank_form_image_bytes=form_img_bytes,
                                    user_language=output_lang,
                                    service_name=service_name,
                                )
                                st.session_state["paper_form_guide"] = guide
                                f_status.update(label="Form cheat sheet ready!", state="complete", expanded=False)
                            except Exception as exc:
                                f_status.update(label="Could not decode form", state="error", expanded=True)
                                st.error(f"Could not generate form guide: {exc}")

                guide_data = st.session_state.get("paper_form_guide")
                if guide_data:
                    st.success(f"**Form Guide: {guide_data.get('form_title', 'Paper Form')}**")
                    for step in guide_data.get("steps", []):
                        tag = "🚫 LEAVE BLANK (Office Use)" if step.get("leave_blank") else "✏️ Write Here"
                        st.markdown(
                            f"**Box {step.get('box_number', '')} — {step.get('field_label', '')}** · {tag}  \n"
                            f"{step.get('what_to_write', '')}"
                        )
                    office_boxes = guide_data.get("office_use_boxes") or []
                    if office_boxes:
                        st.info("**Do NOT fill (For Office Use Only):** " + ", ".join(office_boxes))
                    tips = guide_data.get("tips") or []
                    if tips:
                        st.markdown("**Counter Tips:**")
                        for tip in tips:
                            st.write(f"• {tip}")

    # Compact Save & Privacy Footer
    st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
    save_col, clear_col = st.columns(2)
    with save_col:
        if st.button("💾 Save Progress to This Device", use_container_width=True):
            payload = {
                "user_query": st.session_state.get("user_query", ""),
                "case_data": case_data,
                "verified_docs": st.session_state.get("verified_docs", []),
                "checked_docs": st.session_state.get("checked_docs", {}),
                "preferred_language": st.session_state.get("preferred_language", "Auto"),
            }
            local_storage.setItem(LOCAL_STORAGE_KEY, json.dumps(payload))
            st.success("Progress & checklist saved strictly in your browser (0 server storage).")
    with clear_col:
        if st.button("🗑️ Clear Session & Delete Data", use_container_width=True, key="footer_clear"):
            _clear_all_session_data(local_storage)
            st.rerun()
