"""Pytest fixtures: isolated temporary SQLite DB, audio storage, and TestClient."""

import io
import os
import struct
import wave
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

# Configure deterministic test environment before importing app modules
os.environ["APP_ENV"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-for-fieldvoice-ai-tests-32chars"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["OPENAI_API_KEY"] = ""
os.environ["STT_PROVIDER"] = "auto"
os.environ["DEEPGRAM_API_KEY"] = ""
os.environ["LLM_PROVIDER"] = "auto"
os.environ["LLM_API_KEY"] = ""
os.environ["LLM_BASE_URL"] = ""
os.environ["LLM_MODEL"] = ""

from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.db.base import Base
from app.db.session import get_db
from app.main import app


def make_valid_wav_bytes(duration_ms: int = 200, sample_rate: int = 8000) -> bytes:
    """Create a real valid RIFF/WAVE audio file header + silent PCM samples."""
    buf = io.BytesIO()
    n_frames = int(sample_rate * duration_ms / 1000)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack("<" + "h" * n_frames, *([0] * n_frames)))
    return buf.getvalue()


@pytest.fixture()
def tmp_audio_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("AUDIO_STORAGE_DIR", str(audio_dir))
    get_settings.cache_clear()
    yield audio_dir
    get_settings.cache_clear()


@pytest.fixture()
def db_session(tmp_path: Path, tmp_audio_dir: Path) -> Generator[Session, None, None]:
    db_path = tmp_path / "test_fieldvoice.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    rate_limiter.reset()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def register_org(
    client: TestClient,
    *,
    org_name: str = "Apex Test Org",
    email: str = "admin@apextest.com",
    password: str = "StrongPass@123",
    full_name: str = "Admin User",
) -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": org_name,
            "industry": "fmcg",
            "full_name": full_name,
            "email": email,
            "password": password,
            "preferred_language": "hinglish",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def create_org_user(
    client: TestClient,
    admin_token: str,
    *,
    full_name: str,
    email: str,
    role: str = "field_executive",
    password: str = "ExecPass@123",
) -> dict:
    res = client.post(
        "/api/v1/org/users",
        headers=auth_headers(admin_token),
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "role": role,
            "preferred_language": "hinglish",
        },
    )
    assert res.status_code == 201, res.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return login.json()
