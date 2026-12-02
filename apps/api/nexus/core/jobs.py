"""Durable job queue on the main database (section 26).

- At-least-once delivery; handlers are idempotent (they re-check state before acting).
- Bounded retries with exponential backoff; dead-letter after ``max_attempts``.
- ``SELECT ... FOR UPDATE SKIP LOCKED`` on Postgres so multiple workers are safe.
"""

from __future__ import annotations

import logging
import os
import socket
import traceback
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from nexus.config import get_settings
from nexus.db import SessionLocal, utcnow
from nexus.models import Job

log = logging.getLogger("nexus.jobs")
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"
STALE_LOCK = timedelta(minutes=15)

Handler = Callable[[Session, Job], None]
HANDLERS: dict[str, Handler] = {}


class Retry(Exception):
    """Raise from a handler to retry later without counting as an error."""

    def __init__(self, delay_s: float = 1.0):
        self.delay_s = delay_s


def handler(kind: str) -> Callable[[Handler], Handler]:
    def deco(fn: Handler) -> Handler:
        HANDLERS[kind] = fn
        return fn

    return deco


def enqueue(db: Session, kind: str, ref_id: str, *, workspace_id: str | None = None, payload: dict | None = None, delay_s: float = 0, idempotency_key: str | None = None) -> Job | None:
    if idempotency_key:
        existing = db.scalar(select(Job).where(Job.idempotency_key == idempotency_key))
        if existing is not None:
            return existing
    job = Job(
        kind=kind,
        ref_id=ref_id,
        workspace_id=workspace_id,
        payload=payload or {},
        run_after=utcnow() + timedelta(seconds=delay_s),
        max_attempts=get_settings().job_max_attempts,
        idempotency_key=idempotency_key,
    )
    db.add(job)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return None
    return job


def _claim(db: Session) -> Job | None:
    now = utcnow()
    q = (
        select(Job)
        .where(Job.status == "queued", Job.run_after <= now)
        .order_by(Job.run_after)
        .limit(1)
    )
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        q = q.with_for_update(skip_locked=True)
    job = db.scalars(q).first()
    if job is None:
        return None
    res = db.execute(
        update(Job)
        .where(Job.id == job.id, Job.status == "queued")
        .values(status="running", locked_at=now, locked_by=WORKER_ID, attempts=Job.attempts + 1)
    )
    db.commit()
    if res.rowcount != 1:  # someone else got it
        return None
    db.refresh(job)
    return job


def recover_stale(db: Session) -> int:
    """Requeue jobs whose worker died mid-run (crash recovery / resume)."""
    cutoff = utcnow() - STALE_LOCK
    res = db.execute(update(Job).where(Job.status == "running", Job.locked_at < cutoff).values(status="queued", locked_by=""))
    db.commit()
    return res.rowcount or 0


def run_one(db: Session | None = None) -> bool:
    """Claim and run a single job. Returns False when the queue is empty."""
    own = db is None
    db = db or SessionLocal()
    try:
        job = _claim(db)
        if job is None:
            return False
        fn = HANDLERS.get(job.kind)
        try:
            if fn is None:
                raise RuntimeError(f"no handler for job kind '{job.kind}'")
            fn(db, job)
            db.commit()
            job.status = "done"
            job.last_error = ""
            db.commit()
        except Retry as r:
            db.rollback()
            job = db.get(Job, job.id)
            assert job is not None
            job.status = "queued"
            job.attempts = max(0, job.attempts - 1)
            job.run_after = utcnow() + timedelta(seconds=r.delay_s)
            db.commit()
        except Exception as e:
            db.rollback()
            job = db.get(Job, job.id)
            assert job is not None
            job.last_error = "".join(traceback.format_exception_only(type(e), e))[-2000:]
            if job.attempts >= job.max_attempts:
                job.status = "dead"  # dead-letter queue — no infinite retry
                log.error("job %s (%s) dead-lettered: %s", job.id, job.kind, e)
            else:
                job.status = "queued"
                job.run_after = utcnow() + timedelta(seconds=min(300, 2**job.attempts))
            db.commit()
        return True
    finally:
        if own:
            db.close()


def run_pending(max_jobs: int = 500, include_delayed: bool = False) -> int:
    """Drain the queue synchronously (tests, CLI). ``include_delayed`` fast-forwards backoff."""
    n = 0
    while n < max_jobs:
        if include_delayed:
            with SessionLocal() as db:
                db.execute(update(Job).where(Job.status == "queued").values(run_after=utcnow()))
                db.commit()
        if not run_one():
            break
        n += 1
    return n
