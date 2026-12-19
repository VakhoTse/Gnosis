"""Table definitions only. No queries and no I/O."""

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "account"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    access_mode: Mapped[str] = mapped_column(Text, nullable=False, default="private")


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    json_value: Mapped[str] = mapped_column(Text, nullable=False)


class Region(Base):
    __tablename__ = "regions"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    color_token: Mapped[str] = mapped_column(Text, nullable=False)


class Nerve(Base):
    __tablename__ = "nerves"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    slug: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    region: Mapped[str] = mapped_column(Text, ForeignKey("regions.key"), nullable=False)
    trigger_json: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    why: Mapped[str | None] = mapped_column(Text)
    how: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    requires_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    enforcement: Mapped[str] = mapped_column(Text, nullable=False, default="advisory")
    scope: Mapped[str] = mapped_column(Text, nullable=False, default="global")
    project_id: Mapped[str | None] = mapped_column(Text)
    local_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="draft")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    pos_x: Mapped[float | None] = mapped_column(Float)
    pos_y: Mapped[float | None] = mapped_column(Float)
    pos_z: Mapped[float | None] = mapped_column(Float)
    created_by: Mapped[str | None] = mapped_column(Text)
    updated_by: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (Index("ix_nerves_status_region_scope", "status", "region", "scope"),)


class NerveVersion(Base):
    __tablename__ = "nerve_versions"

    nerve_id: Mapped[str] = mapped_column(Text, ForeignKey("nerves.id"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)
    valid_from: Mapped[str] = mapped_column(Text, nullable=False)
    valid_to: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (Index("ix_nerve_versions_validity", "valid_from", "valid_to"),)
