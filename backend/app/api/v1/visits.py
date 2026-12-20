"""Visits lifecycle API: audio upload, processing, transcript editing, review, and confirmation."""

import uuid
from datetime import date, datetime, timezone

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.exceptions import AINotConfiguredError
from app.core.rate_limit import enforce_ai_rate_limit
from app.core.timezone import now_local, today_local
from app.db.models import (
    AIReport,
    ActionItem,
    AudioRecording,
    Commitment,
    Customer,
    FollowUpMessage,
    Notification,
    Organization,
    ReconciliationEvent,
    Transcription,
    User,
    VisitRecord,
)
from app.db.session import get_db
from app.schemas.visit import (
    AIReportOut,
    ActionItemOut,
    AudioRecordingOut,
    ClarificationAnswersRequest,
    CommitmentOut,
    FollowUpMessageOut,
    ReportConfirmRequest,
    ReportDraftUpdateRequest,
    TranscriptSubmitRequest,
    TranscriptUpdateRequest,
    TranscriptionOut,
    VisitCreate,
    VisitDetailOut,
    VisitListItem,
)
from app.services.ai.validators import parse_iso_date_safe
from app.services.audio_storage import resolve_safe_audio_path, save_audio_upload
from app.services.audit import record_audit_log
from app.services.customer_matching import normalize_customer_name
from app.services.duplicate_detection import (
    compute_visit_fingerprint,
    find_duplicate_audio_visit,
    find_possible_duplicate_visit,
)
from app.services.pipeline import (
    extract_report_from_transcript_sync,
    run_audio_pipeline_background,
)
from app.services.reconciliation import apply_reconciliation_decisions, parse_inr_paise
from app.services.report_quality import evaluate_report_quality

router = APIRouter(prefix="/visits", tags=["Visits"])


def _get_accessible_visit(db: Session, visit_id: uuid.UUID, user: User) -> VisitRecord:
    visit = db.get(VisitRecord, visit_id)
    if not visit or visit.organization_id != user.organization_id:
        raise HTTPException(status_code=404, detail="Visit record not found.")
    if user.role == "field_executive" and visit.executive_id != user.id:
        raise HTTPException(status_code=403, detail="You do not have access to this visit.")
    return visit


def _build_visit_list_item(db: Session, v: VisitRecord) -> VisitListItem:
    exec_user = db.get(User, v.executive_id)
    cust = db.get(Customer, v.customer_id) if v.customer_id else None
    has_audio = (
        db.scalar(
            select(func.count(AudioRecording.id)).where(AudioRecording.visit_id == v.id)
        )
        or 0
    ) > 0
    latest_report = db.scalars(
        select(AIReport).where(AIReport.visit_id == v.id).order_by(AIReport.created_at.desc())
    ).first()
    actions = db.scalars(select(ActionItem).where(ActionItem.visit_id == v.id)).all()
    today = today_local()
    open_actions = sum(1 for a in actions if a.status in {"pending", "in_progress", "overdue"})
    overdue_actions = sum(
        1
        for a in actions
        if a.status == "overdue" or (a.status == "pending" and a.due_date and a.due_date < today)
    )
    summary_snippet = None
    if latest_report:
        data = latest_report.confirmed_json or latest_report.structured_json or {}
        summary = (data.get("visit_summary") or {}).get("summary")
        if summary and summary != "Not provided":
            summary_snippet = summary[:180]

    return VisitListItem(
        id=v.id,
        visit_date=v.visit_date,
        visit_time=v.visit_time,
        visit_category=v.visit_category,
        status=v.status,
        source_type=v.source_type,
        location_text=v.location_text,
        executive_id=v.executive_id,
        executive_name=exec_user.full_name if exec_user else "Unknown",
        customer_id=v.customer_id,
        customer_name=cust.name if cust else None,
        has_audio=has_audio,
        has_report=latest_report is not None,
        report_source_mode=latest_report.source_mode if latest_report else None,
        open_actions_count=open_actions,
        overdue_count=overdue_actions,
        possible_duplicate_of_id=v.possible_duplicate_of_id,
        summary_snippet=summary_snippet,
        created_at=v.created_at,
        updated_at=v.updated_at,
    )


def _build_visit_detail(db: Session, v: VisitRecord) -> VisitDetailOut:
    exec_user = db.get(User, v.executive_id)
    cust = db.get(Customer, v.customer_id) if v.customer_id else None
    recordings = db.scalars(
        select(AudioRecording)
        .where(AudioRecording.visit_id == v.id, AudioRecording.deleted_at.is_(None))
        .order_by(AudioRecording.created_at.desc())
    ).all()
    transcriptions = db.scalars(
        select(Transcription)
        .where(Transcription.visit_id == v.id)
        .order_by(Transcription.created_at.desc())
    ).all()
    latest_report = db.scalars(
        select(AIReport).where(AIReport.visit_id == v.id).order_by(AIReport.created_at.desc())
    ).first()
    actions = db.scalars(
        select(ActionItem)
        .where(ActionItem.visit_id == v.id)
        .order_by(ActionItem.due_date.asc().nulls_last(), ActionItem.created_at.asc())
    ).all()
    commitments = db.scalars(
        select(Commitment)
        .where(Commitment.visit_id == v.id)
        .order_by(Commitment.due_date.asc().nulls_last(), Commitment.created_at.asc())
    ).all()
    followups = db.scalars(
        select(FollowUpMessage)
        .where(FollowUpMessage.visit_id == v.id)
        .order_by(FollowUpMessage.created_at.desc())
    ).all()
    today = today_local()

    return VisitDetailOut(
        id=v.id,
        organization_id=v.organization_id,
        team_id=v.team_id,
        executive_id=v.executive_id,
        executive_name=exec_user.full_name if exec_user else "Unknown",
        customer_id=v.customer_id,
        customer_name=cust.name if cust else None,
        customer_phone=cust.phone if cust else None,
        customer_email=cust.email if cust else None,
        location_id=v.location_id,
        location_text=v.location_text,
        visit_date=v.visit_date,
        visit_time=v.visit_time,
        visit_category=v.visit_category,
        status=v.status,
        source_type=v.source_type,
        possible_duplicate_of_id=v.possible_duplicate_of_id,
        confirmed_at=v.confirmed_at,
        created_at=v.created_at,
        updated_at=v.updated_at,
        recordings=[AudioRecordingOut.model_validate(r) for r in recordings],
        transcriptions=[
            TranscriptionOut(
                id=t.id,
                visit_id=t.visit_id,
                recording_id=t.recording_id,
                provider=t.provider,
                model_name=t.model_name,
                detected_language=t.detected_language,
                raw_text=t.raw_text,
                edited_text=t.edited_text,
                effective_text=t.effective_text,
                segments_json=t.segments_json or [],
                uncertain_segments_json=t.uncertain_segments_json or [],
                confidence_score=t.confidence_score,
                is_user_edited=t.is_user_edited,
                edited_at=t.edited_at,
                created_at=t.created_at,
            )
            for t in transcriptions
        ],
        latest_report=AIReportOut.model_validate(latest_report) if latest_report else None,
        action_items=[
            ActionItemOut(
                id=a.id,
                visit_id=a.visit_id,
                customer_id=a.customer_id,
                customer_name=cust.name if cust else None,
                executive_name=exec_user.full_name if exec_user else None,
                assigned_to_user_id=a.assigned_to_user_id,
                title=a.title,
                description=a.description,
                responsible_person=a.responsible_person,
                responsible_role=a.responsible_role,
                due_date=a.due_date,
                due_date_raw=a.due_date_raw,
                priority=a.priority,
                status="overdue"
                if (a.status == "pending" and a.due_date and a.due_date < today)
                else a.status,
                confidence=a.confidence,
                completed_at=a.completed_at,
                created_at=a.created_at,
            )
            for a in actions
        ],
        commitments=[
            CommitmentOut(
                id=c.id,
                visit_id=c.visit_id,
                customer_id=c.customer_id,
                customer_name=cust.name if cust else None,
                executive_name=exec_user.full_name if exec_user else None,
                owner_type=c.owner_type,
                commitment_type=c.commitment_type,
                description=c.description,
                amount_or_quantity=c.amount_or_quantity,
                due_date=c.due_date,
                due_date_raw=c.due_date_raw,
                status="overdue"
                if (c.status == "pending" and c.due_date and c.due_date < today)
                else c.status,
                confidence=c.confidence,
                resolved_at=c.resolved_at,
                created_at=c.created_at,
            )
            for c in commitments
        ],
        follow_up_messages=[FollowUpMessageOut.model_validate(f) for f in followups],
    )


@router.get("", response_model=list[VisitListItem])
def list_visits(
    q: str | None = Query(default=None, max_length=200),
    status_filter: str | None = Query(default=None, alias="status"),
    customer_id: uuid.UUID | None = Query(default=None),
    executive_id: uuid.UUID | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[VisitListItem]:
    stmt = select(VisitRecord).where(
        VisitRecord.organization_id == current_user.organization_id
    )
    if current_user.role == "field_executive":
        stmt = stmt.where(VisitRecord.executive_id == current_user.id)
    elif executive_id:
        stmt = stmt.where(VisitRecord.executive_id == executive_id)

    if status_filter:
        stmt = stmt.where(VisitRecord.status == status_filter)
    if customer_id:
        stmt = stmt.where(VisitRecord.customer_id == customer_id)
    if date_from:
        stmt = stmt.where(VisitRecord.visit_date >= date_from)
    if date_to:
        stmt = stmt.where(VisitRecord.visit_date <= date_to)
    if q and q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.outerjoin(Customer, Customer.id == VisitRecord.customer_id).where(
            or_(
                func.lower(func.coalesce(Customer.name, "")).like(like),
                func.lower(func.coalesce(VisitRecord.location_text, "")).like(like),
                func.lower(VisitRecord.visit_category).like(like),
            )
        )

    rows = db.scalars(
        stmt.order_by(VisitRecord.visit_date.desc(), VisitRecord.created_at.desc()).limit(limit)
    ).all()
    return [_build_visit_list_item(db, v) for v in rows]


@router.post("", response_model=VisitDetailOut, status_code=status.HTTP_201_CREATED)
def create_visit(
    payload: VisitCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VisitDetailOut:
    # Offline sync idempotency: reuse previously created visit for same (org, client_request_id)
    cleaned_req_id = (payload.client_request_id or "").strip() or None
    if cleaned_req_id:
        existing = db.scalar(
            select(VisitRecord).where(
                VisitRecord.organization_id == current_user.organization_id,
                VisitRecord.client_request_id == cleaned_req_id,
            )
        )
        if existing:
            if existing.executive_id != current_user.id and current_user.role == "field_executive":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Idempotency key belongs to another user's visit.",
                )
            return _build_visit_detail(db, existing)

    location_text = payload.location_text
    if payload.customer_id:
        cust = db.get(Customer, payload.customer_id)
        if not cust or cust.organization_id != current_user.organization_id:
            raise HTTPException(status_code=404, detail="Customer not found.")
        if not location_text:
            location_text = ", ".join(p for p in [cust.address, cust.city] if p) or None

    now = now_local()
    visit = VisitRecord(
        organization_id=current_user.organization_id,
        team_id=current_user.team_id,
        executive_id=current_user.id,
        customer_id=payload.customer_id,
        location_id=payload.location_id,
        visit_date=payload.visit_date or today_local(),
        visit_time=payload.visit_time or now.strftime("%H:%M"),
        visit_category=payload.visit_category,
        location_text=location_text,
        source_type=payload.source_type,
        status="draft",
        client_request_id=cleaned_req_id,
        recording_started_at=payload.recording_started_at,
        recording_completed_at=payload.recording_completed_at,
    )
    db.add(visit)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        if cleaned_req_id:
            existing = db.scalar(
                select(VisitRecord).where(
                    VisitRecord.organization_id == current_user.organization_id,
                    VisitRecord.client_request_id == cleaned_req_id,
                )
            )
            if existing:
                if existing.executive_id != current_user.id and current_user.role == "field_executive":
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Idempotency key belongs to another user's visit.",
                    )
                return _build_visit_detail(db, existing)
        raise
    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="visit",
        entity_id=visit.id,
        action="visit_created",
        summary="Created new visit draft.",
        after_json={"visit_date": visit.visit_date.isoformat(), "category": visit.visit_category},
        request=request,
    )
    db.commit()
    db.refresh(visit)
    return _build_visit_detail(db, visit)


@router.get("/{visit_id}", response_model=VisitDetailOut)
def get_visit(
    visit_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VisitDetailOut:
    visit = _get_accessible_visit(db, visit_id, current_user)
    return _build_visit_detail(db, visit)


@router.post("/{visit_id}/audio", status_code=status.HTTP_202_ACCEPTED)
async def upload_visit_audio(
    visit_id: uuid.UUID,
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    language_hint: str | None = Form(default=None),
    duration_seconds: float | None = Form(default=None),
    auto_process: bool = Form(default=True),
    client_upload_id: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    visit = _get_accessible_visit(db, visit_id, current_user)
    cleaned_upload_id = (client_upload_id or "").strip() or None
    if cleaned_upload_id:
        existing_rec = db.scalar(
            select(AudioRecording).where(
                AudioRecording.organization_id == current_user.organization_id,
                AudioRecording.client_upload_id == cleaned_upload_id,
            )
        )
        if existing_rec:
            if existing_rec.visit_id != visit.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Upload idempotency key is already attached to a different visit.",
                )
            return {
                "recording": AudioRecordingOut.model_validate(existing_rec),
                "visit_status": visit.status,
                "processing_queued": False,
                "possible_duplicate_of_id": (
                    str(visit.possible_duplicate_of_id)
                    if visit.possible_duplicate_of_id
                    else None
                ),
                "idempotent_replay": True,
                "ai_warning": None,
            }

    org = db.get(Organization, current_user.organization_id)
    retention_days = org.audio_retention_days if org else 90

    stored = await save_audio_upload(
        upload=file,
        organization_id=current_user.organization_id,
        retention_days=retention_days,
        duration_seconds=duration_seconds,
    )

    dup_visit = find_duplicate_audio_visit(
        db,
        organization_id=current_user.organization_id,
        sha256_hash=stored.sha256_hash,
        exclude_visit_id=visit.id,
    )
    if dup_visit:
        visit.possible_duplicate_of_id = dup_visit.id

    recording = AudioRecording(
        organization_id=current_user.organization_id,
        visit_id=visit.id,
        uploaded_by_id=current_user.id,
        original_filename=stored.original_filename,
        stored_filename=stored.stored_filename,
        storage_path=str(stored.storage_path),
        mime_type=stored.mime_type,
        file_size_bytes=stored.file_size_bytes,
        duration_seconds=duration_seconds,
        sha256_hash=stored.sha256_hash,
        language_hint=language_hint,
        processing_status="uploaded",
        retention_expires_at=stored.retention_expires_at,
        client_upload_id=cleaned_upload_id,
    )
    db.add(recording)
    db.flush()

    record_audit_log(
        db,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="audio_recording",
        entity_id=recording.id,
        action="audio_uploaded",
        summary=f"Uploaded audio '{stored.original_filename}' ({stored.file_size_bytes} bytes).",
        after_json={
            "sha256": stored.sha256_hash,
            "mime_type": stored.mime_type,
            "duplicate_of_visit_id": str(dup_visit.id) if dup_visit else None,
        },
        request=request,
    )

    settings = get_settings()
    queued = False
    ai_warning = None

    if auto_process:
        if settings.is_stt_configured:
            enforce_ai_rate_limit(request, user_key=str(current_user.id))
            visit.status = "processing"
            recording.processing_status = "transcribing"
            queued = True
            if not settings.is_llm_configured:
                ai_warning = (
                    f"Transcribing audio live with {settings.active_stt_provider} "
                    f"({settings.active_stt_model}). Structured AI report extraction requires "
                    "an LLM key (OPENAI_API_KEY or LLM_BASE_URL + LLM_API_KEY)."
                )
            db.commit()
            background_tasks.add_task(run_audio_pipeline_background, visit.id, recording.id)
        else:
            ai_warning = (
                "Audio saved securely, but automatic AI transcription was skipped because "
                "neither DEEPGRAM_API_KEY nor OPENAI_API_KEY is configured. Set one in "
                "backend/.env or enter a transcript manually."
            )
            db.commit()
    else:
        db.commit()

    db.refresh(recording)
    return {
        "recording": AudioRecordingOut.model_validate(recording),
        "visit_status": visit.status,
        "processing_queued": queued,
        "possible_duplicate_of_id": str(dup_visit.id) if dup_visit else None,
        "ai_warning": ai_warning,
    }


@router.get("/{visit_id}/audio/{recording_id}")
def download_visit_audio(
    visit_id: uuid.UUID,
    recording_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    visit = _get_accessible_visit(db, visit_id, current_user)
    recording = db.get(AudioRecording, recording_id)
    if (
        not recording
        or recording.visit_id != visit.id
        or recording.organization_id != current_user.organization_id
        or recording.deleted_at is not None
    ):
        raise HTTPException(status_code=404, detail="Audio recording not found.")

    path = resolve_safe_audio_path(recording.storage_path, current_user.organization_id)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Audio file is no longer available on disk.")

    return FileResponse(
        path=path,
        media_type=recording.mime_type,
        filename=recording.original_filename,
    )


@router.post("/{visit_id}/process", status_code=status.HTTP_202_ACCEPTED)
def trigger_audio_processing(
    visit_id: uuid.UUID,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    enforce_ai_rate_limit(request, user_key=str(current_user.id))
    visit = _get_accessible_visit(db, visit_id, current_user)
    if not get_settings().is_stt_configured:
        raise AINotConfiguredError(
            "No Speech-to-Text API key is configured. Set DEEPGRAM_API_KEY (nova-3) or OPENAI_API_KEY in backend/.env."
        )

    recording = db.scalars(
        select(AudioRecording)
        .where(AudioRecording.visit_id == visit.id, AudioRecording.deleted_at.is_(None))
        .order_by(AudioRecording.created_at.desc())
    ).first()
    if not recording:
        raise HTTPException(
            status_code=400, detail="No audio recording found for this visit."
        )

    visit.status = "processing"
    recording.processing_status = "transcribing"
    recording.processing_error = None
    db.commit()

    background_tasks.add_task(run_audio_pipeline_background, visit.id, recording.id)
    return {"status": "processing", "visit_id": str(visit.id), "recording_id": str(recording.id)}


@router.post("/{visit_id}/transcript", response_model=VisitDetailOut)
def submit_transcript(
    visit_id: uuid.UUID,
    payload: TranscriptSubmitRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VisitDetailOut:
    visit = _get_accessible_visit(db, visit_id, current_user)
    cleaned = payload.raw_text.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Transcript text cannot be empty.")

    transcription = Transcription(
        organization_id=visit.organization_id,
        visit_id=visit.id,
        provider="manual_input",
        model_name="user-provided",
        detected_language=payload.detected_language or "Hinglish/Mixed",
        raw_text=cleaned,
    )
    db.add(transcription)
    db.flush()
    record_audit_log(
        db,
        organization_id=visit.organization_id,
        actor_user_id=current_user.id,
        entity_type="transcription",
        entity_id=transcription.id,
        action="transcript_submitted",
        summary="Submitted manual transcript text.",
        after_json={"chars": len(cleaned)},
        request=request,
    )
    db.commit()
    db.refresh(transcription)

    if payload.run_ai_extraction:
        enforce_ai_rate_limit(request, user_key=str(current_user.id))
        if not get_settings().is_llm_configured:
            raise AINotConfiguredError(
                "Transcript was saved, but AI report generation requires OPENAI_API_KEY "
                "(or LLM_BASE_URL + LLM_API_KEY + LLM_MODEL) in backend/.env."
            )
        extract_report_from_transcript_sync(
            db, visit=visit, transcription=transcription, actor_user=current_user
        )

    db.refresh(visit)
    return _build_visit_detail(db, visit)


@router.patch("/{visit_id}/transcript/{transcription_id}", response_model=TranscriptionOut)
def edit_transcript(
    visit_id: uuid.UUID,
    transcription_id: uuid.UUID,
    payload: TranscriptUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TranscriptionOut:
    visit = _get_accessible_visit(db, visit_id, current_user)
    t = db.get(Transcription, transcription_id)
    if not t or t.visit_id != visit.id or t.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Transcription not found.")

    before_text = t.effective_text
    t.edited_text = payload.edited_text.strip()
    t.is_user_edited = True
    t.edited_by_id = current_user.id
    t.edited_at = datetime.now(timezone.utc)

    record_audit_log(
        db,
        organization_id=visit.organization_id,
        actor_user_id=current_user.id,
        entity_type="transcription",
        entity_id=t.id,
        action="transcript_edited",
        summary="User edited transcript while preserving original raw_text.",
        before_json={"effective_text": before_text[:1000]},
        after_json={"edited_text": t.edited_text[:1000]},
        request=request,
    )
    db.commit()
    db.refresh(t)
    return TranscriptionOut(
        id=t.id,
        visit_id=t.visit_id,
        recording_id=t.recording_id,
        provider=t.provider,
        model_name=t.model_name,
        detected_language=t.detected_language,
        raw_text=t.raw_text,
        edited_text=t.edited_text,
        effective_text=t.effective_text,
        segments_json=t.segments_json or [],
        uncertain_segments_json=t.uncertain_segments_json or [],
        confidence_score=t.confidence_score,
        is_user_edited=t.is_user_edited,
        edited_at=t.edited_at,
        created_at=t.created_at,
    )


@router.post("/{visit_id}/extract-report", response_model=VisitDetailOut)
def reextract_report(
    visit_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VisitDetailOut:
    enforce_ai_rate_limit(request, user_key=str(current_user.id))
    if not get_settings().is_llm_configured:
        raise AINotConfiguredError(
            "Structured report extraction requires OPENAI_API_KEY (or LLM_BASE_URL + LLM_API_KEY + LLM_MODEL) in backend/.env."
        )

    visit = _get_accessible_visit(db, visit_id, current_user)
    t = db.scalars(
        select(Transcription)
        .where(Transcription.visit_id == visit.id)
        .order_by(Transcription.created_at.desc())
    ).first()
    if not t:
        raise HTTPException(
            status_code=400, detail="No transcript available to extract a report from."
        )

    extract_report_from_transcript_sync(
        db, visit=visit, transcription=t, actor_user=current_user
    )
    db.refresh(visit)
    return _build_visit_detail(db, visit)


@router.post("/{visit_id}/manual-report", response_model=VisitDetailOut)
def create_manual_report_draft(
    visit_id: uuid.UUID,
    payload: ReportDraftUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VisitDetailOut:
    """Save a clearly-labeled manual report draft (never disguised as OpenAI output)."""
    visit = _get_accessible_visit(db, visit_id, current_user)
    latest_t = db.scalars(
        select(Transcription)
        .where(Transcription.visit_id == visit.id)
        .order_by(Transcription.created_at.desc())
    ).first()
    quality = evaluate_report_quality(
        payload.structured_json,
        has_linked_customer=bool(visit.customer_id),
    )
    report = AIReport(
        organization_id=visit.organization_id,
        visit_id=visit.id,
        transcription_id=latest_t.id if latest_t else None,
        schema_version=payload.structured_json.schema_version,
        source_mode="manual_entry",
        model_name="manual-entry",
        structured_json=payload.structured_json.model_dump(),
        extraction_warnings_json=[
            "Manually drafted report (not generated by AI API)."
        ],
        clarification_questions_json=quality["clarification_questions"],
        quality_check_json=quality,
        clarification_answers_json={},
        is_user_edited=True,
        is_confirmed=False,
    )
    db.add(report)
    visit.status = "needs_review"
    db.flush()
    record_audit_log(
        db,
        organization_id=visit.organization_id,
        actor_user_id=current_user.id,
        entity_type="ai_report",
        entity_id=report.id,
        action="manual_report_created",
        summary="Created manual structured report draft.",
        request=request,
    )
    db.commit()
    db.refresh(visit)
    return _build_visit_detail(db, visit)


@router.patch("/{visit_id}/report", response_model=AIReportOut)
def update_draft_report(
    visit_id: uuid.UUID,
    payload: ReportDraftUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIReportOut:
    visit = _get_accessible_visit(db, visit_id, current_user)
    report = db.scalars(
        select(AIReport).where(AIReport.visit_id == visit.id).order_by(AIReport.created_at.desc())
    ).first()
    if not report:
        raise HTTPException(status_code=404, detail="No report exists yet for this visit.")

    before = report.structured_json
    report.structured_json = payload.structured_json.model_dump()
    quality = evaluate_report_quality(
        payload.structured_json,
        clarification_answers=report.clarification_answers_json or {},
        has_linked_customer=bool(visit.customer_id),
    )
    report.quality_check_json = quality
    report.clarification_questions_json = quality["clarification_questions"]
    report.is_user_edited = True
    record_audit_log(
        db,
        organization_id=visit.organization_id,
        actor_user_id=current_user.id,
        entity_type="ai_report",
        entity_id=report.id,
        action="report_edited",
        summary="User edited structured visit report draft.",
        before_json=before,
        after_json=report.structured_json,
        request=request,
    )
    db.commit()
    db.refresh(report)
    return AIReportOut.model_validate(report)


@router.post("/{visit_id}/clarifications", response_model=VisitDetailOut)
def submit_clarification_answers(
    visit_id: uuid.UUID,
    payload: ClarificationAnswersRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VisitDetailOut:
    """Save employee answers to AI report quality clarification questions and recompute quality."""
    visit = _get_accessible_visit(db, visit_id, current_user)
    report = db.scalars(
        select(AIReport).where(AIReport.visit_id == visit.id).order_by(AIReport.created_at.desc())
    ).first()
    if not report:
        raise HTTPException(status_code=404, detail="No report exists yet for this visit.")

    from app.schemas.report import VisitReportSchema
    from app.services.ai.validators import sanitize_report_payload

    merged_answers = dict(report.clarification_answers_json or {})
    for qid, val in payload.answers.items():
        if val is not None and str(val).strip():
            merged_answers[qid] = str(val).strip()

    report_obj = (
        payload.structured_json
        if payload.structured_json is not None
        else VisitReportSchema.model_validate(sanitize_report_payload(report.structured_json))
    )

    # Apply direct known field answers back onto structured report draft
    if merged_answers.get("missing_customer") and report_obj.visit_information.customer_name == "Not provided":
        report_obj.visit_information.customer_name = merged_answers["missing_customer"]
    if merged_answers.get("missing_summary") and (
        report_obj.visit_summary.summary == "Not provided"
        or len(report_obj.visit_summary.summary) < 12
    ):
        report_obj.visit_summary.summary = merged_answers["missing_summary"]
    for idx, order in enumerate(report_obj.orders):
        ans = merged_answers.get(f"order_qty_{idx}")
        if ans and order.quantity == "Not provided":
            order.quantity = ans
        due_ans = merged_answers.get(f"order_due_{idx}")
        if due_ans and not order.delivery_deadline_iso:
            parsed_d = parse_iso_date_safe(due_ans)
            order.delivery_deadline_iso = parsed_d.isoformat() if parsed_d else None
            order.delivery_deadline_raw = due_ans
    for idx, pay in enumerate(report_obj.payment_details):
        pdate = merged_answers.get(f"payment_date_{idx}")
        if pdate and not pay.expected_date_iso:
            parsed_d = parse_iso_date_safe(pdate)
            pay.expected_date_iso = parsed_d.isoformat() if parsed_d else None
            pay.expected_date_raw = pdate
        pamt = merged_answers.get(f"payment_amt_{idx}")
        if pamt and pay.amount == "Not provided":
            pay.amount = pamt
    for idx, comm in enumerate(report_obj.commitments_made):
        cdue = merged_answers.get(f"comm_due_{idx}")
        if cdue and not comm.due_date_iso:
            parsed_d = parse_iso_date_safe(cdue)
            comm.due_date_iso = parsed_d.isoformat() if parsed_d else None
            comm.due_date_raw = cdue
    for idx, act in enumerate(report_obj.action_items):
        adue = merged_answers.get(f"act_due_{idx}")
        if adue and not act.due_date_iso:
            parsed_d = parse_iso_date_safe(adue)
            act.due_date_iso = parsed_d.isoformat() if parsed_d else None
            act.due_date_raw = adue

    quality = evaluate_report_quality(
        report_obj,
        clarification_answers=merged_answers,
        has_linked_customer=bool(visit.customer_id),
    )
    report.structured_json = report_obj.model_dump()
    report.clarification_answers_json = merged_answers
    report.quality_check_json = quality
    report.clarification_questions_json = quality["clarification_questions"]
    report.is_user_edited = True

    record_audit_log(
        db,
        organization_id=visit.organization_id,
        actor_user_id=current_user.id,
        entity_type="ai_report",
        entity_id=report.id,
        action="clarifications_answered",
        summary=f"Answered {len(payload.answers)} clarification question(s); quality score={quality['score']}.",
        after_json={"score": quality["score"], "status": quality["status"]},
        request=request,
    )
    db.commit()
    db.refresh(visit)
    return _build_visit_detail(db, visit)


@router.post("/{visit_id}/confirm", response_model=VisitDetailOut)
def confirm_visit_report(
    visit_id: uuid.UUID,
    payload: ReportConfirmRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VisitDetailOut:
    """Review-and-confirm commit: matches/creates customer, checks duplicates, syncs tasks."""
    visit = _get_accessible_visit(db, visit_id, current_user)
    report_data = payload.structured_json

    # 1. Resolve customer with explicit user confirmation
    resolved_customer: Customer | None = None
    if payload.customer_id:
        resolved_customer = db.get(Customer, payload.customer_id)
        if not resolved_customer or resolved_customer.organization_id != current_user.organization_id:
            raise HTTPException(status_code=404, detail="Selected customer not found.")
    elif payload.create_new_customer:
        new_name = (
            payload.new_customer_name or report_data.visit_information.customer_name
        ).strip()
        if not new_name or new_name == "Not provided":
            raise HTTPException(
                status_code=400, detail="Provide a customer name to create a new customer."
            )
        resolved_customer = Customer(
            organization_id=current_user.organization_id,
            team_id=current_user.team_id,
            assigned_executive_id=visit.executive_id,
            name=new_name,
            normalized_name=normalize_customer_name(new_name),
            customer_type=payload.new_customer_type,
            city=payload.new_customer_city,
            phone=payload.new_customer_phone,
        )
        db.add(resolved_customer)
        db.flush()
        record_audit_log(
            db,
            organization_id=current_user.organization_id,
            actor_user_id=current_user.id,
            entity_type="customer",
            entity_id=resolved_customer.id,
            action="customer_created_from_visit",
            summary=f"Created new customer '{resolved_customer.name}' during visit confirmation.",
            request=request,
        )
    elif visit.customer_id:
        resolved_customer = db.get(Customer, visit.customer_id)

    # 2. Duplicate visit guard
    latest_t = db.scalars(
        select(Transcription)
        .where(Transcription.visit_id == visit.id)
        .order_by(Transcription.created_at.desc())
    ).first()
    dup = find_possible_duplicate_visit(
        db,
        organization_id=visit.organization_id,
        executive_id=visit.executive_id,
        customer_id=resolved_customer.id if resolved_customer else None,
        visit_date=visit.visit_date,
        transcript_text=latest_t.effective_text if latest_t else report_data.visit_summary.summary,
        exclude_visit_id=visit.id,
    )
    if dup and not payload.ignore_duplicate_warning:
        visit.possible_duplicate_of_id = dup.id
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "A similar visit already exists for this customer on the same date. "
                "Review it or confirm again with duplicate override acknowledged."
            ),
        )

    # 3. Persist confirmed report
    now = datetime.now(timezone.utc)
    report = db.scalars(
        select(AIReport).where(AIReport.visit_id == visit.id).order_by(AIReport.created_at.desc())
    ).first()
    if not report:
        report = AIReport(
            organization_id=visit.organization_id,
            visit_id=visit.id,
            transcription_id=latest_t.id if latest_t else None,
            schema_version=report_data.schema_version,
            source_mode="manual_entry",
            model_name="manual-entry",
            structured_json=report_data.model_dump(),
        )
        db.add(report)
        db.flush()

    confirmed_dict = report_data.model_dump()
    if resolved_customer:
        visit.customer_id = resolved_customer.id
        confirmed_dict["visit_information"]["customer_name"] = resolved_customer.name
        if not resolved_customer.last_visited_at or visit.visit_date > resolved_customer.last_visited_at:
            resolved_customer.last_visited_at = visit.visit_date

    visit.visit_category = report_data.visit_information.visit_category or visit.visit_category
    if report_data.visit_information.location != "Not provided":
        visit.location_text = report_data.visit_information.location
    visit.duplicate_fingerprint = compute_visit_fingerprint(
        organization_id=visit.organization_id,
        executive_id=visit.executive_id,
        customer_id=visit.customer_id,
        visit_date=visit.visit_date,
        summary_or_transcript=latest_t.effective_text if latest_t else report_data.visit_summary.summary,
    )
    visit.status = "confirmed"
    visit.confirmed_at = now
    visit.confirmed_by_id = current_user.id
    if payload.review_started_at and not visit.review_started_at:
        visit.review_started_at = payload.review_started_at

    quality = evaluate_report_quality(
        report_data,
        clarification_answers=report.clarification_answers_json or {},
        has_linked_customer=bool(visit.customer_id),
    )
    report.confirmed_json = confirmed_dict
    report.quality_check_json = quality
    report.clarification_questions_json = quality["clarification_questions"]
    report.is_confirmed = True
    report.confirmed_by_id = current_user.id
    report.confirmed_at = now

    # 3b. Atomically apply any confirmed cross-visit reconciliation decisions inside THIS transaction
    reconciled_obligations: list[dict] = []
    existing_rec_events = db.scalars(
        select(ReconciliationEvent).where(
            ReconciliationEvent.organization_id == visit.organization_id,
            ReconciliationEvent.source_visit_id == visit.id,
        )
    ).all()
    for ev in existing_rec_events:
        target_c = db.get(Commitment, ev.target_commitment_id)
        if target_c:
            reconciled_obligations.append(
                {
                    "commitment_type": target_c.commitment_type,
                    "previous_amount_paise": ev.previous_amount_paise,
                    "delta_amount_paise": ev.delta_amount_paise,
                    "new_amount_paise": ev.new_amount_paise,
                    "previous_amount_label": target_c.amount_or_quantity,
                    "description": target_c.description or "",
                    "operation": ev.operation,
                }
            )

    if payload.reconciliation_decisions:
        rec_result = apply_reconciliation_decisions(
            db,
            visit=visit,
            actor_user_id=current_user.id,
            decisions=payload.reconciliation_decisions,
            customer_id=visit.customer_id,
            report_dict=confirmed_dict,
            auto_commit=False,
        )
        if rec_result["rejected"]:
            db.rollback()
            first_err = rec_result["rejected"][0]
            code = status.HTTP_409_CONFLICT if first_err.get("stale") else status.HTTP_400_BAD_REQUEST
            raise HTTPException(
                status_code=code,
                detail=f"Reconciliation validation failed: {first_err['reason']}",
            )
        reconciled_obligations.extend(rec_result["reconciled_obligations"])

    def _is_reconciled_payment_obligation(text: str, amount_str: str | None) -> bool:
        paise = parse_inr_paise(amount_str or text)
        t_low = text.lower()
        for ob in reconciled_obligations:
            if ob["commitment_type"] != "payment":
                continue
            known_paise = {
                p for p in [ob.get("previous_amount_paise"), ob.get("delta_amount_paise"), ob.get("new_amount_paise")] if p is not None
            }
            if paise is not None and paise in known_paise:
                return True
            if paise is None and any(k in t_low for k in ["remaining", "balance", "pending payment", "clear payment", "collect payment"]):
                return True
        return False

    def _is_reconciled_order_obligation(text: str, qty_str: str | None) -> bool:
        t_low = text.lower()
        for ob in reconciled_obligations:
            if ob["commitment_type"] not in {"order", "delivery"}:
                continue
            ob_lbl = (ob.get("previous_amount_label") or "").lower().strip()
            if ob_lbl and ob_lbl in f"{t_low} {(qty_str or '').lower()}":
                return True
        return False

    # 4. Upsert action items & commitments safely (preserve completed/in_progress + skip ONLY exact reconciled duplicates)
    local_today = today_local()
    existing_actions = db.scalars(select(ActionItem).where(ActionItem.visit_id == visit.id)).all()
    existing_action_map = {" ".join(a.title.lower().split()): a for a in existing_actions}
    seen_action_keys: set[str] = set()

    for act in report_data.action_items:
        norm_title = " ".join(act.title.lower().split())
        if not norm_title or norm_title in seen_action_keys:
            continue
        act_text = f"{act.title} {act.description}"
        if any(k in norm_title for k in ["collect payment", "payment collection", "clear payment"]) and _is_reconciled_payment_obligation(act_text, None):
            continue
        if any(k in norm_title for k in ["deliver order", "dispatch order", "delivery confirmation"]) and _is_reconciled_order_obligation(act_text, None):
            continue
        seen_action_keys.add(norm_title)
        due = parse_iso_date_safe(act.due_date_iso)
        default_st = "overdue" if (due and due < local_today) else "pending"
        existing_a = existing_action_map.get(norm_title)
        if existing_a:
            existing_a.customer_id = visit.customer_id
            existing_a.description = act.description
            existing_a.responsible_person = act.responsible_person
            existing_a.responsible_role = act.responsible_role
            existing_a.due_date = due
            existing_a.due_date_raw = act.due_date_raw if act.due_date_raw != "Not provided" else None
            existing_a.priority = act.priority
            existing_a.confidence = act.confidence
            if existing_a.status not in {"completed", "in_progress", "cancelled"}:
                existing_a.status = default_st
        else:
            db.add(
                ActionItem(
                    organization_id=visit.organization_id,
                    visit_id=visit.id,
                    customer_id=visit.customer_id,
                    report_id=report.id,
                    assigned_to_user_id=visit.executive_id if act.responsible_role == "employee" else None,
                    title=act.title[:240],
                    description=act.description,
                    responsible_person=act.responsible_person,
                    responsible_role=act.responsible_role,
                    due_date=due,
                    due_date_raw=act.due_date_raw if act.due_date_raw != "Not provided" else None,
                    priority=act.priority,
                    status=default_st,
                    confidence=act.confidence,
                )
            )
    for key, old_a in existing_action_map.items():
        if key not in seen_action_keys and old_a.status not in {"completed", "in_progress"}:
            db.delete(old_a)

    existing_comms = db.scalars(select(Commitment).where(Commitment.visit_id == visit.id)).all()
    existing_comm_map = {
        f"{c.owner_type}|{' '.join(c.description.lower().split())}": c for c in existing_comms
    }
    seen_comm_keys: set[str] = set()

    for comm in report_data.commitments_made:
        norm_desc = " ".join(comm.description.lower().split())
        comm_key = f"{comm.owner_type}|{norm_desc}"
        if not norm_desc or comm_key in seen_comm_keys:
            continue
        # Skip ONLY when the specific commitment matches the reconciled obligation (never suppress unrelated new orders/payments!)
        if comm.commitment_type == "payment" and _is_reconciled_payment_obligation(
            comm.description, comm.amount_or_quantity
        ):
            continue
        if comm.commitment_type in {"order", "delivery"} and _is_reconciled_order_obligation(
            comm.description, comm.amount_or_quantity
        ):
            continue
        seen_comm_keys.add(comm_key)
        due = parse_iso_date_safe(comm.due_date_iso)
        default_st = "overdue" if (due and due < local_today) else "pending"
        existing_c = existing_comm_map.get(comm_key)
        if existing_c:
            existing_c.customer_id = visit.customer_id
            existing_c.commitment_type = comm.commitment_type
            existing_c.amount_or_quantity = (
                comm.amount_or_quantity if comm.amount_or_quantity != "Not provided" else None
            )
            existing_c.due_date = due
            existing_c.due_date_raw = comm.due_date_raw if comm.due_date_raw != "Not provided" else None
            existing_c.confidence = comm.confidence
            if existing_c.status not in {"completed", "cancelled"}:
                existing_c.status = default_st
        else:
            db.add(
                Commitment(
                    organization_id=visit.organization_id,
                    visit_id=visit.id,
                    customer_id=visit.customer_id,
                    report_id=report.id,
                    owner_type=comm.owner_type,
                    commitment_type=comm.commitment_type,
                    description=comm.description,
                    amount_or_quantity=comm.amount_or_quantity
                    if comm.amount_or_quantity != "Not provided"
                    else None,
                    due_date=due,
                    due_date_raw=comm.due_date_raw if comm.due_date_raw != "Not provided" else None,
                    status=default_st,
                    confidence=comm.confidence,
                )
            )
    for key, old_c in existing_comm_map.items():
        if key not in seen_comm_keys and old_c.status != "completed":
            db.delete(old_c)

    # 5. Notify managers on complaints or urgent warnings
    warnings_sec = report_data.important_warnings
    if warnings_sec.unresolved_complaints or warnings_sec.urgent_matters:
        managers = db.scalars(
            select(User).where(
                User.organization_id == visit.organization_id,
                User.role.in_(["manager", "admin"]),
                User.is_active.is_(True),
            )
        ).all()
        cust_label = resolved_customer.name if resolved_customer else "Customer"
        for mgr in managers:
            db.add(
                Notification(
                    organization_id=visit.organization_id,
                    user_id=mgr.id,
                    visit_id=visit.id,
                    type="complaint_alert",
                    title=f"Urgent alert: {cust_label}",
                    message=(
                        (warnings_sec.urgent_matters or warnings_sec.unresolved_complaints)[0][:240]
                    ),
                    severity="urgent",
                )
            )

    record_audit_log(
        db,
        organization_id=visit.organization_id,
        actor_user_id=current_user.id,
        entity_type="visit",
        entity_id=visit.id,
        action="visit_report_confirmed",
        summary=(
            f"Confirmed visit report for '{resolved_customer.name if resolved_customer else 'Unassigned'}' "
            f"with {len(report_data.action_items)} action item(s) and {len(report_data.commitments_made)} commitment(s)."
        ),
        after_json={
            "customer_id": str(visit.customer_id) if visit.customer_id else None,
            "action_items_count": len(report_data.action_items),
            "commitments_count": len(report_data.commitments_made),
        },
        request=request,
    )
    db.commit()
    db.refresh(visit)
    return _build_visit_detail(db, visit)
