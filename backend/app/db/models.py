"""Relational database schema for Sunao AI (16 normalized multi-tenant tables)."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class Organization(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False, unique=True, index=True)
    industry: Mapped[str] = mapped_column(String(80), nullable=False, default="fmcg")
    audio_retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=90)
    transcript_retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=365)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    settings_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)

    teams: Mapped[list["Team"]] = relationship(back_populates="organization")
    users: Mapped[list["User"]] = relationship(back_populates="organization")
    customers: Mapped[list["Customer"]] = relationship(back_populates="organization")


class Team(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "teams"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_teams_org_name"),
        Index("ix_teams_org", "organization_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    region: Mapped[str] = mapped_column(String(120), nullable=False, default="General")
    manager_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL", use_alter=True, name="fk_teams_manager_id_users"),
        nullable=True,
    )

    organization: Mapped["Organization"] = relationship(back_populates="teams")
    members: Mapped[list["User"]] = relationship(
        back_populates="team", foreign_keys="User.team_id"
    )


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "users"
    __table_args__ = (
        Index("ix_users_org_role", "organization_id", "role"),
        Index("ix_users_org_team", "organization_id", "team_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("teams.id", ondelete="SET NULL"), nullable=True
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        String(32), nullable=False, default="field_executive"
    )  # admin | manager | field_executive
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    preferred_language: Mapped[str] = mapped_column(String(24), nullable=False, default="hinglish")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    organization: Mapped["Organization"] = relationship(back_populates="users")
    team: Mapped["Team | None"] = relationship(back_populates="members", foreign_keys=[team_id])


class Customer(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "customers"
    __table_args__ = (
        Index("ix_customers_org_normalized_name", "organization_id", "normalized_name"),
        Index("ix_customers_org_assigned", "organization_id", "assigned_executive_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("teams.id", ondelete="SET NULL"), nullable=True
    )
    assigned_executive_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(200), nullable=False)
    customer_type: Mapped[str] = mapped_column(
        String(40), nullable=False, default="retail_shop"
    )  # retail_shop | pharmacy | doctor | insurance_site | corporate | other
    contact_person: Mapped[str | None] = mapped_column(String(160), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_visited_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)

    organization: Mapped["Organization"] = relationship(back_populates="customers")
    locations: Mapped[list["CustomerLocation"]] = relationship(
        back_populates="customer", cascade="all, delete-orphan"
    )
    visits: Mapped[list["VisitRecord"]] = relationship(back_populates="customer")


class CustomerLocation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "customer_locations"
    __table_args__ = (Index("ix_customer_locations_customer", "customer_id"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    label: Mapped[str] = mapped_column(String(120), nullable=False, default="Primary Site")
    address: Mapped[str] = mapped_column(Text, nullable=False)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(24), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    customer: Mapped["Customer"] = relationship(back_populates="locations")


class VisitRecord(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "visit_records"
    __table_args__ = (
        Index("ix_visits_org_date", "organization_id", "visit_date"),
        Index("ix_visits_org_exec_date", "organization_id", "executive_id", "visit_date"),
        Index("ix_visits_org_customer", "organization_id", "customer_id"),
        Index("ix_visits_org_status", "organization_id", "status"),
        Index("ix_visits_dup_fp", "organization_id", "duplicate_fingerprint"),
        UniqueConstraint("organization_id", "client_request_id", name="uq_visits_org_client_request_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("teams.id", ondelete="SET NULL"), nullable=True
    )
    executive_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer_locations.id", ondelete="SET NULL"), nullable=True
    )
    visit_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    visit_time: Mapped[str | None] = mapped_column(String(20), nullable=True)
    visit_category: Mapped[str] = mapped_column(
        String(60), nullable=False, default="sales_visit"
    )  # sales_visit | follow_up | collection | inspection | doctor_call | complaint | other
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="draft"
    )  # draft | processing | needs_review | confirmed | archived | failed
    source_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="voice_note"
    )  # voice_note | audio_upload | manual_transcript
    location_text: Mapped[str | None] = mapped_column(String(255), nullable=True)
    duplicate_fingerprint: Mapped[str | None] = mapped_column(String(128), nullable=True)
    possible_duplicate_of_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("visit_records.id", ondelete="SET NULL"), nullable=True
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    client_request_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    recording_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    recording_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    review_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    executive: Mapped["User"] = relationship(foreign_keys=[executive_id])
    customer: Mapped["Customer | None"] = relationship(back_populates="visits")
    location: Mapped["CustomerLocation | None"] = relationship()
    recordings: Mapped[list["AudioRecording"]] = relationship(
        back_populates="visit", cascade="all, delete-orphan"
    )
    transcriptions: Mapped[list["Transcription"]] = relationship(
        back_populates="visit", cascade="all, delete-orphan"
    )
    reports: Mapped[list["AIReport"]] = relationship(
        back_populates="visit", cascade="all, delete-orphan"
    )
    action_items: Mapped[list["ActionItem"]] = relationship(
        back_populates="visit", cascade="all, delete-orphan"
    )
    commitments: Mapped[list["Commitment"]] = relationship(
        back_populates="visit", cascade="all, delete-orphan"
    )
    follow_up_messages: Mapped[list["FollowUpMessage"]] = relationship(
        back_populates="visit", cascade="all, delete-orphan"
    )


class AudioRecording(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "audio_recordings"
    __table_args__ = (
        Index("ix_audio_org_sha256", "organization_id", "sha256_hash"),
        Index("ix_audio_visit", "visit_id"),
        UniqueConstraint("organization_id", "client_upload_id", name="uq_audio_org_client_upload_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    visit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("visit_records.id", ondelete="CASCADE"), nullable=False
    )
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    language_hint: Mapped[str | None] = mapped_column(String(32), nullable=True)
    processing_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="uploaded"
    )  # uploaded | transcribing | extracting | validating | completed | failed
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    retention_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    client_upload_id: Mapped[str | None] = mapped_column(String(120), nullable=True)

    visit: Mapped["VisitRecord"] = relationship(back_populates="recordings")


class Transcription(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "transcriptions"
    __table_args__ = (Index("ix_transcriptions_visit", "visit_id"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    visit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("visit_records.id", ondelete="CASCADE"), nullable=False
    )
    recording_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("audio_recordings.id", ondelete="SET NULL"), nullable=True
    )
    provider: Mapped[str] = mapped_column(String(60), nullable=False, default="openai")
    model_name: Mapped[str] = mapped_column(String(80), nullable=False, default="gpt-4o-transcribe")
    detected_language: Mapped[str | None] = mapped_column(String(60), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    edited_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    segments_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    uncertain_segments_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_user_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    edited_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    visit: Mapped["VisitRecord"] = relationship(back_populates="transcriptions")

    @property
    def effective_text(self) -> str:
        return self.edited_text if self.edited_text is not None else self.raw_text


class AIReport(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "ai_reports"
    __table_args__ = (Index("ix_ai_reports_visit", "visit_id"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    visit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("visit_records.id", ondelete="CASCADE"), nullable=False
    )
    transcription_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("transcriptions.id", ondelete="SET NULL"), nullable=True
    )
    schema_version: Mapped[str] = mapped_column(String(20), nullable=False, default="1.0")
    source_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="openai_structured"
    )  # openai_structured | manual_entry | seeded_demo
    model_name: Mapped[str] = mapped_column(String(80), nullable=False, default="gpt-4o-2024-08-06")
    structured_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    confirmed_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    extraction_warnings_json: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    clarification_questions_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    quality_check_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    clarification_answers_json: Mapped[dict[str, str]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    is_user_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confirmed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processing_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    visit: Mapped["VisitRecord"] = relationship(back_populates="reports")


class ActionItem(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "action_items"
    __table_args__ = (
        Index("ix_action_items_org_status_due", "organization_id", "status", "due_date"),
        Index("ix_action_items_assigned", "assigned_to_user_id", "status"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    visit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("visit_records.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    report_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ai_reports.id", ondelete="SET NULL"), nullable=True
    )
    source_commitment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("commitments.id", ondelete="SET NULL"), nullable=True
    )
    assigned_to_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    responsible_person: Mapped[str] = mapped_column(
        String(160), nullable=False, default="Not provided"
    )
    responsible_role: Mapped[str] = mapped_column(
        String(32), nullable=False, default="employee"
    )  # employee | customer | manager | other
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_date_raw: Mapped[str | None] = mapped_column(String(120), nullable=True)
    priority: Mapped[str] = mapped_column(
        String(20), nullable=False, default="medium"
    )  # low | medium | high | urgent
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pending"
    )  # pending | in_progress | completed | overdue | cancelled
    confidence: Mapped[str] = mapped_column(
        String(20), nullable=False, default="confirmed"
    )  # confirmed | inferred
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    visit: Mapped["VisitRecord"] = relationship(back_populates="action_items")


class Commitment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "commitments"
    __table_args__ = (
        Index("ix_commitments_org_status_due", "organization_id", "status", "due_date"),
        Index("ix_commitments_customer", "customer_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    visit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("visit_records.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    report_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ai_reports.id", ondelete="SET NULL"), nullable=True
    )
    owner_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default="employee"
    )  # employee | customer
    commitment_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="other"
    )  # payment | delivery | order | visit | document | service | other
    description: Mapped[str] = mapped_column(Text, nullable=False)
    amount_or_quantity: Mapped[str | None] = mapped_column(String(120), nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_date_raw: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pending"
    )  # pending | completed | overdue | cancelled
    confidence: Mapped[str] = mapped_column(String(20), nullable=False, default="confirmed")
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    visit: Mapped["VisitRecord"] = relationship(back_populates="commitments")


class FollowUpMessage(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "follow_up_messages"
    __table_args__ = (Index("ix_follow_ups_visit", "visit_id"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    visit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("visit_records.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    channel: Mapped[str] = mapped_column(
        String(24), nullable=False, default="whatsapp"
    )  # whatsapp | sms | email
    language: Mapped[str] = mapped_column(
        String(24), nullable=False, default="english"
    )  # english | hindi | hinglish
    tone: Mapped[str] = mapped_column(
        String(24), nullable=False, default="professional"
    )  # professional | friendly
    subject: Mapped[str | None] = mapped_column(String(240), nullable=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False, default="gpt-4o-2024-08-06")
    is_user_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="draft"
    )  # draft | copied | authorized | sent_manually
    copied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    authorized_for_use_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    authorized_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    visit: Mapped["VisitRecord"] = relationship(back_populates="follow_up_messages")


class Notification(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_unread", "user_id", "is_read", "created_at"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    visit_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("visit_records.id", ondelete="SET NULL"), nullable=True
    )
    type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="info")
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class AuditLog(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_org_created", "organization_id", "created_at"),
        Index("ix_audit_logs_entity", "entity_type", "entity_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(80), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    before_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    after_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class ManagerChatSession(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "manager_chat_sessions"
    __table_args__ = (
        Index("ix_manager_chat_sessions_org_user", "organization_id", "user_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="New Manager Inquiry")

    messages: Mapped[list["ManagerChatMessage"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )


class ManagerChatMessage(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "manager_chat_messages"
    __table_args__ = (
        Index("ix_manager_chat_messages_session", "session_id", "created_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("manager_chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    intent: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    data_payload_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    session: Mapped["ManagerChatSession"] = relationship(back_populates="messages")


class ReconciliationEvent(Base, UUIDPrimaryKeyMixin):
    """Idempotent ledger of confirmed cross-visit commitment/task reconciliations."""

    __tablename__ = "reconciliation_events"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "idempotency_key",
            name="uq_reconciliation_events_org_idem_key",
        ),
        Index("ix_reconciliation_events_source_visit", "organization_id", "source_visit_id"),
        Index("ix_reconciliation_events_target_comm", "organization_id", "target_commitment_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    source_visit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("visit_records.id", ondelete="CASCADE"), nullable=False
    )
    target_commitment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("commitments.id", ondelete="CASCADE"), nullable=False
    )
    related_action_item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("action_items.id", ondelete="SET NULL"), nullable=True
    )
    operation: Mapped[str] = mapped_column(String(48), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(200), nullable=False)
    previous_amount_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    delta_amount_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    new_amount_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    previous_status: Mapped[str] = mapped_column(String(32), nullable=False)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
