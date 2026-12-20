"""End-to-end voice processing pipeline (runs in background or directly in tests)."""

import logging
import time
import uuid
from datetime import date
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.exceptions import AINotConfiguredError, AIProcessingError
from app.db.models import (
    AIReport,
    AudioRecording,
    Customer,
    Notification,
    Transcription,
    User,
    VisitRecord,
)
from app.db.session import SessionLocal
from app.core.timezone import today_local
from app.services.ai.openai_client import OpenAIService
from app.services.audio_storage import resolve_safe_audio_path
from app.services.audit import record_audit_log
from app.services.customer_matching import match_customers
from app.services.duplicate_detection import find_possible_duplicate_visit
from app.services.report_quality import evaluate_report_quality

logger = logging.getLogger(__name__)


def process_audio_recording_sync(
    db: Session,
    *,
    visit_id: uuid.UUID,
    recording_id: uuid.UUID,
    ai_service: OpenAIService | None = None,
) -> VisitRecord:
    """Execute: audio -> transcription -> report extraction -> validation -> needs_review."""
    service = ai_service or OpenAIService()

    visit = db.get(VisitRecord, visit_id)
    recording = db.get(AudioRecording, recording_id)
    if not visit or not recording:
        raise ValueError("Visit or AudioRecording not found.")

    executive = db.get(User, visit.executive_id)
    customer = db.get(Customer, visit.customer_id) if visit.customer_id else None

    try:
        t_pipeline_start = time.perf_counter()
        # Stage 1: Transcribe
        visit.status = "processing"
        recording.processing_status = "transcribing"
        recording.processing_error = None
        db.commit()

        audio_path: Path = resolve_safe_audio_path(
            recording.storage_path, recording.organization_id
        )
        t_result = service.transcribe_audio(
            audio_path=audio_path,
            mime_type=recording.mime_type,
            language_hint=recording.language_hint,
        )

        transcription = Transcription(
            organization_id=visit.organization_id,
            visit_id=visit.id,
            recording_id=recording.id,
            provider=t_result.provider,
            model_name=t_result.model_name,
            detected_language=t_result.detected_language,
            raw_text=t_result.text,
            segments_json=t_result.segments,
            uncertain_segments_json=t_result.uncertain_segments,
            confidence_score=t_result.confidence_score,
        )
        db.add(transcription)
        db.flush()

        record_audit_log(
            db,
            organization_id=visit.organization_id,
            actor_user_id=visit.executive_id,
            entity_type="transcription",
            entity_id=transcription.id,
            action="transcription_created",
            summary=f"Transcribed audio recording using {t_result.provider} ({t_result.model_name}).",
            after_json={"language": t_result.detected_language, "chars": len(t_result.text)},
        )

        # Stage 2: Extract structured visit report (gracefully pause at needs_review if only STT is configured)
        recording.processing_status = "extracting"
        db.commit()

        try:
            r_result = service.extract_visit_report(
                transcript_text=t_result.text,
                employee_name=executive.full_name if executive else "Not provided",
                visit_date=visit.visit_date or today_local(),
                known_customer_name=customer.name if customer else None,
                visit_category_hint=visit.visit_category,
                location_hint=visit.location_text,
            )
        except AINotConfiguredError as llm_exc:
            recording.processing_status = "completed"
            recording.processing_error = llm_exc.message
            visit.status = "needs_review"
            db.add(
                Notification(
                    organization_id=visit.organization_id,
                    user_id=visit.executive_id,
                    visit_id=visit.id,
                    type="report_ready",
                    title="Transcript ready (LLM key needed for auto-report)",
                    message=(
                        f"Audio transcribed using {t_result.provider} ({t_result.model_name}). "
                        "Add OPENAI_API_KEY (or LLM_BASE_URL + LLM_API_KEY) to auto-generate the structured report."
                    ),
                    severity="info",
                )
            )
            db.commit()
            db.refresh(visit)
            return visit

        # Stage 3: Customer hint matching & duplicate warning
        warnings = list(r_result.warnings)
        extracted_customer = r_result.report.visit_information.customer_name
        if not visit.customer_id and extracted_customer != "Not provided":
            match_resp = match_customers(
                db, organization_id=visit.organization_id, query=extracted_customer, limit=3
            )
            if match_resp.exact_match and match_resp.candidates:
                warnings.append(
                    f"Suggested customer match: '{match_resp.candidates[0].name}' (confirm before saving)."
                )
            elif match_resp.suggest_create_new:
                warnings.append(
                    f"Customer '{extracted_customer}' is not in your directory — confirm to create a new record."
                )

        dup = find_possible_duplicate_visit(
            db,
            organization_id=visit.organization_id,
            executive_id=visit.executive_id,
            customer_id=visit.customer_id,
            visit_date=visit.visit_date,
            transcript_text=t_result.text,
            exclude_visit_id=visit.id,
        )
        if dup:
            visit.possible_duplicate_of_id = dup.id
            warnings.append("Possible duplicate visit detected for the same customer and date.")

        quality = evaluate_report_quality(
            r_result.report,
            has_linked_customer=bool(visit.customer_id),
        )
        ai_report = AIReport(
            organization_id=visit.organization_id,
            visit_id=visit.id,
            transcription_id=transcription.id,
            schema_version=r_result.report.schema_version,
            source_mode="openai_structured",
            model_name=r_result.model_name,
            structured_json=r_result.report.model_dump(),
            extraction_warnings_json=warnings,
            clarification_questions_json=quality["clarification_questions"],
            quality_check_json=quality,
            clarification_answers_json={},
            processing_duration_ms=int((time.perf_counter() - t_pipeline_start) * 1000),
            is_confirmed=False,
        )
        db.add(ai_report)
        db.flush()

        recording.processing_status = "completed"
        visit.status = "needs_review"

        db.add(
            Notification(
                organization_id=visit.organization_id,
                user_id=visit.executive_id,
                visit_id=visit.id,
                type="report_ready",
                title="Visit report ready for review",
                message="Please review the AI-generated transcript and report before confirming.",
                severity="info",
            )
        )
        record_audit_log(
            db,
            organization_id=visit.organization_id,
            actor_user_id=visit.executive_id,
            entity_type="ai_report",
            entity_id=ai_report.id,
            action="report_generated",
            summary=f"Generated structured visit report ({r_result.model_name}).",
            after_json={"warnings_count": len(warnings), "model": r_result.model_name},
        )
        db.commit()
        db.refresh(visit)
        return visit

    except (AINotConfiguredError, AIProcessingError) as exc:
        db.rollback()
        v = db.get(VisitRecord, visit_id)
        r = db.get(AudioRecording, recording_id)
        if v and r:
            v.status = "failed"
            r.processing_status = "failed"
            r.processing_error = exc.message
            db.add(
                Notification(
                    organization_id=v.organization_id,
                    user_id=v.executive_id,
                    visit_id=v.id,
                    type="processing_failed",
                    title="Voice processing failed",
                    message=exc.message,
                    severity="warning",
                )
            )
            db.commit()
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Unexpected pipeline failure for visit=%s", visit_id)
        v = db.get(VisitRecord, visit_id)
        r = db.get(AudioRecording, recording_id)
        if v and r:
            v.status = "failed"
            r.processing_status = "failed"
            r.processing_error = "Unexpected processing error. Please retry."
            db.commit()
        raise AIProcessingError("Voice processing failed unexpectedly.") from exc


def run_audio_pipeline_background(visit_id: uuid.UUID, recording_id: uuid.UUID) -> None:
    """Thread-safe FastAPI BackgroundTask entrypoint using a dedicated DB session."""
    db = SessionLocal()
    try:
        process_audio_recording_sync(db, visit_id=visit_id, recording_id=recording_id)
    except Exception:
        # Errors are already persisted on VisitRecord/AudioRecording and logged.
        pass
    finally:
        db.close()


def extract_report_from_transcript_sync(
    db: Session,
    *,
    visit: VisitRecord,
    transcription: Transcription,
    actor_user: User,
    ai_service: OpenAIService | None = None,
) -> AIReport:
    """Generate/regenerate structured report from a raw or user-edited transcript."""
    service = ai_service or OpenAIService()
    customer = db.get(Customer, visit.customer_id) if visit.customer_id else None
    executive = db.get(User, visit.executive_id) or actor_user

    t_extract_start = time.perf_counter()
    result = service.extract_visit_report(
        transcript_text=transcription.effective_text,
        employee_name=executive.full_name,
        visit_date=visit.visit_date,
        known_customer_name=customer.name if customer else None,
        visit_category_hint=visit.visit_category,
        location_hint=visit.location_text,
    )

    warnings = list(result.warnings)
    dup = find_possible_duplicate_visit(
        db,
        organization_id=visit.organization_id,
        executive_id=visit.executive_id,
        customer_id=visit.customer_id,
        visit_date=visit.visit_date,
        transcript_text=transcription.effective_text,
        exclude_visit_id=visit.id,
    )
    if dup:
        visit.possible_duplicate_of_id = dup.id
        warnings.append("Possible duplicate visit detected for the same customer and date.")

    quality = evaluate_report_quality(
        result.report,
        has_linked_customer=bool(visit.customer_id),
    )
    ai_report = AIReport(
        organization_id=visit.organization_id,
        visit_id=visit.id,
        transcription_id=transcription.id,
        schema_version=result.report.schema_version,
        source_mode="openai_structured",
        model_name=result.model_name,
        structured_json=result.report.model_dump(),
        extraction_warnings_json=warnings,
        clarification_questions_json=quality["clarification_questions"],
        quality_check_json=quality,
        clarification_answers_json={},
        processing_duration_ms=int((time.perf_counter() - t_extract_start) * 1000),
        is_confirmed=False,
    )
    db.add(ai_report)
    visit.status = "needs_review"
    # Clear any stale STT-only "LLM key needed" error from the associated audio recording
    if transcription.recording_id:
        rec = db.get(AudioRecording, transcription.recording_id)
        if rec and rec.processing_error:
            rec.processing_error = None
    db.flush()

    record_audit_log(
        db,
        organization_id=visit.organization_id,
        actor_user_id=actor_user.id,
        entity_type="ai_report",
        entity_id=ai_report.id,
        action="report_generated",
        summary=f"Extracted structured report from transcript using {result.model_name}.",
    )
    db.commit()
    db.refresh(ai_report)
    return ai_report
