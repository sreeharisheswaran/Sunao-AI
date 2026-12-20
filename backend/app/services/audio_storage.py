"""Secure audio upload validation, SHA-256 hashing, and tenant-scoped storage."""

import hashlib
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import UploadFile, status

from app.core.config import get_settings
from app.core.exceptions import AppError

ALLOWED_EXTENSIONS = {
    ".webm": "audio/webm",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".flac": "audio/flac",
    ".aac": "audio/aac",
}

ALLOWED_MIME_PREFIXES = (
    "audio/",
    "video/webm",  # Chrome MediaRecorder sometimes tags webm audio blobs as video/webm
    "video/mp4",
    "application/octet-stream",
)

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass(frozen=True)
class StoredAudioFile:
    original_filename: str
    stored_filename: str
    storage_path: Path
    mime_type: str
    file_size_bytes: int
    sha256_hash: str
    retention_expires_at: datetime


def _looks_like_disallowed_file(header: bytes) -> bool:
    if not header:
        return True
    stripped = header.lstrip()
    disallowed_prefixes = (
        b"MZ",  # Windows PE executable
        b"\x7fELF",  # Linux ELF binary
        b"#!/",  # Shell script
        b"%PDF",  # PDF
        b"<!DOCTYPE",
        b"<!doctype",
        b"<html",
        b"<HTML",
        b"<script",
        b"PK\x03\x04",  # ZIP archive
    )
    return any(stripped.startswith(p) for p in disallowed_prefixes)


def _matches_known_audio_signature(header: bytes, ext: str) -> bool:
    if ext == ".wav":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WAVE"
    if ext == ".mp3":
        return header[:3] == b"ID3" or (
            len(header) >= 2 and header[0] == 0xFF and (header[1] & 0xE0) == 0xE0
        )
    if ext == ".webm":
        return header[:4] == b"\x1a\x45\xdf\xa3"
    if ext in {".ogg", ".opus"}:
        return header[:4] == b"OggS"
    if ext == ".flac":
        return header[:4] == b"fLaC"
    if ext in {".m4a", ".mp4"}:
        return len(header) >= 8 and header[4:8] == b"ftyp"
    if ext == ".aac":
        return len(header) >= 2 and (
            (header[0] == 0xFF and (header[1] & 0xF0) == 0xF0) or header[:4] == b"ADIF"
        )
    return False


def sanitize_filename(filename: str | None) -> str:
    raw = (filename or "recording.webm").strip()
    base = Path(raw).name  # Drop any directory components
    cleaned = _SAFE_NAME_RE.sub("_", base)
    return cleaned[:200] if cleaned else "recording.webm"


async def save_audio_upload(
    *,
    upload: UploadFile,
    organization_id: uuid.UUID,
    retention_days: int,
    duration_seconds: float | None = None,
) -> StoredAudioFile:
    settings = get_settings()

    if duration_seconds is not None and duration_seconds > settings.MAX_AUDIO_DURATION_SECONDS:
        raise AppError(
            f"Recording exceeds maximum allowed duration of {settings.MAX_AUDIO_DURATION_SECONDS} seconds.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="AUDIO_DURATION_EXCEEDED",
        )

    safe_original = sanitize_filename(upload.filename)
    ext = Path(safe_original).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise AppError(
            f"Unsupported audio format '{ext or 'unknown'}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="UNSUPPORTED_AUDIO_FORMAT",
        )

    raw_mime = (upload.content_type or ALLOWED_EXTENSIONS[ext]).split(";")[0].strip().lower()
    if raw_mime and not any(raw_mime.startswith(prefix) for prefix in ALLOWED_MIME_PREFIXES):
        raise AppError(
            f"Invalid audio content type '{raw_mime}'.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_MIME_TYPE",
        )

    # Strict tenant-scoped storage directory
    org_dir = (settings.audio_storage_path / str(organization_id)).resolve()
    if settings.audio_storage_path not in org_dir.parents and org_dir != settings.audio_storage_path:
        raise AppError("Invalid storage path.", status_code=status.HTTP_400_BAD_REQUEST)
    org_dir.mkdir(parents=True, exist_ok=True)

    stored_name = f"{uuid.uuid4()}{ext}"
    dest = (org_dir / stored_name).resolve()
    if org_dir not in dest.parents:
        raise AppError("Path traversal blocked.", status_code=status.HTTP_400_BAD_REQUEST)

    hasher = hashlib.sha256()
    total_bytes = 0
    header = b""

    try:
        with dest.open("wb") as out_file:
            while True:
                chunk = await upload.read(64 * 1024)
                if not chunk:
                    break
                if not header:
                    header = chunk[:64]
                total_bytes += len(chunk)
                if total_bytes > settings.max_audio_bytes:
                    raise AppError(
                        f"Audio file exceeds maximum size of {settings.MAX_AUDIO_FILE_MB} MB.",
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        code="AUDIO_TOO_LARGE",
                    )
                hasher.update(chunk)
                out_file.write(chunk)
    except Exception:
        if dest.exists():
            dest.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()

    if total_bytes == 0:
        dest.unlink(missing_ok=True)
        raise AppError(
            "Uploaded audio file is empty. Please record or select a valid audio file.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="EMPTY_AUDIO_FILE",
        )

    if _looks_like_disallowed_file(header) or not _matches_known_audio_signature(header, ext):
        dest.unlink(missing_ok=True)
        raise AppError(
            "File content does not match a valid audio recording header.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_AUDIO_CONTENT",
        )

    canonical_mime = ALLOWED_EXTENSIONS[ext] if raw_mime == "application/octet-stream" else raw_mime
    retention_expires = datetime.now(timezone.utc) + timedelta(days=retention_days)

    return StoredAudioFile(
        original_filename=safe_original,
        stored_filename=stored_name,
        storage_path=dest,
        mime_type=canonical_mime,
        file_size_bytes=total_bytes,
        sha256_hash=hasher.hexdigest(),
        retention_expires_at=retention_expires,
    )


def resolve_safe_audio_path(storage_path_str: str, organization_id: uuid.UUID) -> Path:
    settings = get_settings()
    org_dir = (settings.audio_storage_path / str(organization_id)).resolve()
    target = Path(storage_path_str).resolve()
    if org_dir not in target.parents:
        raise AppError("Forbidden audio path.", status_code=status.HTTP_403_FORBIDDEN)
    return target
