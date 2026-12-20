"""Stabilization guards: reconciliation_events idempotency ledger, offline sync keys, effort timestamps.

Revision ID: 0003_stabilization_guards
Revises: 0002_sunao_upgrades
Create Date: 2026-12-20
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_stabilization_guards"
down_revision: Union[str, None] = "0002_sunao_upgrades"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID_COL = sa.Uuid(as_uuid=True)


def upgrade() -> None:
    with op.batch_alter_table("visit_records") as batch_op:
        batch_op.add_column(sa.Column("client_request_id", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("recording_started_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("recording_completed_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("review_started_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_unique_constraint(
            "uq_visits_org_client_request_id", ["organization_id", "client_request_id"]
        )

    with op.batch_alter_table("audio_recordings") as batch_op:
        batch_op.add_column(sa.Column("client_upload_id", sa.String(length=120), nullable=True))
        batch_op.create_unique_constraint(
            "uq_audio_org_client_upload_id", ["organization_id", "client_upload_id"]
        )

    with op.batch_alter_table("ai_reports") as batch_op:
        batch_op.add_column(sa.Column("processing_duration_ms", sa.Integer(), nullable=True))

    with op.batch_alter_table("action_items") as batch_op:
        batch_op.add_column(sa.Column("source_commitment_id", UUID_COL, nullable=True))
        batch_op.create_foreign_key(
            op.f("fk_action_items_source_commitment_id_commitments"),
            "commitments",
            ["source_commitment_id"],
            ["id"],
            ondelete="SET NULL",
        )

    op.create_table(
        "reconciliation_events",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("organization_id", UUID_COL, nullable=False),
        sa.Column("source_visit_id", UUID_COL, nullable=False),
        sa.Column("target_commitment_id", UUID_COL, nullable=False),
        sa.Column("related_action_item_id", UUID_COL, nullable=True),
        sa.Column("operation", sa.String(length=48), nullable=False),
        sa.Column("idempotency_key", sa.String(length=200), nullable=False),
        sa.Column("previous_amount_paise", sa.BigInteger(), nullable=True),
        sa.Column("delta_amount_paise", sa.BigInteger(), nullable=True),
        sa.Column("new_amount_paise", sa.BigInteger(), nullable=True),
        sa.Column("previous_status", sa.String(length=32), nullable=False),
        sa.Column("new_status", sa.String(length=32), nullable=False),
        sa.Column("actor_user_id", UUID_COL, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_reconciliation_events_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_visit_id"],
            ["visit_records.id"],
            name=op.f("fk_reconciliation_events_source_visit_id_visit_records"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_commitment_id"],
            ["commitments.id"],
            name=op.f("fk_reconciliation_events_target_commitment_id_commitments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["related_action_item_id"],
            ["action_items.id"],
            name=op.f("fk_reconciliation_events_related_action_item_id_action_items"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_reconciliation_events_actor_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reconciliation_events")),
        sa.UniqueConstraint(
            "organization_id",
            "idempotency_key",
            name="uq_reconciliation_events_org_idem_key",
        ),
    )
    op.create_index(
        "ix_reconciliation_events_source_visit",
        "reconciliation_events",
        ["organization_id", "source_visit_id"],
        unique=False,
    )
    op.create_index(
        "ix_reconciliation_events_target_comm",
        "reconciliation_events",
        ["organization_id", "target_commitment_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_reconciliation_events_target_comm", table_name="reconciliation_events")
    op.drop_index("ix_reconciliation_events_source_visit", table_name="reconciliation_events")
    op.drop_table("reconciliation_events")

    with op.batch_alter_table("action_items") as batch_op:
        batch_op.drop_constraint(
            op.f("fk_action_items_source_commitment_id_commitments"), type_="foreignkey"
        )
        batch_op.drop_column("source_commitment_id")

    with op.batch_alter_table("ai_reports") as batch_op:
        batch_op.drop_column("processing_duration_ms")

    with op.batch_alter_table("audio_recordings") as batch_op:
        batch_op.drop_constraint("uq_audio_org_client_upload_id", type_="unique")
        batch_op.drop_column("client_upload_id")

    with op.batch_alter_table("visit_records") as batch_op:
        batch_op.drop_constraint("uq_visits_org_client_request_id", type_="unique")
        batch_op.drop_column("review_started_at")
        batch_op.drop_column("recording_completed_at")
        batch_op.drop_column("recording_started_at")
        batch_op.drop_column("client_request_id")
