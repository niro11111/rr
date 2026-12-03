"""Schema migrations (Alembic), run automatically at startup.

* Fresh database → upgrade to head.
* Database created before migrations existed (tables present, no ``alembic_version``) → stamp the
  baseline, then upgrade. This lets existing deployments move onto migrations without data loss.
* Otherwise → upgrade to head.

New schema change: edit ``nexus/models.py``, then
``uv run python -m nexus.migrate revision "describe the change"`` and review the generated file.
"""

from __future__ import annotations

import os
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from nexus import db, models  # noqa: F401  (register tables)

BASELINE = "0001_baseline"


def config() -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "migrations"))
    return cfg


def upgrade() -> None:
    cfg = config()
    with db.engine().begin() as conn:
        cfg.attributes["connection"] = conn
        if conn.dialect.name == "postgresql":
            conn.execute(text("SELECT pg_advisory_xact_lock(724611)"))  # api + worker start together: one migrates
        tables = set(inspect(conn).get_table_names())
        if tables and "alembic_version" not in tables:
            # Pre-migration database: add any tables it is missing (never alters existing ones), then
            # mark it as the baseline so later revisions apply normally.
            db.Base.metadata.create_all(conn)
            command.stamp(cfg, BASELINE)
        command.upgrade(cfg, "head")


if __name__ == "__main__":  # pragma: no cover - developer tool
    if len(sys.argv) >= 3 and sys.argv[1] == "revision":
        command.revision(config(), message=sys.argv[2], autogenerate=True)
    elif len(sys.argv) >= 2 and sys.argv[1] == "check":
        command.check(config())
    else:
        upgrade()
