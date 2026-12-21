"""Memories for conversation summaries.

Revision ID: 0007_memories
Revises: 0006_audit_log
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_memories"
down_revision = "0006_audit_log"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "memories",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "conversation_id",
            sa.Text(),
            sa.ForeignKey("conversations.id"),
            nullable=True,
        ),
        sa.Column("through_turn_id", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    op.create_index(
        "ix_memories_conversation_type",
        "memories",
        ["conversation_id", "type"],
    )


def downgrade() -> None:
    op.drop_index("ix_memories_conversation_type", table_name="memories")
    op.drop_table("memories")
