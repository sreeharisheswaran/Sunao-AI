"""Duplicate visit & duplicate audio submission prevention."""

import hashlib
import uuid
from datetime import date
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AudioRecording, Transcription, VisitRecord


def compute_visit_fingerprint(
    *,
    organization_id: uuid.UUID,
    executive_id: uuid.UUID,
    customer_id: uuid.UUID | None,
    visit_date: date,
    summary_or_transcript: str = "",
) -> str:
    norm_text = " ".join(summary_or_transcript.lower().split())[:240]
    raw = f"{organization_id}|{executive_id}|{customer_id or 'none'}|{visit_date.isoformat()}|{norm_text}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def find_duplicate_audio_visit(
    db: Session,
    *,
    organization_id: uuid.UUID,
    sha256_hash: str,
    exclude_visit_id: uuid.UUID | None = None,
) -> VisitRecord | None:
    stmt = (
        select(VisitRecord)
        .join(AudioRecording, AudioRecording.visit_id == VisitRecord.id)
        .where(
            AudioRecording.organization_id == organization_id,
            AudioRecording.sha256_hash == sha256_hash,
            VisitRecord.status != "archived",
        )
        .order_by(VisitRecord.created_at.desc())
    )
    if exclude_visit_id:
        stmt = stmt.where(VisitRecord.id != exclude_visit_id)
    return db.scalars(stmt).first()


def find_possible_duplicate_visit(
    db: Session,
    *,
    organization_id: uuid.UUID,
    executive_id: uuid.UUID,
    customer_id: uuid.UUID | None,
    visit_date: date,
    transcript_text: str,
    exclude_visit_id: uuid.UUID,
) -> VisitRecord | None:
    if not customer_id:
        return None
    candidates = db.scalars(
        select(VisitRecord).where(
            VisitRecord.organization_id == organization_id,
            VisitRecord.executive_id == executive_id,
            VisitRecord.customer_id == customer_id,
            VisitRecord.visit_date == visit_date,
            VisitRecord.id != exclude_visit_id,
            VisitRecord.status != "archived",
        )
    ).all()
    if not candidates:
        return None

    norm_new = " ".join(transcript_text.lower().split())
    for cand in candidates:
        latest_t = db.scalars(
            select(Transcription)
            .where(Transcription.visit_id == cand.id)
            .order_by(Transcription.created_at.desc())
        ).first()
        if not latest_t or not norm_new:
            # Same executive + customer + same day already confirmed is a gentle duplicate warning
            if cand.status == "confirmed":
                return cand
            continue
        norm_old = " ".join(latest_t.effective_text.lower().split())
        if SequenceMatcher(None, norm_new, norm_old).ratio() >= 0.82:
            return cand
    return None
