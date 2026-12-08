"""Keel's own database: approvals, runs, the operations log and the per-site id map (brief §8 "Safe apply and
undo", §13; Phase 2 step 2.5a). SQLAlchemy 2; the schema is created and changed only by Alembic migrations
(ADR 0009). Postgres in use; unit tests use SQLite in memory (approved 2026-12-07).

Snapshots in the log hold only the fields Keel manages, plus the record's name and `modified` (approved 2026-12-07),
so unrelated record data never enters the log.
"""

from __future__ import annotations

import datetime as dt
import uuid
from enum import StrEnum
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

JSON = sa.JSON().with_variant(JSONB(), "postgresql")
MIGRATIONS = Path(__file__).resolve().parent / "migrations"


def _enum(e: type[StrEnum]) -> sa.Enum:
    """Store the lower-case values ("applied"), not the member names."""

    def values(members: type[StrEnum]) -> list[str]:
        return [m.value for m in members]

    return sa.Enum(e, native_enum=False, length=20, values_callable=values)


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class Base(DeclarativeBase):
    pass


class RunStatus(StrEnum):
    PLANNED = "planned"
    APPLYING = "applying"
    APPLIED = "applied"
    NEEDS_HUMAN = "needs_human"
    UNDOING = "undoing"
    UNDONE = "undone"


class OpState(StrEnum):
    PLANNED = "planned"
    APPLYING = "applying"
    APPLIED = "applied"
    FAILED = "failed"
    UNDOING = "undoing"
    UNDONE = "undone"
    UNDO_CONFLICT = "undo_conflict"


class Approval(Base):
    """A person approved this requirements hash (Phase 2 stand-in for gate 1; signed tokens arrive in Phase 3)."""

    __tablename__ = "approvals"
    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    client: Mapped[str] = mapped_column(sa.String(64))
    spec_version: Mapped[int]
    requirements_hash: Mapped[str] = mapped_column(sa.String(71), index=True)
    approved_by: Mapped[str] = mapped_column(sa.String(128))
    approved_at: Mapped[dt.datetime] = mapped_column(sa.DateTime(timezone=True), default=utcnow)


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    site: Mapped[str] = mapped_column(sa.String(255))
    client: Mapped[str] = mapped_column(sa.String(64))
    spec_version: Mapped[int]
    requirements_hash: Mapped[str] = mapped_column(sa.String(71))
    plan_hash: Mapped[str] = mapped_column(sa.String(71))
    status: Mapped[RunStatus] = mapped_column(_enum(RunStatus))
    reason: Mapped[str] = mapped_column(sa.Text, default="")
    lease_owner: Mapped[str | None] = mapped_column(sa.String(64))
    lease_until: Mapped[dt.datetime | None] = mapped_column(sa.DateTime(timezone=True))
    created_at: Mapped[dt.datetime] = mapped_column(sa.DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(sa.DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Operation(Base):
    __tablename__ = "operations"
    __table_args__ = (sa.UniqueConstraint("run_id", "keel_id"), sa.UniqueConstraint("run_id", "step"))
    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(sa.ForeignKey("runs.id"), index=True)
    step: Mapped[int]
    idempotency_key: Mapped[str] = mapped_column(sa.String(71), unique=True)
    keel_id: Mapped[str] = mapped_column(sa.String(64))
    doctype: Mapped[str] = mapped_column(sa.String(140))
    action: Mapped[str] = mapped_column(sa.String(10))
    via: Mapped[str | None] = mapped_column(sa.String(200))
    erp_name: Mapped[str | None] = mapped_column(sa.String(255))
    natural_key: Mapped[dict[str, Any]] = mapped_column(JSON)
    desired: Mapped[dict[str, Any]] = mapped_column(JSON)
    before: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    expected_modified: Mapped[str | None] = mapped_column(sa.String(32))
    modified_after: Mapped[str | None] = mapped_column(sa.String(32))
    state: Mapped[OpState] = mapped_column(_enum(OpState))
    error: Mapped[str] = mapped_column(sa.Text, default="")
    attempts: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[dt.datetime] = mapped_column(sa.DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class IdMap(Base):
    """Keel id → ERPNext name on one site (brief §6, §19 #33). Updated after every applied create or update."""

    __tablename__ = "id_map"
    site: Mapped[str] = mapped_column(sa.String(255), primary_key=True)
    keel_id: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    doctype: Mapped[str] = mapped_column(sa.String(140))
    erp_name: Mapped[str] = mapped_column(sa.String(255))
    updated_at: Mapped[dt.datetime] = mapped_column(sa.DateTime(timezone=True), default=utcnow, onupdate=utcnow)


def alembic_config(url: sa.URL | str) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS))
    cfg.attributes["url"] = url
    return cfg


def upgrade(engine: sa.Engine) -> None:
    """Bring the schema to the latest migration (alembic upgrade head) on this engine's connection."""
    cfg = alembic_config(engine.url)
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
