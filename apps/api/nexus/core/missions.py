"""Mission lifecycle — sections 03 and 18.

Received → Planning → Awaiting Approval (plan) → Delegated → Running → Validation → Review → Completed
Stop states: Failed, Cancelled, Blocked, Paused, Expired. Every transition is written to the audit log.
"""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from nexus import audit
from nexus.config import get_settings
from nexus.db import utcnow
from nexus.models import Mission

ACTIVE = {"received", "planning", "delegated", "running", "validation"}
TERMINAL = {"completed", "failed", "cancelled", "expired"}

TRANSITIONS: dict[str, set[str]] = {
    "received": {"planning", "cancelled", "failed"},
    "planning": {"awaiting_approval", "delegated", "blocked", "failed", "cancelled", "paused"},
    "awaiting_approval": {"delegated", "planning", "cancelled", "expired", "review", "completed"},
    "delegated": {"running", "paused", "cancelled", "blocked", "failed"},
    "running": {"running", "validation", "paused", "cancelled", "blocked", "failed", "expired", "awaiting_approval"},
    "validation": {"review", "completed", "failed", "blocked", "cancelled"},
    "review": {"completed", "planning", "cancelled"},
    "paused": {"delegated", "running", "planning", "cancelled"},
    "blocked": {"delegated", "planning", "cancelled", "failed"},
    "failed": {"delegated", "cancelled"},  # resume
    "completed": set(),
    "cancelled": set(),
    "expired": {"delegated"},
}


class InvalidTransition(HTTPException):
    def __init__(self, frm: str, to: str):
        super().__init__(409, f"invalid mission transition {frm} → {to}")


def transition(db: Session, mission: Mission, to: str, *, actor: str, reason: str = "") -> None:
    frm = mission.status
    if to not in TRANSITIONS.get(frm, set()):
        raise InvalidTransition(frm, to)
    mission.status = to
    mission.status_reason = reason
    mission.updated_at = utcnow()
    if to == "running" and mission.started_at is None:
        mission.started_at = utcnow()
    if to in TERMINAL:
        mission.completed_at = utcnow()
    audit.record(db, workspace_id=mission.workspace_id, actor=actor, action="mission.status", object_type="mission", object_id=mission.id, meta={"from": frm, "to": to, "reason": reason})
    db.flush()


def next_number(db: Session, workspace_id: str) -> int:
    current = db.scalar(select(func.max(Mission.number)).where(Mission.workspace_id == workspace_id))
    return (current or 1000) + 1


def create_mission(
    db: Session,
    *,
    workspace_id: str,
    owner_id: str,
    title: str,
    objective: str,
    engine: str = "core",
    scope: str = "",
    constraints: list[str] | None = None,
    priority: str = "normal",
    budget_limit_usd: float | None = None,
    time_limit_s: int = 3600,
    success_criteria: list[str] | None = None,
    deliverables: list[str] | None = None,
    autonomy_level: int = 1,
    auto_approve_plan: bool = False,
    source: str = "user",
    actor: str,
) -> Mission:
    s = get_settings()
    m = Mission(
        workspace_id=workspace_id,
        number=next_number(db, workspace_id),
        title=title.strip()[:300],
        objective=objective.strip(),
        engine=engine,
        scope=scope,
        constraints=constraints or [],
        priority=priority,
        owner_id=owner_id,
        budget_limit_usd=budget_limit_usd if budget_limit_usd is not None else s.default_mission_budget_usd,
        time_limit_s=time_limit_s,
        max_steps=s.default_max_steps,
        success_criteria=success_criteria or [],
        deliverables=deliverables or [],
        autonomy_level=autonomy_level,
        approval_required=not auto_approve_plan,
        source=source,
    )
    db.add(m)
    db.flush()
    audit.record(db, workspace_id=workspace_id, actor=actor, action="MissionCreated", object_type="mission", object_id=m.id, meta={"title": m.title, "engine": engine, "budget": m.budget_limit_usd})
    from nexus.core import jobs

    jobs.enqueue(db, "plan_mission", m.id, workspace_id=workspace_id, idempotency_key=f"plan:{m.id}:1")
    return m


def is_expired(m: Mission) -> bool:
    if m.started_at is None:
        return False
    return (utcnow() - m.started_at).total_seconds() > m.time_limit_s
