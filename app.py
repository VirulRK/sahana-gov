"""
SahanaGov — Zero-Rejection Government Preparation Assistant
DevFest Sri Lanka 2026 (Track 1: Government Digitalisation)
100% Citizen-Only | Hybrid Local + Cloud AI | Zero-Retention Privacy (PDPA 2027 Aligned)
"""

from __future__ import annotations

import base64
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import html
import json
import re
import time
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
    generate_paper_form_guide_pdf,
    get_official_form_path,
)
from pii_scrubber import (
    get_upload_page_count,
    redact_pii_locally,
    render_upload_to_jpeg_bytes,
)

LOCAL_STORAGE_KEY = "sahanagov_saved_case"
LANGUAGE_OPTIONS = ["Auto", "English", "Sinhala", "Tamil"]
MAX_UPLOAD_MB = 20
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024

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
  const { parentElement, setTriggerValue, data } = component;
  const barEl = parentElement.querySelector('#composer-bar');
  const inputEl = parentElement.querySelector('#ask-input');
  const recIndicator = parentElement.querySelector('#rec-indicator');
  const recTimer = parentElement.querySelector('#rec-timer');
  const micBtn = parentElement.querySelector('#btn-mic');
  const sendBtn = parentElement.querySelector('#btn-send');
  const cancelBtn = parentElement.querySelector('#btn-cancel');
  const hintEl = parentElement.querySelector('#composer-hint');
  if (inputEl && data && data.placeholder) {
    inputEl.placeholder = data.placeholder;
  }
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
    page_title="Serve Lanka — Citizen Preparation Assistant",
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


def _empty_local_pii_ram() -> dict[str, Any]:
    return {
        "nics": [],
        "phones": [],
        "names": [],
        "accounts": [],
        "transferor_nic": "",
        "transferee_nic": "",
        "transferor_name": "",
        "transferee_name": "",
    }


def _pick_fuller_name(*candidates: Any) -> str:
    """Return the most complete non-empty name (preferring full local RAM names over redaction-clipped stubs like 'K.')."""
    cleaned = [c.strip() for c in candidates if isinstance(c, str) and c.strip()]
    if not cleaned:
        return ""
    return max(cleaned, key=len)


def _get_best_citizen_name(ext: dict[str, Any], ram: dict[str, Any]) -> str:
    """Recover the citizen's full name from Vision fields or local PDPA RAM."""
    parts_name = " ".join(
        p.strip()
        for p in [ext.get("family_name", ""), ext.get("given_name", ""), ext.get("surname", "")]
        if isinstance(p, str) and p.strip()
    )
    return _pick_fuller_name(
        ext.get("full_name", ""),
        parts_name,
        ext.get("transferee_name", ""),
        ram.get("transferee_name", ""),
        (ram.get("names") or [""])[0],
        ext.get("transferor_name", ""),
        ram.get("transferor_name", ""),
    )


def _get_best_citizen_address(ext: dict[str, Any]) -> str:
    """Recover the citizen's residential address from Vision fields."""
    joined = ", ".join(
        p.strip()
        for p in [ext.get("house_no", ""), ext.get("street", ""), ext.get("city", "")]
        if isinstance(p, str) and p.strip()
    )
    if joined:
        return joined
    for cand in (ext.get("transferee_address", ""), ext.get("transferor_address", "")):
        if isinstance(cand, str) and cand.strip():
            return cand.strip()
    return ""


def _split_full_name_for_nic(full_name: str) -> tuple[str, str, str]:
    """Split a full name into (family_name, given_name, surname) for DRP Form B fallback."""
    tokens = [t for t in str(full_name or "").strip().split() if t]
    if not tokens:
        return ("", "", "")
    if len(tokens) == 1:
        return ("", tokens[0], "")
    if len(tokens) == 2:
        return ("", tokens[0], tokens[1])
    return (" ".join(tokens[:-2]), tokens[-2], tokens[-1])


def _infer_sex_from_sl_nic(nic: str) -> str:
    """Infer gender from official Sri Lankan NIC day-of-year digits (DDD > 500 = Female)."""
    clean = re.sub(r"[^0-9A-Za-z]", "", str(nic or "")).upper()
    day_digits: int | None = None
    if len(clean) == 12 and clean.isdigit():
        day_digits = int(clean[4:7])
    elif len(clean) == 10 and clean[:9].isdigit() and clean[9] in ("V", "X"):
        day_digits = int(clean[2:5])
    if day_digits is None:
        return ""
    if 1 <= day_digits <= 366:
        return "Male"
    if 501 <= day_digits <= 866:
        return "Female"
    return ""


def _build_local_citizen_profile(ext: dict[str, Any], ram: dict[str, Any]) -> dict[str, str]:
    """Build a 100% local citizen profile from extracted Vision fields + local PDPA RAM."""
    full_name = _get_best_citizen_name(ext, ram)
    # Split Sri Lankan names cleanly (e.g. "K. L. G. Kamal Perera" -> first="Kamal", middle="K. L. G.", last="Perera")
    tokens = [t for t in full_name.split() if t]
    initial_tokens: list[str] = []
    word_tokens: list[str] = []
    for tok in tokens:
        bare = tok.replace(".", "")
        if len(bare) <= 2 and tok.endswith(".") or (len(bare) == 1 and bare.isalpha()):
            initial_tokens.append(tok)
        else:
            word_tokens.append(tok)

    if word_tokens:
        first_name = ext.get("given_name") or word_tokens[0]
        last_name = ext.get("surname") or (word_tokens[-1] if len(word_tokens) >= 2 else "")
        mid_words = word_tokens[1:-1] if len(word_tokens) > 2 else []
        middle_name = " ".join([*initial_tokens, *mid_words]).strip()
    else:
        _, first_name, last_name = _split_full_name_for_nic(full_name)
        middle_name = ""

    nic = (ram.get("transferee_nic") or (ram.get("nics") or [""])[0] or "").strip()
    phone = ((ram.get("phones") or [""])[0] or "").strip()

    dob_raw = "".join(ch for ch in str(ext.get("dob_yyyymmdd") or "") if ch.isdigit())
    dob_fmt = ""
    dob_with_age = ""
    if len(dob_raw) == 8:
        try:
            y, m, d = int(dob_raw[:4]), int(dob_raw[4:6]), int(dob_raw[6:8])
            dob_date = datetime.date(y, m, d)
            dob_fmt = dob_date.strftime("%d/%m/%Y")
            today = datetime.date.today()
            age = today.year - dob_date.year - ((today.month, today.day) < (dob_date.month, dob_date.day))
            dob_with_age = f"{dob_fmt} (Age {age})" if 0 <= age <= 120 else dob_fmt
        except ValueError:
            dob_fmt = dob_raw
            dob_with_age = dob_raw

    sex = str(ext.get("sex") or "").strip() or _infer_sex_from_sl_nic(nic)
    house_street = ", ".join(p.strip() for p in [ext.get("house_no", ""), ext.get("street", "")] if isinstance(p, str) and p.strip())
    city = str(ext.get("city") or ext.get("transferee_city") or "").strip()
    full_addr = _get_best_citizen_address(ext)
    if not house_street and full_addr:
        house_street = full_addr.split(",")[0].strip()

    return {
        "full_name": full_name,
        "first_name": str(first_name or "").strip(),
        "middle_name": str(middle_name or "").strip(),
        "last_name": str(last_name or "").strip(),
        "nic": nic,
        "phone": phone,
        "email": str(ext.get("email") or "").strip(),
        "dob": dob_fmt,
        "dob_with_age": dob_with_age,
        "sex": sex,
        "civil_status": str(ext.get("civil_status") or "").strip(),
        "occupation": str(ext.get("occupation") or "").strip(),
        "address_line_1": house_street,
        "address_line_2": city,
        "full_address": full_addr,
        "city": city,
        "postal_code": str(ext.get("postal_code") or "").strip(),
        "district": str(ext.get("transferee_district") or ext.get("district") or "").strip(),
        "ds_division": str(ext.get("ds_division") or ext.get("divisional_secretariat") or "").strip(),
        "gn_division": str(ext.get("gn_division") or "").strip(),
        "deed_no_date": str(ext.get("deed_no_date") or "").strip(),
        "plan_no_date": str(ext.get("plan_no_date") or "").strip(),
        "lot_no": str(ext.get("lot_no") or "").strip(),
        "vehicle_no": str(ext.get("vehicle_no") or "").strip(),
    }


def _resolve_paper_box_value(step: dict[str, Any], profile: dict[str, str]) -> str:
    """Resolve a known local citizen value for a blank paper form box without sending PII to cloud."""
    if step.get("leave_blank"):
        return ""
    lbl = str(step.get("field_label") or "").lower()
    desc = str(step.get("what_to_write") or "").lower()
    mapped = str(step.get("mapped_field") or "none").strip().lower()

    # Check explicit semantic tag from Vision first
    if mapped and mapped != "none":
        if mapped == "dob" and ("age" in lbl or "age" in desc):
            return profile.get("dob_with_age") or profile.get("dob", "")
        val = profile.get(mapped, "")
        if val:
            return val

    # Deterministic fallback matcher on box label (English, Sinhala & Tamil)
    if any(
        k in lbl
        for k in (
            "father",
            "mother",
            "spouse",
            "witness",
            "employer",
            "guarantor",
            "business name",
            "company",
            "land name",
            "පියා",
            "මව",
            "සාක්ෂි",
            "ඉඩමේ නම",
            "ව්‍යාපාරයේ නම",
        )
    ):
        return ""
    if any(k in lbl for k in ("first name", "given name", "මුල් නම")):
        return profile.get("first_name", "")
    if any(k in lbl for k in ("middle name", "initials", "මුලකුරු")):
        return profile.get("middle_name", "")
    if any(k in lbl for k in ("last name", "surname", "family name", "වාසගම", "පෙළපත් නම")):
        return profile.get("last_name", "")
    if (
        "full name" in lbl
        or ("applicant" in lbl and "name" in lbl)
        or lbl.strip().rstrip("*:") in ("name", "නම", "සම්පූර්ණ නම")
        or any(k in lbl for k in ("සම්පූර්ණ නම", "අයදුම්කරුගේ නම", "முழுப் பெயர்"))
    ):
        return profile.get("full_name", "")
    if any(k in lbl for k in ("mobile", "phone", "telephone", "contact no", "tel", "දුරකථන", "ජංගම", "தொலைபேசி")):
        return profile.get("phone", "")
    if any(k in lbl for k in ("email", "e-mail", "විද්‍යුත් තැපැල්", "மின்னஞ்சல்")):
        return profile.get("email", "")
    if any(k in lbl for k in ("date of birth", "dob", "birth date", "උපන් දිනය", "பிறந்த திகதி")):
        return (profile.get("dob_with_age") if ("age" in lbl or "age" in desc or "වයස" in lbl) else profile.get("dob")) or ""
    if any(k in lbl for k in ("gender", "sex", "ස්ත්‍රී", "පුරුෂ", "பால்")):
        return profile.get("sex", "")
    if any(k in lbl for k in ("nic", "identity card", "national id", "ජාතික හැඳුනුම්පත්", "ජා.හැ.අ", "හැඳුනුම්පත් අංකය", "தேசிய அடையாள")):
        return profile.get("nic", "")
    if any(k in lbl for k in ("address line 1", "street", "house no", "නිවසේ අංකය", "වීදිය", "පාර")):
        return profile.get("address_line_1", "")
    if any(k in lbl for k in ("address line 2", "village", "town", "city", "ගම", "නගරය")):
        return profile.get("address_line_2") or profile.get("city", "")
    if any(k in lbl for k in ("address", "ලිපිනය", "முகவரி")):
        return profile.get("full_address", "")
    if any(k in lbl for k in ("postal", "zip", "තැපැල් කේතය")):
        return profile.get("postal_code", "")
    if any(k in lbl for k in ("divisional secretariat", "d.s", "ds division", "ප්‍රාදේශීය ලේකම්", "ප්‍රා.ලේ", "பிரதேச செயலகம்")):
        return profile.get("ds_division", "")
    if any(k in lbl for k in ("grama niladhari", "g.n", "gn division", "ග්‍රාම නිලධාරී", "ග්‍රා.නි", "கிராம அலுவலர்")):
        return profile.get("gn_division", "")
    if any(k in lbl for k in ("district", "දිස්ත්‍රික්කය", "மாவட்டம்")):
        return profile.get("district", "")
    if any(k in lbl for k in ("civil status", "marital", "විවාහක", "අවිවාහක")):
        return profile.get("civil_status", "")
    if any(k in lbl for k in ("occupation", "profession", "රැකියාව", "தொழில்")):
        return profile.get("occupation", "")
    if any(k in lbl for k in ("deed", "ඔප්පු")):
        return profile.get("deed_no_date", "")
    if any(k in lbl for k in ("survey plan", "plan no", "පිඹුරු", "මැනුම් සැලැස්ම")):
        return profile.get("plan_no_date", "")
    if any(k in lbl for k in ("lot no", "කැබැලි අංකය")):
        return profile.get("lot_no", "")
    if ("vehicle" in lbl and ("no" in lbl or "number" in lbl or "reg" in lbl)) or "වාහන අංකය" in lbl:
        return profile.get("vehicle_no", "")
    return ""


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
        "local_pii_ram": _empty_local_pii_ram(),
        "extracted_fields": {},
        "doc_low_confidence_fields": [],
        "doc_detected_languages": [],
        "prefill_version": 0,
        "paper_guide_version": 0,
        "paper_guide_pdf_bytes": None,
        "pending_redacted_docs": [],
        "paper_form_guide": None,
        "show_paper_form_helper": False,
        "selected_district": "",
        "selected_division": "",
        "generated_pdf_bytes": None,
        "generated_pdf_name": "",
        "pdf_preview_payload": None,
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
    st.session_state["local_pii_ram"] = _empty_local_pii_ram()
    st.session_state["extracted_fields"] = {}
    st.session_state["doc_low_confidence_fields"] = []
    st.session_state["doc_detected_languages"] = []
    st.session_state["prefill_version"] = int(st.session_state.get("prefill_version", 0)) + 1
    st.session_state["pending_redacted_docs"] = []
    st.session_state["paper_form_guide"] = None
    st.session_state["paper_guide_pdf_bytes"] = None
    st.session_state["show_paper_form_helper"] = False
    st.session_state["generated_pdf_bytes"] = None
    st.session_state["generated_pdf_name"] = ""
    st.session_state["pdf_preview_payload"] = None
    st.session_state["active_step"] = 1


class _FrostedLoader:
    """Centered frosted popup overlay with civic ring animation and real progressive bar."""

    _ICONS: dict[str, str] = {
        "service": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2L3 7v6c0 5 3.8 9.2 9 10 5.2-.8 9-5 9-10V7l-9-5z"></path><polyline points="9 12 11 14 15 10"></polyline></svg>',
        "verify": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><polyline points="9 15 11 17 15 13"></polyline></svg>',
        "pdf": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 6 2 18 2 18 9"></polyline><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"></path><rect x="6" y="14" width="12" height="8"></rect></svg>',
    }

    def __init__(
        self,
        title: str,
        step_text: str,
        icon: str = "service",
        footnote: str = "Usually takes a few seconds",
        progress: int = 12,
        stage: str = "Progress",
    ) -> None:
        self._slot = st.empty()
        self._title = title
        self._step = step_text
        self._icon = icon
        self._footnote = footnote
        self._progress = max(0, min(100, int(progress)))
        self._stage = stage

    def _render(self) -> None:
        svg = self._ICONS.get(self._icon, self._ICONS["service"])
        pct = self._progress
        self._slot.markdown(
            '<div class="sg-loader-backdrop">'
            '<div class="sg-loader-card">'
            '<div class="sg-loader-ring-wrap">'
            '<div class="sg-loader-ring-outer"></div>'
            '<div class="sg-loader-ring-inner"></div>'
            f'<div class="sg-loader-core">{svg}</div>'
            '</div>'
            f'<div class="sg-loader-title">{html.escape(self._title)}</div>'
            f'<div class="sg-loader-step">{html.escape(self._step)}</div>'
            '<div class="sg-loader-prog-head">'
            f'<span>{html.escape(self._stage)}</span>'
            f'<span class="sg-loader-prog-pct">{pct}%</span>'
            '</div>'
            f'<div class="sg-loader-bar-track"><div class="sg-loader-bar-fill" style="width:{pct}%;"></div></div>'
            f'<div class="sg-loader-foot">{html.escape(self._footnote)}</div>'
            '</div>'
            '</div>',
            unsafe_allow_html=True,
        )

    def update(
        self,
        step_text: str,
        title: str | None = None,
        progress: int | None = None,
        stage: str | None = None,
    ) -> None:
        if title is not None:
            self._title = title
        if progress is not None:
            self._progress = max(0, min(100, int(progress)))
        if stage is not None:
            self._stage = stage
        self._step = step_text
        self._render()

    def close(self) -> None:
        self._slot.empty()

    def __enter__(self) -> "_FrostedLoader":
        self._render()
        return self

    def __exit__(self, _exc_type: Any, _exc: Any, _tb: Any) -> bool:
        self.close()
        return False


def _render_pdf_pages_for_preview(
    pdf_bytes: bytes,
    page_labels: dict[int, str] | None = None,
    loader: _FrostedLoader | None = None,
) -> list[tuple[str, bytes]]:
    """Render every page of a generated PDF to crisp JPEG bytes with per-page progress."""
    total_pages = get_upload_page_count(pdf_bytes, filename="print_ready.pdf")
    labels = page_labels or {}
    rendered: list[tuple[str, bytes]] = []
    for p_idx in range(total_pages):
        if loader is not None:
            pct = 35 + int(round(((p_idx + 1) / max(1, total_pages)) * 60))
            loader.update(
                f"Rendering preview page {p_idx + 1} of {total_pages}...",
                progress=pct,
                stage=f"Page {p_idx + 1} of {total_pages}",
            )
        img_bytes = render_upload_to_jpeg_bytes(pdf_bytes, filename="print_ready.pdf", page_index=p_idx)
        cap = labels.get(p_idx) or f"Page {p_idx + 1} of {total_pages}"
        rendered.append((cap, img_bytes))
    return rendered


@st.dialog("Print-Ready PDF", width="large")
def _show_pdf_preview_dialog() -> None:
    """Instant modal preview showing all filled PDF pages scrollable + single clean bottom action bar."""
    payload = st.session_state.get("pdf_preview_payload")
    if not isinstance(payload, dict) or not payload.get("pdf_bytes"):
        st.info("No PDF has been generated yet.")
        return

    title = str(payload.get("title") or "Official Form — Print-Ready PDF")
    subtitle = str(payload.get("subtitle") or "Review all filled pages below, then download and print at 100% scale (A4).")
    file_name = str(payload.get("file_name") or "servelanka_filled_form.pdf")
    pdf_bytes: bytes = payload["pdf_bytes"]
    page_images: list[tuple[str, bytes]] = payload.get("page_images") or []
    total_pages = len(page_images)

    st.markdown(
        '<div class="sg-pdf-meta-bar">'
        '<div>'
        f'<div class="sg-pdf-meta-title">{html.escape(title)}</div>'
        f'<div class="sg-pdf-meta-sub">{html.escape(subtitle)}</div>'
        '</div>'
        f'<span class="ws-badge-blue">{total_pages} page{"s" if total_pages != 1 else ""}</span>'
        '</div>',
        unsafe_allow_html=True,
    )

    with st.container(height=430, border=True):
        for p_idx, (cap, img_b) in enumerate(page_images):
            st.markdown(f'<div class="sg-pdf-page-tag">{html.escape(cap)}</div>', unsafe_allow_html=True)
            st.image(img_b, use_container_width=True)
            if p_idx < total_pages - 1:
                st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

    st.markdown('<div class="sg-pdf-actions-gap"></div>', unsafe_allow_html=True)
    d_c1, d_c2 = st.columns([2, 1], gap="small")
    with d_c1:
        st.download_button(
            label="Download Print-Ready PDF",
            data=pdf_bytes,
            file_name=file_name,
            mime="application/pdf",
            type="primary",
            use_container_width=True,
            key=f"dlg_dl_bottom_{file_name}",
        )
    with d_c2:
        if st.button("Close & edit form", type="secondary", use_container_width=True, key="dlg_close_pdf_btn"):
            st.rerun()


def _open_pdf_preview_with_loader(
    pdf_bytes: bytes,
    file_name: str,
    title: str,
    subtitle: str,
    page_labels: dict[int, str] | None = None,
    loader: _FrostedLoader | None = None,
) -> None:
    """Render all PDF pages (with live per-page progress), store payload, and pop open the preview modal."""
    existing = st.session_state.get("pdf_preview_payload")
    if (
        isinstance(existing, dict)
        and existing.get("pdf_bytes") == pdf_bytes
        and existing.get("page_images")
    ):
        page_images = existing["page_images"]
    else:
        page_images = _render_pdf_pages_for_preview(pdf_bytes, page_labels=page_labels, loader=loader)
    st.session_state["pdf_preview_payload"] = {
        "title": title,
        "subtitle": subtitle,
        "file_name": file_name,
        "pdf_bytes": pdf_bytes,
        "page_images": page_images,
    }
    if loader is not None:
        loader.update("Print-ready PDF ready!", progress=100, stage="Complete")
        loader.close()
    _show_pdf_preview_dialog()


def _normalize_ui_lang(lang: str | None) -> str:
    """Normalize any language label into 'English', 'Sinhala', or 'Tamil'."""
    low = str(lang or "").strip().lower()
    if "sinhala" in low or "singlish" in low:
        return "Sinhala"
    if "tamil" in low or "tanglish" in low:
        return "Tamil"
    return "English"


_UI_STRINGS: dict[str, dict[str, str]] = {
    "English": {
        "hero_tagline": "Prepare your government visit without rejections",
        "ask_or_speak": "Ask a Question or Speak",
        "reply_language": "Reply Language",
        "ask_placeholder": "Ask a question or tap the mic to speak...",
        "popular_services": "Popular Citizen Services",
        "svc_boundary_title": "Boundary Wall Rule",
        "svc_boundary_btn": "Check Boundary Wall Rule →",
        "svc_income_title": "Income Certificate",
        "svc_income_btn": "Prepare Income Certificate →",
        "svc_tree_title": "Cutting of Jackfruit Trees",
        "svc_tree_btn": "Prepare Tree Cutting Permit →",
        "svc_vehicle_title": "Vehicle Transfer (MTA 6 & 8)",
        "svc_vehicle_btn": "Prepare Vehicle Transfer →",
        "back_to_services": "‹ Back to services",
        "rule_in_short": "The rule in short",
        "not_allowed_wall": "Not allowed on a boundary wall",
        "not_allowed": "Not allowed",
        "what_to_do": "What you need to do",
        "full_explanation": "Full explanation",
        "official_citation": "Official Citation:",
        "confirm_wall_note": "Confirm exact setback distances with your local authority before you start building.",
        "confirm_gen_note": "Confirm any site-specific requirements with your relevant local authority before proceeding.",
        "at_a_glance": "At a glance",
        "type_lbl": "Type",
        "legal_rule": "Legal rule",
        "law_lbl": "Law",
        "section_lbl": "Section",
        "app_form_lbl": "Application form",
        "docs_to_bring": "Documents to bring",
        "none_needed": "None needed",
        "reply_lang_lbl": "Reply language",
        "how_rule_works": "How the rule works",
        "diagram_cap": "Illustration of Section 57(2). Openings are only allowed on walls set back from the boundary.",
        "other_services": "Other services",
        "view_all_services": "View all services",
        "prepare_btn": "Prepare ›",
        "step1_title": "1 · Rules & checklist",
        "step2_title": "2 · Verify documents",
        "step3_title": "3 · Download form",
        "step1_sub_tree": "Offices, penalties & documents",
        "step1_sub_veh": "Deadlines, offices & documents",
        "step1_sub_gen": "Offices, timeline & documents",
        "step2_sub_veh": "Check CR book, licence & NICs",
        "step2_sub_gen": "Private on-device check",
        "where_to_go": "Where to go (in order)",
        "charter_time": "Citizen Charter estimated time",
        "rules_to_know": "Rules to know",
        "legal_penalties": "Legal rules & penalties",
        "protected_tree": "Protected tree",
        "tree_warn_title": "Do not cut before receiving a Divisional Secretary permit",
        "stat_fine": "Statutory fine",
        "imprisonment": "Imprisonment",
        "unpermitted_logs": "Unpermitted logs",
        "transfer_rules": "Transfer deadline & rules",
        "limit_14_days": "14-day limit",
        "veh_warn_title": "Submit within 14 days of purchase to avoid daily late fees",
        "transfer_deadline": "Transfer deadline",
        "late_penalty": "Late penalty",
        "official_forms": "Official forms",
        "one_day_service": "One-Day Service",
        "one_day_desc": "Submit directly at DMT for same-day registration transfer.",
        "normal_service": "Normal Service",
        "normal_desc": "Submit via DMT or your local Divisional Secretariat.",
        "next_verify_docs": "Next: Verify your documents ›",
        "verify_docs_title": "Verify supporting documents",
        "verify_docs_sub": "Optional private check before visiting the counter",
        "privacy_notice": "<strong>Private by design:</strong> Your NIC, phone number, name, and account numbers are blacked out on your device before documents are checked with AI — so your personal details never leave your device.",
        "verification_results": "Verification results",
        "status_verified": "Verified",
        "status_attention": "Needs attention",
        "back_to_rules": "Back to rules",
        "back_to_rules_chk": "← Back to rules & checklist",
        "next_autofill": "Next: Auto-fill official form ›",
        "opt_form_title": "Optional: Need help filling a blank paper form?",
        "opt_form_desc": "If you have an empty office form and want box-by-box explanations (plus which sections to leave for the officer), you can open our optional helper below.",
        "opt_form_open": "Need help filling the form?",
        "opt_form_hide": "Hide blank form helper",
        "authorities_title": "Official authorities to contact",
        "authorities_sub": "Need more information? Contact the relevant Sri Lankan government authorities below.",
        "gn_office": "Grama Niladhari (GN) Office",
        "gn_local_note": "Contact your local Grama Niladhari officer",
        "select_loc_pill": "Select location for number",
        "gic_title": "Government Information Center — National Hotline",
        "gic_sub": "Free 24/7 trilingual helpline (Sinhala, Tamil & English)",
        "loc_prompt_empty": "We can provide direct numbers for your regional authorities if you select your location.",
        "loc_prompt_set": "Showing regional authority numbers for",
        "select_location": "Select location",
        "change_location": "Change location",
        "save_progress": "Save Progress",
        "start_new": "Start a New Request",
        "clear_data": "Clear & Delete Data",
    },
    "Sinhala": {
        "hero_tagline": "ප්‍රතික්ෂේප වීමකින් තොරව ඔබේ රාජ්‍ය සේවා කටයුතු සූදානම් කරගන්න",
        "ask_or_speak": "ප්‍රශ්නයක් අසන්න හෝ කතා කරන්න",
        "reply_language": "පිළිතුරු භාෂාව",
        "ask_placeholder": "ප්‍රශ්නයක් ටයිප් කරන්න හෝ මයික් එක ඔබා කතා කරන්න...",
        "popular_services": "ජනප්‍රිය පුරවැසි සේවා",
        "svc_boundary_title": "මායිම් බිත්ති රෙගුලාසි",
        "svc_boundary_btn": "මායිම් බිත්ති නීතිය බලන්න →",
        "svc_income_title": "ආදායම් සහතිකය",
        "svc_income_btn": "ආදායම් සහතිකය සූදානම් කරන්න →",
        "svc_tree_title": "කොස් ගස් කැපීමේ බලපත්‍රය",
        "svc_tree_btn": "ගස් කැපීමේ බලපත්‍රය සූදානම් කරන්න →",
        "svc_vehicle_title": "වාහන හිමිකම් පැවරීම (MTA 6 & 8)",
        "svc_vehicle_btn": "වාහන පැවරීම සූදානම් කරන්න →",
        "back_to_services": "‹ සේවා වෙත ආපසු යන්න",
        "rule_in_short": "කෙටි නීතිමය පැහැදිලි කිරීම",
        "not_allowed_wall": "මායිම් බිත්තියකට අවසර නැති දේ",
        "not_allowed": "අවසර නැති දේ",
        "what_to_do": "ඔබ කළ යුතු දේ",
        "full_explanation": "සම්පූර්ණ විස්තරය",
        "official_citation": "නිල නීතිමය සඳහන:",
        "confirm_wall_note": "ඉදිකිරීම් ආරම්භ කිරීමට පෙර ඔබේ ප්‍රදේශයේ පළාත් පාලන ආයතනයෙන් නිවැරදි දුර ප්‍රමාණ තහවුරු කරගන්න.",
        "confirm_gen_note": "ඉදිරියට යාමට පෙර අදාළ පළාත් පාලන ආයතනයෙන් නිවැරදි අවශ්‍යතා තහවුරු කරගන්න.",
        "at_a_glance": "කෙටියෙන්",
        "type_lbl": "වර්ගය",
        "legal_rule": "නීතිමය රෙගුලාසිය",
        "law_lbl": "නීතිය",
        "section_lbl": "වගන්තිය",
        "app_form_lbl": "අයදුම්පත",
        "docs_to_bring": "රැගෙන යා යුතු ලේඛන",
        "none_needed": "අවශ්‍ය නොවේ",
        "reply_lang_lbl": "භාෂාව",
        "how_rule_works": "නීතිය ක්‍රියාත්මක වන ආකාරය",
        "diagram_cap": "57(2) වගන්තියේ රූප සටහන. ජනෙල් හෝ විවර තැබිය හැක්කේ මායිමෙන් ඇතුළට ගත් බිත්තිවල පමණි.",
        "other_services": "වෙනත් සේවා",
        "view_all_services": "සියලු සේවා බලන්න",
        "prepare_btn": "සූදානම් වන්න ›",
        "step1_title": "1 · නීති සහ ලේඛන ලැයිස්තුව",
        "step2_title": "2 · ලේඛන පරීක්ෂා කිරීම",
        "step3_title": "3 · අයදුම්පත බාගත කිරීම",
        "step1_sub_tree": "කාර්යාල, දඩ සහ ලේඛන",
        "step1_sub_veh": "කාලසීමා, කාර්යාල සහ ලේඛන",
        "step1_sub_gen": "කාර්යාල, කාලය සහ ලේඛන",
        "step2_sub_veh": "CR පොත, බලපත්‍රය සහ හැඳුනුම්පත්",
        "step2_sub_gen": "ඔබේ උපාංගයේ පෞද්ගලික පරීක්ෂාව",
        "where_to_go": "යා යුතු කාර්යාල (පිළිවෙළින්)",
        "charter_time": "පුරවැසි ප්‍රඥප්ති ඇස්තමේන්තු කාලය",
        "rules_to_know": "දැනගත යුතු නීති",
        "legal_penalties": "නීතිමය රෙගුලාසි සහ දඬුවම්",
        "protected_tree": "ආරක්ෂිත ශාකයකි",
        "tree_warn_title": "ප්‍රාදේශීය ලේකම් අවසරය නොමැතිව ගස් නොකපන්න",
        "stat_fine": "නීතිමය දඩය",
        "imprisonment": "සිර දඬුවම",
        "unpermitted_logs": "අවසර නැති දැව",
        "transfer_rules": "පැවරීමේ කාලසීමා සහ නීති",
        "limit_14_days": "දින 14 කාලසීමාව",
        "veh_warn_title": "දෛනික ප්‍රමාද ගාස්තු වළක්වා ගැනීමට දින 14ක් ඇතුළත භාර දෙන්න",
        "transfer_deadline": "පැවරීමේ කාලසීමාව",
        "late_penalty": "ප්‍රමාද ගාස්තුව",
        "official_forms": "නිල පෝරම",
        "one_day_service": "එක්දින සේවාව",
        "one_day_desc": "එදිනම පැවරීම සඳහා මෝටර් රථ ප්‍රවාහන දෙපාර්තමේන්තුවට සෘජුවම භාර දෙන්න.",
        "normal_service": "සාමාන්‍ය සේවාව",
        "normal_desc": "මෝටර් රථ ප්‍රවාහන දෙපාර්තමේන්තුව හෝ ප්‍රාදේශීය ලේකම් කාර්යාලය හරහා භාර දෙන්න.",
        "next_verify_docs": "ඊළඟට: ලේඛන පරීක්ෂා කරන්න ›",
        "verify_docs_title": "උපකාරක ලේඛන පරීක්ෂා කරන්න",
        "verify_docs_sub": "කාර්යාලයට යාමට පෙර ඔබේ උපාංගයේ සිදු කරන පරීක්ෂාව",
        "privacy_notice": "<strong>පෞද්ගලිකත්වය සුරකී:</strong> ලේඛන AI මගින් පරීක්ෂා කිරීමට පෙර ඔබේ හැඳුනුම්පත් අංකය, දුරකථන අංකය, නම සහ ගිණුම් අංක ඔබේ උපාංගය තුළදීම කළු පැහැයෙන් ආවරණය කෙරේ.",
        "verification_results": "පරීක්ෂණ ප්‍රතිඵල",
        "status_verified": "තහවුරු විය",
        "status_attention": "අවධානය යොමු කරන්න",
        "back_to_rules": "නීති වෙත ආපසු",
        "back_to_rules_chk": "← නීති සහ ලැයිස්තුව වෙත ආපසු",
        "next_autofill": "ඊළඟට: නිල අයදුම්පත පුරවන්න ›",
        "opt_form_title": "විකල්ප: හිස් කඩදාසි අයදුම්පතක් පිරවීමට උදව් අවශ්‍යද?",
        "opt_form_desc": "හිස් කාර්යාල අයදුම්පතක එක් එක් කොටුවේ ලිවිය යුතු දේ දැනගැනීමට පහත උදව් මෙවලම විවෘත කරන්න.",
        "opt_form_open": "අයදුම්පත පිරවීමට උදව් අවශ්‍යද?",
        "opt_form_hide": "අයදුම්පත් උදව්ව සඟවන්න",
        "authorities_title": "සම්බන්ධ කරගත හැකි නිල ආයතන",
        "authorities_sub": "වැඩිදුර තොරතුරු සඳහා පහත ශ්‍රී ලංකා රාජ්‍ය ආයතන සම්බන්ධ කරගන්න.",
        "gn_office": "ග්‍රාම නිලධාරී කාර්යාලය",
        "gn_local_note": "ඔබේ ප්‍රදේශයේ ග්‍රාම නිලධාරීතුමා සම්බන්ධ කරගන්න",
        "select_loc_pill": "අංකය සඳහා ප්‍රදේශය තෝරන්න",
        "gic_title": "රාජ්‍ය තොරතුරු කේන්ද්‍රය — ජාතික ක්ෂණික ඇමතුම් අංකය",
        "gic_sub": "පැය 24 පුරා නොමිලේ ත්‍රෛභාෂා සේවාව (සිංහල, දෙමළ සහ ඉංග්‍රීසි)",
        "loc_prompt_empty": "ඔබේ ප්‍රදේශය තෝරා ගැනීමෙන් ප්‍රාදේශීය කාර්යාලවල සෘජු දුරකථන අංක ලබා ගත හැක.",
        "loc_prompt_set": "ප්‍රාදේශීය අංක පෙන්වන ප්‍රදේශය:",
        "select_location": "ප්‍රදේශය තෝරන්න",
        "change_location": "ප්‍රදේශය වෙනස් කරන්න",
        "save_progress": "ප්‍රගතිය සුරකින්න",
        "start_new": "නව ඉල්ලීමක් අරඹන්න",
        "clear_data": "දත්ත මකා දමන්න",
    },
    "Tamil": {
        "hero_tagline": "நிராகரிப்புகள் இன்றி உங்கள் அரசாங்க சேவை வருகையைத் தயாரிக்கவும்",
        "ask_or_speak": "கேள்வி கேளுங்கள் அல்லது பேசுங்கள்",
        "reply_language": "பதில் மொழி",
        "ask_placeholder": "கேள்வியை தட்டச்சு செய்யவும் அல்லது மைக்கை அழுத்தி பேசவும்...",
        "popular_services": "பிரபலமான பொதுமக்கள் சேவைகள்",
        "svc_boundary_title": "எல்லைச் சுவர் விதிமுறைகள்",
        "svc_boundary_btn": "எல்லைச் சுவர் விதியை பார்க்க →",
        "svc_income_title": "வருமானச் சான்றிதழ்",
        "svc_income_btn": "வருமானச் சான்றிதழை தயாரிக்க →",
        "svc_tree_title": "பலா மரம் வெட்டும் அனுமதிப்பத்திரம்",
        "svc_tree_btn": "மரம் வெட்டும் அனுமதியை தயாரிக்க →",
        "svc_vehicle_title": "வாகன உரிமை மாற்றம் (MTA 6 & 8)",
        "svc_vehicle_btn": "வாகன உரிமை மாற்றத்தை தயாரிக்க →",
        "back_to_services": "‹ சேவைகளுக்குத் திரும்பு",
        "rule_in_short": "சுருக்கமான விதிமுறை",
        "not_allowed_wall": "எல்லைச் சுவரில் அனுமதிக்கப்படாதவை",
        "not_allowed": "அனுமதிக்கப்படாதவை",
        "what_to_do": "நீங்கள் செய்ய வேண்டியவை",
        "full_explanation": "முழு விளக்கம்",
        "official_citation": "அதிகாரப்பூர்வ சட்ட மேற்கோள்:",
        "confirm_wall_note": "கட்டுமானத்தைத் தொடங்கும் முன் உங்கள் உள்ளூராட்சி மன்றத்துடன் துல்லியமான இடைவெளிகளை உறுதிப்படுத்தவும்.",
        "confirm_gen_note": "தொடரும் முன் சம்பந்தப்பட்ட உள்ளூராட்சி அதிகாரியுடன் தேவைகளை உறுதிப்படுத்தவும்.",
        "at_a_glance": "சுருக்கமாக",
        "type_lbl": "வகை",
        "legal_rule": "சட்ட விதிமுறை",
        "law_lbl": "சட்டம்",
        "section_lbl": "பிரிவு",
        "app_form_lbl": "விண்ணப்பப் படிவம்",
        "docs_to_bring": "கொண்டு செல்ல வேண்டிய ஆவணங்கள்",
        "none_needed": "தேவையில்லை",
        "reply_lang_lbl": "மொழி",
        "how_rule_works": "விதிமுறை செயல்படும் விதம்",
        "diagram_cap": "பிரிவு 57(2) விளக்கப்படம். எல்லையிலிருந்து பின்னோக்கி உள்ள சுவர்களில் மட்டுமே ஜன்னல்கள் அமைக்கலாம்.",
        "other_services": "பிற சேவைகள்",
        "view_all_services": "அனைத்து சேவைகளையும் காண்க",
        "prepare_btn": "தயாராகுங்கள் ›",
        "step1_title": "1 · விதிகள் & ஆவணப் பட்டியல்",
        "step2_title": "2 · ஆவணங்களைச் சரிபார்க்கவும்",
        "step3_title": "3 · படிவத்தைப் பதிவிறக்கவும்",
        "step1_sub_tree": "அலுவலகங்கள், அபராதம் & ஆவணங்கள்",
        "step1_sub_veh": "காலக்கெடு, அலுவலகங்கள் & ஆவணங்கள்",
        "step1_sub_gen": "அலுவலகங்கள், நேரம் & ஆவணங்கள்",
        "step2_sub_veh": "CR புத்தகம், உரிமம் & NIC",
        "step2_sub_gen": "உங்கள் சாதனத்தில் தனிப்பட்ட சரிபார்ப்பு",
        "where_to_go": "செல்ல வேண்டிய அலுவலகங்கள் (வரிசையாக)",
        "charter_time": "குடிமக்கள் சாசன மதிப்பீட்டு நேரம்",
        "rules_to_know": "அறிந்து கொள்ள வேண்டிய விதிகள்",
        "legal_penalties": "சட்ட விதிகள் & அபராதங்கள்",
        "protected_tree": "பாதுகாக்கப்பட்ட மரம்",
        "tree_warn_title": "பிரதேச செயலாளர் அனுமதியின்றி மரம் வெட்ட வேண்டாம்",
        "stat_fine": "சட்ட அபராதம்",
        "imprisonment": "சிறைத்தண்டனை",
        "unpermitted_logs": "அனுமதியற்ற மரங்கள்",
        "transfer_rules": "மாற்ற காலக்கெடு & விதிகள்",
        "limit_14_days": "14 நாட்கள் வரம்பு",
        "veh_warn_title": "தாமதக் கட்டணத்தைத் தவிர்க்க 14 நாட்களுக்குள் சமர்ப்பிக்கவும்",
        "transfer_deadline": "மாற்ற காலக்கெடு",
        "late_penalty": "தாமதக் கட்டணம்",
        "official_forms": "அதிகாரப்பூர்வ படிவங்கள்",
        "one_day_service": "ஒரு நாள் சேவை",
        "one_day_desc": "அதே நாளில் பதிவு மாற்றத்திற்கு DMT அலுவலகத்தில் நேரடியாகச் சமர்ப்பிக்கவும்.",
        "normal_service": "சாதாரண சேவை",
        "normal_desc": "DMT அல்லது உங்கள் பிரதேச செயலகம் மூலம் சமர்ப்பிக்கவும்.",
        "next_verify_docs": "அடுத்து: ஆவணங்களைச் சரிபார்க்கவும் ›",
        "verify_docs_title": "ஆதார ஆவணங்களைச் சரிபார்க்கவும்",
        "verify_docs_sub": "அலுவலகம் செல்லும் முன் விருப்பத் தனிப்பட்ட சரிபார்ப்பு",
        "privacy_notice": "<strong>தனியுரிமை பாதுகாப்பு:</strong> ஆவணங்கள் AI மூலம் சரிபார்க்கப்படும் முன் உங்கள் NIC, தொலைபேசி எண், பெயர் மற்றும் கணக்கு எண்கள் உங்கள் சாதனத்திலேயே கருப்பு நிறத்தில் மறைக்கப்படும்.",
        "verification_results": "சரிபார்ப்பு முடிவுகள்",
        "status_verified": "சரிபார்க்கப்பட்டது",
        "status_attention": "கவனம் தேவை",
        "back_to_rules": "விதிகளுக்குத் திரும்பு",
        "back_to_rules_chk": "← விதிகள் & பட்டியலுக்குத் திரும்பு",
        "next_autofill": "அடுத்து: அதிகாரப்பூர்வ படிவத்தை நிரப்பவும் ›",
        "opt_form_title": "விருப்பம்: வெற்று காகிதப் படிவத்தை நிரப்ப உதவி தேவையா?",
        "opt_form_desc": "காலியான அலுவலகப் படிவத்தின் ஒவ்வொரு பெட்டியிலும் என்ன எழுத வேண்டும் என்பதை அறிய கீழே உள்ள உதவியைத் திறக்கவும்.",
        "opt_form_open": "படிவத்தை நிரப்ப உதவி தேவையா?",
        "opt_form_hide": "படிவ உதவியை மறை",
        "authorities_title": "தொடர்பு கொள்ள வேண்டிய அதிகாரப்பூர்வ நிறுவனங்கள்",
        "authorities_sub": "மேலதிக தகவல்களுக்கு கீழே உள்ள இலங்கை அரசாங்க நிறுவனங்களைத் தொடர்பு கொள்ளவும்.",
        "gn_office": "கிராம அலுவலர் (GN) அலுவலகம்",
        "gn_local_note": "உங்கள் பகுதி கிராம அலுவலரைத் தொடர்பு கொள்ளவும்",
        "select_loc_pill": "எண்ணுக்கு இடத்தைத் தேர்ந்தெடுக்கவும்",
        "gic_title": "அரசாங்க தகவல் மையம் — தேசிய அவசர எண்",
        "gic_sub": "24/7 இலவச மும்மொழி உதவி (சிங்களம், தமிழ் & ஆங்கிலம்)",
        "loc_prompt_empty": "உங்கள் இடத்தைத் தேர்ந்தெடுத்தால் பிராந்திய அலுவலகங்களின் நேரடி எண்களைப் பெறலாம்.",
        "loc_prompt_set": "பிராந்திய எண்கள் காட்டப்படும் பகுதி:",
        "select_location": "இடத்தைத் தேர்ந்தெடுக்கவும்",
        "change_location": "இடத்தை மாற்று",
        "save_progress": "முன்னேற்றத்தைச் சேமி",
        "start_new": "புதிய கோரிக்கையைத் தொடங்கு",
        "clear_data": "தரவை அழி",
    },
}


def _ui_t(key: str, lang: str = "English") -> str:
    norm = _normalize_ui_lang(lang)
    return _UI_STRINGS.get(norm, _UI_STRINGS["English"]).get(key) or _UI_STRINGS["English"].get(key, key)


def _run_with_live_progress(
    fn: Callable[[], Any],
    loader: _FrostedLoader,
    start_pct: int,
    cap_pct: int,
    stages: list[tuple[int, str, str]],
    tick_seconds: float = 0.26,
) -> Any:
    """Run a blocking task in a background thread while smoothly advancing the progressive bar."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(fn)
        pct = float(start_pct)
        while not future.done():
            time.sleep(tick_seconds)
            if future.done():
                break
            remaining = max(0.0, float(cap_pct) - pct)
            step = max(1.4, remaining * 0.16)
            pct = min(float(cap_pct), pct + step)
            cur_pct = int(round(pct))
            cur_stage, cur_msg = stages[0][1], stages[0][2]
            for thresh, stg, msg in stages:
                if cur_pct >= thresh:
                    cur_stage, cur_msg = stg, msg
            loader.update(cur_msg, progress=cur_pct, stage=cur_stage)
        return future.result()


def _run_analysis(
    user_text: str | None = None,
    audio_bytes: bytes | None = None,
    audio_mime: str = "audio/wav",
) -> None:
    pref_lang = st.session_state.get("preferred_language", "Auto")
    total_steps = 3 if audio_bytes else 2
    initial_step = (
        "Listening and transcribing your Sinhala, Tamil, or English voice recording..."
        if audio_bytes
        else "Checking official Sri Lankan Acts, circulars, and Citizen Charters..."
    )
    try:
        with _FrostedLoader(
            title="Preparing your service guide",
            step_text=initial_step,
            icon="service",
            footnote="Matching your request against official Sri Lankan regulations",
            progress=12,
            stage=f"Step 1 of {total_steps}",
        ) as loader:
            transcript: str | None = None
            if audio_bytes:
                transcript = _run_with_live_progress(
                    lambda: transcribe_citizen_audio(
                        audio_bytes=audio_bytes,
                        audio_mime_type=audio_mime,
                    ),
                    loader=loader,
                    start_pct=12,
                    cap_pct=38,
                    stages=[
                        (12, f"Step 1 of {total_steps}", "Listening to your voice recording..."),
                        (24, f"Step 1 of {total_steps}", "Transcribing Sinhala, Tamil, or English speech..."),
                    ],
                )
                loader.update(
                    "Checking official Sri Lankan Acts, circulars, and Citizen Charters...",
                    progress=42,
                    stage=f"Step 2 of {total_steps}",
                )

            an_start = 42 if audio_bytes else 16
            an_stages = (
                [
                    (42, f"Step 2 of {total_steps}", "Checking official Sri Lankan Acts and circulars..."),
                    (62, f"Step 2 of {total_steps}", "Reading relevant legal sections and requirements..."),
                    (78, f"Step 2 of {total_steps}", "Preparing your office sequence and checklist..."),
                ]
                if audio_bytes
                else [
                    (16, f"Step 1 of {total_steps}", "Checking official Sri Lankan Acts and circulars..."),
                    (40, f"Step 1 of {total_steps}", "Reading relevant legal sections and requirements..."),
                    (66, f"Step 1 of {total_steps}", "Preparing your office sequence and checklist..."),
                ]
            )
            result = _run_with_live_progress(
                lambda: analyze_citizen_request(
                    user_text=user_text,
                    audio_bytes=audio_bytes,
                    audio_mime_type=audio_mime,
                    preferred_language=pref_lang,
                    precomputed_transcript=transcript,
                ),
                loader=loader,
                start_pct=an_start,
                cap_pct=88,
                stages=an_stages,
            )
            loader.update(
                "Finalizing your personalized service page...",
                progress=95,
                stage=f"Step {total_steps} of {total_steps}",
            )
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
            st.session_state["local_pii_ram"] = _empty_local_pii_ram()
            st.session_state["extracted_fields"] = {}
            st.session_state["doc_low_confidence_fields"] = []
            st.session_state["doc_detected_languages"] = []
            st.session_state["prefill_version"] = int(st.session_state.get("prefill_version", 0)) + 1
            st.session_state["pending_redacted_docs"] = []
            st.session_state["paper_form_guide"] = None
            st.session_state["paper_guide_pdf_bytes"] = None
            st.session_state["show_paper_form_helper"] = False
            st.session_state["generated_pdf_bytes"] = None
            st.session_state["generated_pdf_name"] = ""
            st.session_state["pdf_preview_payload"] = None
            st.session_state["active_step"] = 1
            loader.update("Guidance ready!", progress=100, stage="Complete")
        st.rerun()
    except Exception as exc:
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

    lines = [f"Serve Lanka Checklist — {service}"]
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


_BOUNDARY_WALL_DIAGRAM_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="400" height="260" viewBox="0 0 400 260">
  <defs>
    <marker id="law-arr" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#64748B"/></marker>
    <marker id="law-arr-blue" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#2188F3"/></marker>
  </defs>
  <g font-family="-apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif">
    <rect x="6" y="206" width="388" height="48" fill="#EAEFF6"/>
    <line x1="6" y1="206" x2="394" y2="206" stroke="#CBD5E1" stroke-width="1.5"/>
    <text x="98" y="244" font-size="13" fill="#334155" text-anchor="middle" font-weight="600">Your land</text>
    <text x="322" y="244" font-size="12.5" fill="#64748B" text-anchor="middle">Neighbour's land</text>
    <text x="14" y="24" font-size="12" fill="#1768BE">Rainwater drains onto your own land</text>
    <line x1="150" y1="30" x2="180" y2="108" stroke="#94A3B8" stroke-width="1"/>
    <polygon points="28,112 104,68 180,112" fill="#E2E8F0" stroke="#94A3B8" stroke-width="1.5"/>
    <rect x="42" y="112" width="124" height="94" fill="#FFFFFF" stroke="#94A3B8" stroke-width="1.5"/>
    <rect x="60" y="134" width="26" height="26" fill="#EBF5FF" stroke="#94A3B8"/>
    <rect x="108" y="164" width="26" height="42" fill="#F1F5F9" stroke="#94A3B8"/>
    <rect x="158" y="130" width="8" height="36" fill="#BAE0FF" stroke="#3B9EFF" stroke-width="1.5"/>
    <path d="M180,114 C 183,140 184,172 184,198" fill="none" stroke="#2188F3" stroke-width="1.8" stroke-dasharray="4 4" marker-end="url(#law-arr-blue)"/>
    <line x1="170" y1="218" x2="234" y2="218" stroke="#64748B" stroke-width="1.3" marker-start="url(#law-arr)" marker-end="url(#law-arr)"/>
    <text x="202" y="232" font-size="11" fill="#334155" text-anchor="middle">Open space</text>
    <line x1="250" y1="36" x2="250" y2="216" stroke="#64748B" stroke-width="1.5" stroke-dasharray="6 5"/>
    <text x="256" y="44" font-size="11.5" fill="#64748B">Property boundary</text>
    <rect x="236" y="104" width="14" height="102" fill="#334155"/>
    <line x1="270" y1="88" x2="251" y2="108" stroke="#94A3B8" stroke-width="1"/>
    <circle cx="274" cy="74" r="10" fill="#FCF7F7" stroke="#CB2213" stroke-width="2"/>
    <line x1="267" y1="67" x2="281" y2="81" stroke="#CB2213" stroke-width="2"/>
    <text x="290" y="71" font-size="12" fill="#1E293B" font-weight="600">Solid blind wall</text>
    <text x="290" y="86" font-size="11" fill="#64748B">No openings</text>
    <polygon points="290,152 330,128 370,152" fill="#F1F5F9" stroke="#CBD5E1" stroke-width="1.5"/>
    <rect x="298" y="152" width="64" height="54" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.5"/>
  </g>
</svg>""".strip()

_BOUNDARY_WALL_DIAGRAM_DATA_URI = (
    "data:image/svg+xml;base64,"
    + base64.b64encode(_BOUNDARY_WALL_DIAGRAM_SVG.encode("utf-8")).decode("ascii")
)


def _parse_citation_parts(law_citation: str) -> tuple[str, str]:
    """Split a legal citation into (regulation_name, section_number) when possible."""
    raw = (law_citation or "").strip()
    if not raw:
        return ("Official regulation", "")
    match = re.search(r",?\s*(?:Section|Sec\.?|§)\s*([A-Za-z0-9()./-]+)", raw, flags=re.IGNORECASE)
    if match:
        sec = match.group(1).strip().rstrip(",.")
        law_name = raw[: match.start()].strip().rstrip(",–—-")
        return (law_name or raw, sec)
    return (raw, "")


def _is_boundary_wall_rule(service_name: str, law_citation: str, law_summary: str) -> bool:
    """Return True when the law-only guidance is about the UDA Section 57(2) boundary/blind wall rule."""
    blob = f"{service_name} {law_citation} {law_summary}".lower()
    return any(tok in blob for tok in ("blind wall", "57(2)", "boundary wall", "parapet wall"))


def _infer_authority_label(case_data: dict[str, Any]) -> str:
    """Derive a concise Sri Lankan office/authority label from the case metadata when available."""
    blob = " ".join(
        [
            str(case_data.get("law_citation") or ""),
            str(case_data.get("service_name") or ""),
            " ".join(str(s) for s in (case_data.get("office_sequence") or [])),
        ]
    ).lower()
    if any(k in blob for k in ("motor traffic", "dmt", "mta 6", "mta 8", "vehicle")):
        return "Department of Motor Traffic"
    if any(k in blob for k in ("drp", "registration of persons", "identity card", "nic")):
        return "Dept. for Registration of Persons"
    if any(k in blob for k in ("divisional secretariat", "divisional secretary", "grama niladhari")):
        return "Divisional Secretariat"
    if "uda" in blob or "urban development" in blob:
        return "Urban Development Authority"
    if "pradeshiya sabha" in blob:
        return "Pradeshiya Sabha"
    return ""


def _split_office_step(step_text: str) -> tuple[str, str]:
    """Strip redundant 'Step N:' prefixes and extract a crisp office heading when present."""
    clean = re.sub(r"^\s*(?:step\s*\d+\s*[:.\-–—]\s*|\d+\s*[.)]\s*)", "", str(step_text).strip(), flags=re.IGNORECASE)
    low = clean.lower()
    if "grama niladhari" in low and ("divisional secretariat" not in low or low.find("grama niladhari") < low.find("divisional secretariat")):
        return ("Grama Niladhari (GN) Office", clean)
    if "divisional secretariat" in low or "divisional secretary" in low:
        return ("Divisional Secretariat (DS)", clean)
    if "department of motor traffic" in low or " dmt" in low or low.startswith("dmt"):
        return ("Department of Motor Traffic (DMT)", clean)
    if "registration of persons" in low or " drp" in low:
        return ("Dept. for Registration of Persons (DRP)", clean)
    if "pradeshiya sabha" in low:
        return ("Pradeshiya Sabha", clean)
    if "police" in low:
        return ("Local Police Station", clean)
    return ("", clean)


def _is_tree_felling_service(case_data: dict[str, Any], service_name: str) -> bool:
    """Return True when the active request is for a protected tree / timber cutting permit."""
    if case_data.get("form_template_id") == "timber_cutting_permit":
        return True
    blob = f"{service_name} {case_data.get('law_citation', '')}".lower()
    return any(k in blob for k in ("jack", "jak", "kos", "tree", "timber", "felling", "කොස්", "ගස්", "மரம்"))


def _is_vehicle_transfer_service(case_data: dict[str, Any], service_name: str) -> bool:
    """Return True when the active request is for a DMT motor vehicle ownership transfer (MTA 6/8)."""
    if case_data.get("form_template_id") == "mta6_mta8":
        return True
    blob = f"{service_name} {case_data.get('law_citation', '')}".lower()
    return any(k in blob for k in ("vehicle", "motor", "transfer", "mta", "car", "ownership", "dmt", "වාහන", "வாகன"))


_OFFICIAL_CONTACTS_CACHE: dict[str, Any] | None = None
_OFFICIAL_CONTACTS_PATH = Path(__file__).resolve().parent / "official_contacts.json"


def _load_official_contacts() -> dict[str, Any]:
    """Load verified Sri Lankan government authority contacts from official_contacts.json."""
    global _OFFICIAL_CONTACTS_CACHE
    if _OFFICIAL_CONTACTS_CACHE is None:
        try:
            _OFFICIAL_CONTACTS_CACHE = json.loads(_OFFICIAL_CONTACTS_PATH.read_text(encoding="utf-8"))
        except Exception:
            _OFFICIAL_CONTACTS_CACHE = {"national": {}, "districts": {}}
    return _OFFICIAL_CONTACTS_CACHE


def _infer_authorities_service_kind(case_data: dict[str, Any], service_name: str) -> str:
    """Map an active case to its verified authority contact template."""
    law_citation = str(case_data.get("law_citation") or "")
    law_summary = str(case_data.get("law_summary") or "")
    if _is_boundary_wall_rule(service_name, law_citation, law_summary):
        return "boundary_wall"
    if _is_tree_felling_service(case_data, service_name):
        return "tree_felling"
    if _is_vehicle_transfer_service(case_data, service_name):
        return "vehicle_transfer"
    blob = f"{service_name} {law_citation}".lower()
    if case_data.get("form_template_id") == "nic_drp_1_7_8" or any(
        k in blob for k in ("nic", "identity card", "registration of persons", "drp", "හැඳුනුම්පත", "அடையாள")
    ):
        return "nic"
    if any(k in blob for k in ("income", "adayam", "ආදායම්", "வருமான")):
        return "income_cert"
    return "general"


def _render_authority_item_html(
    name: str,
    phone: str = "",
    alt_phone: str = "",
    website: str = "",
    pending_text: str = "",
    resolved: bool = False,
) -> str:
    """Build compact single-line HTML for one verified authority card item (no verbose sub-sentence)."""
    phone_svg = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"></path></svg>'
    cls = "auth-item auth-item-resolved" if resolved else "auth-item"
    action_parts: list[str] = []
    if phone:
        tel_href = re.sub(r"[^0-9+]", "", phone)
        action_parts.append(
            f'<a class="auth-phone-link" href="tel:{html.escape(tel_href)}">{phone_svg}<span>{html.escape(phone)}</span></a>'
        )
    if alt_phone:
        alt_href = re.sub(r"[^0-9+]", "", alt_phone)
        action_parts.append(
            f'<a class="auth-phone-link" href="tel:{html.escape(alt_href)}">{phone_svg}<span>{html.escape(alt_phone)}</span></a>'
        )
    if website:
        clean_host = website.replace("https://", "").replace("http://", "").rstrip("/")
        action_parts.append(
            f'<a class="auth-web-link" href="{html.escape(website)}" target="_blank" rel="noopener noreferrer">{html.escape(clean_host)}</a>'
        )
    if action_parts:
        bottom_html = f'<div class="auth-phone-row">{"".join(action_parts)}</div>'
    elif pending_text:
        bottom_html = f'<div class="auth-pending-pill">{html.escape(pending_text)}</div>'
    else:
        bottom_html = ""
    return f'<div class="{cls}"><div class="auth-name">{html.escape(name)}</div>{bottom_html}</div>'


def _render_authorities_card(service_kind: str, key_prefix: str, ui_lang: str = "English") -> None:
    """
    Render the compact two-state 'Official authorities to contact' card using verified
    contacts from official_contacts.json and a manual (no-GPS-tracking) District
    & Divisional Secretariat selector.
    """
    contacts = _load_official_contacts()
    national = contacts.get("national", {})
    districts = contacts.get("districts", {})
    district_names = sorted(districts.keys())

    sel_district = str(st.session_state.get("selected_district") or "").strip()
    sel_division = str(st.session_state.get("selected_division") or "").strip()
    if sel_district not in districts:
        sel_district = ""
        sel_division = ""

    dist_obj = districts.get(sel_district, {}) if sel_district else {}
    dist_sec = dist_obj.get("district_secretariat") or {}
    divisions_map = dist_obj.get("divisions") or {}
    div_obj = divisions_map.get(sel_division) if (sel_division and sel_division in divisions_map) else None
    ds_info = (div_obj or {}).get("ds") if div_obj else None
    la_info = (div_obj or {}).get("local_authority") if div_obj else None

    has_loc = bool(sel_district)
    loc_label = (
        f"{sel_division}, {sel_district}"
        if (sel_district and sel_division and not sel_division.startswith("Other area"))
        else (f"{sel_district} District" if sel_district else "")
    )

    items_html: list[str] = []
    select_pill = _ui_t("select_loc_pill", ui_lang)

    def _add_gn_item() -> None:
        items_html.append(
            _render_authority_item_html(
                name=_ui_t("gn_office", ui_lang),
                pending_text=_ui_t("gn_local_note", ui_lang),
            )
        )

    def _add_ds_item() -> None:
        if has_loc and ds_info:
            items_html.append(
                _render_authority_item_html(
                    name=ds_info["name"],
                    phone=ds_info.get("phone", ""),
                    website=ds_info.get("website", ""),
                    resolved=True,
                )
            )
        elif has_loc and dist_sec:
            items_html.append(
                _render_authority_item_html(
                    name=f"Divisional Secretariat ({sel_district})",
                    website=dist_sec.get("website", ""),
                    pending_text="Check district portal",
                )
            )
        else:
            items_html.append(
                _render_authority_item_html(
                    name="Divisional Secretariat",
                    pending_text=select_pill,
                )
            )

    def _add_local_council_item() -> None:
        if has_loc and la_info:
            items_html.append(
                _render_authority_item_html(
                    name=la_info["name"],
                    phone=la_info.get("phone", ""),
                    website=la_info.get("website", ""),
                    resolved=True,
                )
            )
        elif has_loc and dist_sec:
            items_html.append(
                _render_authority_item_html(
                    name=f"Municipal / Urban Council / Pradeshiya Sabha ({sel_district})",
                    website=dist_sec.get("website", ""),
                    pending_text="Confirm via 1919",
                )
            )
        else:
            items_html.append(
                _render_authority_item_html(
                    name="Municipal / Urban Council / Pradeshiya Sabha",
                    pending_text=select_pill,
                )
            )

    def _add_district_sec_item() -> None:
        if has_loc and dist_sec:
            items_html.append(
                _render_authority_item_html(
                    name=dist_sec["name"],
                    phone=dist_sec.get("phone", ""),
                    alt_phone=dist_sec.get("alt_phone", ""),
                    website=dist_sec.get("website", ""),
                    resolved=True,
                )
            )
        else:
            items_html.append(
                _render_authority_item_html(
                    name="District Secretariat",
                    pending_text=select_pill,
                )
            )

    if service_kind == "boundary_wall":
        uda = national.get("uda")
        if uda:
            items_html.append(
                _render_authority_item_html(
                    name=uda["name"],
                    phone=uda.get("phone", ""),
                    alt_phone=uda.get("alt_phone", ""),
                    website=uda.get("website", ""),
                    resolved=True,
                )
            )
        _add_local_council_item()
        _add_ds_item()
        _add_district_sec_item()
    elif service_kind == "vehicle_transfer":
        dmt = national.get("dmt")
        if dmt:
            items_html.append(
                _render_authority_item_html(
                    name=dmt["name"],
                    phone=dmt.get("phone", ""),
                    alt_phone=dmt.get("alt_phone", ""),
                    website=dmt.get("website", ""),
                    resolved=True,
                )
            )
        _add_ds_item()
        _add_district_sec_item()
    elif service_kind == "tree_felling":
        _add_gn_item()
        _add_ds_item()
        _add_district_sec_item()
    elif service_kind == "nic":
        drp = national.get("drp")
        if drp:
            items_html.append(
                _render_authority_item_html(
                    name=drp["name"],
                    phone=drp.get("phone", ""),
                    alt_phone=drp.get("alt_phone", ""),
                    website=drp.get("website", ""),
                    resolved=True,
                )
            )
        _add_gn_item()
        _add_ds_item()
        _add_district_sec_item()
    else:
        _add_gn_item()
        _add_ds_item()
        _add_district_sec_item()

    gic = national.get("gic_1919") or {}
    gic_phone = gic.get("phone", "1919")
    phone_svg = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"></path></svg>'

    badge_html = (
        f'<span class="ws-badge-blue">{html.escape(loc_label)}</span>'
        if has_loc
        else ""
    )

    with st.container(border=True):
        st.markdown(
            f'<div class="ws-card-head"><h2>{html.escape(_ui_t("authorities_title", ui_lang))}</h2>{badge_html}</div>'
            f'<div class="auth-header-sub">{html.escape(_ui_t("authorities_sub", ui_lang))}</div>'
            f'<div class="auth-grid">{"".join(items_html)}</div>'
            '<div class="auth-gic-strip">'
            '<div class="auth-gic-left">'
            f'<div class="auth-gic-title">{html.escape(_ui_t("gic_title", ui_lang))}</div>'
            f'<div class="auth-gic-sub">{html.escape(_ui_t("gic_sub", ui_lang))}</div>'
            '</div>'
            '<div class="auth-phone-row" style="margin-top:0;">'
            f'<a class="auth-phone-link" href="tel:{html.escape(gic_phone)}">{phone_svg}<span>{html.escape(gic_phone)}</span></a>'
            '<a class="auth-web-link" href="https://www.gic.gov.lk" target="_blank" rel="noopener noreferrer">gic.gov.lk</a>'
            '</div>'
            '</div>',
            unsafe_allow_html=True,
        )

        loc_msg_col, loc_btn_col = st.columns([2.2, 1.0], gap="medium", vertical_alignment="center")
        with loc_msg_col:
            if has_loc:
                st.markdown(
                    f'<div class="auth-loc-prompt">{html.escape(_ui_t("loc_prompt_set", ui_lang))} <strong>{html.escape(loc_label)}</strong>.</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f'<div class="auth-loc-prompt">{html.escape(_ui_t("loc_prompt_empty", ui_lang))}</div>',
                    unsafe_allow_html=True,
                )
        with loc_btn_col:
            pop_label = _ui_t("change_location", ui_lang) if has_loc else _ui_t("select_location", ui_lang)
            with st.popover(pop_label, use_container_width=True):
                st.caption("Choose your District and Divisional Secretariat area (no GPS tracking).")
                dist_options = ["-- Select District --", *district_names]
                cur_dist_idx = dist_options.index(sel_district) if sel_district in dist_options else 0
                chosen_dist = st.selectbox(
                    "District",
                    options=dist_options,
                    index=cur_dist_idx,
                    key=f"{key_prefix}_auth_district",
                )
                chosen_div = ""
                if chosen_dist != "-- Select District --":
                    avail_divs = sorted((districts.get(chosen_dist, {}).get("divisions") or {}).keys())
                    div_options = [*avail_divs, f"Other area in {chosen_dist}"]
                    cur_div_idx = div_options.index(sel_division) if (chosen_dist == sel_district and sel_division in div_options) else 0
                    chosen_div = st.selectbox(
                        "Divisional Secretariat / Area",
                        options=div_options,
                        index=cur_div_idx,
                        key=f"{key_prefix}_auth_division_{chosen_dist}",
                    )
                btn_c1, btn_c2 = st.columns([1.4, 1.0], gap="small")
                with btn_c1:
                    if st.button(
                        "Show numbers",
                        type="primary",
                        use_container_width=True,
                        disabled=(chosen_dist == "-- Select District --"),
                        key=f"{key_prefix}_auth_apply",
                    ):
                        st.session_state["selected_district"] = chosen_dist
                        st.session_state["selected_division"] = chosen_div
                        st.rerun()
                with btn_c2:
                    if has_loc and st.button(
                        "Clear",
                        type="secondary",
                        use_container_width=True,
                        key=f"{key_prefix}_auth_clear",
                    ):
                        st.session_state["selected_district"] = ""
                        st.session_state["selected_division"] = ""
                        st.rerun()


def _render_optional_paper_form_helper(service_name: str, output_lang: str) -> None:
    """Render the optional blank paper form guide (demoted from a main step)."""
    with st.container(border=True):
        st.markdown(
            '<div class="ws-card-head">'
            '<h2>Optional: Blank paper form helper</h2>'
            '<span class="ws-badge-subtle">Optional tool</span>'
            '</div>',
            unsafe_allow_html=True,
        )
        st.caption(
            "Upload a photo or PDF of the empty office form before writing on it to see what each box asks for "
            "and which sections to leave for the officer. Always double-check any auto-filled entries before copying onto the paper form."
        )

        blank_form = st.file_uploader(
            f"Upload blank paper form (JPG, PNG, or PDF · Max {MAX_UPLOAD_MB} MB)",
            type=["jpg", "jpeg", "png", "pdf"],
            key="blank_form_uploader",
        )
        form_page_idx = 0
        raw_form_bytes = b""
        if blank_form is not None:
            raw_form_bytes = blank_form.getvalue()
            if len(raw_form_bytes) > MAX_UPLOAD_BYTES:
                st.error(
                    f"`{blank_form.name}` exceeds the {MAX_UPLOAD_MB} MB limit. Please upload a smaller image or PDF."
                )
                blank_form = None
        if blank_form is not None:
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

            if st.button("Decode blank form boxes", type="primary", use_container_width=True, key="decode_blank_form_btn"):
                try:
                    with _FrostedLoader(
                        title="Decoding blank paper form",
                        step_text="Preparing form image on your device...",
                        icon="verify",
                        footnote="Preparing a box-by-box guide in your language",
                        progress=20,
                        stage="Step 1 of 3",
                    ) as loader:
                        form_img_bytes = render_upload_to_jpeg_bytes(
                            raw_form_bytes,
                            filename=blank_form.name,
                            page_index=form_page_idx,
                        )
                        guide = _run_with_live_progress(
                            lambda: generate_paper_form_guide(
                                blank_form_image_bytes=form_img_bytes,
                                user_language=output_lang,
                                service_name=service_name,
                            ),
                            loader=loader,
                            start_pct=28,
                            cap_pct=90,
                            stages=[
                                (28, "Step 2 of 3", "Reading every box and label on your form..."),
                                (55, "Step 2 of 3", "Identifying office-use-only sections..."),
                                (76, "Step 2 of 3", "Preparing plain-language filling instructions..."),
                            ],
                        )
                        loader.update("Finalizing editable box-by-box guide...", progress=95, stage="Step 3 of 3")
                        st.session_state["paper_form_guide"] = guide
                        st.session_state["paper_guide_version"] = int(st.session_state.get("paper_guide_version", 0)) + 1
                        st.session_state["paper_guide_pdf_bytes"] = None
                        loader.update("Form guide ready!", progress=100, stage="Complete")
                except Exception as exc:
                    st.error(f"Could not generate form guide: {exc}")

        guide_data = st.session_state.get("paper_form_guide")
        if guide_data:
            local_profile = _build_local_citizen_profile(
                st.session_state.get("extracted_fields", {}),
                st.session_state.get("local_pii_ram", {}),
            )
            steps_list = guide_data.get("steps", [])
            resolved_vals = [_resolve_paper_box_value(s, local_profile) for s in steps_list]
            fillable_count = sum(1 for s in steps_list if not s.get("leave_blank"))
            filled_box_count = sum(1 for v in resolved_vals if v)
            guide_ver = int(st.session_state.get("paper_guide_version", 0))
            prefill_ver = int(st.session_state.get("prefill_version", 0))

            guide_badge = (
                f'<span class="ws-pg-chip ws-pg-chip-you">{filled_box_count} of {fillable_count} boxes suggested on device</span>'
                if filled_box_count > 0
                else '<span class="ws-badge-blue">Editable box-by-box guide</span>'
            )
            st.markdown(
                f'<div class="ws-card-head" style="margin-top:0.5rem;"><h2>{html.escape(str(guide_data.get("form_title", "Paper Form")))}</h2>'
                f'{guide_badge}</div>',
                unsafe_allow_html=True,
            )
            st.caption(
                "Review or edit any suggested box below before writing on your physical paper form."
                if filled_box_count > 0
                else "Type directly into any box below if you want to draft your entries before filling the paper form."
            )
            _non_en_langs_pg = [l for l in st.session_state.get("doc_detected_languages", []) if l and l != "English"]
            _lc_fields_pg = [str(f).replace("_", " ") for f in st.session_state.get("doc_low_confidence_fields", []) if str(f).strip()]
            if filled_box_count > 0 and (_non_en_langs_pg or _lc_fields_pg):
                _pg_prefix = (
                    f"Some entries were transliterated from {', '.join(_non_en_langs_pg)} documents. "
                    if _non_en_langs_pg
                    else ""
                )
                _pg_suffix = (
                    f"Please check the spelling of: <strong>{html.escape(', '.join(_lc_fields_pg))}</strong>."
                    if _lc_fields_pg
                    else "Please double-check English spellings in the editable boxes below."
                )
                st.markdown(
                    f'<div class="fds-alert fds-alert-info">{_pg_prefix}{_pg_suffix}</div>',
                    unsafe_allow_html=True,
                )

            edited_entries: list[dict[str, Any]] = []
            for s_idx, (step, known_val) in enumerate(zip(steps_list, resolved_vals)):
                is_blank = bool(step.get("leave_blank"))
                b_num = str(step.get("box_number", ""))
                b_lbl = str(step.get("field_label", ""))
                b_desc = str(step.get("what_to_write", ""))

                if is_blank:
                    st.markdown(
                        '<div class="ws-box-item">'
                        '<div class="ws-box-head">'
                        f'<span class="ws-box-title">Box {html.escape(b_num)} — {html.escape(b_lbl)}</span>'
                        '<span class="ws-tag-blank">Leave blank · Office use</span>'
                        '</div>'
                        f'<div class="ws-box-desc">{html.escape(b_desc)}</div>'
                        '</div>',
                        unsafe_allow_html=True,
                    )
                    edited_entries.append(
                        {
                            "box_number": b_num,
                            "field_label": b_lbl,
                            "what_to_write": b_desc,
                            "leave_blank": True,
                            "value": "",
                        }
                    )
                else:
                    item_cls = "ws-box-item ws-box-item-filled" if known_val else "ws-box-item"
                    tag_lbl = "Suggested on device · Editable" if known_val else "Write here · Editable"
                    st.markdown(
                        f'<div class="{item_cls}" style="margin-bottom:0.25rem;">'
                        '<div class="ws-box-head">'
                        f'<span class="ws-box-title">Box {html.escape(b_num)} — {html.escape(b_lbl)}</span>'
                        f'<span class="ws-tag-write">{tag_lbl}</span>'
                        '</div>'
                        f'<div class="ws-box-desc">{html.escape(b_desc)}</div>'
                        '</div>',
                        unsafe_allow_html=True,
                    )
                    box_val = st.text_input(
                        f"Box {b_num} — {b_lbl}",
                        value=known_val,
                        placeholder="Type or edit what to write in this box...",
                        label_visibility="collapsed",
                        key=f"paper_box_v{guide_ver}_p{prefill_ver}_{s_idx}",
                    )
                    edited_entries.append(
                        {
                            "box_number": b_num,
                            "field_label": b_lbl,
                            "what_to_write": b_desc,
                            "leave_blank": False,
                            "value": box_val.strip(),
                        }
                    )

            office_boxes = guide_data.get("office_use_boxes") or []
            if office_boxes:
                st.markdown(
                    f'<div class="law-citation-bar"><strong>Do not fill (office use only):</strong> {html.escape(", ".join(office_boxes))}</div>',
                    unsafe_allow_html=True,
                )
            tips = guide_data.get("tips") or []
            if tips:
                st.markdown("**Counter tips:**")
                for tip in tips:
                    st.write(f"• {tip}")

            summary_lines = [f"{guide_data.get('form_title', 'Paper Form')} — Filled Box Guide"]
            for ent in edited_entries:
                if ent["leave_blank"]:
                    summary_lines.append(f"Box {ent['box_number']} ({ent['field_label']}): [LEAVE BLANK — Office Use]")
                elif ent["value"]:
                    summary_lines.append(f"Box {ent['box_number']} ({ent['field_label']}): {ent['value']}")
                else:
                    summary_lines.append(f"Box {ent['box_number']} ({ent['field_label']}): {ent['what_to_write']}")
            generated_text = "\n".join(summary_lines)

            with st.expander("Review or edit final generated guide text"):
                st.text_area(
                    "Editable generated output",
                    value=generated_text,
                    height=220,
                    key=f"paper_guide_outcome_v{guide_ver}_p{prefill_ver}_{hash(generated_text)}",
                )

            if st.button("Prepare print-ready filled guide (PDF)", type="primary", use_container_width=True, key="gen_paper_guide_pdf"):
                guide_title = str(guide_data.get("form_title", "Paper Form"))
                guide_fname = f"servelanka_{service_name.lower().replace(' ', '_')}_guide.pdf"
                with _FrostedLoader(
                    title="Preparing your print-ready guide",
                    step_text="Building your personalized box-by-box PDF guide...",
                    icon="pdf",
                    footnote="Generated privately in local RAM",
                    progress=25,
                    stage="Building PDF",
                ) as loader:
                    pdf_out = generate_paper_form_guide_pdf(
                        form_title=guide_title,
                        service_name=service_name,
                        filled_boxes=edited_entries,
                        office_use_boxes=office_boxes,
                        tips=tips,
                    )
                    st.session_state["paper_guide_pdf_bytes"] = pdf_out
                    _open_pdf_preview_with_loader(
                        pdf_bytes=pdf_out,
                        file_name=guide_fname,
                        title=f"{guide_title} — Personalized Guide",
                        subtitle="Copy these verified entries onto the official paper form using a black or blue pen.",
                        loader=loader,
                    )

            if st.session_state.get("paper_guide_pdf_bytes"):
                pg_fname = f"servelanka_{service_name.lower().replace(' ', '_')}_guide.pdf"
                pg_b1, pg_b2 = st.columns(2, gap="small")
                with pg_b1:
                    if st.button("Open print-ready PDF preview", type="secondary", use_container_width=True, key="reopen_paper_guide_pdf"):
                        _open_pdf_preview_with_loader(
                            pdf_bytes=st.session_state["paper_guide_pdf_bytes"],
                            file_name=pg_fname,
                            title=f"{guide_data.get('form_title', 'Paper Form')} — Personalized Guide",
                            subtitle="Copy these verified entries onto the official paper form using a black or blue pen.",
                        )
                with pg_b2:
                    st.download_button(
                        label="⬇ Download PDF",
                        data=st.session_state["paper_guide_pdf_bytes"],
                        file_name=pg_fname,
                        mime="application/pdf",
                        type="secondary",
                        use_container_width=True,
                        key="dl_paper_guide_pdf",
                    )


def _render_law_only_view(
    case_data: dict[str, Any],
    service_name: str,
    output_lang: str,
    is_grounded: bool,
    voice_transcript: str,
) -> None:
    """Render the balanced 2-column v2 layout for law-only citizen guidance."""
    law_summary = str(case_data.get("law_summary") or "").strip()
    law_citation = str(case_data.get("law_citation") or "").strip()
    short_answer = str(case_data.get("short_answer") or "").strip()
    short_answer_detail = str(case_data.get("short_answer_detail") or "").strip()
    not_allowed = [str(x).strip() for x in (case_data.get("not_allowed") or []) if str(x).strip()]
    what_to_do = [str(x).strip() for x in (case_data.get("what_to_do") or []) if str(x).strip()]

    law_name, section_num = _parse_citation_parts(law_citation)
    show_boundary_diagram = _is_boundary_wall_rule(service_name, law_citation, law_summary)

    ui_lang = _normalize_ui_lang(output_lang)

    # Top quiet Back link
    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
    st.markdown('<span class="law-link-anchor-empty"></span>', unsafe_allow_html=True)
    if st.button(_ui_t("back_to_services", ui_lang), type="secondary", key="law_top_back_btn"):
        _return_to_services()
        st.rerun()

    # Clean left-aligned service title (no noisy metadata subtitle pills)
    st.markdown(
        f'<div class="law-header"><h1>{html.escape(str(service_name))}</h1></div>',
        unsafe_allow_html=True,
    )

    # Echo voice recording & transcript when used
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

    # Build Left Card HTML
    answer_html = ""
    if short_answer or short_answer_detail:
        title_part = f'<div class="law-answer-title">{html.escape(short_answer)}</div>' if short_answer else ""
        sub_part = f'<div class="law-answer-sub">{html.escape(short_answer_detail)}</div>' if short_answer_detail else ""
        answer_html = f'<div class="law-answer">{title_part}{sub_part}</div>'

    lists_html = ""
    if not_allowed or what_to_do:
        x_icon = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#9E130F" stroke-width="2" stroke-linecap="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>'
        chk_icon = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#1C5A34" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>'
        no_box = ""
        if not_allowed:
            no_items = "".join(f"<li>{x_icon}<span>{html.escape(item)}</span></li>" for item in not_allowed)
            no_title = _ui_t("not_allowed_wall", ui_lang) if show_boundary_diagram else _ui_t("not_allowed", ui_lang)
            no_box = (
                '<div class="law-list-box law-list-no">'
                '<div class="law-list-title">'
                '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"></circle><line x1="5.6" y1="5.6" x2="18.4" y2="18.4"></line></svg>'
                f"<span>{html.escape(no_title)}</span>"
                "</div>"
                f"<ul>{no_items}</ul>"
                "</div>"
            )
        yes_box = ""
        if what_to_do:
            yes_items = "".join(f"<li>{chk_icon}<span>{html.escape(item)}</span></li>" for item in what_to_do)
            yes_box = (
                '<div class="law-list-box law-list-yes">'
                '<div class="law-list-title">'
                '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"></circle><polyline points="16 9.5 10.5 15 8 12.5"></polyline></svg>'
                f'<span>{html.escape(_ui_t("what_to_do", ui_lang))}</span>'
                "</div>"
                f"<ul>{yes_items}</ul>"
                "</div>"
            )
        lists_html = f'<div class="law-lists">{no_box}{yes_box}</div>'

    explain_cls = "law-explain" if (answer_html or lists_html) else "law-explain law-explain-first"
    explain_heading = f'<div class="law-sub-heading">{html.escape(_ui_t("full_explanation", ui_lang))}</div>' if (answer_html or lists_html) else ""
    explain_html = (
        f'<div class="{explain_cls}">{explain_heading}<p>{html.escape(law_summary)}</p></div>'
        if law_summary
        else ""
    )

    citation_bar = (
        f'<div class="law-citation-bar"><strong>{html.escape(_ui_t("official_citation", ui_lang))}</strong> {html.escape(law_citation)}</div>'
        if law_citation
        else ""
    )
    confirm_note_text = (
        _ui_t("confirm_wall_note", ui_lang)
        if show_boundary_diagram
        else _ui_t("confirm_gen_note", ui_lang)
    )
    citation_wrap = (
        '<div class="law-citation-wrap">'
        f"{citation_bar}"
        '<div class="law-note">'
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#64748B" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="9"></circle><line x1="12" y1="11" x2="12" y2="16"></line><line x1="12" y1="8" x2="12" y2="8"></line></svg>'
        f"<span>{html.escape(confirm_note_text)}</span>"
        "</div>"
        "</div>"
    )

    left_card_html = (
        '<div class="law-col">'
        '<section class="law-card law-card-fill">'
        f'<div class="law-card-heading">{html.escape(_ui_t("rule_in_short", ui_lang))}</div>'
        f"{answer_html}"
        f"{lists_html}"
        f"{explain_html}"
        f"{citation_wrap}"
        "</section>"
        "</div>"
    )

    # Build Right Column HTML (At a glance + optional rule diagram)
    section_row = (
        f'<div class="law-glance-row"><span class="law-glance-k">{html.escape(_ui_t("section_lbl", ui_lang))}</span><span class="law-glance-v law-glance-v-mono">{html.escape(section_num)}</span></div>'
        if section_num
        else ""
    )
    law_row = (
        f'<div class="law-glance-row"><span class="law-glance-k">{html.escape(_ui_t("law_lbl", ui_lang))}</span><span class="law-glance-v">{html.escape(law_name)}</span></div>'
        if law_citation
        else ""
    )
    glance_card_cls = "law-card" if show_boundary_diagram else "law-card law-card-fill"
    glance_card_html = (
        f'<section class="{glance_card_cls}">'
        f'<div class="law-card-heading">{html.escape(_ui_t("at_a_glance", ui_lang))}</div>'
        f'<div class="law-glance-row law-glance-row-first"><span class="law-glance-k">{html.escape(_ui_t("type_lbl", ui_lang))}</span><span class="law-glance-v">{html.escape(_ui_t("legal_rule", ui_lang))}</span></div>'
        f"{law_row}"
        f"{section_row}"
        f'<div class="law-glance-row"><span class="law-glance-k">{html.escape(_ui_t("app_form_lbl", ui_lang))}</span><span class="law-glance-v law-glance-v-good">{html.escape(_ui_t("none_needed", ui_lang))}</span></div>'
        f'<div class="law-glance-row"><span class="law-glance-k">{html.escape(_ui_t("docs_to_bring", ui_lang))}</span><span class="law-glance-v law-glance-v-good">{html.escape(_ui_t("none_needed", ui_lang))}</span></div>'
        f'<div class="law-glance-row"><span class="law-glance-k">{html.escape(_ui_t("reply_lang_lbl", ui_lang))}</span><span class="law-glance-v">{html.escape(ui_lang)}</span></div>'
        "</section>"
    )

    diagram_card_html = ""
    if show_boundary_diagram:
        diagram_card_html = (
            '<section class="law-card law-card-fill">'
            f'<div class="law-card-heading">{html.escape(_ui_t("how_rule_works", ui_lang))}</div>'
            '<div class="law-diagram-box">'
            f'<img src="{_BOUNDARY_WALL_DIAGRAM_DATA_URI}" alt="Diagram illustrating UDA Section 57(2) solid blind wall on property boundary with setback open space and rainwater draining onto your own land" style="width:100%;height:auto;display:block;" />'
            f'<div class="law-diagram-cap">{html.escape(_ui_t("diagram_cap", ui_lang))}</div>'
            "</div>"
            "</section>"
        )

    right_col_html = f'<div class="law-col">{glance_card_html}{diagram_card_html}</div>'

    st.markdown(f'<div class="law-grid">{left_card_html}{right_col_html}</div>', unsafe_allow_html=True)

    # Official Authorities to Contact (with manual regional lookup)
    _render_authorities_card(
        service_kind=_infer_authorities_service_kind(case_data, service_name),
        key_prefix="law_view",
        ui_lang=ui_lang,
    )

    # Other Services Row
    other_head_l, other_head_r = st.columns([3, 1], vertical_alignment="center")
    with other_head_l:
        st.markdown(f'<div class="law-other-heading">{html.escape(_ui_t("other_services", ui_lang))}</div>', unsafe_allow_html=True)
    with other_head_r:
        st.markdown('<span class="law-link-anchor-right"></span>', unsafe_allow_html=True)
        if st.button(_ui_t("view_all_services", ui_lang), type="secondary", key="law_view_all_services"):
            _return_to_services()
            st.rerun()

    other_services = [
        (
            _ui_t("svc_income_title", ui_lang),
            "Grama Niladhari steps and proofs from the Divisional Secretariat" if ui_lang == "English" else _ui_t("step1_sub_gen", ui_lang),
            "I run a small shop and need an income certificate from the Divisional Secretariat.",
            "law_other_income",
        ),
        (
            _ui_t("svc_tree_title", ui_lang),
            "Permit rules, land documents and the official tree cutting form" if ui_lang == "English" else _ui_t("step1_sub_tree", ui_lang),
            "I want to get a permit to cut jackfruit trees on my land to build a house.",
            "law_other_tree",
        ),
        (
            _ui_t("svc_vehicle_title", ui_lang),
            "Buyer and seller checklist with pre-filled transfer forms" if ui_lang == "English" else _ui_t("step1_sub_veh", ui_lang),
            "I just bought a used car and want to transfer ownership to my name.",
            "law_other_vehicle",
        ),
    ]
    o_cols = st.columns(3, gap="medium")
    for col, (o_title, o_desc, o_query, o_key) in zip(o_cols, other_services):
        with col:
            with st.container(border=True):
                st.markdown(
                    f'<div class="law-other-title">{html.escape(o_title)}</div>'
                    f'<div class="law-other-desc">{html.escape(o_desc)}</div>'
                    '<span class="law-link-anchor"></span>',
                    unsafe_allow_html=True,
                )
                if st.button(_ui_t("prepare_btn", ui_lang), type="secondary", key=o_key):
                    _run_analysis(user_text=o_query)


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
    _home_lang = _normalize_ui_lang(st.session_state.get("preferred_language", "Auto"))

    # Full-Width Serve Lanka Top Header Banner (faded smoothly at the bottom into the light-blue wash)
    _assets_dir = Path(__file__).parent / "assets"
    _header_img_path = None
    for _candidate_name in (
        "welcome_header.png",
        "welcome_header.jpg",
        "welcome_footer.png",
        "welcome_footer.jpg",
    ):
        _cand = _assets_dir / _candidate_name
        if _cand.is_file():
            _header_img_path = _cand
            break

    _header_img_html = ""
    if _header_img_path is not None:
        _ext = _header_img_path.suffix.lower().lstrip(".")
        _mime = "image/jpeg" if _ext in ("jpg", "jpeg") else f"image/{_ext}"
        _b64 = base64.b64encode(_header_img_path.read_bytes()).decode("ascii")
        _header_img_html = (
            '<div class="sl-header-img-banner">'
            f'<img src="data:{_mime};base64,{_b64}" alt="Serve Lanka" />'
            '</div>'
        )

    st.markdown(
        f"""
        <style>
        /* Full-page light civic sky-blue wash (Landing Page only, flowing smoothly from the top banner) */
        .stApp,
        [data-testid="stAppViewContainer"] {{
            background:
                radial-gradient(ellipse 72% 55% at 92% 18%, rgba(169, 211, 245, 0.50) 0%, rgba(198, 226, 249, 0.22) 48%, rgba(244, 249, 255, 0) 78%),
                radial-gradient(ellipse 62% 48% at 14% 85%, rgba(255, 255, 255, 0.80) 0%, rgba(235, 245, 255, 0) 72%),
                linear-gradient(180deg, #DDECF9 0%, #EAF3FC 48%, #F4F9FF 100%) !important;
        }}
        [data-testid="stMain"],
        section.main {{
            background: transparent !important;
        }}
        .micro-label {{
            color: #436080 !important;
        }}
        .service-card-title {{
            color: #16365D !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"] {{
            background-color: rgba(255, 255, 255, 0.94) !important;
            border: 1px solid rgba(188, 214, 240, 0.88) !important;
            box-shadow: 0 4px 16px rgba(24, 78, 142, 0.06) !important;
            backdrop-filter: blur(6px);
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:hover {{
            border-color: #92C2EE !important;
            box-shadow: 0 6px 20px rgba(33, 136, 243, 0.12) !important;
        }}
        button[kind="secondary"] {{
            background-color: #FFFFFF !important;
            border-color: #CFE1F3 !important;
            color: #1E3A5F !important;
        }}
        button[kind="secondary"]:hover {{
            background-color: #EBF5FF !important;
            border-color: #7CC0FA !important;
            color: #1768BE !important;
        }}
        .sl-header-img-banner {{
            width: 100%;
            margin: 0 0 1rem 0;
            border-radius: 14px;
            overflow: hidden;
            background: transparent !important;
            line-height: 0;
            -webkit-mask-image: linear-gradient(to bottom, #000 0%, #000 76%, rgba(0, 0, 0, 0.5) 90%, transparent 100%);
            mask-image: linear-gradient(to bottom, #000 0%, #000 76%, rgba(0, 0, 0, 0.5) 90%, transparent 100%);
        }}
        .sl-header-img-banner img {{
            width: 100%;
            height: auto;
            display: block;
            object-fit: cover;
        }}
        .sl-bottom-tagline {{
            margin-top: 1.15rem !important;
            margin-bottom: 0.25rem !important;
            padding: 1rem 1.5rem !important;
        }}
        .sl-bottom-tagline h1 {{
            font-size: clamp(1.25rem, 1rem + 0.95vw, 1.68rem) !important;
            line-height: 1.3 !important;
            max-width: 48rem !important;
        }}
        @media (min-width: 900px) {{
            html, body,
            [data-testid="stAppViewContainer"],
            [data-testid="stMain"],
            section.main {{
                overflow-x: hidden !important;
                min-height: 100vh !important;
            }}
            .block-container {{
                padding-top: clamp(205px, 30vh, 290px) !important;
                padding-bottom: 1.25rem !important;
                position: relative !important;
                z-index: 20 !important;
            }}
            div[data-testid="stVerticalBlockBorderWrapper"] {{
                padding: 0.9rem 1.15rem !important;
            }}
            .sl-header-img-banner {{
                position: fixed !important;
                left: 0 !important;
                right: 0 !important;
                top: 0 !important;
                width: 100vw !important;
                height: clamp(220px, 32vh, 305px) !important;
                margin: 0 !important;
                border: none !important;
                border-radius: 0 !important;
                box-shadow: none !important;
                pointer-events: none !important;
                z-index: 10 !important;
                -webkit-mask-image: linear-gradient(to bottom, #000 0%, #000 70%, rgba(0, 0, 0, 0.52) 86%, transparent 100%) !important;
                mask-image: linear-gradient(to bottom, #000 0%, #000 70%, rgba(0, 0, 0, 0.52) 86%, transparent 100%) !important;
            }}
            .sl-header-img-banner img {{
                width: 100% !important;
                height: 100% !important;
                object-fit: cover !important;
                object-position: center 46% !important;
            }}
        }}
        </style>
        {_header_img_html}
        """,
        unsafe_allow_html=True,
    )

    # Desktop 2-Column Split (stacks cleanly on mobile): Ask Input (Left) + Popular Services 2x2 (Right)
    ask_col, svc_col = st.columns([1.05, 1.0], gap="large")

    with ask_col:
        st.markdown(f'<div class="micro-label">{html.escape(_ui_t("ask_or_speak", _home_lang))}</div>', unsafe_allow_html=True)
        with st.container(border=True):
            lang_lbl_col, lang_btn_col, _tail = st.columns([0.95, 0.85, 1.4], gap="small", vertical_alignment="center")
            with lang_lbl_col:
                st.markdown(
                    f'<div class="micro-label" style="margin:0;padding:0;line-height:2.1rem;white-space:nowrap;">{html.escape(_ui_t("reply_language", _home_lang))}</div>',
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

            ask_event = _UNIFIED_ASK_COMPONENT(
                key="unified_ask_bar",
                data={"placeholder": _ui_t("ask_placeholder", _home_lang)},
            )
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
        st.markdown(f'<div class="micro-label">{html.escape(_ui_t("popular_services", _home_lang))}</div>', unsafe_allow_html=True)

        row1_c1, row1_c2 = st.columns(2, gap="medium")
        with row1_c1:
            with st.container(border=True):
                st.markdown(
                    f'<div class="service-card-title" style="margin-bottom:0.65rem;">{html.escape(_ui_t("svc_boundary_title", _home_lang))}</div>',
                    unsafe_allow_html=True,
                )
                if st.button(_ui_t("svc_boundary_btn", _home_lang), type="secondary", use_container_width=True, key="card_uda"):
                    _run_analysis(user_text="Can I build a boundary wall with windows facing my neighbor?")
        with row1_c2:
            with st.container(border=True):
                st.markdown(
                    f'<div class="service-card-title" style="margin-bottom:0.65rem;">{html.escape(_ui_t("svc_income_title", _home_lang))}</div>',
                    unsafe_allow_html=True,
                )
                if st.button(_ui_t("svc_income_btn", _home_lang), type="secondary", use_container_width=True, key="card_income"):
                    _run_analysis(user_text="I run a small shop and need an income certificate from the Divisional Secretariat.")

        row2_c1, row2_c2 = st.columns(2, gap="medium")
        with row2_c1:
            with st.container(border=True):
                st.markdown(
                    f'<div class="service-card-title" style="margin-bottom:0.65rem;">{html.escape(_ui_t("svc_tree_title", _home_lang))}</div>',
                    unsafe_allow_html=True,
                )
                if st.button(_ui_t("svc_tree_btn", _home_lang), type="secondary", use_container_width=True, key="card_tree"):
                    _run_analysis(user_text="I want to get a permit to cut jackfruit trees on my land to build a house.")
        with row2_c2:
            with st.container(border=True):
                st.markdown(
                    f'<div class="service-card-title" style="margin-bottom:0.65rem;">{html.escape(_ui_t("svc_vehicle_title", _home_lang))}</div>',
                    unsafe_allow_html=True,
                )
                if st.button(_ui_t("svc_vehicle_btn", _home_lang), type="secondary", use_container_width=True, key="card_vehicle"):
                    _run_analysis(user_text="I just bought a used car and want to transfer ownership to my name.")

    # Swapped Bottom Tagline Card (translated for Sinhala / Tamil / English)
    st.markdown(
        f"""
        <div class="lifesg-hero sl-bottom-tagline">
            <h1>{html.escape(_ui_t("hero_tagline", _home_lang))}</h1>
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
    output_lang = _normalize_ui_lang(
        detected_lang
        if st.session_state.get("preferred_language", "Auto") == "Auto"
        else st.session_state["preferred_language"]
    )
    is_grounded = case_data.get("is_grounded_in_official_pdfs", True)
    voice_transcript = case_data.get("voice_transcript", "")

    # Law-only services (e.g. Boundary Wall Rule): Balanced 2-column v2 legal guidance view
    if intent == "law_only":
        _render_law_only_view(
            case_data=case_data,
            service_name=service_name,
            output_lang=output_lang,
            is_grounded=is_grounded,
            voice_transcript=voice_transcript,
        )

    # Guided 3-Step Workspace for Services with Checklists, Docs & Forms
    else:
        office_sequence = case_data.get("office_sequence") or []
        required_docs = case_data.get("required_documents") or []
        estimated_time = str(case_data.get("estimated_time") or "").strip()
        authority_label = _infer_authority_label(case_data)
        is_tree_service = _is_tree_felling_service(case_data, service_name)
        is_vehicle_service = (not is_tree_service) and _is_vehicle_transfer_service(case_data, service_name)

        # Clean Left-Aligned Header (no subtitle metadata pills)
        st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
        st.markdown('<span class="law-link-anchor-empty"></span>', unsafe_allow_html=True)
        if st.button(_ui_t("back_to_services", output_lang), type="secondary", key="top_back_btn"):
            _return_to_services()
            st.rerun()

        is_paper_only = form_type == "paper_only"
        st.markdown(
            f'<div class="law-header"><h1>{html.escape(str(service_name))}</h1></div>',
            unsafe_allow_html=True,
        )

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

        if is_tree_service:
            step1_sub = _ui_t("step1_sub_tree", output_lang)
            step2_sub = _ui_t("step2_sub_gen", output_lang)
        elif is_vehicle_service:
            step1_sub = _ui_t("step1_sub_veh", output_lang)
            step2_sub = _ui_t("step2_sub_veh", output_lang)
        else:
            step1_sub = _ui_t("step1_sub_gen", output_lang)
            step2_sub = _ui_t("step2_sub_gen", output_lang)

        if is_paper_only:
            step_cards = [
                (_ui_t("step1_title", output_lang), step1_sub),
                (_ui_t("step2_title", output_lang), step2_sub),
            ]
            max_step = 2
        else:
            if is_tree_service:
                step3_sub = "KTN/ADM/FORM-11 PDF"
            elif is_vehicle_service:
                step3_sub = "MTA 6 & MTA 8 PDF"
            else:
                step3_sub = "Print-ready PDF"
            step_cards = [
                (_ui_t("step1_title", output_lang), step1_sub),
                (_ui_t("step2_title", output_lang), step2_sub),
                (_ui_t("step3_title", output_lang), step3_sub),
            ]
            max_step = 3

        current_step = int(st.session_state.get("active_step", 1))
        if current_step < 1 or current_step > max_step:
            current_step = 1

        # Clickable Guided Step Bar (2 steps for counter-only paper services, 3 steps for official PDF services)
        s_cols = st.columns(len(step_cards), gap="small")
        for idx, (s_title, s_sub) in enumerate(step_cards, start=1):
            is_active = current_step == idx
            anchor_cls = "ws-step-anchor-active" if is_active else "ws-step-anchor-idle"
            with s_cols[idx - 1]:
                st.markdown(f'<span class="{anchor_cls}"></span>', unsafe_allow_html=True)
                if st.button(f"**{s_title}**  \n{s_sub}", type="secondary", use_container_width=True, key=f"nav_step_{idx}"):
                    st.session_state["active_step"] = idx
                    st.rerun()

        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)

        # ----------------------------------------------------------------------
        # STEP 1: Where to go (in order), Rules to know & Documents Checklist
        # ----------------------------------------------------------------------
        if current_step == 1:
            col_ratio = [1.08, 0.92] if is_tree_service else ([1.06, 0.94] if is_vehicle_service else [1.05, 0.95])
            left_info_col, right_chk_col = st.columns(col_ratio, gap="large")

            with left_info_col:
                office_card_html = ""
                if office_sequence or estimated_time:
                    timeline_items_html = []
                    for i, step in enumerate(office_sequence, start=1):
                        office_heading, clean_desc = _split_office_step(str(step))
                        heading_html = f'<div class="ws-timeline-office">{html.escape(office_heading)}</div>' if office_heading else ""
                        timeline_items_html.append(
                            f'<div class="ws-timeline-item">'
                            f'<div class="ws-timeline-node">{i}</div>'
                            f'<div class="ws-timeline-body">{heading_html}<div class="ws-timeline-desc">{html.escape(clean_desc)}</div></div>'
                            f'</div>'
                        )
                    stops_badge = (
                        f'<span class="ws-badge-subtle">{len(office_sequence)} stop{"s" if len(office_sequence) != 1 else ""}</span>'
                        if office_sequence
                        else ""
                    )
                    time_html = (
                        '<div class="ws-time-strip">'
                        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"></circle><polyline points="12 7 12 12 15.5 14"></polyline></svg>'
                        '<div>'
                        f'<div class="ws-time-k">{html.escape(_ui_t("charter_time", output_lang))}</div>'
                        f'<div class="ws-time-v">{html.escape(estimated_time)}</div>'
                        '</div>'
                        '</div>'
                        if estimated_time
                        else ""
                    )
                    office_card_html = (
                        '<section class="law-card">'
                        f'<div class="ws-card-head"><h2>{html.escape(_ui_t("where_to_go", output_lang))}</h2>{stops_badge}</div>'
                        f'<div class="ws-timeline">{"".join(timeline_items_html)}</div>'
                        f'{time_html}'
                        '</section>'
                    )

                rules_card_html = ""
                if case_data.get("law_summary") or case_data.get("law_citation") or is_tree_service or is_vehicle_service:
                    law_summary = str(case_data.get("law_summary") or "").strip()
                    law_citation = str(case_data.get("law_citation") or "").strip()
                    cite_html = (
                        f'<div class="law-citation-bar"><strong>{html.escape(_ui_t("official_citation", output_lang))}</strong> {html.escape(law_citation)}</div>'
                        if law_citation
                        else ""
                    )
                    if is_tree_service:
                        warn_desc = html.escape(
                            law_summary
                            or "Jackfruit (Kos), Breadfruit (Del), and Female Palmyra are legally protected. Valid grounds include house construction, hazardous trees, or non-yielding trees."
                        )
                        rules_card_html = (
                            '<section class="law-card">'
                            f'<div class="ws-card-head"><h2>{html.escape(_ui_t("legal_penalties", output_lang))}</h2><span class="ws-badge-warn">{html.escape(_ui_t("protected_tree", output_lang))}</span></div>'
                            '<div class="ws-warn-banner">'
                            '<div class="ws-warn-title">'
                            '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path><line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>'
                            f'<span>{html.escape(_ui_t("tree_warn_title", output_lang))}</span>'
                            '</div>'
                            f'<p class="ws-warn-desc">{warn_desc}</p>'
                            '</div>'
                            '<div class="ws-penalty-grid">'
                            f'<div class="ws-pen-box"><div class="ws-pen-k">{html.escape(_ui_t("stat_fine", output_lang))}</div><div class="ws-pen-v">Rs. 5,000 – 50,000</div></div>'
                            f'<div class="ws-pen-box"><div class="ws-pen-k">{html.escape(_ui_t("imprisonment", output_lang))}</div><div class="ws-pen-v">6 months – 1 year</div></div>'
                            f'<div class="ws-pen-box"><div class="ws-pen-k">{html.escape(_ui_t("unpermitted_logs", output_lang))}</div><div class="ws-pen-v">Forfeited to State</div></div>'
                            '</div>'
                            f'{cite_html}'
                            '</section>'
                        )
                    elif is_vehicle_service:
                        warn_desc = html.escape(
                            law_summary
                            or "Both seller (Form MTA 6) and buyer (Form MTA 8) must sign the transfer forms. Ensure the vehicle has a valid Revenue Licence before applying."
                        )
                        rules_card_html = (
                            '<section class="law-card">'
                            f'<div class="ws-card-head"><h2>{html.escape(_ui_t("transfer_rules", output_lang))}</h2><span class="ws-badge-warn">{html.escape(_ui_t("limit_14_days", output_lang))}</span></div>'
                            '<div class="ws-warn-banner">'
                            '<div class="ws-warn-title">'
                            '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"></circle><polyline points="12 7 12 12 15.5 14"></polyline></svg>'
                            f'<span>{html.escape(_ui_t("veh_warn_title", output_lang))}</span>'
                            '</div>'
                            f'<p class="ws-warn-desc">{warn_desc}</p>'
                            '</div>'
                            '<div class="ws-penalty-grid">'
                            f'<div class="ws-pen-box"><div class="ws-pen-k">{html.escape(_ui_t("transfer_deadline", output_lang))}</div><div class="ws-pen-v">14 days</div></div>'
                            f'<div class="ws-pen-box"><div class="ws-pen-k">{html.escape(_ui_t("late_penalty", output_lang))}</div><div class="ws-pen-v">Rs. 100 / day</div></div>'
                            f'<div class="ws-pen-box"><div class="ws-pen-k">{html.escape(_ui_t("official_forms", output_lang))}</div><div class="ws-pen-v">MTA 6 &amp; MTA 8</div></div>'
                            '</div>'
                            '<div class="ws-speed-grid">'
                            f'<div class="ws-speed-box"><div class="ws-speed-t">{html.escape(_ui_t("one_day_service", output_lang))}</div><div class="ws-speed-d">{html.escape(_ui_t("one_day_desc", output_lang))}</div></div>'
                            f'<div class="ws-speed-box"><div class="ws-speed-t">{html.escape(_ui_t("normal_service", output_lang))}</div><div class="ws-speed-d">{html.escape(_ui_t("normal_desc", output_lang))}</div></div>'
                            '</div>'
                            f'{cite_html}'
                            '</section>'
                        )
                    else:
                        summary_html = f'<p class="ws-rule-p">{html.escape(law_summary)}</p>' if law_summary else ""
                        rules_card_html = (
                            '<section class="law-card">'
                            f'<div class="ws-card-head"><h2>{html.escape(_ui_t("rules_to_know", output_lang))}</h2></div>'
                            f'{summary_html}'
                            f'{cite_html}'
                            '</section>'
                        )

                ordered_left = (
                    [rules_card_html, office_card_html]
                    if (is_tree_service or is_vehicle_service)
                    else [office_card_html, rules_card_html]
                )
                left_cards = [c for c in ordered_left if c]
                if left_cards:
                    st.markdown(f'<div class="ws-left-stack">{"".join(left_cards)}</div>', unsafe_allow_html=True)

            with right_chk_col:
                with st.container(border=True):
                    total_docs = len(required_docs)
                    for idx in range(total_docs):
                        chk_key = f"chk_doc_{idx}"
                        if chk_key not in st.session_state:
                            st.session_state[chk_key] = bool(st.session_state["checked_docs"].get(str(idx), False))
                    live_checked = sum(1 for idx in range(total_docs) if bool(st.session_state.get(f"chk_doc_{idx}", False)))
                    readiness_pct = round(100 * live_checked / total_docs) if total_docs else 100
                    remaining = max(0, total_docs - live_checked)
                    count_badge = (
                        f'<span class="ws-badge-blue">{live_checked} of {total_docs} ready</span>'
                        if total_docs
                        else '<span class="ws-badge-subtle">None required</span>'
                    )
                    bar_cls = "ws-bar-fill ws-bar-fill-done" if (total_docs and live_checked == total_docs) else "ws-bar-fill"
                    readiness_label = (
                        "All documents ready — bring originals to the counter"
                        if (total_docs and live_checked == total_docs)
                        else f"Counter readiness ({remaining} remaining)"
                    )
                    readiness_html = (
                        f'<div class="ws-readiness">'
                        f'<div class="ws-readiness-top">'
                        f'<span class="ws-readiness-label">{readiness_label}</span>'
                        f'<span class="ws-readiness-pct">{readiness_pct}%</span>'
                        f'</div>'
                        f'<div class="ws-bar-track"><div class="{bar_cls}" style="width:{readiness_pct}%;"></div></div>'
                        f'</div>'
                        if total_docs
                        else ""
                    )
                    st.markdown(
                        '<span class="ws-checklist-anchor"></span>'
                        f'<div class="ws-card-head"><h2>{html.escape(_ui_t("docs_to_bring", output_lang))}</h2>{count_badge}</div>'
                        f'{readiness_html}',
                        unsafe_allow_html=True,
                    )

                    if required_docs:
                        ai_verified_set = set(st.session_state.get("ai_verified_doc_indices", []))
                        for idx, doc_item in enumerate(required_docs):
                            chk_key = f"chk_doc_{idx}"
                            is_checked = st.checkbox(doc_item, key=chk_key)
                            st.session_state["checked_docs"][str(idx)] = is_checked
                            if str(idx) in ai_verified_set:
                                st.markdown(
                                    '<div class="ws-verified-caption">Verified automatically on your device</div>',
                                    unsafe_allow_html=True,
                                )

                        with st.expander("Copy WhatsApp-ready checklist"):
                            st.code(
                                _build_whatsapp_checklist_text(case_data, st.session_state["checked_docs"]),
                                language=None,
                            )
                    else:
                        st.info("No supporting documents required for this step.")

                    if st.button(_ui_t("next_verify_docs", output_lang), type="primary", use_container_width=True, key="go_step_2"):
                        st.session_state["active_step"] = 2
                        st.rerun()

            # Official Authorities to Contact (with manual regional lookup)
            st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
            _render_authorities_card(
                service_kind=_infer_authorities_service_kind(case_data, service_name),
                key_prefix="step1_ws",
                ui_lang=output_lang,
            )

        # ----------------------------------------------------------------------
        # STEP 2: Verify Your Documents (Merged 1-Click Flow + Optional Preview)
        # ----------------------------------------------------------------------
        elif current_step == 2:
            with st.container(border=True):
                st.markdown(
                    '<div class="ws-step-header">'
                    '<div class="ws-step-badge">2</div>'
                    '<div>'
                    f'<div class="ws-step-title">{html.escape(_ui_t("verify_docs_title", output_lang))}</div>'
                    f'<div class="ws-step-sub">{html.escape(_ui_t("verify_docs_sub", output_lang))}</div>'
                    '</div>'
                    '</div>'
                    '<div class="ws-privacy-box">'
                    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"></path></svg>'
                    f'<div>{_ui_t("privacy_notice", output_lang)}</div>'
                    '</div>',
                    unsafe_allow_html=True,
                )

                MAX_VERIFY_FILES = 5
                uploaded_docs = st.file_uploader(
                    f"Upload up to {MAX_VERIFY_FILES} supporting documents (JPG, PNG, or PDF · Max {MAX_UPLOAD_MB} MB per file)",
                    type=["jpg", "jpeg", "png", "pdf"],
                    accept_multiple_files=True,
                    key="doc_uploader",
                )

                raw_selected = list(uploaded_docs or [])
                oversized_docs = [f.name for f in raw_selected if len(f.getvalue()) > MAX_UPLOAD_BYTES]
                if oversized_docs:
                    st.error(
                        f"File size exceeds the {MAX_UPLOAD_MB} MB limit and was skipped: "
                        + ", ".join(oversized_docs)
                    )
                selected_files = [f for f in raw_selected if len(f.getvalue()) <= MAX_UPLOAD_BYTES]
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
                        try:
                            n_files = len(selected_files)
                            with _FrostedLoader(
                                title="Protecting & verifying documents",
                                step_text="Preparing local privacy redaction on your device...",
                                icon="verify",
                                footnote="Personal IDs are blacked out locally before AI inspection",
                                progress=8,
                                stage=f"Masking 0 of {n_files}",
                            ) as loader:
                                masked_batch: list[dict[str, Any]] = []
                                for f_idx, up_file in enumerate(selected_files):
                                    p_idx = page_choices.get(f_idx, 0)
                                    mask_start = 8 + int(round((f_idx / max(1, n_files)) * 36))
                                    mask_end = 8 + int(round(((f_idx + 1) / max(1, n_files)) * 36)) - 2
                                    raw_file_bytes = up_file.getvalue()
                                    raw_file_name = up_file.name
                                    redacted_bytes, detected_pii = _run_with_live_progress(
                                        lambda rb=raw_file_bytes, fn=raw_file_name, pi=p_idx: redact_pii_locally(
                                            rb,
                                            filename=fn,
                                            page_index=pi,
                                        ),
                                        loader=loader,
                                        start_pct=mask_start,
                                        cap_pct=max(mask_start + 4, mask_end),
                                        stages=[
                                            (
                                                mask_start,
                                                f"Masking file {f_idx + 1} of {n_files}",
                                                f"Blacking out sensitive IDs on {raw_file_name} (Page {p_idx + 1}) on your device...",
                                            )
                                        ],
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
                                            "filename": up_file.name,
                                            "doc_nics": doc_nics,
                                            "doc_names": doc_names,
                                            "redacted_bytes": redacted_bytes,
                                            "redacted_count": detected_pii.get("redacted_count", 0),
                                            "sent_to_ai": False,
                                        }
                                    )

                                st.session_state["pending_redacted_docs"] = masked_batch
                                loader.update(
                                    f"Checking stamps, dates & details across {len(masked_batch)} redacted document(s)...",
                                    title="Verifying your documents",
                                    progress=48,
                                    stage=f"Verified 0 of {n_files}",
                                )

                                def _verify_one(doc_item: dict[str, Any]) -> dict[str, Any]:
                                    res = verify_redacted_document(
                                        redacted_image_bytes=doc_item["redacted_bytes"],
                                        required_documents_list=required_docs,
                                        service_name=service_name,
                                        user_language=output_lang,
                                    )
                                    res["source_file"] = doc_item["source"]
                                    return res

                                batch_verified_slots: list[dict[str, Any] | None] = [None] * len(masked_batch)
                                completed_cnt = 0
                                live_pct = 48.0
                                with ThreadPoolExecutor(max_workers=min(5, max(1, len(masked_batch)))) as pool:
                                    fut_to_idx = {
                                        pool.submit(_verify_one, doc_item): i
                                        for i, doc_item in enumerate(masked_batch)
                                    }
                                    pending_futs = set(fut_to_idx.keys())
                                    while pending_futs:
                                        done_now = [f for f in pending_futs if f.done()]
                                        if done_now:
                                            for fut in done_now:
                                                pending_futs.remove(fut)
                                                idx_done = fut_to_idx[fut]
                                                batch_verified_slots[idx_done] = fut.result()
                                                completed_cnt += 1
                                            target_floor = 48.0 + (completed_cnt / max(1, n_files)) * 46.0
                                            live_pct = max(live_pct, target_floor)
                                            loader.update(
                                                f"Verified {completed_cnt} of {n_files} document(s)...",
                                                title="Verifying your documents",
                                                progress=int(round(min(94.0, live_pct))),
                                                stage=f"Verified {completed_cnt} of {n_files}",
                                            )
                                        else:
                                            time.sleep(0.26)
                                            cap_for_phase = 48.0 + ((completed_cnt + 0.85) / max(1, n_files)) * 44.0
                                            cap_for_phase = min(93.0, cap_for_phase)
                                            if live_pct < cap_for_phase:
                                                live_pct = min(cap_for_phase, live_pct + max(1.2, (cap_for_phase - live_pct) * 0.16))
                                                loader.update(
                                                    f"Checking stamps, dates & details ({completed_cnt} of {n_files} finished)...",
                                                    title="Verifying your documents",
                                                    progress=int(round(live_pct)),
                                                    stage=f"Verifying {min(n_files, completed_cnt + 1)} of {n_files}",
                                                )
                                batch_verified = [r for r in batch_verified_slots if r is not None]

                                loader.update(
                                    "Applying verified details to your form...",
                                    progress=98,
                                    stage="Finalizing",
                                )

                                for item, verification in zip(masked_batch, batch_verified):
                                    doc_type_low = str(verification.get("document_type", "")).lower()
                                    fname_item_low = str(item.get("filename", "")).lower()
                                    role_hint = f"{fname_item_low} {doc_type_low}"
                                    is_seller_doc = any(
                                        k in role_hint
                                        for k in ("certificate of registration", "cr book", "log book", "seller", "transferor", "revenue licence", "revenue license")
                                    ) or ("cr" in re.findall(r"[a-z]+", role_hint))
                                    is_buyer_doc = (not is_seller_doc) and any(
                                        k in role_hint
                                        for k in ("buyer", "transferee", "national identity", "identity card", "nic")
                                    )

                                    item_nics = item.get("doc_nics") or []
                                    item_names = item.get("doc_names") or []
                                    if is_seller_doc:
                                        if item_nics and not st.session_state["local_pii_ram"].get("transferor_nic"):
                                            st.session_state["local_pii_ram"]["transferor_nic"] = item_nics[0]
                                        if item_names and not st.session_state["local_pii_ram"].get("transferor_name"):
                                            st.session_state["local_pii_ram"]["transferor_name"] = item_names[0]
                                    elif is_buyer_doc:
                                        if item_nics and not st.session_state["local_pii_ram"].get("transferee_nic"):
                                            st.session_state["local_pii_ram"]["transferee_nic"] = item_nics[0]
                                        if item_names and not st.session_state["local_pii_ram"].get("transferee_name"):
                                            st.session_state["local_pii_ram"]["transferee_name"] = item_names[0]

                                    new_fields = verification.get("extracted_fields") or {}
                                    for fk, fv in new_fields.items():
                                        if not (isinstance(fv, str) and fv.strip()):
                                            continue
                                        clean_val = fv.strip()
                                        # Avoid letting a seller CR book overwrite the buyer's residential district/city
                                        if is_seller_doc and fk in ("district", "city", "house_no", "street") and st.session_state["extracted_fields"].get(fk):
                                            continue
                                        st.session_state["extracted_fields"][fk] = clean_val
                                    if is_buyer_doc and new_fields.get("district") and not st.session_state["extracted_fields"].get("transferee_district"):
                                        st.session_state["extracted_fields"]["transferee_district"] = str(new_fields["district"]).strip()

                                    det_lang = str(verification.get("detected_document_language") or "").strip()
                                    if det_lang and det_lang not in st.session_state.setdefault("doc_detected_languages", []):
                                        st.session_state["doc_detected_languages"].append(det_lang)
                                    for lc_field in verification.get("low_confidence_fields") or []:
                                        lc_clean = str(lc_field or "").strip()
                                        if lc_clean and lc_clean not in st.session_state.setdefault("doc_low_confidence_fields", []):
                                            st.session_state["doc_low_confidence_fields"].append(lc_clean)

                                    item["sent_to_ai"] = True
                                    if verification.get("is_valid"):
                                        _auto_tick_matching_doc(
                                            verification.get("document_type", ""),
                                            required_docs,
                                        )

                                st.session_state["verified_docs"] = batch_verified
                                st.session_state["prefill_version"] = int(st.session_state.get("prefill_version", 0)) + 1
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Could not verify documents: {exc}")

            # Verification Results
            if st.session_state["verified_docs"]:
                with st.container(border=True):
                    passed_n = sum(1 for v in st.session_state["verified_docs"] if v.get("is_valid"))
                    total_n = len(st.session_state["verified_docs"])
                    st.markdown(
                        f'<div class="ws-card-head"><h2>{html.escape(_ui_t("verification_results", output_lang))}</h2>'
                        f'<span class="ws-badge-blue">{passed_n} of {total_n}</span></div>',
                        unsafe_allow_html=True,
                    )
                    for idx, v in enumerate(st.session_state["verified_docs"], start=1):
                        doc_name = html.escape(str(v.get("document_type", "Document")))
                        src_label = html.escape(f" ({v['source_file']})") if v.get("source_file") else ""
                        summary_html = html.escape(str(v.get("summary", "")))
                        det_lang = str(v.get("detected_document_language") or "").strip()
                        lc_list = [str(f).replace("_", " ") for f in (v.get("low_confidence_fields") or []) if str(f).strip()]
                        lang_note_html = ""
                        if det_lang and det_lang != "English":
                            lc_hint = f" · Please double-check spelling of: {', '.join(lc_list)}" if lc_list else ""
                            lang_note_html = (
                                f'<div style="margin-top:6px;font-size:0.82rem;color:#06547B;">'
                                f'<strong>{html.escape(det_lang)} document detected:</strong> '
                                f'Transliterated into English for form filling{html.escape(lc_hint)}.'
                                f'</div>'
                            )
                        elif lc_list:
                            lang_note_html = (
                                f'<div style="margin-top:6px;font-size:0.82rem;color:#744408;">'
                                f'<strong>Review suggested:</strong> Please verify spelling of {", ".join(html.escape(x) for x in lc_list)} in Step 3.'
                                f'</div>'
                            )
                        if v.get("is_valid"):
                            st.markdown(
                                f'<div class="ws-res-card ws-res-pass">'
                                f'<div class="ws-res-head">'
                                f'<span class="ws-res-name">{idx}. {doc_name}{src_label}</span>'
                                f'<span class="ws-status-tag ws-status-pass">{html.escape(_ui_t("status_verified", output_lang))}</span>'
                                f'</div>'
                                f'<div>{summary_html}</div>'
                                f'{lang_note_html}'
                                f'</div>',
                                unsafe_allow_html=True,
                            )
                        else:
                            warnings = v.get("missing_items_or_warnings") or []
                            warn_items = "".join(f"<li>{html.escape(str(w))}</li>" for w in warnings)
                            warn_ul = f'<ul style="margin:6px 0 0 18px;padding:0;">{warn_items}</ul>' if warn_items else ""
                            st.markdown(
                                f'<div class="ws-res-card ws-res-fail">'
                                f'<div class="ws-res-head">'
                                f'<span class="ws-res-name">{idx}. {doc_name}{src_label}</span>'
                                f'<span class="ws-status-tag ws-status-fail">{html.escape(_ui_t("status_attention", output_lang))}</span>'
                                f'</div>'
                                f'<div>{summary_html}</div>'
                                f'{warn_ul}'
                                f'{lang_note_html}'
                                f'</div>',
                                unsafe_allow_html=True,
                            )

                # Optional Masked Preview Expander
                pending_docs: list[dict[str, Any]] = st.session_state.get("pending_redacted_docs", [])
                if pending_docs:
                    with st.expander("Preview masked documents sent for checking"):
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

            if is_paper_only:
                if st.button(_ui_t("back_to_rules_chk", output_lang), type="secondary", use_container_width=True, key="back_to_step_1"):
                    st.session_state["active_step"] = 1
                    st.rerun()

                # Demoted optional paper form helper (opened only if the citizen clicks the button)
                helper_open = bool(st.session_state.get("show_paper_form_helper", False))
                st.markdown(
                    '<div class="ws-opt-helper-box">'
                    f'<div class="ws-opt-helper-title">{html.escape(_ui_t("opt_form_title", output_lang))}</div>'
                    f'<div class="ws-opt-helper-desc">{html.escape(_ui_t("opt_form_desc", output_lang))}</div>'
                    '</div>',
                    unsafe_allow_html=True,
                )
                toggle_lbl = _ui_t("opt_form_hide", output_lang) if helper_open else _ui_t("opt_form_open", output_lang)
                if st.button(toggle_lbl, type="secondary", use_container_width=True, key="toggle_paper_helper_btn"):
                    st.session_state["show_paper_form_helper"] = not helper_open
                    st.rerun()
                if st.session_state.get("show_paper_form_helper", False):
                    _render_optional_paper_form_helper(service_name=service_name, output_lang=output_lang)
            else:
                nav_back_col, nav_next_col = st.columns([1, 2])
                with nav_back_col:
                    if st.button(_ui_t("back_to_rules", output_lang), type="secondary", use_container_width=True, key="back_to_step_1"):
                        st.session_state["active_step"] = 1
                        st.rerun()
                with nav_next_col:
                    if st.button(_ui_t("next_autofill", output_lang), type="primary", use_container_width=True, key="go_step_3"):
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
                ram = st.session_state.get("local_pii_ram", {})
                prefill_ver = int(st.session_state.get("prefill_version", 0))
                default_nic = (ram.get("nics") or [""])[0]
                default_phone = (ram.get("phones") or [""])[0]

                with st.container(border=True):
                    if template_id == "timber_cutting_permit":
                        step3_hdr_title = "Official Timber Cutting Permit (KTN/ADM/FORM-11)"
                        step3_hdr_sub = "Review auto-filled details and complete any blank boxes before printing"
                    elif template_id == "mta6_mta8":
                        step3_hdr_title = "Official DMT Transfer Forms (MTA 6 & MTA 8)"
                        step3_hdr_sub = "Review auto-filled vehicle, seller, and buyer details before printing"
                    else:
                        step3_hdr_title = "Download official form"
                        step3_hdr_sub = "Review your pre-filled details before generating the print-ready PDF"
                    st.markdown(
                        '<div class="ws-step-header">'
                        '<div class="ws-step-badge">3</div>'
                        '<div>'
                        f'<div class="ws-step-title">{step3_hdr_title}</div>'
                        f'<div class="ws-step-sub">{step3_hdr_sub}</div>'
                        '</div>'
                        '</div>',
                        unsafe_allow_html=True,
                    )
                    _non_en_langs = [l for l in st.session_state.get("doc_detected_languages", []) if l and l != "English"]
                    _lc_fields = [str(f).replace("_", " ") for f in st.session_state.get("doc_low_confidence_fields", []) if str(f).strip()]
                    if _non_en_langs or _lc_fields:
                        _lang_prefix = (
                            f"Some details were transliterated from {', '.join(_non_en_langs)} documents. "
                            if _non_en_langs
                            else ""
                        )
                        _fields_suffix = (
                            f"Please double-check these editable fields before printing: <strong>{html.escape(', '.join(_lc_fields))}</strong>."
                            if _lc_fields
                            else "Please review the English spelling of names and addresses in the editable fields below before printing."
                        )
                        st.markdown(
                            f'<div class="fds-alert fds-alert-info">{_lang_prefix}{_fields_suffix}</div>',
                            unsafe_allow_html=True,
                        )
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

                        fb_family, fb_given, fb_surname = _split_full_name_for_nic(_get_best_citizen_name(ext, ram))
                        nic_family_default = ext.get("family_name", "") or fb_family
                        nic_given_default = ext.get("given_name", "") or fb_given
                        nic_surname_default = ext.get("surname", "") or fb_surname

                        with st.form(f"nic_drp_official_form_v{prefill_ver}"):
                            st.markdown("**Official Header (Page 1)**")
                            h1, h2, h3 = st.columns(3)
                            with h1:
                                district = st.text_input("District", value=ext.get("district", ""))
                            with h2:
                                ds_div = st.text_input("D.S. Division", value=ext.get("ds_division", "") or ext.get("divisional_secretariat", ""))
                            with h3:
                                gn_div = st.text_input("G.N. Number & Division", value=ext.get("gn_division", ""))

                            st.markdown("**Name in Full — English Block Letters (Page 1, Box 2)**")
                            n1, n2, n3 = st.columns(3)
                            with n1:
                                family_name = st.text_input("Family Name", value=nic_family_default)
                            with n2:
                                given_name = st.text_input("Given Name(s)", value=nic_given_default)
                            with n3:
                                surname = st.text_input("Surname", value=nic_surname_default)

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
                            with _FrostedLoader(
                                title="Preparing your official NIC form",
                                step_text='Filling DRP Form "B" (DRP 1,7,8) with your verified details...',
                                icon="pdf",
                                footnote="Generated privately in local RAM",
                                progress=20,
                                stage="Filling official form",
                            ) as loader:
                                pdf_out = fill_nic_drp_form_pdf(nic_details)
                                st.session_state["generated_pdf_bytes"] = pdf_out
                                st.session_state["generated_pdf_name"] = "DRP_Form_B_NIC_Application_Filled.pdf"
                                _open_pdf_preview_with_loader(
                                    pdf_bytes=pdf_out,
                                    file_name="DRP_Form_B_NIC_Application_Filled.pdf",
                                    title='DRP Form "B" — National Identity Card Application',
                                    subtitle="All filled pages are ready below. Download and print at 100% scale (A4).",
                                    page_labels={
                                        0: "Page 1 — Official Header & Full Name (Filled)",
                                        1: "Page 2 — Personal Details & Address (Filled)",
                                    },
                                    loader=loader,
                                )

                        if st.session_state.get("generated_pdf_bytes"):
                            _fname = st.session_state.get("generated_pdf_name", "DRP_Form_B_NIC_Application_Filled.pdf")
                            pb1, pb2 = st.columns(2, gap="small")
                            with pb1:
                                if st.button("Open print-ready PDF preview", type="secondary", use_container_width=True, key="reopen_nic_pdf"):
                                    _open_pdf_preview_with_loader(
                                        pdf_bytes=st.session_state["generated_pdf_bytes"],
                                        file_name=_fname,
                                        title='DRP Form "B" — National Identity Card Application',
                                        subtitle="All filled pages are ready below. Download and print at 100% scale (A4).",
                                        page_labels={
                                            0: "Page 1 — Official Header & Full Name (Filled)",
                                            1: "Page 2 — Personal Details & Address (Filled)",
                                        },
                                    )
                            with pb2:
                                st.download_button(
                                    label="⬇ Download Print-Ready PDF",
                                    data=st.session_state["generated_pdf_bytes"],
                                    file_name=_fname,
                                    mime="application/pdf",
                                    type="secondary",
                                    use_container_width=True,
                                    key="dl_nic_pdf_inline",
                                )

                    elif template_id == "mta6_mta8" and official_form_path:
                        meta = FORM_TEMPLATES["mta6_mta8"]

                        ram_nics = ram.get("nics") or []
                        ram_names = ram.get("names") or []
                        default_transferor_nic = ram.get("transferor_nic") or (ram_nics[0] if len(ram_nics) >= 2 else "")
                        default_transferee_nic = ram.get("transferee_nic") or (ram_nics[1] if len(ram_nics) >= 2 else (ram_nics[0] if ram_nics else ""))
                        fallback_buyer_name = ram.get("transferee_name") or (ram_names[-1] if ram_names else "")
                        fallback_seller_name = ram.get("transferor_name") or (ram_names[0] if len(ram_names) >= 2 else "")

                        prefill_mta = {
                            "vehicle_no": ext.get("vehicle_no", ""),
                            "vehicle_purpose": ext.get("vehicle_purpose", ""),
                            "licensing_authority": ext.get("licensing_authority", ""),
                            "date_of_transfer": ext.get("date_of_transfer") or datetime.date.today().strftime("%Y-%m-%d"),
                            "transferor_name": _pick_fuller_name(ext.get("transferor_name"), fallback_seller_name),
                            "transferor_nic": default_transferor_nic,
                            "transferor_address": ext.get("transferor_address", ""),
                            "transferee_name": _pick_fuller_name(ext.get("transferee_name"), fallback_buyer_name),
                            "transferee_nic": default_transferee_nic,
                            "transferee_address": ext.get("transferee_address") or _get_best_citizen_address(ext),
                            "transferee_city": ext.get("transferee_city") or ext.get("city", ""),
                            "divisional_secretariat": ext.get("divisional_secretariat") or ext.get("ds_division", ""),
                            "district": ext.get("transferee_district") or ext.get("district", ""),
                        }
                        filled_count = sum(1 for v in prefill_mta.values() if str(v).strip())
                        total_count = len(prefill_mta)
                        st.markdown(
                            '<div class="ws-docket">'
                            '<div>'
                            '<div class="ws-docket-code">OFFICIAL FORMS · DMT MTA 6 &amp; MTA 8</div>'
                            f'<div class="ws-docket-title">{html.escape(meta["title"])}</div>'
                            '</div>'
                            '<div class="ws-page-guide">'
                            f'<span class="ws-pg-chip ws-pg-chip-you">{filled_count} of {total_count} fields auto-filled privately on your device</span>'
                            '<span class="ws-pg-chip">Page 1: MTA 6 · Page 3: MTA 8</span>'
                            '</div>'
                            '</div>',
                            unsafe_allow_html=True,
                        )

                        with st.expander("Preview blank official DMT form (Page 1)"):
                            blank_preview = render_upload_to_jpeg_bytes(
                                official_form_path.read_bytes(),
                                filename=official_form_path.name,
                                page_index=0,
                            )
                            st.image(blank_preview, caption=meta["title"], use_container_width=True)

                        with st.form(f"mta6_mta8_official_form_v{prefill_ver}"):
                            # Section 1: Shared Vehicle & Transfer Details (4 columns)
                            with st.container(border=True):
                                st.markdown(
                                    '<div class="ws-form-sec-head">'
                                    '<span class="ws-form-sec-title">1. Vehicle &amp; transfer details</span>'
                                    '<span class="ws-form-sec-nums">Shared on MTA 6 &amp; MTA 8</span>'
                                    '</div>',
                                    unsafe_allow_html=True,
                                )
                                v1, v2, v3, v4 = st.columns(4)
                                with v1:
                                    vehicle_no = st.text_input("Vehicle Registration No", value=prefill_mta["vehicle_no"], placeholder="e.g. WP CAB-4521")
                                with v2:
                                    vehicle_purpose = st.text_input("Vehicle Purpose", value=prefill_mta["vehicle_purpose"] or "Private")
                                with v3:
                                    licensing_authority = st.text_input("Licensing Authority", value=prefill_mta["licensing_authority"])
                                with v4:
                                    date_of_transfer = st.text_input("Date of Transfer", value=prefill_mta["date_of_transfer"])

                            # Side-by-side Seller (MTA 6) | Buyer (MTA 8)
                            mta_l, mta_r = st.columns(2, gap="medium")
                            with mta_l:
                                with st.container(border=True):
                                    st.markdown(
                                        '<div class="ws-form-sec-head">'
                                        '<span class="ws-form-sec-title">2. Transferor / Seller</span>'
                                        '<span class="ws-form-sec-nums">Form MTA 6</span>'
                                        '</div>',
                                        unsafe_allow_html=True,
                                    )
                                    s1, s2 = st.columns(2)
                                    with s1:
                                        transferor_name = st.text_input("Transferor Full Name", value=prefill_mta["transferor_name"])
                                    with s2:
                                        transferor_nic = st.text_input("Transferor NIC", value=prefill_mta["transferor_nic"])
                                    transferor_address = st.text_input("Transferor Address", value=prefill_mta["transferor_address"])
                                    st.markdown(
                                        '<div class="ws-sign-note">Stamped onto Page 1 (Form MTA 6 — Notice of Change of Ownership). Seller signs after printing.</div>',
                                        unsafe_allow_html=True,
                                    )

                            with mta_r:
                                with st.container(border=True):
                                    st.markdown(
                                        '<div class="ws-form-sec-head">'
                                        '<span class="ws-form-sec-title">3. Transferee / Buyer</span>'
                                        '<span class="ws-form-sec-nums">Form MTA 8</span>'
                                        '</div>',
                                        unsafe_allow_html=True,
                                    )
                                    b1, b2 = st.columns(2)
                                    with b1:
                                        transferee_name = st.text_input("Transferee Full Name", value=prefill_mta["transferee_name"])
                                    with b2:
                                        transferee_nic = st.text_input("Transferee NIC", value=prefill_mta["transferee_nic"])
                                    transferee_address = st.text_input("Transferee Address", value=prefill_mta["transferee_address"])
                                    b3, b4 = st.columns(2)
                                    with b3:
                                        transferee_city = st.text_input("City / Town", value=prefill_mta["transferee_city"])
                                    with b4:
                                        divisional_secretariat = st.text_input("Divisional Secretariat", value=prefill_mta["divisional_secretariat"])
                                    district = st.text_input("District", value=prefill_mta["district"])

                            submitted_mta = st.form_submit_button(
                                "Prepare print-ready MTA 6 & MTA 8 PDF",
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
                            with _FrostedLoader(
                                title="Preparing DMT Transfer Forms",
                                step_text="Filling official Form MTA 6 (Seller) & Form MTA 8 (Buyer)...",
                                icon="pdf",
                                footnote="Generated privately in local RAM",
                                progress=20,
                                stage="Filling official forms",
                            ) as loader:
                                pdf_out = fill_mta6_mta8_pdf(mta_details)
                                st.session_state["generated_pdf_bytes"] = pdf_out
                                st.session_state["generated_pdf_name"] = "DMT_MTA6_MTA8_Vehicle_Transfer.pdf"
                                _open_pdf_preview_with_loader(
                                    pdf_bytes=pdf_out,
                                    file_name="DMT_MTA6_MTA8_Vehicle_Transfer.pdf",
                                    title="DMT Form MTA 6 & MTA 8 — Vehicle Ownership Transfer",
                                    subtitle="Review all filled pages below. Both seller and buyer must sign the printed forms.",
                                    page_labels={
                                        0: "Page 1 — Form MTA 6 (Seller Copy · Filled)",
                                        1: "Page 2 — Form MTA 6 Continuation / Instructions",
                                        2: "Page 3 — Form MTA 8 (Buyer Copy · Filled)",
                                        3: "Page 4 — Form MTA 8 Continuation / Instructions",
                                    },
                                    loader=loader,
                                )

                        if st.session_state.get("generated_pdf_bytes"):
                            _fname = st.session_state.get("generated_pdf_name", "DMT_MTA6_MTA8_Vehicle_Transfer.pdf")
                            mb1, mb2 = st.columns(2, gap="small")
                            with mb1:
                                if st.button("Open print-ready PDF preview", type="secondary", use_container_width=True, key="reopen_mta_pdf"):
                                    _open_pdf_preview_with_loader(
                                        pdf_bytes=st.session_state["generated_pdf_bytes"],
                                        file_name=_fname,
                                        title="DMT Form MTA 6 & MTA 8 — Vehicle Ownership Transfer",
                                        subtitle="Review all filled pages below. Both seller and buyer must sign the printed forms.",
                                        page_labels={
                                            0: "Page 1 — Form MTA 6 (Seller Copy · Filled)",
                                            1: "Page 2 — Form MTA 6 Continuation / Instructions",
                                            2: "Page 3 — Form MTA 8 (Buyer Copy · Filled)",
                                            3: "Page 4 — Form MTA 8 Continuation / Instructions",
                                        },
                                    )
                            with mb2:
                                st.download_button(
                                    label="⬇ Download Print-Ready PDF",
                                    data=st.session_state["generated_pdf_bytes"],
                                    file_name=_fname,
                                    mime="application/pdf",
                                    type="secondary",
                                    use_container_width=True,
                                    key="dl_mta_pdf_inline",
                                )

                    elif template_id == "timber_cutting_permit" and official_form_path:
                        meta = FORM_TEMPLATES["timber_cutting_permit"]

                        default_name = _get_best_citizen_name(ext, ram)
                        default_addr = _get_best_citizen_address(ext)
                        default_gn = ext.get("gn_division") or ext.get("ds_division") or ext.get("divisional_secretariat") or ""
                        default_deed = ext.get("deed_no_date", "")
                        default_land_name = ext.get("land_name", "")
                        default_acres = ext.get("extent_acres") or "0"
                        default_roods = ext.get("extent_roods") or "0"
                        default_perches = ext.get("extent_perches", "")
                        default_plan = ext.get("plan_no_date", "")
                        default_lot = ext.get("lot_no", "")
                        default_north = ext.get("boundary_north", "")
                        default_south = ext.get("boundary_south", "")
                        default_east = ext.get("boundary_east", "")
                        default_west = ext.get("boundary_west", "")
                        default_app_date = datetime.date.today().strftime("%Y-%m-%d")

                        ownership_opts = ["Freehold (Sinnakkara)", "Shared (Hawul)", "Swarnabhoomi / Jayabhoomi"]
                        ext_own = str(ext.get("ownership_type", "")).lower()
                        default_own_idx = (
                            1
                            if "shared" in ext_own or "hawul" in ext_own
                            else (2 if "swarna" in ext_own or "jaya" in ext_own else 0)
                        )

                        q_low = st.session_state.get("user_query", "").lower()
                        q_tree_match = re.search(r"\b(\d{1,2})\s*k?\b", q_low)
                        default_fell_count = q_tree_match.group(1) if q_tree_match else "1"
                        default_reasons = (
                            ["house_construction"]
                            if any(w in q_low for w in ("house", "geyak", "hadanna", "build", "home", "නිවස"))
                            else ["hazardous"]
                        )

                        prefill_timber_check = [
                            default_name,
                            default_addr,
                            default_phone,
                            default_gn,
                            default_deed,
                            default_land_name,
                            default_perches,
                            default_plan,
                            default_lot,
                            default_north,
                            default_south,
                            default_east,
                            default_west,
                        ]
                        timber_filled = sum(1 for v in prefill_timber_check if str(v).strip())
                        timber_fill_chip = (
                            f'<span class="ws-pg-chip ws-pg-chip-you">{timber_filled} fields auto-filled from your documents</span>'
                            if timber_filled > 0
                            else '<span class="ws-pg-chip ws-pg-chip-you">Page 1: Filled by you below</span>'
                        )

                        st.markdown(
                            '<div class="ws-docket">'
                            '<div>'
                            '<div class="ws-docket-code">OFFICIAL FORM · KTN/ADM/FORM-11</div>'
                            f'<div class="ws-docket-title">{html.escape(meta["title"])}</div>'
                            '</div>'
                            '<div class="ws-page-guide">'
                            f'{timber_fill_chip}'
                            '<span class="ws-pg-chip">Pages 2 &amp; 3: Left blank for GN &amp; Timber Committee</span>'
                            '</div>'
                            '</div>',
                            unsafe_allow_html=True,
                        )

                        with st.expander("Preview blank official form (Page 1)"):
                            blank_preview = render_upload_to_jpeg_bytes(
                                official_form_path.read_bytes(),
                                filename=official_form_path.name,
                                page_index=0,
                            )
                            st.image(blank_preview, caption=meta["title"], use_container_width=True)

                        reason_labels = {
                            "hazardous": "2) Hazardous / Dangerous (අනතුරුදායක නිසා)",
                            "house_construction": "3) Building a House (නිවාසය තැනීමට)",
                            "naturally_dead": "5) Naturally Dead / Withered (මැරී ඇති නිසා)",
                            "non_yielding": "6) Non-Yielding (ඵල නොදරන නිසා)",
                            "ceb_directive": "7) CEB / Electricity Board Notice (විදුලිබල මණ්ඩල දැන්වීම)",
                            "public_development": "1) Public Development (පොදු සංවර්ධන)",
                            "court_order": "4) Court / Mediation Board Order (අධිකරණ තීරණය)",
                        }

                        with st.form(f"timber_cutting_official_form_v{prefill_ver}"):
                            # Row 1: Section 1 (Items 1–7) | Section 2 (Items 8–10)
                            sec_r1_l, sec_r1_r = st.columns(2, gap="medium")
                            with sec_r1_l:
                                with st.container(border=True):
                                    st.markdown(
                                        '<div class="ws-form-sec-head">'
                                        '<span class="ws-form-sec-title">Applicant &amp; land details</span>'
                                        '<span class="ws-form-sec-nums">Items 1–7</span>'
                                        '</div>',
                                        unsafe_allow_html=True,
                                    )
                                    t1_a, t1_b = st.columns(2)
                                    with t1_a:
                                        t_name = st.text_input("1. Applicant's Full Name", value=default_name)
                                    with t1_b:
                                        t_phone = st.text_input("3. Telephone Number", value=default_phone)
                                    t_addr = st.text_input("2. Applicant's Address", value=default_addr)
                                    tc1, tc2 = st.columns(2)
                                    with tc1:
                                        t_gn = st.text_input("4. Grama Niladhari Division", value=default_gn)
                                        t_deed = st.text_input("5. Land Deed No. & Date", value=default_deed)
                                    with tc2:
                                        t_own = st.selectbox(
                                            "6. Land Ownership",
                                            ownership_opts,
                                            index=default_own_idx,
                                        )
                                        t_land_name = st.text_input("7. Name of Land", value=default_land_name)

                            with sec_r1_r:
                                with st.container(border=True):
                                    st.markdown(
                                        '<div class="ws-form-sec-head">'
                                        '<span class="ws-form-sec-title">Extent, survey plan &amp; boundaries</span>'
                                        '<span class="ws-form-sec-nums">Items 8–10</span>'
                                        '</div>',
                                        unsafe_allow_html=True,
                                    )
                                    ec1, ec2, ec3 = st.columns(3)
                                    with ec1:
                                        t_acres = st.text_input("8a. Acres", value=default_acres)
                                    with ec2:
                                        t_roods = st.text_input("8b. Roods", value=default_roods)
                                    with ec3:
                                        t_perches = st.text_input("8c. Perches", value=default_perches)
                                    pc1, pc2 = st.columns(2)
                                    with pc1:
                                        t_plan = st.text_input("9a. Survey Plan No. & Date", value=default_plan)
                                        t_north = st.text_input("10a. North Boundary", value=default_north)
                                        t_east = st.text_input("10c. East Boundary", value=default_east)
                                    with pc2:
                                        t_lot = st.text_input("9b. Lot No.", value=default_lot)
                                        t_south = st.text_input("10b. South Boundary", value=default_south)
                                        t_west = st.text_input("10d. West Boundary", value=default_west)

                            # Row 2: Section 3 (Items 11–13) | Section 4 (Items 14–17)
                            sec_r2_l, sec_r2_r = st.columns(2, gap="medium")
                            with sec_r2_l:
                                with st.container(border=True):
                                    st.markdown(
                                        '<div class="ws-form-sec-head">'
                                        '<span class="ws-form-sec-title">Existing trees &amp; trees to fell</span>'
                                        '<span class="ws-form-sec-nums">Items 11–13</span>'
                                        '</div>',
                                        unsafe_allow_html=True,
                                    )
                                    tr1, tr2, tr3, tr4 = st.columns(4)
                                    with tr1:
                                        t_ex_jack = st.text_input("Jack (Kos)", value="")
                                    with tr2:
                                        t_ex_bread = st.text_input("Breadfruit", value="")
                                    with tr3:
                                        t_ex_coco = st.text_input("Coconut", value="")
                                    with tr4:
                                        t_ex_palm = st.text_input("F. Palmyra", value="")

                                    t_fell_count = st.text_input("12. Number of Trees Requested to Fell", value=default_fell_count)

                                    st.caption("13. Primary Tree Details (Row 1)")
                                    r1c1, r1c2, r1c3, r1c4 = st.columns(4)
                                    with r1c1:
                                        t1_species = st.text_input("Species", value="Jack (Kos)", key=f"t1_sp_v{prefill_ver}")
                                    with r1c2:
                                        t1_height = st.text_input("Height (ft)", value="", key=f"t1_ht_v{prefill_ver}")
                                    with r1c3:
                                        t1_girth = st.text_input("Girth (ft)", value="", key=f"t1_gr_v{prefill_ver}")
                                    with r1c4:
                                        t1_yield = st.text_input("Yield Status", value="Non-yielding", key=f"t1_yd_v{prefill_ver}")

                                    with st.expander("Add 2nd tree row (optional)"):
                                        r2c1, r2c2, r2c3, r2c4 = st.columns(4)
                                        with r2c1:
                                            t2_species = st.text_input("Species", value="", key=f"t2_sp_v{prefill_ver}")
                                        with r2c2:
                                            t2_height = st.text_input("Height (ft)", value="", key=f"t2_ht_v{prefill_ver}")
                                        with r2c3:
                                            t2_girth = st.text_input("Girth (ft)", value="", key=f"t2_gr_v{prefill_ver}")
                                        with r2c4:
                                            t2_yield = st.text_input("Yield Status", value="", key=f"t2_yd_v{prefill_ver}")

                            with sec_r2_r:
                                with st.container(border=True):
                                    st.markdown(
                                        '<div class="ws-form-sec-head">'
                                        '<span class="ws-form-sec-title">Reason, prior felling &amp; directions</span>'
                                        '<span class="ws-form-sec-nums">Items 14–17</span>'
                                        '</div>',
                                        unsafe_allow_html=True,
                                    )
                                    t_reasons = st.multiselect(
                                        "14. Reason(s) for Felling",
                                        options=list(reason_labels.keys()),
                                        default=default_reasons,
                                        format_func=lambda k: reason_labels[k],
                                    )
                                    pf1, pf2, pf3 = st.columns(3)
                                    with pf1:
                                        t_prev = st.selectbox("15. Prev. Felled?", ["No", "Yes"])
                                    with pf2:
                                        t_prev_cnt = st.text_input("15.1. Count", value="0")
                                    with pf3:
                                        t_replant = st.text_input("16. Replanted", value="")

                                    t_directions = st.text_area(
                                        "17. Directions from Divisional Secretariat to Land (with landmarks)",
                                        value="",
                                        height=76,
                                    )
                                    t_date = st.text_input("Application Date (YYYY-MM-DD)", value=default_app_date)

                            submitted_timber = st.form_submit_button(
                                "Prepare print-ready Timber Cutting Permit PDF",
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
                            with _FrostedLoader(
                                title="Preparing Timber Cutting Permit",
                                step_text="Filling official KTN/ADM/FORM-11 with your land & tree details...",
                                icon="pdf",
                                footnote="Generated privately in local RAM",
                                progress=20,
                                stage="Filling official form",
                            ) as loader:
                                pdf_out = fill_timber_cutting_permit_pdf(timber_details)
                                st.session_state["generated_pdf_bytes"] = pdf_out
                                st.session_state["generated_pdf_name"] = "KTN_ADM_FORM_11_Timber_Cutting_Permit_Filled.pdf"
                                _open_pdf_preview_with_loader(
                                    pdf_bytes=pdf_out,
                                    file_name="KTN_ADM_FORM_11_Timber_Cutting_Permit_Filled.pdf",
                                    title="KTN/ADM/FORM-11 — Timber Cutting Permit Application",
                                    subtitle="Page 1 is filled; Pages 2 & 3 are preserved blank for the Grama Niladhari and Timber Committee.",
                                    page_labels={
                                        0: "Page 1 — Applicant, Land & Tree Details (Filled)",
                                        1: "Page 2 — Grama Niladhari Report (Leave for Officer)",
                                        2: "Page 3 — Timber Committee Approval (Leave for Officer)",
                                    },
                                    loader=loader,
                                )

                        if st.session_state.get("generated_pdf_bytes"):
                            _fname = st.session_state.get(
                                "generated_pdf_name", "KTN_ADM_FORM_11_Timber_Cutting_Permit_Filled.pdf"
                            )
                            tb1, tb2 = st.columns(2, gap="small")
                            with tb1:
                                if st.button("Open print-ready PDF preview", type="secondary", use_container_width=True, key="reopen_timber_pdf"):
                                    _open_pdf_preview_with_loader(
                                        pdf_bytes=st.session_state["generated_pdf_bytes"],
                                        file_name=_fname,
                                        title="KTN/ADM/FORM-11 — Timber Cutting Permit Application",
                                        subtitle="Page 1 is filled; Pages 2 & 3 are preserved blank for the Grama Niladhari and Timber Committee.",
                                        page_labels={
                                            0: "Page 1 — Applicant, Land & Tree Details (Filled)",
                                            1: "Page 2 — Grama Niladhari Report (Leave for Officer)",
                                            2: "Page 3 — Timber Committee Approval (Leave for Officer)",
                                        },
                                    )
                            with tb2:
                                st.download_button(
                                    label="⬇ Download Print-Ready PDF",
                                    data=st.session_state["generated_pdf_bytes"],
                                    file_name=_fname,
                                    mime="application/pdf",
                                    type="secondary",
                                    use_container_width=True,
                                    key="dl_timber_pdf_inline",
                                )
                    else:
                        st.caption(
                            "Official form template for this specific service isn't mapped yet — "
                            "you can still generate a clean print-ready preparation summary below."
                        )
                        default_full_name = _get_best_citizen_name(ext, ram)
                        default_addr = _get_best_citizen_address(ext)

                        with st.form(f"pdf_details_form_v{prefill_ver}"):
                            full_name = st.text_input("Full Name", value=default_full_name)
                            col_a, col_b = st.columns(2)
                            with col_a:
                                nic_val = st.text_input("NIC Number", value=default_nic)
                                gn_div = st.text_input("Grama Niladhari Division", value=ext.get("gn_division", ""))
                            with col_b:
                                phone_val = st.text_input("Phone Number", value=default_phone)
                                ds_div = st.text_input("Divisional Secretariat", value=ext.get("ds_division", "") or ext.get("divisional_secretariat", ""))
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
                            gen_fname = f"servelanka_{service_name.lower().replace(' ', '_')}.pdf"
                            with _FrostedLoader(
                                title="Preparing your print-ready PDF",
                                step_text=f"Building your preparation summary for {service_name}...",
                                icon="pdf",
                                footnote="Generated privately in local RAM",
                                progress=20,
                                stage="Building PDF",
                            ) as loader:
                                pdf_out = generate_application_pdf(
                                    service_name=service_name,
                                    citizen_details=citizen_details,
                                    verified_docs=st.session_state["verified_docs"],
                                    case_data=case_data,
                                )
                                st.session_state["generated_pdf_bytes"] = pdf_out
                                st.session_state["generated_pdf_name"] = gen_fname
                                _open_pdf_preview_with_loader(
                                    pdf_bytes=pdf_out,
                                    file_name=gen_fname,
                                    title=f"{service_name} — Print-Ready Summary",
                                    subtitle="Review your preparation summary below, then download and print.",
                                    loader=loader,
                                )

                        if st.session_state.get("generated_pdf_bytes"):
                            _fname = st.session_state.get("generated_pdf_name", "servelanka_application.pdf")
                            gb1, gb2 = st.columns(2, gap="small")
                            with gb1:
                                if st.button("Open print-ready PDF preview", type="secondary", use_container_width=True, key="reopen_generic_pdf"):
                                    _open_pdf_preview_with_loader(
                                        pdf_bytes=st.session_state["generated_pdf_bytes"],
                                        file_name=_fname,
                                        title=f"{service_name} — Print-Ready Summary",
                                        subtitle="Review your preparation summary below, then download and print.",
                                    )
                            with gb2:
                                st.download_button(
                                    label="⬇ Download Print-Ready PDF",
                                    data=st.session_state["generated_pdf_bytes"],
                                    file_name=_fname,
                                    mime="application/pdf",
                                    type="secondary",
                                    use_container_width=True,
                                    key="dl_generic_pdf_inline",
                                )

            elif form_type == "paper_only":
                _render_optional_paper_form_helper(service_name=service_name, output_lang=output_lang)

            if st.button("Back to verify documents", type="secondary", use_container_width=True, key="back_to_step_2"):
                st.session_state["active_step"] = 2
                st.rerun()

    # Clean Secondary Footer Actions in View 2
    st.markdown('<div class="ws-footer-divider"></div>', unsafe_allow_html=True)
    f1, f2, f3 = st.columns(3)
    with f1:
        if st.button(_ui_t("save_progress", output_lang), type="secondary", use_container_width=True, key="footer_save"):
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
        if st.button(_ui_t("start_new", output_lang), type="secondary", use_container_width=True, key="footer_new_req"):
            _return_to_services()
            st.rerun()
    with f3:
        if st.button(_ui_t("clear_data", output_lang), type="secondary", use_container_width=True, key="footer_clear"):
            _clear_all_session_data(local_storage)
            st.rerun()
