from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from nexus import audit
from nexus.api import serial
from nexus.core import jobs, orchestrator
from nexus.core.missions import create_mission, transition
from nexus.core.schemas import ENGINES
from nexus.deps import Ctx, ctx
from nexus.models import (
    Approval,
    Artifact,
    AuditEvent,
    IdempotencyRecord,
    Mission,
    Task,
    UsageEvent,
)
from nexus.security import action_limiter

router = APIRouter(tags=["missions"])


class MissionIn(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    objective: str = Field(min_length=5, max_length=8000)
    engine: str = "core"
    scope: str = Field(default="", max_length=4000)
    constraints: list[str] = Field(default_factory=list, max_length=20)
    success_criteria: list[str] = Field(default_factory=list, max_length=20)
    deliverables: list[str] = Field(default_factory=list, max_length=20)
    priority: str = Field(default="normal", pattern="^(low|normal|high|urgent)$")
    budget_limit_usd: float | None = Field(default=None, ge=0, le=500)
    time_limit_s: int = Field(default=3600, ge=60, le=7 * 24 * 3600)


@router.post("/missions", status_code=201)
def create(body: MissionIn, c: Ctx = Depends(ctx), idempotency_key: str | None = Header(default=None)):
    c.require("operator")
    if not action_limiter.allow(f"mission:{c.ws_id}"):
        raise HTTPException(429, "rate limit")
    if body.engine not in ENGINES:
        raise HTTPException(422, f"engine must be one of {ENGINES}")
    if idempotency_key:
        prior = c.db.scalar(select(IdempotencyRecord).where(IdempotencyRecord.workspace_id == c.ws_id, IdempotencyRecord.key == idempotency_key))
        if prior:
            return prior.response
    default_budget = float(c.workspace.settings.get("default_mission_budget_usd", 2.0))
    m = create_mission(
        c.db,
        workspace_id=c.ws_id,
        owner_id=c.user.id,
        title=body.title,
        objective=body.objective,
        engine=body.engine,
        scope=body.scope,
        constraints=body.constraints,
        success_criteria=body.success_criteria,
        deliverables=body.deliverables,
        priority=body.priority,
        budget_limit_usd=body.budget_limit_usd if body.budget_limit_usd is not None else default_budget,
        time_limit_s=body.time_limit_s,
        auto_approve_plan=bool(c.workspace.settings.get("auto_approve_internal_plans")),
        actor=c.actor,
    )
    out = serial.mission(m, full=True)
    if idempotency_key:
        c.db.add(IdempotencyRecord(workspace_id=c.ws_id, key=idempotency_key, endpoint="POST /missions", response=out))
    c.db.commit()
    return out


@router.get("/missions")
def list_missions(
    c: Ctx = Depends(ctx),
    status: str | None = None,
    engine: str | None = None,
    q: str | None = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
):
    query = c.scoped(Mission)
    if status:
        query = query.where(Mission.status.in_(status.split(",")))
    if engine:
        query = query.where(Mission.engine == engine)
    if q:
        query = query.where(or_(Mission.title.ilike(f"%{q}%"), Mission.objective.ilike(f"%{q}%")))
    total = c.db.scalar(select(func.count()).select_from(query.subquery()))
    rows = c.db.scalars(query.order_by(Mission.created_at.desc()).limit(limit).offset(offset)).all()
    return {"items": [serial.mission(m) for m in rows], "total": total, "limit": limit, "offset": offset}


@router.get("/missions/{mission_id}")
def get_mission(mission_id: str, c: Ctx = Depends(ctx)):
    m = c.get(Mission, mission_id)
    tasks = c.db.scalars(select(Task).where(Task.mission_id == m.id).order_by(Task.seq)).all()
    arts = c.db.scalars(select(Artifact).where(Artifact.mission_id == m.id).order_by(Artifact.created_at)).all()
    apps = c.db.scalars(select(Approval).where(Approval.mission_id == m.id).order_by(Approval.created_at.desc())).all()
    timeline = c.db.scalars(
        select(AuditEvent).where(AuditEvent.workspace_id == c.ws_id, AuditEvent.object_id.in_([m.id, *[t.id for t in tasks], *[a.id for a in arts]])).order_by(AuditEvent.timestamp)
    ).all()
    return {
        "mission": serial.mission(m, full=True),
        "tasks": [serial.task(t) for t in tasks],
        "artifacts": [serial.artifact(a, full=False) for a in arts],
        "approvals": [serial.approval(a) for a in apps],
        "timeline": [serial.audit_event(e) for e in timeline],
    }


def _control(mission_id: str, c: Ctx, action: str):
    c.require("operator")
    m = c.get(Mission, mission_id)
    extra: dict = {}
    if action == "pause":
        orchestrator.pause(c.db, m, c.actor)
    elif action == "resume":
        orchestrator.resume(c.db, m, c.actor)
    elif action == "cancel":
        extra = orchestrator.cancel(c.db, m, c.actor)
    elif action == "plan":
        if m.status not in ("received", "review", "blocked", "paused", "failed", "awaiting_approval"):
            raise HTTPException(409, f"cannot replan a mission in status '{m.status}'")
        for a in c.db.scalars(select(Approval).where(Approval.mission_id == m.id, Approval.status == "pending", Approval.kind == "plan")):
            a.status = "cancelled"
        if m.status != "received":
            transition(c.db, m, "planning", actor=c.actor, reason="replan requested")
        jobs.enqueue(c.db, "plan_mission", m.id, workspace_id=c.ws_id)
    elif action == "close":
        if m.status != "review":
            raise HTTPException(409, "only missions in review can be closed")
        transition(c.db, m, "completed", actor=c.actor, reason="closed after review")
        audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="MissionCompleted", object_type="mission", object_id=m.id, meta={"title": m.title, "reviewed": True})
    c.db.commit()
    return {"mission": serial.mission(m, full=True), **extra}


@router.post("/missions/{mission_id}/pause")
def pause(mission_id: str, c: Ctx = Depends(ctx)):
    return _control(mission_id, c, "pause")


@router.post("/missions/{mission_id}/resume")
def resume(mission_id: str, c: Ctx = Depends(ctx)):
    return _control(mission_id, c, "resume")


@router.post("/missions/{mission_id}/cancel")
def cancel(mission_id: str, c: Ctx = Depends(ctx)):
    return _control(mission_id, c, "cancel")


@router.post("/missions/{mission_id}/plan")
def replan(mission_id: str, c: Ctx = Depends(ctx)):
    return _control(mission_id, c, "plan")


@router.post("/missions/{mission_id}/close")
def close(mission_id: str, c: Ctx = Depends(ctx)):
    return _control(mission_id, c, "close")


@router.get("/tasks")
def list_tasks(mission_id: str, c: Ctx = Depends(ctx)):
    m = c.get(Mission, mission_id)
    return {"items": [serial.task(t) for t in c.db.scalars(select(Task).where(Task.mission_id == m.id).order_by(Task.seq))]}


@router.get("/missions/{mission_id}/audit-report")
def audit_report(mission_id: str, c: Ctx = Depends(ctx), format: str = "json"):
    """Export a full audit report for a mission (user story: 'I can export an audit report')."""
    m = c.get(Mission, mission_id)
    detail = get_mission(mission_id, c)
    usage = c.db.scalars(select(UsageEvent).where(UsageEvent.mission_id == m.id).order_by(UsageEvent.created_at)).all()
    detail["usage"] = [{"model": u.model, "agent": u.agent_key, "input_tokens": u.input_tokens, "output_tokens": u.output_tokens, "cost_usd": u.cost_usd, "at": serial.iso(u.created_at)} for u in usage]
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="mission.audit_exported", object_type="mission", object_id=m.id)
    c.db.commit()
    if format == "md":
        lines = [f"# Audit report — Mission #{m.number}: {m.title}", "", f"Status: {m.status} · Spent ${m.spent_usd:.4f} / ${m.budget_limit_usd:.2f}", "", "## Timeline"]
        lines += [f"- {e['timestamp']} · {e['actor']} · {e['action']} · {e['metadata']}" for e in detail["timeline"]]
        lines += ["", "## Model usage"] + [f"- {u['at']} · {u['agent']} · {u['model']} · in {u['input_tokens']} / out {u['output_tokens']} · ${u['cost_usd']:.5f}" for u in detail["usage"]]
        lines += ["", "## Approvals"] + [f"- {a['title']} · {a['status']} · hash {a['action_hash'][:12]}…" for a in detail["approvals"]]
        return PlainTextResponse("\n".join(lines), media_type="text/markdown; charset=utf-8")
    return detail
