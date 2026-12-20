"""Initial relational schema for FieldVoice AI (14 multi-tenant tables).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-20
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON_COL = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")
UUID_COL = sa.Uuid(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("industry", sa.String(length=80), nullable=False),
        sa.Column("audio_retention_days", sa.Integer(), nullable=False),
        sa.Column("transcript_retention_days", sa.Integer(), nullable=False),
        sa.Column("settings_json", JSON_COL, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organizations")),
        sa.UniqueConstraint("slug", name=op.f("uq_organizations_slug")),
    )
    op.create_index(op.f("ix_organizations_slug"), "organizations", ["slug"], unique=True)

    op.create_table(
        "teams",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("organization_id", UUID_COL, nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("region", sa.String(length=120), nullable=False),
        sa.Column("manager_id", UUID_COL, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_teams_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_teams")),
        sa.UniqueConstraint("organization_id", "name", name="uq_teams_org_name"),
    )
    op.create_index("ix_teams_org", "teams", ["organization_id"], unique=False)

    op.create_table(
        "users",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("organization_id", UUID_COL, nullable=False),
        sa.Column("team_id", UUID_COL, nullable=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=160), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("phone", sa.String(length=40), nullable=True),
        sa.Column("preferred_language", sa.String(length=24), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_users_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"], ["teams.id"], name=op.f("fk_users_team_id_teams"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)
    op.create_index("ix_users_org_role", "users", ["organization_id", "role"], unique=False)
    op.create_index("ix_users_org_team", "users", ["organization_id", "team_id"], unique=False)

    # Deferred FK for teams.manager_id -> users.id (skip altering on SQLite batch only when needed)
    if op.get_bind().dialect.name != "sqlite":
        op.create_foreign_key(
            "fk_teams_manager_id_users",
            "teams",
            "users",
            ["manager_id"],
            ["id"],
            ondelete="SET NULL",
        )

    op.create_table(
        "customers",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("organization_id", UUID_COL, nullable=False),
        sa.Column("team_id", UUID_COL, nullable=True),
        sa.Column("assigned_executive_id", UUID_COL, nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("normalized_name", sa.String(length=200), nullable=False),
        sa.Column("customer_type", sa.String(length=40), nullable=False),
        sa.Column("contact_person", sa.String(length=160), nullable=True),
        sa.Column("phone", sa.String(length=40), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("city", sa.String(length=120), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("metadata_json", JSON_COL, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["assigned_executive_id"],
            ["users.id"],
            name=op.f("fk_customers_assigned_executive_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_customers_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"], ["teams.id"], name=op.f("fk_customers_team_id_teams"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customers")),
    )
    op.create_index(
        "ix_customers_org_assigned",
        "customers",
        ["organization_id", "assigned_executive_id"],
        unique=False,
    )
    op.create_index(
        "ix_customers_org_normalized_name",
        "customers",
        ["organization_id", "normalized_name"],
        unique=False,
    )

    op.create_table(
        "customer_locations",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("organization_id", UUID_COL, nullable=False),
        sa.Column("customer_id", UUID_COL, nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("city", sa.String(length=120), nullable=True),
        sa.Column("state", sa.String(length=120), nullable=True),
        sa.Column("postal_code", sa.String(length=24), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_customer_locations_customer_id_customers"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_customer_locations_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_locations")),
    )
    op.create_index(
        "ix_customer_locations_customer", "customer_locations", ["customer_id"], unique=False
    )

    op.create_table(
        "visit_records",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("organization_id", UUID_COL, nullable=False),
        sa.Column("team_id", UUID_COL, nullable=True),
        sa.Column("executive_id", UUID_COL, nullable=False),
        sa.Column("customer_id", UUID_COL, nullable=True),
        sa.Column("location_id", UUID_COL, nullable=True),
        sa.Column("visit_date", sa.Date(), nullable=False),
        sa.Column("visit_time", sa.String(length=20), nullable=True),
        sa.Column("visit_category", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("location_text", sa.String(length=255), nullable=True),
        sa.Column("duplicate_fingerprint", sa.String(length=128), nullable=True),
        sa.Column("possible_duplicate_of_id", UUID_COL, nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_by_id", UUID_COL, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["confirmed_by_id"],
            ["users.id"],
            name=op.f("fk_visit_records_confirmed_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_visit_records_customer_id_customers"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["executive_id"],
            ["users.id"],
            name=op.f("fk_visit_records_executive_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["customer_locations.id"],
            name=op.f("fk_visit_records_location_id_customer_locations"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_visit_records_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["possible_duplicate_of_id"],
            ["visit_records.id"],
            name=op.f("fk_visit_records_possible_duplicate_of_id_visit_records"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["teams.id"],
            name=op.f("fk_visit_records_team_id_teams"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_visit_records")),
    )
    op.create_index(
        "ix_visits_dup_fp", "visit_records", ["organization_id", "duplicate_fingerprint"]
    )
    op.create_index("ix_visits_org_customer", "visit_records", ["organization_id", "customer_id"])
    op.create_index("ix_visits_org_date", "visit_records", ["organization_id", "visit_date"])
    op.create_index(
        "ix_visits_org_exec_date",
        "visit_records",
        ["organization_id", "executive_id", "visit_date"],
    )
    op.create_index("ix_visits_org_status", "visit_records", ["organization_id", "status"])

    op.create_table(
        "audio_recordings",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("organization_id", UUID_COL, nullable=False),
        sa.Column("visit_id", UUID_COL, nullable=False),
        sa.Column("uploaded_by_id", UUID_COL, nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("language_hint", sa.String(length=32), nullable=True),
        sa.Column("processing_status", sa.String(length=32), nullable=False),
        sa.Column("processing_error", sa.Text(), nullable=True),
        sa.Column("retention_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_audio_recordings_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_id"],
            ["users.id"],
            name=op.f("fk_audio_recordings_uploaded_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["visit_id"],
            ["visit_records.id"],
            name=op.f("fk_audio_recordings_visit_id_visit_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audio_recordings")),
    )
    op.create_index("ix_audio_org_sha256", "audio_recordings", ["organization_id", "sha256_hash"])
    op.create_index("ix_audio_visit", "audio_recordings", ["visit_id"])

    op.create_table(
        "transcriptions",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("organization_id", UUID_COL, nullable=False),
        sa.Column("visit_id", UUID_COL, nullable=False),
        sa.Column("recording_id", UUID_COL, nullable=True),
        sa.Column("provider", sa.String(length=60), nullable=False),
        sa.Column("model_name", sa.String(length=80), nullable=False),
        sa.Column("detected_language", sa.String(length=60), nullable=True),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("edited_text", sa.Text(), nullable=True),
        sa.Column("segments_json", JSON_COL, nullable=False),
        sa.Column("uncertain_segments_json", JSON_COL, nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=True),
        sa.Column("is_user_edited", sa.Boolean(), nullable=False),
        sa.Column("edited_by_id", UUID_COL, nullable=True),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["edited_by_id"],
            ["users.id"],
            name=op.f("fk_transcriptions_edited_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_transcriptions_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["recording_id"],
            ["audio_recordings.id"],
            name=op.f("fk_transcriptions_recording_id_audio_recordings"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["visit_id"],
            ["visit_records.id"],
            name=op.f("fk_transcriptions_visit_id_visit_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transcriptions")),
    )
    op.create_index("ix_transcriptions_visit", "transcriptions", ["visit_id"])

    op.create_table(
        "ai_reports",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("organization_id", UUID_COL, nullable=False),
        sa.Column("visit_id", UUID_COL, nullable=False),
        sa.Column("transcription_id", UUID_COL, nullable=True),
        sa.Column("schema_version", sa.String(length=20), nullable=False),
        sa.Column("source_mode", sa.String(length=32), nullable=False),
        sa.Column("model_name", sa.String(length=80), nullable=False),
        sa.Column("structured_json", JSON_COL, nullable=False),
        sa.Column("confirmed_json", JSON_COL, nullable=True),
        sa.Column("extraction_warnings_json", JSON_COL, nullable=False),
        sa.Column("clarification_questions_json", JSON_COL, nullable=False),
        sa.Column("is_user_edited", sa.Boolean(), nullable=False),
        sa.Column("is_confirmed", sa.Boolean(), nullable=False),
        sa.Column("confirmed_by_id", UUID_COL, nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["confirmed_by_id"],
            ["users.id"],
            name=op.f("fk_ai_reports_confirmed_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_ai_reports_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["transcription_id"],
            ["transcriptions.id"],
            name=op.f("fk_ai_reports_transcription_id_transcriptions"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["visit_id"],
            ["visit_records.id"],
            name=op.f("fk_ai_reports_visit_id_visit_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_reports")),
    )
    op.create_index("ix_ai_reports_visit", "ai_reports", ["visit_id"])

    op.create_table(
        "action_items",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("organization_id", UUID_COL, nullable=False),
        sa.Column("visit_id", UUID_COL, nullable=False),
        sa.Column("customer_id", UUID_COL, nullable=True),
        sa.Column("report_id", UUID_COL, nullable=True),
        sa.Column("assigned_to_user_id", UUID_COL, nullable=True),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("responsible_person", sa.String(length=160), nullable=False),
        sa.Column("responsible_role", sa.String(length=32), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("due_date_raw", sa.String(length=120), nullable=True),
        sa.Column("priority", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("confidence", sa.String(length=20), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["assigned_to_user_id"],
            ["users.id"],
            name=op.f("fk_action_items_assigned_to_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_action_items_customer_id_customers"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_action_items_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["ai_reports.id"],
            name=op.f("fk_action_items_report_id_ai_reports"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["visit_id"],
            ["visit_records.id"],
            name=op.f("fk_action_items_visit_id_visit_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_action_items")),
    )
    op.create_index("ix_action_items_assigned", "action_items", ["assigned_to_user_id", "status"])
    op.create_index(
        "ix_action_items_org_status_due",
        "action_items",
        ["organization_id", "status", "due_date"],
    )

    op.create_table(
        "commitments",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("organization_id", UUID_COL, nullable=False),
        sa.Column("visit_id", UUID_COL, nullable=False),
        sa.Column("customer_id", UUID_COL, nullable=True),
        sa.Column("report_id", UUID_COL, nullable=True),
        sa.Column("owner_type", sa.String(length=24), nullable=False),
        sa.Column("commitment_type", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("amount_or_quantity", sa.String(length=120), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("due_date_raw", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("confidence", sa.String(length=20), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_commitments_customer_id_customers"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_commitments_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["ai_reports.id"],
            name=op.f("fk_commitments_report_id_ai_reports"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["visit_id"],
            ["visit_records.id"],
            name=op.f("fk_commitments_visit_id_visit_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_commitments")),
    )
    op.create_index("ix_commitments_customer", "commitments", ["customer_id"])
    op.create_index(
        "ix_commitments_org_status_due",
        "commitments",
        ["organization_id", "status", "due_date"],
    )

    op.create_table(
        "follow_up_messages",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("organization_id", UUID_COL, nullable=False),
        sa.Column("visit_id", UUID_COL, nullable=False),
        sa.Column("customer_id", UUID_COL, nullable=True),
        sa.Column("created_by_id", UUID_COL, nullable=False),
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column("language", sa.String(length=24), nullable=False),
        sa.Column("tone", sa.String(length=24), nullable=False),
        sa.Column("subject", sa.String(length=240), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("model_name", sa.String(length=80), nullable=False),
        sa.Column("is_user_edited", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("copied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("authorized_for_use_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("authorized_by_id", UUID_COL, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["authorized_by_id"],
            ["users.id"],
            name=op.f("fk_follow_up_messages_authorized_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_follow_up_messages_created_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_follow_up_messages_customer_id_customers"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_follow_up_messages_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["visit_id"],
            ["visit_records.id"],
            name=op.f("fk_follow_up_messages_visit_id_visit_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_follow_up_messages")),
    )
    op.create_index("ix_follow_ups_visit", "follow_up_messages", ["visit_id"])

    op.create_table(
        "notifications",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("organization_id", UUID_COL, nullable=False),
        sa.Column("user_id", UUID_COL, nullable=False),
        sa.Column("visit_id", UUID_COL, nullable=True),
        sa.Column("type", sa.String(length=48), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_notifications_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_notifications_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["visit_id"],
            ["visit_records.id"],
            name=op.f("fk_notifications_visit_id_visit_records"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
    )
    op.create_index(
        "ix_notifications_user_unread", "notifications", ["user_id", "is_read", "created_at"]
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("organization_id", UUID_COL, nullable=False),
        sa.Column("actor_user_id", UUID_COL, nullable=True),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=80), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("before_json", JSON_COL, nullable=True),
        sa.Column("after_json", JSON_COL, nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_audit_logs_actor_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_audit_logs_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index("ix_audit_logs_entity", "audit_logs", ["entity_type", "entity_id"])
    op.create_index("ix_audit_logs_org_created", "audit_logs", ["organization_id", "created_at"])


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("notifications")
    op.drop_table("follow_up_messages")
    op.drop_table("commitments")
    op.drop_table("action_items")
    op.drop_table("ai_reports")
    op.drop_table("transcriptions")
    op.drop_table("audio_recordings")
    op.drop_table("visit_records")
    op.drop_table("customer_locations")
    op.drop_table("customers")
    if op.get_bind().dialect.name != "sqlite":
        op.drop_constraint("fk_teams_manager_id_users", "teams", type_="foreignkey")
    op.drop_table("users")
    op.drop_table("teams")
    op.drop_table("organizations")
