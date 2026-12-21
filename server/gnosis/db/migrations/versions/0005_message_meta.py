"""Message status and model metadata.

Revision ID: 0005_message_meta
Revises: 0004_sessions
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_message_meta"
down_revision = "0004_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("messages") as batch:
        batch.add_column(sa.Column("status", sa.Text(), nullable=False, server_default="done"))
        batch.add_column(sa.Column("provider", sa.Text(), nullable=True))
        batch.add_column(sa.Column("model", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("messages") as batch:
        batch.drop_column("model")
        batch.drop_column("provider")
        batch.drop_column("status")
