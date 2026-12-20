"""Tests for audio upload validation, magic-byte checks, playback download, and AI key honesty."""

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, make_valid_wav_bytes, register_org


def test_audio_upload_validation_and_authenticated_download(client: TestClient):
    org = register_org(client, email="audio@test.com")
    headers = auth_headers(org["access_token"])

    visit = client.post("/api/v1/visits", headers=headers, json={"visit_category": "sales_visit"})
    assert visit.status_code == 201
    vid = visit.json()["id"]

    # Reject empty audio file
    empty = client.post(
        f"/api/v1/visits/{vid}/audio",
        headers=headers,
        files={"file": ("empty.wav", b"", "audio/wav")},
        data={"auto_process": "false"},
    )
    assert empty.status_code == 400
    assert empty.json()["error"]["code"] == "EMPTY_AUDIO_FILE"

    # Reject disguised executable / HTML payload pretending to be .wav
    fake = client.post(
        f"/api/v1/visits/{vid}/audio",
        headers=headers,
        files={"file": ("evil.wav", b"<html><script>alert(1)</script></html>", "audio/wav")},
        data={"auto_process": "false"},
    )
    assert fake.status_code == 400
    assert fake.json()["error"]["code"] == "INVALID_AUDIO_CONTENT"

    # Reject unsupported file extension
    bad_ext = client.post(
        f"/api/v1/visits/{vid}/audio",
        headers=headers,
        files={"file": ("notes.pdf", b"%PDF-1.4", "application/pdf")},
        data={"auto_process": "false"},
    )
    assert bad_ext.status_code == 400
    assert bad_ext.json()["error"]["code"] == "UNSUPPORTED_AUDIO_FORMAT"

    # Valid WAV upload succeeds and honestly reports skipped AI when OPENAI_API_KEY is unset
    wav_bytes = make_valid_wav_bytes()
    ok = client.post(
        f"/api/v1/visits/{vid}/audio",
        headers=headers,
        files={"file": ("sharma_visit.wav", wav_bytes, "audio/wav")},
        data={"auto_process": "true", "duration_seconds": "1.5"},
    )
    assert ok.status_code == 202, ok.text
    payload = ok.json()
    assert payload["processing_queued"] is False
    assert "OPENAI_API_KEY" in payload["ai_warning"]
    rec_id = payload["recording"]["id"]

    # Authenticated playback download works; unauthenticated is blocked
    assert client.get(f"/api/v1/visits/{vid}/audio/{rec_id}").status_code == 401
    dl = client.get(f"/api/v1/visits/{vid}/audio/{rec_id}", headers=headers)
    assert dl.status_code == 200
    assert dl.content == wav_bytes

    # Manual trigger of AI pipeline returns honest 503 AI_NOT_CONFIGURED when key is absent
    proc = client.post(f"/api/v1/visits/{vid}/process", headers=headers)
    assert proc.status_code == 503
    assert proc.json()["error"]["code"] == "AI_NOT_CONFIGURED"

    # Uploading identical audio hash on a second visit flags possible duplicate!
    visit2 = client.post("/api/v1/visits", headers=headers, json={"visit_category": "sales_visit"})
    vid2 = visit2.json()["id"]
    dup_up = client.post(
        f"/api/v1/visits/{vid2}/audio",
        headers=headers,
        files={"file": ("same_audio.wav", wav_bytes, "audio/wav")},
        data={"auto_process": "false"},
    )
    assert dup_up.status_code == 202
    assert dup_up.json()["possible_duplicate_of_id"] == vid
