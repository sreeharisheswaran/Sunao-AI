"""Deepgram Nova-3 speech-to-text client supporting Hindi, English, and Hinglish code-switching."""

import logging
import re
from pathlib import Path
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.exceptions import AINotConfiguredError, AIProcessingError

logger = logging.getLogger(__name__)

_CRITICAL_TOKEN_RE = re.compile(
    r"(?:\d+|₹|\brs\.?\b|\binr\b|\blakh\b|\bcrore\b|\bcartons?\b|\bpeti\b|\bdabba\b|\bbori\b|\bstrips?\b|\bboxes?\b|\bdozen\b|\bunits?\b|\bkal\b|\bparso\b|\btomorrow\b|\byesterday\b|\bfriday\b|\bmonday\b|\btuesday\b|\bwednesday\b|\bthursday\b|\bsaturday\b|\bsunday\b|\bnext\b|\bweek\b|\bnahi\b|\bnot\b|\bcancel(?:led)?\b|\bpaid\b|\bpending\b|\bpromised\b|\bconfirmed\b|\bdelivered\b|\bdiya\b|\bdega\b)",
    re.IGNORECASE,
)


def detect_critical_terms(text: str) -> list[str]:
    """Identify high-impact numbers, currency, units, dates, and negation words in text."""
    seen: list[str] = []
    for match in _CRITICAL_TOKEN_RE.finditer(text or ""):
        token = match.group(0).strip()
        if token.lower() not in {t.lower() for t in seen}:
            seen.append(token)
    return seen[:6]


def _infer_hinglish_label(text: str, raw_langs: list[str] | None = None) -> str:
    has_devanagari = any("\u0900" <= ch <= "\u097f" for ch in text)
    has_latin = any("a" <= ch.lower() <= "z" for ch in text)
    lang_set = {lang.lower() for lang in (raw_langs or []) if lang}
    if ("hi" in lang_set and "en" in lang_set) or (has_devanagari and has_latin):
        return "Hinglish"
    if has_devanagari or lang_set == {"hi"}:
        return "Hindi"
    hinglish_markers = {
        "aaj",
        "kal",
        "parso",
        "kiya",
        "bola",
        "unhone",
        "maine",
        "unko",
        "hai",
        "hain",
        "jayega",
        "chahiye",
        "bataya",
        "karna",
        "nahi",
        "ji",
    }
    words = {w.strip(".,!?;:\"'").lower() for w in text.split()}
    if len(words & hinglish_markers) >= 2:
        return "Hinglish"
    return "English"


class DeepgramClient:
    """Calls Deepgram pre-recorded `/v1/listen` REST API using `httpx`."""

    def __init__(self, http_client: httpx.Client | None = None) -> None:
        self._settings = get_settings()
        self._injected_client = http_client

    def transcribe_file(
        self,
        *,
        audio_path: Path,
        mime_type: str = "audio/wav",
        language_hint: str | None = None,
    ) -> dict[str, Any]:
        api_key = (self._settings.DEEPGRAM_API_KEY or "").strip()
        if not self._settings.is_deepgram_configured:
            raise AINotConfiguredError(
                "Deepgram API key is not configured. Set DEEPGRAM_API_KEY in backend/.env."
            )

        url = (self._settings.DEEPGRAM_BASE_URL or "https://api.deepgram.com/v1/listen").strip()
        model = (self._settings.DEEPGRAM_MODEL or "nova-3").strip()

        params: list[tuple[str, str]] = [
            ("model", model),
            ("smart_format", "true"),
            ("numerals", "true"),
            ("punctuate", "true"),
            ("utterances", "true"),
            ("diarize", "true"),
        ]
        if language_hint == "hi":
            params.append(("language", "hi"))
        elif language_hint == "en":
            params.append(("language", "en"))
        else:
            # Official Deepgram Nova-3 multilingual code-switching parameters for Hinglish
            params.append(("language", "multi"))
            params.append(("language_hint", "hi"))
            params.append(("language_hint", "en"))

        headers = {
            "Authorization": f"Token {api_key}",
            "Content-Type": mime_type or "application/octet-stream",
        }

        audio_bytes = audio_path.read_bytes()
        timeout = float(self._settings.OPENAI_REQUEST_TIMEOUT_SECONDS)

        try:
            if self._injected_client is not None:
                resp = self._injected_client.post(
                    url, params=params, headers=headers, content=audio_bytes, timeout=timeout
                )
            else:
                with httpx.Client(timeout=timeout) as client:
                    resp = client.post(url, params=params, headers=headers, content=audio_bytes)
        except (httpx.TimeoutException, httpx.ConnectError, httpx.RequestError) as exc:
            raise AIProcessingError(
                "Could not reach Deepgram transcription service. Check internet connectivity and retry."
            ) from exc

        if resp.status_code in {401, 403}:
            raise AIProcessingError(
                "Deepgram rejected the API key (401/403). Please verify DEEPGRAM_API_KEY in backend/.env."
            )
        if resp.status_code == 429:
            raise AIProcessingError(
                "Deepgram rate limit reached (429). Please retry in a moment."
            )
        if resp.status_code >= 400:
            detail = resp.text[:300]
            logger.error("Deepgram error %s: %s", resp.status_code, detail)
            raise AIProcessingError(
                f"Deepgram transcription failed ({resp.status_code}). Check model '{model}' and audio format."
            )

        data = resp.json()
        results = data.get("results") or {}
        channels = results.get("channels") or []
        alt = ((channels[0].get("alternatives") or [{}])[0]) if channels else {}
        transcript_text = (alt.get("transcript") or "").strip()
        overall_conf = alt.get("confidence")
        detected_langs = alt.get("languages") or (
            [channels[0]["detected_language"]] if channels and channels[0].get("detected_language") else []
        )

        segments: list[dict[str, Any]] = []
        uncertain: list[dict[str, Any]] = []
        flagged_ranges: list[tuple[float, float]] = []
        for utt in results.get("utterances") or []:
            u_text = (utt.get("transcript") or "").strip()
            u_conf = utt.get("confidence")
            u_start = utt.get("start")
            u_end = utt.get("end")
            critical_terms = detect_critical_terms(u_text)
            segments.append(
                {
                    "start": u_start,
                    "end": u_end,
                    "text": u_text,
                    "confidence": u_conf,
                    "speaker": utt.get("speaker"),
                    "critical_terms": critical_terms,
                }
            )
            if u_conf is not None and u_conf < 0.72:
                pct = round(u_conf * 100)
                crit_note = (
                    f" Verify critical term(s): {', '.join(critical_terms)}."
                    if critical_terms
                    else ""
                )
                uncertain.append(
                    {
                        "start": u_start,
                        "end": u_end,
                        "text": u_text,
                        "confidence": float(u_conf),
                        "critical_terms": critical_terms,
                        "reason": f"Low transcription confidence ({pct}%).{crit_note}",
                    }
                )
                if isinstance(u_start, (int, float)) and isinstance(u_end, (int, float)):
                    flagged_ranges.append((float(u_start), float(u_end)))

        # Check word-level confidence specifically for numbers/currency/dates/negations
        # not already inside a flagged utterance.
        for word_obj in alt.get("words") or []:
            if not isinstance(word_obj, dict):
                continue
            w_text = str(word_obj.get("punctuated_word") or word_obj.get("word") or "").strip()
            w_conf = word_obj.get("confidence")
            w_start = word_obj.get("start")
            w_end = word_obj.get("end")
            if not w_text or w_conf is None or float(w_conf) >= 0.75:
                continue
            if not _CRITICAL_TOKEN_RE.search(w_text):
                continue
            if isinstance(w_start, (int, float)) and any(
                s <= float(w_start) <= e for s, e in flagged_ranges
            ):
                continue
            uncertain.append(
                {
                    "start": w_start,
                    "end": w_end,
                    "text": w_text,
                    "confidence": float(w_conf),
                    "critical_terms": [w_text],
                    "reason": (
                        f"Critical amount/quantity/date/negation term '{w_text}' has low confidence "
                        f"({round(float(w_conf) * 100)}%). Confirm before finalizing."
                    ),
                }
            )

        if not transcript_text:
            uncertain.append(
                {
                    "text": "",
                    "reason": "No intelligible speech was detected in the recording.",
                }
            )

        return {
            "text": transcript_text,
            "detected_language": _infer_hinglish_label(transcript_text, detected_langs),
            "provider": "deepgram",
            "model_name": model,
            "confidence_score": float(overall_conf) if overall_conf is not None else None,
            "segments": segments,
            "uncertain_segments": uncertain,
        }
