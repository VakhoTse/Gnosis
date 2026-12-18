"""Initial tables: account, settings, regions, nerves, nerve_versions.

Revision ID: 0001_initial
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "account",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("access_mode", sa.Text(), nullable=False, server_default="private"),
    )
    op.create_table(
        "settings",
        sa.Column("key", sa.Text(), primary_key=True),
        sa.Column("json_value", sa.Text(), nullable=False),
    )
    op.create_table(
        "regions",
        sa.Column("key", sa.Text(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("color_token", sa.Text(), nullable=False),
    )
    op.create_table(
        "nerves",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("slug", sa.Text(), nullable=False, unique=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("region", sa.Text(), sa.ForeignKey("regions.key"), nullable=False),
        sa.Column("trigger_json", sa.Text(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("why", sa.Text()),
        sa.Column("how", sa.Text()),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("score", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("requires_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("enforcement", sa.Text(), nullable=False, server_default="advisory"),
        sa.Column("scope", sa.Text(), nullable=False, server_default="global"),
        sa.Column("project_id", sa.Text()),
        sa.Column("local_only", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("status", sa.Text(), nullable=False, server_default="draft"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("pos_x", sa.Float()),
        sa.Column("pos_y", sa.Float()),
        sa.Column("pos_z", sa.Float()),
        sa.Column("created_by", sa.Text()),
        sa.Column("updated_by", sa.Text()),
    )
    op.create_index("ix_nerves_status_region_scope", "nerves", ["status", "region", "scope"])
    op.create_table(
        "nerve_versions",
        sa.Column("nerve_id", sa.Text(), sa.ForeignKey("nerves.id"), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("snapshot_json", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Text(), nullable=False),
        sa.Column("valid_to", sa.Text()),
        sa.Column("reason", sa.Text()),
    )
    op.create_index("ix_nerve_versions_validity", "nerve_versions", ["valid_from", "valid_to"])


def downgrade() -> None:
    op.drop_table("nerve_versions")
    op.drop_table("nerves")
    op.drop_table("regions")
    op.drop_table("settings")
    op.drop_table("account")
