"""Price table and usage records.

Revision ID: 0003_usage_cost
Revises: 0002_turns
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_usage_cost"
down_revision = "0002_turns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "price_table",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("input_per_million", sa.Float(), nullable=False),
        sa.Column("output_per_million", sa.Float(), nullable=False),
        sa.Column("effective_from", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    op.create_index(
        "ix_price_table_lookup",
        "price_table",
        ["provider", "model", "effective_from"],
        unique=True,
    )
    op.create_table(
        "usage_records",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("turn_id", sa.Text(), sa.ForeignKey("turns.id"), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("estimated_cost", sa.Float(), nullable=False),
        sa.Column("price_effective_from", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    op.create_index("ix_usage_records_created_at", "usage_records", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_usage_records_created_at", table_name="usage_records")
    op.drop_table("usage_records")
    op.drop_index("ix_price_table_lookup", table_name="price_table")
    op.drop_table("price_table")
