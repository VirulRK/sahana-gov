"""
SahanaGov — Zero-Rejection Government Preparation Assistant
DevFest Sri Lanka 2026 (Track 1: Government Digitalisation)
100% Citizen-Only | Hybrid Local + Cloud AI | Zero-Retention Privacy (PDPA 2027 Aligned)
"""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import datetime
import html
import json
from pathlib import Path
from typing import Any

import streamlit as st
from streamlit_local_storage import LocalStorage

from ai_engine import (
    analyze_citizen_request,
    generate_paper_form_guide,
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

_UNIFIED_ASK_HTML = """
<div class="composer-wrap">
  <div class="composer-bar" id="composer-bar">
    <input
      id="ask-input"
      type="text"
      class="composer-input"
      placeholder="Ask a question or tap the mic to speak..."
      autocomplete="off"
    />
    <span id="rec-indicator" class="rec-indicator" hidden>
      <span class="rec-dot"></span>
      <span id="rec-timer">Recording 00:00</span>
    </span>
    <div class="composer-actions">
      <button id="btn-cancel" type="button" class="icon-btn cancel-btn" title="Cancel recording" aria-label="Cancel recording" hidden>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
          <line x1="18" y1="6" x2="6" y2="18"></line>
          <line x1="6" y1="6" x2="18" y2="18"></line>
        </svg>
      </button>
      <button id="btn-mic" type="button" class="icon-btn mic-btn" title="Speak your request" aria-label="Speak your request">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"></path>
          <path d="M19 10v2a7 7 0 0 1-14 0v-2"></path>
          <line x1="12" y1="19" x2="12" y2="22"></line>
        </svg>
      </button>
      <button id="btn-send" type="button" class="icon-btn send-btn" title="Send" aria-label="Send">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round">
          <line x1="5" y1="12" x2="19" y2="12"></line>
          <polyline points="12 5 19 12 12 19"></polyline>
        </svg>
      </button>
    </div>
  </div>
  <div id="composer-hint" class="composer-hint" hidden></div>
</div>
"""

_UNIFIED_ASK_CSS = """
.composer-wrap {
  font-family: 'Open Sans', -apple-system, BlinkMacSystemFont, sans-serif;
  margin: 0;
}
.composer-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px 6px 14px;
  border-radius: 999px;
  background: #FFFFFF;
  border: 1.5px solid #CBD5E1;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
  transition: border-color 0.16s ease, box-shadow 0.16s ease;
}
.composer-bar:focus-within {
  border-color: #3B9EFF;
  box-shadow: 0 0 0 3px rgba(59, 158, 255, 0.18);
}
.composer-bar.recording {
  border-color: #3B9EFF;
  background: #F5FAFF;
}
.composer-input {
  flex: 1;
  border: none;
  outline: none;
  background: transparent;
  font-size: 0.96rem;
  color: #1E293B;
  padding: 8px 4px;
  min-width: 0;
}
.composer-input::placeholder {
  color: #94A3B8;
}
.composer-input[hidden] {
  display: none;
}
.rec-indicator {
  flex: 1;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 0.92rem;
  font-weight: 600;
  color: #1E293B;
  padding: 8px 4px;
}
.rec-indicator[hidden] {
  display: none;
}
.rec-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: #EF4444;
  display: inline-block;
  animation: recPulse 1.2s ease-in-out infinite;
}
@keyframes recPulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.45; transform: scale(1.25); }
}
.composer-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}
.icon-btn {
  width: 38px;
  height: 38px;
  border-radius: 999px;
  border: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background-color 0.15s ease, color 0.15s ease, transform 0.12s ease;
}
.icon-btn[hidden] {
  display: none;
}
.mic-btn {
  background: #EBF5FF;
  color: #3B9EFF;
}
.mic-btn:hover {
  background: #D6EBFF;
  color: #2188F3;
}
.send-btn {
  background: #3B9EFF;
  color: #FFFFFF;
}
.send-btn:hover {
  background: #2188F3;
  transform: translateY(-1px);
}
.send-btn:disabled {
  opacity: 0.6;
  cursor: wait;
}
.cancel-btn {
  background: #F1F5F9;
  color: #475569;
}
.cancel-btn:hover {
  background: #E2E8F0;
  color: #1E293B;
}
.composer-hint {
  font-size: 0.80rem;
  color: #64748B;
  margin-top: 6px;
  padding-left: 14px;
}
.composer-hint[hidden] {
  display: none;
}
"""

_UNIFIED_ASK_JS = """
export default function(component) {
  const { parentElement, setTriggerValue } = component;
  const barEl = parentElement.querySelector('#composer-bar');
  const inputEl = parentElement.querySelector('#ask-input');
  const recIndicator = parentElement.querySelector('#rec-indicator');
  const recTimer = parentElement.querySelector('#rec-timer');
  const micBtn = parentElement.querySelector('#btn-mic');
  const sendBtn = parentElement.querySelector('#btn-send');
  const cancelBtn = parentElement.querySelector('#btn-cancel');
  const hintEl = parentElement.querySelector('#composer-hint');
  if (!barEl || barEl.dataset.bound === '1') return;
  barEl.dataset.bound = '1';

  let recorder = null;
  let stream = null;
  let chunks = [];
  let timer = null;
  let seconds = 0;
  let isRecording = false;

  const stopTracks = () => {
    if (timer) { clearInterval(timer); timer = null; }
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      stream = null;
    }
  };

  const showHint = (msg) => {
    if (msg) {
      hintEl.textContent = msg;
      hintEl.hidden = false;
    } else {
      hintEl.textContent = '';
      hintEl.hidden = true;
    }
  };

  const resetUI = (msg) => {
    isRecording = false;
    barEl.classList.remove('recording');
    inputEl.hidden = false;
    recIndicator.hidden = true;
    micBtn.hidden = false;
    cancelBtn.hidden = true;
    sendBtn.disabled = false;
    sendBtn.title = 'Send';
    showHint(msg || '');
  };

  const submitText = () => {
    const text = (inputEl.value || '').trim();
    if (!text) {
      inputEl.focus();
      return;
    }
    inputEl.value = '';
    showHint('');
    setTriggerValue('ask_payload', { type: 'text', text });
  };

  inputEl.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      submitText();
    }
  });

  micBtn.onclick = async () => {
    try {
      showHint('');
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
      isRecording = true;
      seconds = 0;
      barEl.classList.add('recording');
      inputEl.hidden = true;
      recIndicator.hidden = false;
      micBtn.hidden = true;
      cancelBtn.hidden = false;
      sendBtn.title = 'Send voice';
      recTimer.textContent = 'Recording 00:00 — tap arrow to send';
      timer = setInterval(() => {
        seconds += 1;
        const mm = String(Math.floor(seconds / 60)).padStart(2, '0');
        const ss = String(seconds % 60).padStart(2, '0');
        recTimer.textContent = `Recording ${mm}:${ss} — tap arrow to send`;
      }, 1000);
    } catch (err) {
      stopTracks();
      resetUI('Microphone permission denied or unavailable.');
    }
  };

  sendBtn.onclick = () => {
    if (isRecording && recorder && recorder.state !== 'inactive') {
      sendBtn.disabled = true;
      recTimer.textContent = 'Sending voice...';
      recorder.onstop = () => {
        const actualMime = recorder.mimeType || 'audio/webm';
        const blob = new Blob(chunks, { type: actualMime });
        stopTracks();
        const reader = new FileReader();
        reader.onloadend = () => {
          resetUI('');
          setTriggerValue('ask_payload', { type: 'audio', dataUrl: reader.result, mime: actualMime });
        };
        reader.readAsDataURL(blob);
      };
      recorder.stop();
    } else {
      submitText();
    }
  };

  cancelBtn.onclick = () => {
    if (recorder && recorder.state !== 'inactive') {
      recorder.onstop = () => {};
      recorder.stop();
    }
    chunks = [];
    stopTracks();
    resetUI('Recording cancelled.');
  };
}
"""

_UNIFIED_ASK_COMPONENT = st.components.v2.component(
    "sahanagov_unified_ask",
    html=_UNIFIED_ASK_HTML,
    css=_UNIFIED_ASK_CSS,
    js=_UNIFIED_ASK_JS,
)

st.set_page_config(
    page_title="SahanaGov — Citizen Preparation Assistant",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Load LifeSG FDS civic design system from styles.css
with open("styles.css", encoding="utf-8") as _css_file:
    st.markdown(f"<style>{_css_file.read()}</style>", unsafe_allow_html=True)

# Light-mode civic helper styles for micro-labels & local PDPA badges
st.markdown(
    """
    <style>
    .micro-label {
        font-size: 0.74rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        color: #686868;
        margin-bottom: 0.45rem;
    }
    .pdpa-badge {
        display: inline-flex;
        align-items: center;
        gap: 0.35rem;
        padding: 0.25rem 0.75rem;
        border-radius: 9999px;
        font-size: 0.78rem;
        font-weight: 600;
        background: #EFFCF4;
        color: #1C5A34;
        border: 1px solid #44A068;
        margin-bottom: 0.55rem;
    }
    .service-card-title {
        font-size: 1.02rem;
        font-weight: 700;
        color: #282828;
        margin-bottom: 0.25rem;
    }
    .service-card-desc {
        font-size: 0.88rem;
        color: #686868;
        margin-bottom: 0.75rem;
        line-height: 1.45;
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
        "active_step": 1,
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


def _return_to_services() -> None:
    """Return cleanly from View 2 (Workspace) to View 1 (Landing Page)."""
    st.session_state["case_data"] = None
    st.session_state["user_query"] = ""
    st.session_state["last_audio_bytes"] = None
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
    st.session_state["active_step"] = 1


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
            transcript_slot.info("**Listening and transcribing your voice recording...**")
            st.button(
                "⏹ Stop & Re-record",
                key="stop_during_analysis",
                help="Wrong transcription? Click to cancel and try again.",
            )

    with st.status("Preparing your personalized guidance...", expanded=True) as status:
        try:
            transcript: str | None = None
            if audio_bytes:
                st.write("Transcribing your voice recording...")
                transcript = transcribe_citizen_audio(
                    audio_bytes=audio_bytes,
                    audio_mime_type=audio_mime,
                )
                if transcript:
                    transcript_slot.info(f"**Heard from voice:** {transcript}")
                else:
                    transcript_slot.warning("Could not detect clear speech in the recording.")

            st.write("Checking official Sri Lankan Acts, circulars, and Citizen Charters...")
            result = analyze_citizen_request(
                user_text=user_text,
                audio_bytes=audio_bytes,
                audio_mime_type=audio_mime,
                preferred_language=pref_lang,
                precomputed_transcript=transcript,
            )
            st.write("Building your office sequence and readiness checklist...")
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
            st.session_state["active_step"] = 1
            live_box.empty()
            status.update(label="Guidance ready!", state="complete", expanded=False)
            st.rerun()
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

if st.session_state.get("session_cleared_msg"):
    st.success("All temporary session data and browser-saved progress have been cleared.")
    st.session_state["session_cleared_msg"] = False

case_data: dict[str, Any] | None = st.session_state.get("case_data")

# ==============================================================================
# VIEW 1 — LANDING PAGE (shown when no active service/request is selected)
# ==============================================================================
if case_data is None:
    st.markdown(
        """
        <div class="lifesg-hero">
            <h1>Prepare your government visit without rejections</h1>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Desktop 2-Column Split (stacks cleanly on mobile): Ask Input (Left) + Popular Services 2x2 (Right)
    ask_col, svc_col = st.columns([1.05, 1.0], gap="large")

    with ask_col:
        st.markdown('<div class="micro-label">Ask a Question or Speak</div>', unsafe_allow_html=True)
        with st.container(border=True):
            lang_lbl_col, lang_btn_col, _tail = st.columns([0.9, 0.85, 1.45], gap="small", vertical_alignment="center")
            with lang_lbl_col:
                st.markdown(
                    '<div class="micro-label" style="margin:0;padding:0;line-height:2.1rem;white-space:nowrap;">Reply Language</div>',
                    unsafe_allow_html=True,
                )
            with lang_btn_col:
                current_lang = st.session_state.get("preferred_language", "Auto")
                with st.popover(current_lang, use_container_width=True):
                    for lang_opt in LANGUAGE_OPTIONS:
                        btn_kind = "primary" if lang_opt == current_lang else "secondary"
                        if st.button(lang_opt, type=btn_kind, use_container_width=True, key=f"lang_opt_{lang_opt}"):
                            st.session_state["preferred_language"] = lang_opt
                            st.rerun()

            ask_event = _UNIFIED_ASK_COMPONENT(key="unified_ask_bar")
            ask_payload = (
                ask_event.get("ask_payload")
                if hasattr(ask_event, "get")
                else getattr(ask_event, "ask_payload", None)
            )
            if isinstance(ask_payload, dict):
                if ask_payload.get("type") == "text" and (ask_payload.get("text") or "").strip():
                    _run_analysis(user_text=ask_payload["text"].strip())
                elif ask_payload.get("type") == "audio" and ask_payload.get("dataUrl"):
                    data_url = ask_payload["dataUrl"]
                    if "," in data_url:
                        raw_audio_bytes = base64.b64decode(data_url.split(",", 1)[1])
                        raw_audio_mime = ask_payload.get("mime") or "audio/webm"
                        if raw_audio_bytes:
                            _run_analysis(
                                audio_bytes=raw_audio_bytes,
                                audio_mime=raw_audio_mime,
                            )

    with svc_col:
        st.markdown('<div class="micro-label">Popular Citizen Services</div>', unsafe_allow_html=True)

        row1_c1, row1_c2 = st.columns(2, gap="medium")
        with row1_c1:
            with st.container(border=True):
                st.markdown(
                    '<div class="service-card-title" style="margin-bottom:0.65rem;">Boundary Wall Rule</div>',
                    unsafe_allow_html=True,
                )
                if st.button("Check Boundary Rule →", type="secondary", use_container_width=True, key="card_uda"):
                    _run_analysis(user_text="Can I build a boundary wall with windows facing my neighbor?")
        with row1_c2:
            with st.container(border=True):
                st.markdown(
                    '<div class="service-card-title" style="margin-bottom:0.65rem;">Income Certificate</div>',
                    unsafe_allow_html=True,
                )
                if st.button("Prepare Income Cert →", type="secondary", use_container_width=True, key="card_income"):
                    _run_analysis(user_text="I run a small shop and need an income certificate from the Divisional Secretariat.")

        row2_c1, row2_c2 = st.columns(2, gap="medium")
        with row2_c1:
            with st.container(border=True):
                st.markdown(
                    '<div class="service-card-title" style="margin-bottom:0.65rem;">Jackfruit Tree Felling</div>',
                    unsafe_allow_html=True,
                )
                if st.button("Prepare Tree Permit →", type="secondary", use_container_width=True, key="card_tree"):
                    _run_analysis(user_text="Mage watte kos gas 4k kapanna ona geyak hadanna")
        with row2_c2:
            with st.container(border=True):
                st.markdown(
                    '<div class="service-card-title" style="margin-bottom:0.65rem;">Vehicle Transfer (MTA 6/8)</div>',
                    unsafe_allow_html=True,
                )
                if st.button("Prepare Vehicle Transfer →", type="secondary", use_container_width=True, key="card_vehicle"):
                    _run_analysis(user_text="I just bought a used car and want to transfer ownership to my name.")

    # Full-Width Graphical Footer Image (Landing Page)
    _assets_dir = Path(__file__).parent / "assets"
    _footer_img_path = None
    for _candidate_name in ("welcome_footer.png", "welcome_footer.jpg", "welcome_footer.jpeg", "welcome_footer.webp"):
        _cand = _assets_dir / _candidate_name
        if _cand.is_file():
            _footer_img_path = _cand
            break
    if _footer_img_path is None and _assets_dir.is_dir():
        _chatgpt_imgs = sorted(_assets_dir.glob("ChatGPT Image*.png"), reverse=True)
        if _chatgpt_imgs:
            _footer_img_path = _chatgpt_imgs[0]

    if _footer_img_path is not None:
        _ext = _footer_img_path.suffix.lower().lstrip(".")
        _mime = "image/jpeg" if _ext in ("jpg", "jpeg") else f"image/{_ext}"
        _b64 = base64.b64encode(_footer_img_path.read_bytes()).decode("ascii")
        st.markdown(
            f"""
            <style>
            @media (min-width: 900px) {{
                html, body,
                [data-testid="stAppViewContainer"],
                [data-testid="stMain"],
                section.main {{
                    overflow: hidden !important;
                    height: 100vh !important;
                    max-height: 100vh !important;
                }}
                .block-container {{
                    padding-top: 0.75rem !important;
                    padding-bottom: 0 !important;
                }}
                .lifesg-hero {{
                    padding: 1.1rem 1.5rem !important;
                    margin-top: 0.25rem !important;
                    margin-bottom: 0.9rem !important;
                }}
                div[data-testid="stVerticalBlockBorderWrapper"] {{
                    padding: 0.9rem 1.15rem !important;
                }}
                .sl-footer-img-banner {{
                    position: fixed !important;
                    left: 0 !important;
                    right: 0 !important;
                    bottom: 0 !important;
                    width: 100vw !important;
                    height: clamp(245px, 38vh, 360px) !important;
                    margin: 0 !important;
                    border: none !important;
                    border-radius: 0 !important;
                    box-shadow: none !important;
                    z-index: 10 !important;
                }}
                .sl-footer-img-banner img {{
                    width: 100% !important;
                    height: 100% !important;
                    object-fit: cover !important;
                    object-position: center 15% !important;
                }}
            }}
            </style>
            <div class="sl-footer-img-banner">
                <img src="data:{_mime};base64,{_b64}" alt="Welcome to SahanaGov" />
            </div>
            """,
            unsafe_allow_html=True,
        )


# ==============================================================================
# VIEW 2 — GUIDED 3-STEP SERVICE WORKSPACE
# ==============================================================================
else:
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

    # Clean Top Bar: Back to Services | Centered Service Title | Symmetric Spacer
    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
    top_left, top_mid, top_right = st.columns([1.3, 2.8, 1.3], vertical_alignment="center")
    with top_left:
        if st.button("← Back to Services", type="secondary", use_container_width=True, key="top_back_btn"):
            _return_to_services()
            st.rerun()
    with top_mid:
        st.markdown(
            f"<h2 style='margin:0;text-align:center;font-size:1.35rem;'>{html.escape(str(service_name))}</h2>",
            unsafe_allow_html=True,
        )
    with top_right:
        st.empty()

    # Echo Voice playback when recorded
    if st.session_state.get("last_audio_bytes"):
        st.audio(
            st.session_state["last_audio_bytes"],
            format=st.session_state.get("last_audio_mime", "audio/wav"),
        )
    if voice_transcript:
        st.caption(f"**Heard from voice:** {voice_transcript}")

    if not is_grounded:
        st.markdown(
            '<div class="fds-alert fds-alert-warning">'
            "This topic isn't inside our loaded official circulars yet. Please confirm exact requirements with the relevant Sri Lankan office."
            "</div>",
            unsafe_allow_html=True,
        )

    # Law-only services (e.g. Boundary Wall Rule): Single-card legal answer
    if intent == "law_only":
        law_summary = case_data.get("law_summary", "")
        law_citation = case_data.get("law_citation", "")
        with st.container(border=True):
            st.markdown('<div class="micro-label">Rules &amp; Laws You Must Know</div>', unsafe_allow_html=True)
            st.write(law_summary)
            if law_citation:
                st.markdown(
                    f'<div class="fds-alert fds-alert-info"><strong>Official Citation:</strong> {html.escape(str(law_citation))}</div>',
                    unsafe_allow_html=True,
                )

    # Guided 3-Step Workspace for Services with Checklists, Docs & Forms
    else:
        office_sequence = case_data.get("office_sequence") or []
        required_docs = case_data.get("required_documents") or []
        estimated_time = case_data.get("estimated_time", "")

        step3_label = "3. Blank Form Guide" if form_type == "paper_only" else "3. Download Form"
        step_options = [
            "1. Rules & Checklist",
            "2. Verify Documents",
            step3_label,
        ]
        current_step = int(st.session_state.get("active_step", 1))
        if current_step not in (1, 2, 3):
            current_step = 1

        # Clickable 3-Step Progress Bar
        s_cols = st.columns(3, gap="small")
        for idx, label in enumerate(step_options, start=1):
            btn_type = "primary" if current_step == idx else "secondary"
            if s_cols[idx - 1].button(label, type=btn_type, use_container_width=True, key=f"nav_step_{idx}"):
                st.session_state["active_step"] = idx
                st.rerun()

        st.markdown("<div style='height:6px'></div>", unsafe_allow_html=True)

        # ----------------------------------------------------------------------
        # STEP 1: Rules, Office Sequence & Merged Document Checklist (2-Col Desktop)
        # ----------------------------------------------------------------------
        if current_step == 1:
            left_info_col, right_chk_col = st.columns([1.15, 0.95], gap="large")

            with left_info_col:
                if case_data.get("law_summary") or case_data.get("law_citation"):
                    law_summary = case_data.get("law_summary", "")
                    law_citation = case_data.get("law_citation", "")
                    with st.container(border=True):
                        st.markdown('<div class="micro-label">Rules &amp; Laws You Must Know</div>', unsafe_allow_html=True)
                        st.write(law_summary)
                        if law_citation:
                            st.markdown(
                                f'<div class="fds-alert fds-alert-info"><strong>Official Citation:</strong> {html.escape(str(law_citation))}</div>',
                                unsafe_allow_html=True,
                            )

                if office_sequence or estimated_time:
                    steps_html = "".join(
                        f'<div class="fds-timeline-item">'
                        f'<div class="fds-timeline-badge">{i}</div>'
                        f'<div>{html.escape(str(step))}</div>'
                        f'</div>'
                        for i, step in enumerate(office_sequence, start=1)
                    )
                    time_html = (
                        f'<div style="margin-top:0.85rem;">'
                        f'<span class="fds-pill fds-pill-primary">Citizen Charter Time: {html.escape(str(estimated_time))}</span>'
                        f'</div>'
                        if estimated_time
                        else ""
                    )
                    with st.container(border=True):
                        st.markdown(f'<div class="fds-timeline">{steps_html}</div>{time_html}', unsafe_allow_html=True)

            with right_chk_col:
                with st.container(border=True):
                    st.markdown('<div class="micro-label">Required Documents Checklist</div>', unsafe_allow_html=True)
                    if required_docs:
                        total_docs = len(required_docs)
                        checked_count = 0
                        ai_verified_set = set(st.session_state.get("ai_verified_doc_indices", []))
                        for idx, doc_item in enumerate(required_docs):
                            chk_key = f"chk_doc_{idx}"
                            if chk_key not in st.session_state:
                                st.session_state[chk_key] = bool(st.session_state["checked_docs"].get(str(idx), False))
                            is_checked = st.checkbox(doc_item, key=chk_key)
                            st.session_state["checked_docs"][str(idx)] = is_checked
                            if str(idx) in ai_verified_set:
                                st.caption("↳ Auto-checked because our AI verified this document as valid (you can uncheck anytime).")
                            if is_checked:
                                checked_count += 1

                        readiness_pct = round(100 * checked_count / total_docs)
                        st.progress(readiness_pct / 100.0)
                        if checked_count == total_docs:
                            st.success(
                                f"**{readiness_pct}% Ready!** All {total_docs} required documents are checked off. Bring originals to the counter."
                            )
                        else:
                            remaining = total_docs - checked_count
                            st.caption(
                                f"**Counter Readiness: {readiness_pct}%** — {checked_count} of {total_docs} documents ready ({remaining} remaining)."
                            )

                        with st.expander("Copy WhatsApp-Ready Checklist"):
                            st.code(
                                _build_whatsapp_checklist_text(case_data, st.session_state["checked_docs"]),
                                language=None,
                            )
                    else:
                        st.info("No supporting documents required for this step.")

                if st.button("Next: Check Your Documents →", type="primary", use_container_width=True, key="go_step_2"):
                    st.session_state["active_step"] = 2
                    st.rerun()

        # ----------------------------------------------------------------------
        # STEP 2: Verify Your Documents (Merged 1-Click Flow + Optional Preview)
        # ----------------------------------------------------------------------
        elif current_step == 2:
            with st.container(border=True):
                st.markdown('<div class="micro-label">Verify Supporting Documents</div>', unsafe_allow_html=True)
                st.markdown(
                    '<div class="fds-alert fds-alert-info">'
                    "<strong>Private by Design:</strong> Your NIC, phone, and account numbers are automatically blacked out "
                    "on your device before AI checks your documents."
                    "</div>",
                    unsafe_allow_html=True,
                )

                MAX_VERIFY_FILES = 5
                uploaded_docs = st.file_uploader(
                    f"Upload up to {MAX_VERIFY_FILES} supporting documents (JPG, PNG, or PDF)",
                    type=["jpg", "jpeg", "png", "pdf"],
                    accept_multiple_files=True,
                    key="doc_uploader",
                )

                selected_files = list(uploaded_docs or [])
                if len(selected_files) > MAX_VERIFY_FILES:
                    st.warning(
                        f"You selected {len(selected_files)} files. Only the first **{MAX_VERIFY_FILES}** files will be checked at once."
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

                    # Single 1-click button: masks locally first, then verifies redacted copies in parallel
                    if st.button(
                        f"Verify Documents ({len(selected_files)} File{'s' if len(selected_files) > 1 else ''})",
                        type="primary",
                        use_container_width=True,
                        key="verify_one_click_btn",
                    ):
                        with st.status("Protecting personal details & checking documents...", expanded=True) as v_status:
                            try:
                                masked_batch: list[dict[str, Any]] = []
                                for f_idx, up_file in enumerate(selected_files):
                                    p_idx = page_choices.get(f_idx, 0)
                                    st.write(f"Blacking out sensitive IDs on `{up_file.name}` (Page {p_idx + 1}) on your device...")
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
                                st.write(f"Checking {len(masked_batch)} redacted document(s) in parallel...")

                                def _verify_one(doc_item: dict[str, Any]) -> dict[str, Any]:
                                    res = verify_redacted_document(
                                        redacted_image_bytes=doc_item["redacted_bytes"],
                                        required_documents_list=required_docs,
                                        service_name=service_name,
                                        user_language=output_lang,
                                    )
                                    res["source_file"] = doc_item["source"]
                                    return res

                                with ThreadPoolExecutor(max_workers=min(5, max(1, len(masked_batch)))) as pool:
                                    batch_verified = list(pool.map(_verify_one, masked_batch))

                                for item, verification in zip(masked_batch, batch_verified):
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
                                v_status.update(label="Document check complete!", state="complete", expanded=False)
                                st.rerun()
                            except Exception as exc:
                                v_status.update(label="Verification failed", state="error", expanded=True)
                                st.error(f"Could not verify documents: {exc}")

            # Verification Results (PASS / FAIL cards)
            if st.session_state["verified_docs"]:
                with st.container(border=True):
                    st.markdown('<div class="micro-label">Verification Results</div>', unsafe_allow_html=True)
                    for idx, v in enumerate(st.session_state["verified_docs"], start=1):
                        doc_name = html.escape(str(v.get("document_type", "Document")))
                        src_label = html.escape(f" ({v['source_file']})") if v.get("source_file") else ""
                        summary_html = html.escape(str(v.get("summary", "")))
                        if v.get("is_valid"):
                            st.markdown(
                                f'<div class="fds-alert fds-alert-success">'
                                f'<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;">'
                                f'<strong>{idx}. {doc_name}{src_label}</strong>'
                                f'<span class="fds-pill fds-pill-success">PASS</span>'
                                f'</div>'
                                f'<div>{summary_html}</div>'
                                f'</div>',
                                unsafe_allow_html=True,
                            )
                        else:
                            warnings = v.get("missing_items_or_warnings") or []
                            warn_items = "".join(f"<li>{html.escape(str(w))}</li>" for w in warnings)
                            warn_ul = f'<ul style="margin:6px 0 0 18px;padding:0;">{warn_items}</ul>' if warn_items else ""
                            st.markdown(
                                f'<div class="fds-alert fds-alert-error">'
                                f'<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;">'
                                f'<strong>{idx}. {doc_name}{src_label}</strong>'
                                f'<span class="fds-pill fds-pill-error">FAIL</span>'
                                f'</div>'
                                f'<div>{summary_html}</div>'
                                f'{warn_ul}'
                                f'</div>',
                                unsafe_allow_html=True,
                            )

                # Optional Masked Preview Expander
                pending_docs: list[dict[str, Any]] = st.session_state.get("pending_redacted_docs", [])
                if pending_docs:
                    with st.expander("Preview Masked Documents Sent to AI"):
                        st.caption("These are the privacy-masked images checked by AI (sensitive IDs blacked out on your device).")
                        p_cols = st.columns(min(2, len(pending_docs)), gap="medium")
                        for d_idx, item in enumerate(pending_docs):
                            with p_cols[d_idx % len(p_cols)]:
                                count = item.get("redacted_count", 0)
                                st.image(
                                    item["redacted_bytes"],
                                    caption=f"{item['source']} — {count} detail(s) masked",
                                    use_container_width=True,
                                )

            next_step_btn_label = "Next: Blank Form Guide →" if form_type == "paper_only" else "Next: Auto-Fill Official Form →"
            nav_back_col, nav_next_col = st.columns([1, 2])
            with nav_back_col:
                if st.button("← Back to Rules", type="secondary", use_container_width=True, key="back_to_step_1"):
                    st.session_state["active_step"] = 1
                    st.rerun()
            with nav_next_col:
                if st.button(next_step_btn_label, type="primary", use_container_width=True, key="go_step_3"):
                    st.session_state["active_step"] = 3
                    st.rerun()

        # ----------------------------------------------------------------------
        # STEP 3: Review & Download Official Form (or Blank Form Guide)
        # ----------------------------------------------------------------------
        elif current_step == 3:
            if form_type == "online_pdf":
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

                with st.container(border=True):
                    if template_id == "nic_drp_1_7_8" and official_form_path:
                        meta = FORM_TEMPLATES["nic_drp_1_7_8"]
                        st.markdown(
                            f'<span class="pdpa-badge">Official Form: {html.escape(meta["title"])}</span>',
                            unsafe_allow_html=True,
                        )
                        st.caption(
                            "Details from your uploaded documents are auto-filled privately on your device below. "
                            "Review or edit anything before creating your print-ready PDF."
                        )

                        with st.expander("Preview Blank Official Form (Page 1)"):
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
                                "Prepare Print-Ready DRP Form B",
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
                            st.success("Your official DRP Form B is ready to download and print!")
                            with st.expander("Preview Filled Form (Page 1 & Page 2)"):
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
                                label="⬇ Download Print-Ready PDF",
                                data=st.session_state["generated_pdf_bytes"],
                                file_name=st.session_state.get("generated_pdf_name", "DRP_Form_B_NIC_Application_Filled.pdf"),
                                mime="application/pdf",
                                type="primary",
                                use_container_width=True,
                            )

                    elif template_id == "mta6_mta8" and official_form_path:
                        meta = FORM_TEMPLATES["mta6_mta8"]
                        st.markdown(
                            f'<span class="pdpa-badge">Official Form: {html.escape(meta["title"])}</span>',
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
                        st.markdown(
                            f'<div class="fds-alert fds-alert-info">'
                            f"<strong>{filled_count}/{total_count} fields auto-filled</strong> from your uploaded documents — "
                            f"personal ID numbers were auto-filled privately on your device."
                            f"</div>",
                            unsafe_allow_html=True,
                        )

                        with st.expander("Preview Blank Official DMT Form (Page 1)"):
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
                                transferor_nic = st.text_input("Transferor NIC", value=prefill_mta["transferor_nic"])
                            transferor_address = st.text_input("Transferor Address", value=prefill_mta["transferor_address"])

                            st.markdown("**3. Transferee / Buyer (Form MTA 8)**")
                            b1, b2 = st.columns(2)
                            with b1:
                                transferee_name = st.text_input("Transferee Full Name", value=prefill_mta["transferee_name"])
                                transferee_address = st.text_input("Transferee Address", value=prefill_mta["transferee_address"])
                                divisional_secretariat = st.text_input("Divisional Secretariat", value=prefill_mta["divisional_secretariat"])
                            with b2:
                                transferee_nic = st.text_input("Transferee NIC", value=prefill_mta["transferee_nic"])
                                transferee_city = st.text_input("Transferee City / Town", value=prefill_mta["transferee_city"])
                                district = st.text_input("District", value=prefill_mta["district"])

                            submitted_mta = st.form_submit_button(
                                "Prepare Print-Ready MTA 6 & MTA 8 PDF",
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
                            st.success("Your official DMT Form MTA 6 & MTA 8 is ready to download and print!")
                            with st.expander("Preview Filled Official Form (MTA 6 & MTA 8)"):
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
                                label="⬇ Download Print-Ready PDF",
                                data=st.session_state["generated_pdf_bytes"],
                                file_name=st.session_state.get("generated_pdf_name", "DMT_MTA6_MTA8_Vehicle_Transfer.pdf"),
                                mime="application/pdf",
                                type="primary",
                                use_container_width=True,
                            )

                    elif template_id == "timber_cutting_permit" and official_form_path:
                        meta = FORM_TEMPLATES["timber_cutting_permit"]
                        st.markdown(
                            f'<span class="pdpa-badge">Official Form: {html.escape(meta["title"])}</span>',
                            unsafe_allow_html=True,
                        )
                        st.caption(
                            "Fill or review your details in English/transliterated text below before stamping onto Page 1 "
                            "of the official KTN/ADM/FORM-11 PDF (Pages 2 & 3 remain blank for the Grama Niladhari & Timber Committee)."
                        )

                        with st.expander("Preview Blank Official Form (Page 1)"):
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
                                "Prepare Print-Ready Timber Cutting Permit",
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
                            st.success("Your official Timber Cutting Permit (KTN/ADM/FORM-11) is ready to download and print!")
                            with st.expander("Preview Filled Official Form (Page 1)"):
                                st.image(
                                    render_upload_to_jpeg_bytes(
                                        st.session_state["generated_pdf_bytes"], "filled_timber.pdf", page_index=0
                                    ),
                                    caption="Page 1 (Filled — Pages 2 & 3 preserved for GN & Timber Committee)",
                                    use_container_width=True,
                                )
                            st.download_button(
                                label="⬇ Download Print-Ready PDF",
                                data=st.session_state["generated_pdf_bytes"],
                                file_name=st.session_state.get(
                                    "generated_pdf_name", "KTN_ADM_FORM_11_Timber_Cutting_Permit_Filled.pdf"
                                ),
                                mime="application/pdf",
                                type="primary",
                                use_container_width=True,
                            )
                    else:
                        st.caption(
                            "Official form template for this specific service isn't mapped yet — "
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
                            submitted = st.form_submit_button("Prepare Print-Ready PDF", type="primary", use_container_width=True)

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
                                label="⬇ Download Print-Ready PDF",
                                data=st.session_state["generated_pdf_bytes"],
                                file_name=st.session_state.get("generated_pdf_name", "sahanagov_application.pdf"),
                                mime="application/pdf",
                                type="primary",
                                use_container_width=True,
                            )

            elif form_type == "paper_only":
                with st.container(border=True):
                    st.markdown('<div class="micro-label">How to Fill Your Paper Form</div>', unsafe_allow_html=True)
                    st.caption(
                        "Have an empty paper form from the office? Take a photo or upload a PDF of the blank form "
                        "(before writing any personal details) to get simple, box-by-box instructions on what to fill in "
                        "and which sections to leave for the officer."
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

                        if st.button("Decode Blank Form Boxes", type="primary", use_container_width=True):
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
                                    f_status.update(label="Form guide ready!", state="complete", expanded=False)
                                except Exception as exc:
                                    f_status.update(label="Could not decode form", state="error", expanded=True)
                                    st.error(f"Could not generate form guide: {exc}")

                    guide_data = st.session_state.get("paper_form_guide")
                    if guide_data:
                        st.success(f"**Form Guide: {guide_data.get('form_title', 'Paper Form')}**")
                        for step in guide_data.get("steps", []):
                            tag = "LEAVE BLANK (Office Use)" if step.get("leave_blank") else "Write Here"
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

            if st.button("← Back to Verify Documents", type="secondary", use_container_width=True, key="back_to_step_2"):
                st.session_state["active_step"] = 2
                st.rerun()

    # Clean Secondary Footer Actions in View 2
    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
    f1, f2, f3 = st.columns(3)
    with f1:
        if st.button("Save Progress", type="secondary", use_container_width=True, key="footer_save"):
            payload = {
                "user_query": st.session_state.get("user_query", ""),
                "case_data": case_data,
                "verified_docs": st.session_state.get("verified_docs", []),
                "checked_docs": st.session_state.get("checked_docs", {}),
                "preferred_language": st.session_state.get("preferred_language", "Auto"),
            }
            local_storage.setItem(LOCAL_STORAGE_KEY, json.dumps(payload))
            st.success("Progress saved in your browser (0 server storage).")
    with f2:
        if st.button("Start a New Request", type="secondary", use_container_width=True, key="footer_new_req"):
            _return_to_services()
            st.rerun()
    with f3:
        if st.button("Clear & Delete Data", type="secondary", use_container_width=True, key="footer_clear"):
            _clear_all_session_data(local_storage)
            st.rerun()
