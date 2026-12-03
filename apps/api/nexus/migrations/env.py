"""Alembic environment: uses the app's configured engine and model metadata."""

from __future__ import annotations

from alembic import context

from nexus import db, models  # noqa: F401  (register tables)

target_metadata = db.Base.metadata


def run_migrations_online() -> None:
    connectable = context.config.attributes.get("connection") or db.engine()
    if hasattr(connectable, "connect") and not hasattr(connectable, "execute"):
        with connectable.connect() as connection:
            _run(connection)
    else:
        _run(connectable)


def _run(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=connection.dialect.name == "sqlite",  # SQLite needs batch mode for ALTER
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


run_migrations_online()
