from __future__ import annotations

import csv
import io
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select

from nexus import audit
from nexus.api import serial
from nexus.core import approvals as policy
from nexus.core.budget import month_spend, usage_summary
from nexus.db import utcnow
from nexus.deps import Ctx, ctx
from nexus.engines.registry import ENGINES, ROLES
from nexus.integrations import service as integrations
from nexus.integrations.connectors import CONNECTORS, ConnectorError
from nexus.llm.provider import provider_status
from nexus.models import (
    Agent,
    Approval,
    Artifact,
    AuditEvent,
    Integration,
    Membership,
    Mission,
    Notification,
    Opportunity,
    User,
    Workflow,
    WorkflowRun,
)
from nexus.services import autoflow

router = APIRouter(tags=["operations"])


# ------------------------------------------------------------------ dashboard
@router.get("/dashboard")
def dashboard(c: Ctx = Depends(ctx)):
    db, ws = c.db, c.ws_id
    count = lambda q: db.scalar(select(func.count()).select_from(q.subquery())) or 0  # noqa: E731
    active = count(c.scoped(Mission).where(Mission.status.in_(["received", "planning", "delegated", "running", "validation"])))
    pending = count(c.scoped(Approval).where(Approval.status == "pending"))
    opps = count(c.scoped(Opportunity))
    high = count(c.scoped(Opportunity).where(Opportunity.total_score >= 75))
    spent = month_spend(db, ws)
    since = utcnow() - timedelta(days=6)
    daily = db.execute(
        select(func.date(Mission.created_at), func.count()).where(Mission.workspace_id == ws, Mission.created_at >= since.replace(hour=0, minute=0)).group_by(func.date(Mission.created_at))
    ).all()
    by_day = {str(d): n for d, n in daily}
    activity = [{"day": (since + timedelta(days=i)).strftime("%Y-%m-%d"), "missions": by_day.get((since + timedelta(days=i)).strftime("%Y-%m-%d"), 0)} for i in range(7)]
    # Two grouped queries instead of two per engine.
    running_by = dict(
        db.execute(
            select(Mission.engine, func.count()).where(Mission.workspace_id == ws, Mission.status.in_(["running", "delegated", "validation", "planning"])).group_by(Mission.engine)
        ).all()
    )
    failed_by = dict(
        db.execute(
            select(Mission.engine, func.count())
            .where(Mission.workspace_id == ws, Mission.status == "failed", Mission.updated_at >= utcnow() - timedelta(days=1))
            .group_by(Mission.engine)
        ).all()
    )
    pulse = []
    for key, meta in ENGINES.items():
        if key == "core":
            continue
        running, failed = running_by.get(key, 0), failed_by.get(key, 0)
        pulse.append({"engine": key, "name": meta["name"], "he": meta["he"], "running": running, "health": "degraded" if failed else ("active" if running else "idle")})
    recent = db.scalars(c.scoped(Mission).order_by(Mission.updated_at.desc()).limit(6)).all()
    arts = db.scalars(c.scoped(Artifact).order_by(Artifact.created_at.desc()).limit(5)).all()
    feed = db.scalars(select(AuditEvent).where(AuditEvent.workspace_id == ws).order_by(AuditEvent.timestamp.desc()).limit(10)).all()
    alerts = db.scalars(c.scoped(Notification).where(Notification.read_state.is_(False), Notification.severity.in_(["warning", "danger"])).order_by(Notification.created_at.desc()).limit(5)).all()
    approvals_q = db.scalars(c.scoped(Approval).where(Approval.status == "pending").order_by(Approval.created_at.desc()).limit(5)).all()
    return {
        "kpis": {
            "active_missions": active,
            "pending_approvals": pending,
            "opportunities": opps,
            "high_potential": high,
            "budget_used_pct": round(100 * spent / c.workspace.monthly_budget_usd, 1) if c.workspace.monthly_budget_usd else 0,
            "month_spend_usd": round(spent, 4),
            "monthly_budget_usd": c.workspace.monthly_budget_usd,
        },
        "activity": activity,
        "pulse": pulse,
        "recent_missions": [serial.mission(m) for m in recent],
        "recent_artifacts": [serial.artifact(a, full=False) for a in arts],
        "audit_feed": [serial.audit_event(e) for e in feed],
        "alerts": [serial.notification(n) for n in alerts],
        "approval_queue": [serial.approval(a) for a in approvals_q],
        "ai": provider_status(),
    }


# ------------------------------------------------------------------ engines & playbooks
PLAYBOOKS = [
    ("research_new_domain", "intelligence", "תחקור תחום חדש שיכול להניב הכנסה והצג רק רעיונות עם ראיות."),
    ("find_20_problems", "opportunity", "תמצא 20 בעיות אמיתיות שעסקים מוכנים לשלם כדי לפתור. דרג ותבחר 3 לבדיקה."),
    ("plan_mvp", "software", "נתח את הפרויקט, בנה תוכנית MVP, כתוב דרישות, הצג סיכונים והמתן לאישור לפני תחילת שינוי בקוד."),
    ("audit_expenses", "business", "בדוק את ההוצאות שהעליתי, חפש חריגות ואל תסיק מסקנות בלי להציג את הנתונים."),
    ("compare_suppliers", "business", "השווה ספקים לפי מחיר, איכות, זמינות, אחריות וסיכון."),
    ("defensive_review", "cyber", "בדוק את מערכת האפליקציה שלי מבחינה הגנתית, רק בסביבה המורשית, ותן remediation plan."),
    ("budget_simulation", "simulation", "הרץ סימולציה לתקציב של ₪1,000 בשלושה תרחישים והציג הנחות."),
    ("weekly_summary", "core", "תן לי סיכום שבועי: מה הושלם, מה נתקע, מה למדנו, מה העלות ומה מומלץ."),
]


@router.get("/engines")
def engines(c: Ctx = Depends(ctx)):
    out = []
    for key, meta in ENGINES.items():
        roles = [r for r in ROLES.values() if r["engine"] == key]
        n_missions = c.db.scalar(select(func.count()).select_from(c.scoped(Mission).where(Mission.engine == key).subquery())) or 0
        out.append({"key": key, **meta, "roles": roles, "missions": n_missions})
    return {"items": out, "playbooks": [{"key": k, "engine": e, "command": t} for k, e, t in PLAYBOOKS]}


# ------------------------------------------------------------------ software factory release gate
class ReleaseIn(BaseModel):
    version: str = Field(min_length=1, max_length=50)
    environment: str = Field(pattern="^(staging|production)$")
    notes: str = Field(default="", max_length=10000)
    rollback_plan: str = Field(min_length=5, max_length=5000)
    mission_id: str | None = None


@router.post("/software/releases", status_code=201)
def request_release(body: ReleaseIn, c: Ctx = Depends(ctx)):
    """No deploy without approval. Production requires an authorized (admin+) approver."""
    c.require("operator")
    if body.mission_id:
        c.get(Mission, body.mission_id)
    payload = body.model_dump()
    a = policy.request_approval(
        c.db, workspace_id=c.ws_id, kind="deployment", title=f"Release {body.version} → {body.environment}", payload=payload,
        risk="high" if body.environment == "production" else "medium", requested_by=c.actor, mission_id=body.mission_id,
        impact=f"Deployment to {body.environment}", reason=body.notes[:500], autonomy_level=4 if body.environment == "production" else 2,
    )
    if body.environment == "staging":
        a.min_role = "operator"
    c.db.commit()
    return serial.approval(a)


# ------------------------------------------------------------------ cyber defense
class RiskIn(BaseModel):
    title: str = Field(max_length=300)
    impact: int = Field(ge=1, le=5)
    likelihood: int = Field(ge=1, le=5)
    exposure: int = Field(ge=1, le=5)
    asset_criticality: int = Field(ge=1, le=5)
    confidence: int = Field(ge=1, le=5)
    mitigations: int = Field(default=0, ge=0, le=5)


@router.post("/cyber/risk-score")
def risk_score(body: RiskIn):
    """Section 07: risk from Impact, Likelihood, Exposure, Asset Criticality, Confidence and Mitigations — not from a single scanner rating."""
    raw = body.impact * body.likelihood * (body.exposure + body.asset_criticality) / 2  # 1..125 → normalize
    adjusted = raw * (0.6 + 0.1 * body.confidence) * (1 - 0.12 * body.mitigations)
    score = round(min(100, adjusted / 125 * 100), 1)
    severity = "critical" if score >= 70 else "high" if score >= 45 else "medium" if score >= 20 else "low"
    return {"title": body.title, "score": score, "severity": severity, "inputs": body.model_dump(), "note": "Defensive prioritization only; validate findings before remediation."}


# ------------------------------------------------------------------ workflows
class WorkflowPatch(BaseModel):
    config: dict | None = None
    trigger: dict | None = None
    policy: dict | None = None


@router.get("/workflows")
def workflows(c: Ctx = Depends(ctx)):
    if autoflow.ensure_workflows(c.db, c.ws_id):
        c.db.commit()
    return {"items": [serial.workflow(w) for w in c.db.scalars(c.scoped(Workflow).order_by(Workflow.name))]}


@router.patch("/workflows/{wf_id}")
def patch_workflow(wf_id: str, body: WorkflowPatch, c: Ctx = Depends(ctx)):
    c.require("admin")
    wf = c.get(Workflow, wf_id)
    if body.config is not None:
        wf.config = {**wf.config, **{k: v for k, v in body.config.items() if not k.startswith("_")}}
    if body.trigger is not None:
        wf.trigger = {**wf.trigger, **body.trigger}
    if body.policy is not None:
        merged = {**wf.policy, **body.policy}
        merged["max_retries"] = min(5, int(merged.get("max_retries", 1)))
        wf.policy = merged
    wf.verified = False  # any change requires a new test run
    if wf.status in ("enabled", "tested"):
        wf.status = "draft"
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="workflow.updated", object_type="workflow", object_id=wf.id, meta=body.model_dump(exclude_none=True))
    c.db.commit()
    return serial.workflow(wf)


@router.post("/workflows/{wf_id}/test")
def test_workflow(wf_id: str, c: Ctx = Depends(ctx)):
    c.require("operator")
    wf = c.get(Workflow, wf_id)
    errors = autoflow.validate_config(wf)
    if errors:
        raise HTTPException(422, "; ".join(errors))
    run = autoflow.start_run(c.db, wf, mode="test", actor=c.actor)
    c.db.commit()
    return serial.workflow_run(run)


@router.post("/workflows/{wf_id}/run")
def run_workflow(wf_id: str, c: Ctx = Depends(ctx)):
    c.require("operator")
    wf = c.get(Workflow, wf_id)
    run = autoflow.start_run(c.db, wf, mode="live", actor=c.actor)
    c.db.commit()
    return serial.workflow_run(run)


@router.post("/workflows/{wf_id}/enable")
def enable_workflow(wf_id: str, c: Ctx = Depends(ctx)):
    c.require("admin")
    wf = c.get(Workflow, wf_id)
    autoflow.enable(c.db, wf, c.actor)
    c.db.commit()
    return serial.workflow(wf)


@router.post("/workflows/{wf_id}/disable")
def disable_workflow(wf_id: str, c: Ctx = Depends(ctx)):
    c.require("operator")
    wf = c.get(Workflow, wf_id)
    wf.status = "disabled"
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="workflow.disabled", object_type="workflow", object_id=wf.id)
    c.db.commit()
    return serial.workflow(wf)


@router.get("/workflows/{wf_id}/runs")
def workflow_runs(wf_id: str, c: Ctx = Depends(ctx)):
    wf = c.get(Workflow, wf_id)
    rows = c.db.scalars(select(WorkflowRun).where(WorkflowRun.workflow_id == wf.id).order_by(WorkflowRun.started_at.desc()).limit(50)).all()
    return {"items": [serial.workflow_run(r) for r in rows]}


# ------------------------------------------------------------------ usage, costs, audit
@router.get("/usage/costs")
def costs(c: Ctx = Depends(ctx), days: int = 30):
    summary = usage_summary(c.db, c.ws_id, days=min(max(days, 1), 365))
    titles = dict(c.db.execute(select(Mission.id, Mission.title).where(Mission.workspace_id == c.ws_id, Mission.id.in_(list(summary["by_mission"]) or ["-"]))).all())
    summary["by_mission"] = [{"mission_id": k, "title": titles.get(k, k), "cost_usd": v} for k, v in sorted(summary["by_mission"].items(), key=lambda x: -x[1])][:20]
    summary["month_spend_usd"] = round(month_spend(c.db, c.ws_id), 4)
    summary["monthly_budget_usd"] = c.workspace.monthly_budget_usd
    return summary


@router.get("/audit/events")
def audit_events(c: Ctx = Depends(ctx), action: str | None = None, object_id: str | None = None, actor: str | None = None, limit: int = 100, offset: int = 0):
    q = select(AuditEvent).where(AuditEvent.workspace_id == c.ws_id)
    if action:
        q = q.where(AuditEvent.action.in_(action.split(",")))
    if object_id:
        q = q.where(AuditEvent.object_id == object_id)
    if actor:
        q = q.where(AuditEvent.actor.ilike(f"%{actor}%"))
    total = c.db.scalar(select(func.count()).select_from(q.subquery()))
    rows = c.db.scalars(q.order_by(AuditEvent.timestamp.desc()).limit(min(limit, 500)).offset(offset)).all()
    return {"items": [serial.audit_event(e) for e in rows], "total": total}


@router.get("/audit/export")
def audit_export(c: Ctx = Depends(ctx)):
    c.require("admin")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["timestamp", "actor", "action", "object_type", "object_id", "trace_id", "metadata"])
    for e in c.db.scalars(select(AuditEvent).where(AuditEvent.workspace_id == c.ws_id).order_by(AuditEvent.timestamp)):
        w.writerow([serial.iso(e.timestamp), e.actor, e.action, e.object_type, e.object_id, e.trace_id, e.meta])
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="audit.exported", object_type="workspace", object_id=c.ws_id)
    c.db.commit()
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=audit.csv"})


# ------------------------------------------------------------------ notifications
@router.get("/notifications")
def notifications(c: Ctx = Depends(ctx), unread: bool = False):
    q = c.scoped(Notification).where((Notification.user_id.is_(None)) | (Notification.user_id == c.user.id))
    if unread:
        q = q.where(Notification.read_state.is_(False))
    rows = c.db.scalars(q.order_by(Notification.created_at.desc()).limit(100)).all()
    unread_n = c.db.scalar(select(func.count()).select_from(c.scoped(Notification).where(Notification.read_state.is_(False)).subquery()))
    return {"items": [serial.notification(n) for n in rows], "unread": unread_n}


@router.post("/notifications/read-all")
def read_all(c: Ctx = Depends(ctx)):
    for n in c.db.scalars(c.scoped(Notification).where(Notification.read_state.is_(False))):
        n.read_state = True
    c.db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ integrations
def _integration_out(c: Ctx, i: Integration) -> dict:
    conn = CONNECTORS.get(i.provider)
    out = serial.integration(i)
    out["adapter"] = conn.public() if conn else None
    out["has_credential"] = bool(conn and conn.public()["secret_present"]) if conn else (i.provider == "anthropic" and provider_status()["live"])
    out["config"] = integrations.config(c.workspace, i.provider) if conn else {}
    return out


@router.get("/integrations")
def list_integrations(c: Ctx = Depends(ctx)):
    integrations.ensure_registry(c.db, c.ws_id)
    rows = c.db.scalars(c.scoped(Integration).order_by(Integration.category, Integration.provider)).all()
    ai = provider_status()
    for i in rows:
        if i.provider == "anthropic":
            i.status = "connected" if ai["live"] else "not_connected"
    c.db.commit()
    return {"items": [_integration_out(c, i) for i in rows]}


@router.post("/integrations/{integration_id}/test")
def test_integration(integration_id: str, c: Ctx = Depends(ctx)):
    c.require("admin")
    i = c.get(Integration, integration_id)
    if i.provider == "anthropic":
        i.last_test = utcnow()
        ok = provider_status()["live"]
        detail: dict = {}
        if ok:
            from nexus.llm.anthropic_provider import AnthropicProvider
            from nexus.llm.provider import LLMError

            try:
                detail = AnthropicProvider.shared().ping()  # a real request, not just "a key is set"
            except LLMError as e:
                ok, detail = False, {"error": str(e)[:300]}
        i.status = "connected" if ok else ("error" if detail.get("error") else "not_connected")
        i.last_error = "" if ok else (detail.get("error") or "ANTHROPIC_API_KEY is not set on the API server")
        if ok:
            i.last_health = utcnow()
        audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="integration.tested", object_type="integration", object_id=i.id, meta={"provider": i.provider, "status": i.status, **{k: v for k, v in detail.items() if k != "error"}})
    else:
        integrations.test(c.db, c.workspace, i, c.actor)
    c.db.commit()
    return _integration_out(c, i)


class ConnectorConfigIn(BaseModel):
    values: dict[str, str | bool] = Field(default_factory=dict)


@router.patch("/integrations/{integration_id}/config")
def configure_integration(integration_id: str, body: ConnectorConfigIn, c: Ctx = Depends(ctx)):
    c.require("admin")
    i = c.get(Integration, integration_id)
    if i.provider not in CONNECTORS:
        raise HTTPException(422, "this provider has no adapter yet")
    cfg = integrations.set_config(c.workspace, i.provider, body.values)
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="integration.configured", object_type="integration", object_id=i.id, meta={"provider": i.provider, "config": cfg})
    c.db.commit()
    return _integration_out(c, i)


@router.post("/integrations/{integration_id}/disconnect")
def disconnect_integration(integration_id: str, c: Ctx = Depends(ctx)):
    c.require("admin")
    i = c.get(Integration, integration_id)
    i.status, i.disabled_at = "not_connected", utcnow()
    if i.provider in CONNECTORS:
        integrations.set_config(c.workspace, i.provider, {"notify": False})
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="integration.disconnected", object_type="integration", object_id=i.id, meta={"provider": i.provider})
    c.db.commit()
    return _integration_out(c, i)


class ActionIn(BaseModel):
    action: str = Field(max_length=40)
    title: str = Field(min_length=3, max_length=300)
    params: dict[str, str] = Field(default_factory=dict)


@router.post("/integrations/{integration_id}/actions", status_code=201)
def request_integration_action(integration_id: str, body: ActionIn, c: Ctx = Depends(ctx)):
    """Draft an outbound action. It runs only after an admin approves the exact payload."""
    c.require("operator")
    i = c.get(Integration, integration_id)
    if i.status != "connected":
        raise HTTPException(409, "connector is not connected — run a successful test first")
    params = {k: v[:20000] for k, v in body.params.items()}
    a = integrations.request_action(c.db, c.workspace, i.provider, body.action, params, title=body.title, requested_by=c.actor)
    c.db.commit()
    return serial.approval(a)


@router.post("/integrations/{integration_id}/test-notification")
def test_notification(integration_id: str, c: Ctx = Depends(ctx)):
    c.require("admin")
    i = c.get(Integration, integration_id)
    conn = CONNECTORS.get(i.provider)
    if conn is None or not conn.can_notify or i.status != "connected":
        raise HTTPException(409, "connector is not a connected notification channel")
    try:
        conn.notify(integrations.config(c.workspace, i.provider), "התראת בדיקה", "אם קיבלת את זה — ערוץ ההתראות עובד.", "/integrations")
    except ConnectorError as e:
        raise HTTPException(502, str(e)) from None
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="integration.delivered", object_type="integration", object_id=i.id, meta={"provider": i.provider, "test": True})
    c.db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ settings & members
class SettingsPatch(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    monthly_budget_usd: float | None = Field(default=None, ge=0, le=100_000)
    retention_days: int | None = Field(default=None, ge=7, le=3650)
    locale: str | None = Field(default=None, pattern="^(he|en)$")
    auto_approve_internal_plans: bool | None = None
    default_mission_budget_usd: float | None = Field(default=None, ge=0.01, le=500)
    require_mfa: bool | None = None


class MemberIn(BaseModel):
    email: EmailStr
    role: str = Field(pattern="^(admin|operator|viewer)$")


@router.get("/settings")
def get_settings_(c: Ctx = Depends(ctx)):
    members = c.db.execute(select(User.id, User.email, User.name, Membership.role, Membership.status).join(Membership, Membership.user_id == User.id).where(Membership.workspace_id == c.ws_id)).all()
    agents_enabled = c.db.scalar(select(func.count()).select_from(c.scoped(Agent).where(Agent.enabled.is_(True)).subquery()))
    ws = c.workspace
    return {
        "workspace": {"id": ws.id, "name": ws.name, "monthly_budget_usd": ws.monthly_budget_usd, "retention_days": ws.retention_days, "locale": ws.locale, "settings": ws.settings},
        "members": [{"id": m[0], "email": m[1], "name": m[2], "role": m[3], "status": m[4]} for m in members],
        "role": c.role,
        "agents_enabled": agents_enabled,
        "ai": provider_status(),
        "policies": {k: {"name": v[0], "actions": v[1], "limit": v[2]} for k, v in policy.AUTONOMY_LEVELS.items()},
    }


@router.patch("/settings")
def patch_settings(body: SettingsPatch, c: Ctx = Depends(ctx)):
    c.require("admin")
    ws = c.workspace
    data = body.model_dump(exclude_none=True)
    if "monthly_budget_usd" in data or "retention_days" in data:
        c.require("owner")
    for k in ("name", "monthly_budget_usd", "retention_days", "locale"):
        if k in data:
            setattr(ws, k, data[k])
    if "require_mfa" in data:
        from nexus import mfa

        c.require("owner")
        if data["require_mfa"] and not mfa.enabled(c.user):
            raise HTTPException(409, "turn on two-factor for your own account first")
    flags = {k: data[k] for k in ("auto_approve_internal_plans", "default_mission_budget_usd", "require_mfa") if k in data}
    if flags:
        ws.settings = {**ws.settings, **flags}
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="settings.updated", object_type="workspace", object_id=ws.id, meta=data)
    c.db.commit()
    return get_settings_(c)


@router.post("/settings/members", status_code=201)
def add_member(body: MemberIn, c: Ctx = Depends(ctx)):
    c.require("admin")
    user = c.db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None:
        raise HTTPException(404, "user must register first")
    if c.db.scalar(select(Membership).where(Membership.user_id == user.id, Membership.workspace_id == c.ws_id)):
        raise HTTPException(409, "already a member")
    from nexus import billing

    limit = billing.member_limit(c.workspace)
    if limit is not None and c.db.scalar(select(func.count()).select_from(Membership).where(Membership.workspace_id == c.ws_id)) >= limit:
        raise HTTPException(402, f"your plan allows {limit} members — upgrade in Billing")
    c.db.add(Membership(user_id=user.id, workspace_id=c.ws_id, role=body.role))
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="member.added", object_type="user", object_id=user.id, meta={"role": body.role})
    c.db.commit()
    return {"ok": True}


class MemberPatch(BaseModel):
    role: str = Field(pattern="^(owner|admin|operator|viewer)$")


@router.patch("/settings/members/{user_id}")
def change_member(user_id: str, body: MemberPatch, c: Ctx = Depends(ctx)):
    """Change a member's role. Making someone owner transfers ownership (owner only); the previous owner becomes admin."""
    c.require("admin")
    m = c.db.scalar(select(Membership).where(Membership.user_id == user_id, Membership.workspace_id == c.ws_id))
    if m is None:
        raise HTTPException(404, "not a member")
    if m.role == "owner" or body.role == "owner":
        c.require("owner")
    if m.role == "owner" and body.role != "owner":
        raise HTTPException(409, "a workspace always has an owner — make someone else owner instead")
    if body.role == "owner" and m.role != "owner":
        old = c.db.scalar(select(Membership).where(Membership.workspace_id == c.ws_id, Membership.role == "owner"))
        if old is not None:
            old.role = "admin"
        c.workspace.owner_id = user_id
    m.role = body.role
    audit.record(
        c.db,
        workspace_id=c.ws_id,
        actor=c.actor,
        action="member.role_changed",
        object_type="user",
        object_id=user_id,
        meta={"role": body.role},
    )
    c.db.commit()
    return {"ok": True}


@router.delete("/settings/members/{user_id}", status_code=204)
def remove_member(user_id: str, c: Ctx = Depends(ctx)):
    c.require("admin")
    m = c.db.scalar(select(Membership).where(Membership.user_id == user_id, Membership.workspace_id == c.ws_id))
    if m is None:
        raise HTTPException(404, "not a member")
    if m.role == "owner":
        raise HTTPException(409, "the owner cannot be removed — transfer ownership first")
    if m.role == "admin":
        c.require("owner")
    c.db.delete(m)
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="member.removed", object_type="user", object_id=user_id)
    c.db.commit()


# Columns that hold credentials or their hashes never leave the server, even in an owner export.
_EXPORT_SKIP = ("hash", "secret", "token", "password")


@router.get("/settings/export")
def export_workspace(c: Ctx = Depends(ctx)):
    """Full JSON export of the workspace's data (data portability). Owner only."""
    import json

    from nexus.models import Base

    c.require("owner")
    out: dict = {"format": "instinct-nexus-export", "version": 1, "exported_at": utcnow().isoformat(), "workspace": {}, "tables": {}}
    ws = c.workspace
    out["workspace"] = {
        "id": ws.id,
        "name": ws.name,
        "settings": ws.settings,
        "monthly_budget_usd": ws.monthly_budget_usd,
        "retention_days": ws.retention_days,
        "locale": ws.locale,
    }
    for table in Base.metadata.sorted_tables:
        if "workspace_id" not in table.c or table.name == "workspaces":
            continue
        cols = [col for col in table.c if not any(k in col.name for k in _EXPORT_SKIP)]
        rows = c.db.execute(select(*cols).where(table.c.workspace_id == c.ws_id)).mappings().all()
        out["tables"][table.name] = [dict(r) for r in rows]
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="workspace.exported", object_type="workspace", object_id=c.ws_id)
    c.db.commit()
    body = json.dumps(out, ensure_ascii=False, default=str, indent=1)
    return StreamingResponse(
        iter([body]),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="nexus-export-{utcnow():%Y%m%d}.json"'},
    )
