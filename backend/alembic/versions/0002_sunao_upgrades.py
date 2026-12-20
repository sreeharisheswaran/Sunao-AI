"""Sunao AI v2 upgrades: demo flag, customer last visit, report quality checks, manager chat.

Revision ID: 0002_sunao_upgrades
Revises: 0001_initial_schema
Create Date: 2026-12-20
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_sunao_upgrades"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON_COL = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")
UUID_COL = sa.Uuid(as_uuid=True)


def upgrade() -> None:
    with op.batch_alter_table("organizations") as batch_op:
        batch_op.add_column(
            sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false())
        )

    with op.batch_alter_table("customers") as batch_op:
        batch_op.add_column(sa.Column("last_visited_at", sa.Date(), nullable=True))

    with op.batch_alter_table("ai_reports") as batch_op:
        batch_op.add_column(sa.Column("quality_check_json", JSON_COL, nullable=True))
        batch_op.add_column(
            sa.Column(
                "clarification_answers_json",
                JSON_COL,
                nullable=False,
                server_default=sa.text("'{}'"),
            )
        )

    op.create_table(
        "manager_chat_sessions",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("organization_id", UUID_COL, nullable=False),
        sa.Column("user_id", UUID_COL, nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_manager_chat_sessions_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_manager_chat_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_manager_chat_sessions")),
    )
    op.create_index(
        "ix_manager_chat_sessions_org_user",
        "manager_chat_sessions",
        ["organization_id", "user_id"],
        unique=False,
    )

    op.create_table(
        "manager_chat_messages",
        sa.Column("id", UUID_COL, nullable=False),
        sa.Column("organization_id", UUID_COL, nullable=False),
        sa.Column("session_id", UUID_COL, nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("intent", sa.String(length=64), nullable=True),
        sa.Column("source_mode", sa.String(length=32), nullable=True),
        sa.Column("data_payload_json", JSON_COL, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_manager_chat_messages_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["manager_chat_sessions.id"],
            name=op.f("fk_manager_chat_messages_session_id_manager_chat_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_manager_chat_messages")),
    )
    op.create_index(
        "ix_manager_chat_messages_session",
        "manager_chat_messages",
        ["session_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("manager_chat_messages")
    op.drop_table("manager_chat_sessions")

    with op.batch_alter_table("ai_reports") as batch_op:
        batch_op.drop_column("clarification_answers_json")
        batch_op.drop_column("quality_check_json")

    with op.batch_alter_table("customers") as batch_op:
        batch_op.drop_column("last_visited_at")

    with op.batch_alter_table("organizations") as batch_op:
        batch_op.drop_column("is_demo")
