"""Tests for Deepgram Nova-3 STT integration and graceful STT-only pipeline mode."""

from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AIProcessingError
from app.db.models import AudioRecording, Organization, User, VisitRecord
from app.services.ai.deepgram_client import DeepgramClient
from app.services.ai.openai_client import OpenAIService
from app.services.pipeline import process_audio_recording_sync
from tests.conftest import make_valid_wav_bytes


def test_deepgram_nova3_hinglish_request_and_low_confidence_flagging(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-test-key-12345")
    monkeypatch.setenv("DEEPGRAM_BASE_URL", "https://api.deepgram.com/v1/listen")
    monkeypatch.setenv("DEEPGRAM_MODEL", "nova-3")
    get_settings.cache_clear()

    audio_file = tmp_path / "visit.wav"
    audio_file.write_bytes(make_valid_wav_bytes())

    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["content_type"] = request.headers.get("content-type")
        return httpx.Response(
            200,
            json={
                "results": {
                    "channels": [
                        {
                            "alternatives": [
                                {
                                    "transcript": "Aaj Sharma General Store visit kiya, 20 cartons confirm.",
                                    "confidence": 0.91,
                                    "languages": ["hi", "en"],
                                }
                            ]
                        }
                    ],
                    "utterances": [
                        {
                            "start": 0.0,
                            "end": 2.4,
                            "transcript": "Aaj Sharma General Store visit kiya",
                            "confidence": 0.94,
                        },
                        {
                            "start": 2.5,
                            "end": 4.1,
                            "transcript": "20 cartons confirm",
                            "confidence": 0.58,
                        },
                    ],
                }
            },
        )

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as mock_http:
        dg = DeepgramClient(http_client=mock_http)
        out = dg.transcribe_file(audio_path=audio_file, mime_type="audio/wav")

    assert captured["auth"] == "Token dg-test-key-12345"
    assert captured["content_type"] == "audio/wav"
    assert "model=nova-3" in captured["url"]
    assert "language=multi" in captured["url"]
    assert "language_hint=hi" in captured["url"]
    assert "language_hint=en" in captured["url"]
    assert out["provider"] == "deepgram"
    assert out["model_name"] == "nova-3"
    assert out["detected_language"] == "Hinglish"
    assert out["confidence_score"] == 0.91
    assert len(out["uncertain_segments"]) == 1
    assert "58%" in out["uncertain_segments"][0]["reason"]


def test_deepgram_401_mapped_cleanly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DEEPGRAM_API_KEY", "bad-key")
    get_settings.cache_clear()

    audio_file = tmp_path / "visit.wav"
    audio_file.write_bytes(make_valid_wav_bytes())

    transport = httpx.MockTransport(lambda _req: httpx.Response(401, text="Unauthorized"))
    with httpx.Client(transport=transport) as mock_http:
        dg = DeepgramClient(http_client=mock_http)
        with pytest.raises(AIProcessingError, match="401/403"):
            dg.transcribe_file(audio_path=audio_file, mime_type="audio/wav")


def test_pipeline_saves_deepgram_transcript_when_no_llm_key_set(
    db_session: Session, tmp_audio_dir: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-live-mock")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("LLM_BASE_URL", "")
    get_settings.cache_clear()

    org = Organization(name="DG Org", slug="dg-org", industry="fmcg")
    db_session.add(org)
    db_session.flush()
    user = User(
        organization_id=org.id,
        email="dg@test.com",
        full_name="Ravi Verma",
        password_hash="hashed",
        role="field_executive",
    )
    db_session.add(user)
    db_session.flush()
    visit = VisitRecord(
        organization_id=org.id,
        executive_id=user.id,
        visit_date=date(2026, 12, 20),
        visit_category="sales_visit",
        status="draft",
    )
    db_session.add(visit)
    db_session.flush()

    org_dir = tmp_audio_dir / str(org.id)
    org_dir.mkdir(parents=True, exist_ok=True)
    wav_path = org_dir / "dg.wav"
    wav_path.write_bytes(make_valid_wav_bytes())

    rec = AudioRecording(
        organization_id=org.id,
        visit_id=visit.id,
        uploaded_by_id=user.id,
        original_filename="dg.wav",
        stored_filename="dg.wav",
        storage_path=str(wav_path),
        mime_type="audio/wav",
        file_size_bytes=wav_path.stat().st_size,
        sha256_hash="b" * 64,
        processing_status="uploaded",
    )
    db_session.add(rec)
    db_session.commit()

    mock_dg = MagicMock()
    mock_dg.transcribe_file.return_value = {
        "text": "Aaj Sharma General Store visit kiya.",
        "detected_language": "Hinglish",
        "provider": "deepgram",
        "model_name": "nova-3",
        "confidence_score": 0.93,
        "segments": [],
        "uncertain_segments": [],
    }
    service = OpenAIService(deepgram_client=mock_dg)
    updated = process_audio_recording_sync(
        db_session, visit_id=visit.id, recording_id=rec.id, ai_service=service
    )

    assert updated.status == "needs_review"
    assert len(updated.transcriptions) == 1
    assert updated.transcriptions[0].provider == "deepgram"
    assert updated.transcriptions[0].model_name == "nova-3"
    assert updated.transcriptions[0].raw_text == "Aaj Sharma General Store visit kiya."
    assert updated.reports == []
    assert updated.recordings[0].processing_status == "completed"
