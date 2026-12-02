"""Products, playbooks, intake, Nexus Pulse, incidents, weekly report, kill switch and event feed."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from nexus import audit
from nexus.api import serial
from nexus.core.missions import create_mission
from nexus.core.schemas import ENGINES
from nexus.deps import Ctx, ctx
from nexus.models import AuditEvent
from nexus.security import action_limiter
from nexus.services import insights, products

router = APIRouter(tags=["insights"])

# Section 22 event bus: domain events are the PascalCase audit actions.
DOMAIN_EVENTS = [
    "MissionCreated", "PlanApproved", "TaskAssigned", "TaskStarted", "ArtifactCreated", "ValidationFailed",
    "ApprovalRequested", "ApprovalGranted", "WorkflowTriggered", "CostLimitReached", "MissionCompleted",
]


# ------------------------------------------------------------------ section 10: product engines
@router.get("/products")
def list_products(c: Ctx = Depends(ctx)):
    return {"items": [products.public_product(p) for p in products.PRODUCTS]}


@router.get("/products/{key}")
def get_product(key: str, c: Ctx = Depends(ctx)):
    p = products.PRODUCT_BY_KEY.get(key)
    if p is None:
        raise HTTPException(404, "unknown product")
    return products.public_product(p)


class LaunchIn(BaseModel):
    inputs: dict[str, str] = Field(default_factory=dict)
    budget_limit_usd: float | None = Field(default=None, ge=0, le=500)
    priority: str = Field(default="normal", pattern="^(low|normal|high|urgent)$")


@router.post("/products/{key}/launch", status_code=201)
def launch_product(key: str, body: LaunchIn, c: Ctx = Depends(ctx)):
    c.require("operator")
    if not action_limiter.allow(f"mission:{c.ws_id}"):
        raise HTTPException(429, "rate limit")
    spec = products.build_product_mission(key, body.inputs)
    budget = body.budget_limit_usd if body.budget_limit_usd is not None else float(c.workspace.settings.get("default_mission_budget_usd", 2.0))
    m = create_mission(
        c.db, workspace_id=c.ws_id, owner_id=c.user.id, priority=body.priority, budget_limit_usd=budget,
        auto_approve_plan=bool(c.workspace.settings.get("auto_approve_internal_plans")), actor=c.actor, **spec,
    )
    out = serial.mission(m, full=True)
    c.db.commit()
    return out


# ------------------------------------------------------------------ section 31: playbooks + section 30: intake
@router.get("/playbooks")
def list_playbooks(c: Ctx = Depends(ctx)):
    return {"items": products.PLAYBOOKS}


class IntakeIn(BaseModel):
    text: str = Field(min_length=5, max_length=8000)


@router.post("/intake")
def intake(body: IntakeIn, c: Ctx = Depends(ctx)):
    c.require("operator")
    out = products.intake(body.text)
    if out["draft"]["engine"] not in ENGINES:
        out["draft"]["engine"] = "core"
    return out


# ------------------------------------------------------------------ sections 25, 26, 31, 41
@router.get("/metrics/kpis")
def kpis(c: Ctx = Depends(ctx), days: int = Query(30, ge=1, le=365)):
    return insights.kpis(c.db, c.workspace, days)


@router.get("/metrics/observability")
def observability(c: Ctx = Depends(ctx), days: int = Query(7, ge=1, le=90)):
    return insights.observability(c.db, c.workspace, days)


@router.get("/incidents")
def incidents(c: Ctx = Depends(ctx)):
    return {"items": insights.incidents(c.db, c.workspace)}


@router.get("/reports/weekly")
def weekly(c: Ctx = Depends(ctx), days: int = Query(7, ge=1, le=90)):
    return insights.weekly_report(c.db, c.workspace, days)


@router.post("/reports/weekly/save", status_code=201)
def save_weekly(c: Ctx = Depends(ctx), days: int = Query(7, ge=1, le=90)):
    """Store the report as an artifact so it is versioned and can be saved to the vault."""
    from nexus.models import Artifact

    c.require("operator")
    r = insights.weekly_report(c.db, c.workspace, days)
    a = Artifact(workspace_id=c.ws_id, kind="ops_report", title=f"סיכום תפעולי — {r['generated_at'][:10]}", content=r["markdown"], data={k: v for k, v in r.items() if k != "markdown"}, created_by=c.actor)
    c.db.add(a)
    c.db.flush()
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="ArtifactCreated", object_type="artifact", object_id=a.id, meta={"kind": "ops_report"})
    c.db.commit()
    return serial.artifact(a)


# ------------------------------------------------------------------ section 26: kill switch
class KillSwitchIn(BaseModel):
    all: bool = False
    engines: list[str] = Field(default_factory=list, max_length=10)
    workflows: bool = False
    reason: str = Field(default="", max_length=500)


@router.get("/kill-switch")
def get_kill_switch(c: Ctx = Depends(ctx)):
    return insights.kill_switch_state(c.workspace)


@router.put("/kill-switch")
def set_kill_switch(body: KillSwitchIn, c: Ctx = Depends(ctx)):
    c.require("admin")
    bad = [e for e in body.engines if e not in ENGINES]
    if bad:
        raise HTTPException(422, f"unknown engines: {bad}")
    state = {"all": body.all, "engines": sorted(set(body.engines)), "workflows": body.workflows}
    c.workspace.settings = {**c.workspace.settings, "kill_switch": state}
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="killswitch.changed", object_type="workspace", object_id=c.ws_id, meta={**state, "reason": body.reason})
    if body.all or body.engines or body.workflows:
        audit.notify(c.db, c.ws_id, "killswitch", "מתג חירום הופעל", body.reason or "פעילות AI נעצרה חלקית או מלאה", "danger", "/pulse")
    c.db.commit()
    return insights.kill_switch_state(c.workspace)


# ------------------------------------------------------------------ section 22: event feed
@router.get("/events")
def events(c: Ctx = Depends(ctx), after: datetime | None = None, types: str | None = None, limit: int = Query(100, ge=1, le=500)):
    """Domain events in the section 22 envelope. Poll with ``after`` = last timestamp; consumers must be idempotent on event_id."""
    wanted = [t for t in (types.split(",") if types else DOMAIN_EVENTS) if t in DOMAIN_EVENTS]
    q = select(AuditEvent).where(AuditEvent.workspace_id == c.ws_id, AuditEvent.action.in_(wanted))
    if after:
        q = q.where(AuditEvent.timestamp > after.replace(tzinfo=None))
    rows = c.db.scalars(q.order_by(AuditEvent.timestamp.asc()).limit(limit)).all()
    return {
        "items": [
            {
                "event_id": e.id,
                "type": e.action,
                "workspace_id": e.workspace_id,
                "timestamp": serial.iso(e.timestamp),
                "actor": e.actor,
                "object_ref": {"type": e.object_type, "id": e.object_id},
                "schema_version": e.schema_version,
                "trace_id": e.trace_id,
                "data": e.meta,
            }
            for e in rows
        ],
        "types": DOMAIN_EVENTS,
    }
