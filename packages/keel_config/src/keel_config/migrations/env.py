"""Alembic environment for Keel's database. Called only through keel_config.db.upgrade, which passes the
connection (no alembic.ini, no URL or password in any file)."""

from __future__ import annotations

from alembic import context

from keel_config.db import Base

config = context.config
connection = config.attributes.get("connection")
if connection is None:
    raise RuntimeError("run migrations through keel_config.db.upgrade(engine)")
context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
with context.begin_transaction():
    context.run_migrations()
