"""System health and honest AI configuration status endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter(prefix="/system", tags=["System"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict[str, object]:
    settings = get_settings()
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database_connected": db_ok,
        "database_dialect": "sqlite" if settings.is_sqlite else "postgresql",
        "ai_configured": settings.is_ai_configured,
    }


@router.get("/ai-status")
def ai_status() -> dict[str, object]:
    settings = get_settings()
    stt_ok = settings.is_stt_configured
    llm_ok = settings.is_llm_configured
    stt_provider = settings.active_stt_provider
    llm_provider = settings.active_llm_provider

    missing: list[str] = []
    if not stt_ok:
        missing.append("DEEPGRAM_API_KEY (or OPENAI_API_KEY)")
    if not llm_ok:
        missing.append("OPENAI_API_KEY (or LLM_BASE_URL + LLM_API_KEY + LLM_MODEL)")

    if stt_ok and llm_ok:
        message = (
            f"Live voice pipeline ready: {stt_provider} ({settings.active_stt_model}) for "
            f"transcription and {llm_provider} ({settings.active_llm_model}) for reports & follow-ups."
        )
    elif stt_ok and not llm_ok:
        message = (
            f"Voice transcription is live via {stt_provider} ({settings.active_stt_model}). "
            "Structured AI report generation and AI follow-ups require an LLM key "
            "(OPENAI_API_KEY, or LLM_BASE_URL + LLM_API_KEY + LLM_MODEL for Gemini/Groq/Ollama)."
        )
    else:
        message = (
            "No AI speech/LLM key is configured. Audio recording, storage, manual transcripts, "
            "manual report drafting, database updates, and dashboards work normally. "
            "Set DEEPGRAM_API_KEY (nova-3) for transcription and/or OPENAI_API_KEY for full AI."
        )

    return {
        "ai_configured": settings.is_ai_configured,
        "stt_configured": stt_ok,
        "llm_configured": llm_ok,
        "provider": llm_provider or stt_provider or "unconfigured",
        "stt_provider": stt_provider or "unconfigured",
        "llm_provider": llm_provider or "unconfigured",
        "transcription_model": settings.active_stt_model,
        "report_model": settings.active_llm_model,
        "followup_model": settings.active_llm_model if llm_provider == "compatible" else settings.OPENAI_FOLLOWUP_MODEL,
        "missing_env_vars": missing,
        "max_audio_file_mb": settings.MAX_AUDIO_FILE_MB,
        "max_audio_duration_seconds": settings.MAX_AUDIO_DURATION_SECONDS,
        "demo_seed_hints": settings.ENABLE_DEMO_SEED_HINTS,
        "message": message,
    }
