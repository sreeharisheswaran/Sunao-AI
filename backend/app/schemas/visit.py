"""Visit, recording, transcription, action item, and commitment API schemas."""

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel
from app.schemas.report import VisitReportSchema


class VisitCreate(BaseModel):
    customer_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    visit_date: date | None = None
    visit_time: str | None = Field(default=None, max_length=20)
    visit_category: str = Field(default="sales_visit", max_length=60)
    location_text: str | None = Field(default=None, max_length=255)
    source_type: Literal["voice_note", "audio_upload", "manual_transcript"] = "voice_note"
    client_request_id: str | None = Field(default=None, max_length=120)
    recording_started_at: datetime | None = None
    recording_completed_at: datetime | None = None


class TranscriptSubmitRequest(BaseModel):
    raw_text: str = Field(min_length=1, max_length=20000)
    detected_language: str | None = Field(default=None, max_length=60)
    run_ai_extraction: bool = True


class TranscriptUpdateRequest(BaseModel):
    edited_text: str = Field(min_length=1, max_length=20000)


class ReportDraftUpdateRequest(BaseModel):
    structured_json: VisitReportSchema


class ClarificationAnswersRequest(BaseModel):
    answers: dict[str, str] = Field(default_factory=dict)
    structured_json: VisitReportSchema | None = None


class ReportConfirmRequest(BaseModel):
    structured_json: VisitReportSchema
    customer_id: uuid.UUID | None = None
    create_new_customer: bool = False
    new_customer_name: str | None = Field(default=None, max_length=200)
    new_customer_type: str = Field(default="retail_shop", max_length=40)
    new_customer_city: str | None = Field(default=None, max_length=120)
    new_customer_phone: str | None = Field(default=None, max_length=40)
    ignore_duplicate_warning: bool = False
    review_started_at: datetime | None = None
    reconciliation_decisions: list[dict[str, Any]] = Field(default_factory=list)


class AudioRecordingOut(ORMModel):
    id: uuid.UUID
    visit_id: uuid.UUID
    original_filename: str
    mime_type: str
    file_size_bytes: int
    duration_seconds: float | None = None
    sha256_hash: str
    language_hint: str | None = None
    processing_status: str
    processing_error: str | None = None
    retention_expires_at: datetime | None = None
    created_at: datetime


class TranscriptionOut(ORMModel):
    id: uuid.UUID
    visit_id: uuid.UUID
    recording_id: uuid.UUID | None = None
    provider: str
    model_name: str
    detected_language: str | None = None
    raw_text: str
    edited_text: str | None = None
    effective_text: str
    segments_json: list[dict[str, Any]] = Field(default_factory=list)
    uncertain_segments_json: list[dict[str, Any]] = Field(default_factory=list)
    confidence_score: float | None = None
    is_user_edited: bool
    edited_at: datetime | None = None
    created_at: datetime


class AIReportOut(ORMModel):
    id: uuid.UUID
    visit_id: uuid.UUID
    transcription_id: uuid.UUID | None = None
    schema_version: str
    source_mode: str
    model_name: str
    structured_json: dict[str, Any]
    confirmed_json: dict[str, Any] | None = None
    extraction_warnings_json: list[str] = Field(default_factory=list)
    clarification_questions_json: list[dict[str, Any]] = Field(default_factory=list)
    quality_check_json: dict[str, Any] | None = None
    clarification_answers_json: dict[str, str] = Field(default_factory=dict)
    is_user_edited: bool
    is_confirmed: bool
    confirmed_at: datetime | None = None
    processing_duration_ms: int | None = None
    created_at: datetime
    updated_at: datetime


class ActionItemOut(ORMModel):
    id: uuid.UUID
    visit_id: uuid.UUID
    customer_id: uuid.UUID | None = None
    customer_name: str | None = None
    executive_name: str | None = None
    assigned_to_user_id: uuid.UUID | None = None
    title: str
    description: str
    responsible_person: str
    responsible_role: str
    due_date: date | None = None
    due_date_raw: str | None = None
    priority: str
    status: str
    confidence: str
    completed_at: datetime | None = None
    created_at: datetime


class ActionItemUpdate(BaseModel):
    status: Literal["pending", "in_progress", "completed", "overdue", "cancelled"] | None = None
    priority: Literal["low", "medium", "high", "urgent"] | None = None
    due_date: date | None = None
    title: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = None


class CommitmentOut(ORMModel):
    id: uuid.UUID
    visit_id: uuid.UUID
    customer_id: uuid.UUID | None = None
    customer_name: str | None = None
    executive_name: str | None = None
    owner_type: str
    commitment_type: str
    description: str
    amount_or_quantity: str | None = None
    due_date: date | None = None
    due_date_raw: str | None = None
    status: str
    confidence: str
    resolved_at: datetime | None = None
    created_at: datetime


class CommitmentUpdate(BaseModel):
    status: Literal["pending", "completed", "overdue", "cancelled"] | None = None
    due_date: date | None = None
    amount_or_quantity: str | None = Field(default=None, max_length=120)


class FollowUpMessageOut(ORMModel):
    id: uuid.UUID
    visit_id: uuid.UUID
    customer_id: uuid.UUID | None = None
    channel: str
    language: str
    tone: str
    subject: str | None = None
    body: str
    model_name: str
    is_user_edited: bool
    status: str
    copied_at: datetime | None = None
    authorized_for_use_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class VisitListItem(BaseModel):
    id: uuid.UUID
    visit_date: date
    visit_time: str | None = None
    visit_category: str
    status: str
    source_type: str
    location_text: str | None = None
    executive_id: uuid.UUID
    executive_name: str
    customer_id: uuid.UUID | None = None
    customer_name: str | None = None
    has_audio: bool = False
    has_report: bool = False
    report_source_mode: str | None = None
    open_actions_count: int = 0
    overdue_count: int = 0
    possible_duplicate_of_id: uuid.UUID | None = None
    summary_snippet: str | None = None
    created_at: datetime
    updated_at: datetime


class VisitDetailOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    team_id: uuid.UUID | None = None
    executive_id: uuid.UUID
    executive_name: str
    customer_id: uuid.UUID | None = None
    customer_name: str | None = None
    customer_phone: str | None = None
    customer_email: str | None = None
    location_id: uuid.UUID | None = None
    location_text: str | None = None
    visit_date: date
    visit_time: str | None = None
    visit_category: str
    status: str
    source_type: str
    possible_duplicate_of_id: uuid.UUID | None = None
    confirmed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    recordings: list[AudioRecordingOut] = Field(default_factory=list)
    transcriptions: list[TranscriptionOut] = Field(default_factory=list)
    latest_report: AIReportOut | None = None
    action_items: list[ActionItemOut] = Field(default_factory=list)
    commitments: list[CommitmentOut] = Field(default_factory=list)
    follow_up_messages: list[FollowUpMessageOut] = Field(default_factory=list)
