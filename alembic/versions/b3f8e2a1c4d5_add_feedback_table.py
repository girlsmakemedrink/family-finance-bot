"""add feedback table

Revision ID: b3f8e2a1c4d5
Revises: a5247aca19c3
Create Date: 2026-05-28 01:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b3f8e2a1c4d5"
down_revision: Union[str, None] = "a5247aca19c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "feedback",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("trigger_type", sa.String(length=50), nullable=False),
        sa.Column("trigger_entity_id", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_positive", sa.Boolean(), nullable=False),
        sa.Column("complaint_category", sa.String(length=50), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "trigger_type",
            "trigger_entity_id",
            name="uq_feedback_user_trigger",
        ),
    )
    op.create_index("ix_feedback_user_trigger", "feedback", ["user_id", "trigger_type"])
    op.create_index("ix_feedback_created", "feedback", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_feedback_created", table_name="feedback")
    op.drop_index("ix_feedback_user_trigger", table_name="feedback")
    op.drop_table("feedback")
