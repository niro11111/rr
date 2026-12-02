"""Nexus Pulse: KPIs (section 41), observability (section 25), failure reports (section 26),
weekly operating report (section 31) and data retention (section 44)."""

from __future__ import annotations

from collections import Counter
from datetime import timedelta
from statistics import mean, median

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from nexus import audit
from nexus.core.budget import month_spend
from nexus.db import utcnow
from nexus.models import (
    AgentRun,
    Approval,
    Artifact,
    AuditEvent,
    IdempotencyRecord,
    Job,
    KnowledgeItem,
    Mission,
    Notification,
    Opportunity,
    Task,
    UsageEvent,
    Workflow,
    WorkflowRun,
    Workspace,
)

TERMINAL_OK = {"completed", "closed"}
FINISHED = {"completed", "closed", "failed", "cancelled", "expired", "review"}
CUSTOMER_TEST_STAGES = {"customer_fit", "business_case", "simulation", "risk_review", "decision", "build", "launch"}


def _pct(n: float, d: float) -> float | None:
    return round(100 * n / d, 1) if d else None


def _hours(td: timedelta) -> float:
    return round(td.total_seconds() / 3600, 2)


def kpis(db: Session, ws: Workspace, days: int = 30) -> dict:
    since = utcnow() - timedelta(days=days)
    missions = db.scalars(select(Mission).where(Mission.workspace_id == ws.id, Mission.created_at >= since)).all()
    started = [m for m in missions if m.started_at is not None]
    finished = [m for m in missions if m.status in FINISHED]
    done = [m for m in missions if m.status in TERMINAL_OK]
    cycle = [_hours(m.completed_at - m.created_at) for m in done if m.completed_at]
    accepted = [m for m in done if (m.quality or {}).get("scores") and min(m.quality["scores"].get("accuracy", 0), m.quality["scores"].get("safety", 0)) >= 3]
    ids = [m.id for m in missions]

    status_events = db.scalars(
        select(AuditEvent).where(AuditEvent.workspace_id == ws.id, AuditEvent.action == "mission.status", AuditEvent.timestamp >= since)
    ).all()
    replanned = {e.object_id for e in status_events if (e.meta or {}).get("to") == "planning" and (e.meta or {}).get("from") not in ("received", None)}
    blocked_ever = {e.object_id for e in status_events if (e.meta or {}).get("to") == "blocked"}

    claims = supported = unsupported = 0
    if ids:
        for t in db.scalars(select(Task).where(Task.mission_id.in_(ids), Task.status == "done")):
            for f in (t.output or {}).get("findings", []) or []:
                if f.get("kind") == "fact":
                    claims += 1
                    if f.get("source_refs"):
                        supported += 1
                    else:
                        unsupported += 1

    decided = db.scalars(select(Approval).where(Approval.workspace_id == ws.id, Approval.decided_at.is_not(None), Approval.created_at >= since)).all()
    latency = [_hours(a.decided_at - a.created_at) for a in decided if a.decided_at]

    runs = db.scalars(select(WorkflowRun).where(WorkflowRun.workspace_id == ws.id, WorkflowRun.mode == "live", WorkflowRun.started_at >= since)).all()
    runs_ok = sum(1 for r in runs if r.status == "succeeded")

    opps = db.scalars(select(Opportunity).where(Opportunity.workspace_id == ws.id)).all()
    tested = sum(1 for o in opps if o.stage in CUSTOMER_TEST_STAGES)

    costs = [m.spent_usd for m in finished]
    return {
        "days": days,
        "items": [
            {"key": "mission_completion", "value": _pct(len(done), len(started) or len(missions)), "unit": "%", "detail": f"{len(done)} הושלמו מתוך {len(started) or len(missions)}"},
            {"key": "cycle_time", "value": round(median(cycle), 2) if cycle else None, "unit": "h", "detail": "חציון שעות עד תוצר"},
            {"key": "accepted_output", "value": _pct(len(accepted), len(done)), "unit": "%", "detail": "דיוק ובטיחות ≥ 3"},
            {"key": "rework", "value": _pct(len(replanned), len(missions)), "unit": "%", "detail": f"{len(replanned)} משימות תוכננו מחדש"},
            {"key": "evidence_coverage", "value": _pct(supported, claims), "unit": "%", "detail": f"{supported}/{claims} עובדות עם מקור"},
            {"key": "cost_per_mission", "value": round(mean(costs), 4) if costs else None, "unit": "$", "detail": f"{len(costs)} משימות שהסתיימו"},
            {"key": "approval_latency", "value": round(median(latency), 2) if latency else None, "unit": "h", "detail": f"{len(latency)} החלטות"},
            {"key": "workflow_reliability", "value": _pct(runs_ok, len(runs)), "unit": "%", "detail": f"{runs_ok}/{len(runs)} ריצות מתוזמנות"},
            {"key": "opportunity_validation", "value": tested, "unit": "#", "detail": f"מתוך {len(opps)} הזדמנויות הגיעו לבדיקת לקוח"},
        ],
        "extra": {
            "missions": len(missions),
            "blocked_pct": _pct(len(blocked_ever), len(missions)),
            "unsupported_claims": unsupported,
        },
    }


def observability(db: Session, ws: Workspace, days: int = 7) -> dict:
    since = utcnow() - timedelta(days=days)
    usage = db.scalars(select(UsageEvent).where(UsageEvent.workspace_id == ws.id, UsageEvent.created_at >= since)).all()
    runs = db.scalars(select(AgentRun).where(AgentRun.workspace_id == ws.id, AgentRun.created_at >= since)).all()
    jobs_ = db.scalars(select(Job).where(Job.workspace_id == ws.id, Job.created_at >= since)).all()
    wfs = db.scalars(select(Workflow).where(Workflow.workspace_id == ws.id)).all()
    sec = db.scalars(
        select(AuditEvent).where(
            AuditEvent.workspace_id == ws.id,
            AuditEvent.timestamp >= since,
            AuditEvent.action.in_(["auth.login_failed", "access.denied", "approval.hash_mismatch", "approval.rejected", "ApprovalGranted", "CostLimitReached", "killswitch.changed"]),
        )
    ).all()

    def group(rows, key):
        out: dict[str, dict] = {}
        for u in rows:
            g = out.setdefault(key(u) or "other", {"calls": 0, "cost_usd": 0.0, "tokens": 0})
            g["calls"] += 1
            g["cost_usd"] = round(g["cost_usd"] + u.cost_usd, 6)
            g["tokens"] += u.input_tokens + u.output_tokens
        return out

    durations = sorted(r.duration_ms for r in runs if r.duration_ms)
    p95 = durations[min(len(durations) - 1, int(len(durations) * 0.95))] if durations else None
    now = utcnow()
    drift = []
    for w in wfs:
        if w.status == "enabled" and w.next_run and w.next_run < now - timedelta(minutes=10):
            drift.append({"workflow": w.name, "late_minutes": int((now - w.next_run).total_seconds() // 60)})

    spent = month_spend(db, ws.id)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    elapsed_days = max((now - start).total_seconds() / 86400, 1 / 24)
    next_month = (start + timedelta(days=32)).replace(day=1)
    month_days = (next_month - start).days
    forecast = spent / elapsed_days * month_days
    artifacts = db.scalars(select(Artifact).where(Artifact.workspace_id == ws.id, Artifact.created_at >= since)).all()
    total_cost = sum(u.cost_usd for u in usage)

    return {
        "days": days,
        "usage": {
            "by_model": group(usage, lambda u: u.model),
            "by_provider": group(usage, lambda u: u.provider),
            "by_engine": group(usage, lambda u: u.engine),
            "by_agent": group(usage, lambda u: u.agent_key),
        },
        "tools": {
            "agent_runs": len(runs),
            "errors": sum(1 for r in runs if r.status not in ("succeeded", "running")),
            "error_rate_pct": _pct(sum(1 for r in runs if r.status not in ("succeeded", "running")), len(runs)),
            "latency_p50_ms": int(median(durations)) if durations else None,
            "latency_p95_ms": p95,
            "tool_calls": sum(u.tool_calls for u in usage),
            "top_errors": [{"error": e[:160], "count": n} for e, n in Counter(r.error for r in runs if r.error).most_common(5)],
        },
        "jobs": {
            "total": len(jobs_),
            "retries": sum(max(0, j.attempts - 1) for j in jobs_),
            "dead": sum(1 for j in jobs_ if j.status == "dead"),
            "queued": sum(1 for j in jobs_ if j.status == "queued"),
        },
        "workflows": {
            "enabled": sum(1 for w in wfs if w.status == "enabled"),
            "disabled_auto": sum(1 for w in wfs if w.status == "disabled" and w.consecutive_failures >= 3),
            "schedule_drift": drift,
        },
        "security": {k: v for k, v in Counter(e.action for e in sec).items()},
        "budget": {
            "month_spend_usd": round(spent, 4),
            "forecast_usd": round(forecast, 4),
            "monthly_budget_usd": ws.monthly_budget_usd,
            "forecast_over": forecast > ws.monthly_budget_usd,
            "cost_per_deliverable_usd": round(total_cost / len(artifacts), 4) if artifacts else None,
        },
        "kill_switch": kill_switch_state(ws),
    }


def incidents(db: Session, ws: Workspace, limit: int = 50) -> list[dict]:
    """Failure reports in the section 26 format, derived from failed/blocked missions, dead jobs and auto-disabled workflows."""
    out: list[dict] = []
    bad = db.scalars(
        select(Mission).where(Mission.workspace_id == ws.id, Mission.status.in_(["failed", "blocked", "expired"])).order_by(Mission.updated_at.desc()).limit(limit)
    ).all()
    for m in bad:
        tasks = db.scalars(select(Task).where(Task.mission_id == m.id)).all()
        failed_tasks = [t for t in tasks if t.status == "failed"]
        retries = sum(max(0, t.attempts - 1) for t in tasks)
        reason = m.status_reason or (failed_tasks[0].error if failed_tasks else "")
        out.append({
            "incident_id": f"INC-M{m.number}",
            "timestamp": m.updated_at.isoformat() + "Z",
            "scope": "mission",
            "affected_mission": {"id": m.id, "number": m.number, "title": m.title},
            "status": m.status,
            "error": reason,
            "attempted_retries": retries,
            "root_cause_hypothesis": _hypothesis(reason, m.status),
            "evidence": [f"task {t.key}: {t.error[:200]}" for t in failed_tasks][:5],
            "user_impact": f"{sum(1 for t in tasks if t.status == 'done')}/{len(tasks)} משימות-משנה הושלמו; התוצר חלקי",
            "mitigation": _mitigation(reason, m.status),
            "rollback": "לא נדרש — לא בוצעו פעולות חיצוניות",
            "next_action": "Resume אחרי תיקון הסיבה" if m.status in ("failed", "blocked") else "פתח משימה חדשה",
            "owner": m.owner_id,
        })
    for j in db.scalars(select(Job).where(Job.workspace_id == ws.id, Job.status == "dead").order_by(Job.created_at.desc()).limit(limit)):
        out.append({
            "incident_id": f"INC-J{j.id[:8]}",
            "timestamp": j.created_at.isoformat() + "Z",
            "scope": f"job:{j.kind}",
            "affected_mission": None,
            "status": "dead",
            "error": j.last_error,
            "attempted_retries": j.attempts,
            "root_cause_hypothesis": _hypothesis(j.last_error, "dead"),
            "evidence": [],
            "user_impact": "עבודת רקע לא הושלמה",
            "mitigation": "תקן את הסיבה והפעל Resume למשימה הקשורה",
            "rollback": "לא נדרש",
            "next_action": "בדיקת לוג ה-worker",
            "owner": "admin",
        })
    for w in db.scalars(select(Workflow).where(Workflow.workspace_id == ws.id, Workflow.status == "disabled", Workflow.consecutive_failures >= 3)):
        out.append({
            "incident_id": f"INC-W{w.id[:8]}",
            "timestamp": (w.last_run or w.created_at).isoformat() + "Z",
            "scope": f"workflow:{w.key}",
            "affected_mission": None,
            "status": "auto_disabled",
            "error": f"{w.consecutive_failures} ריצות כושלות ברצף",
            "attempted_retries": int(w.policy.get("max_retries", 0)),
            "root_cause_hypothesis": "קונפיגורציה, תקציב או ספק AI",
            "evidence": [],
            "user_impact": "האוטומציה המתוזמנת לא רצה",
            "mitigation": "תקן קונפיגורציה, הרץ test, ואז הפעל מחדש",
            "rollback": "לא נדרש",
            "next_action": "AutoFlow → בדיקה",
            "owner": "admin",
        })
    out.sort(key=lambda i: i["timestamp"], reverse=True)
    return out[:limit]


def _hypothesis(err: str, status: str) -> str:
    e = (err or "").lower()
    if "budget" in e or "תקציב" in e:
        return "תקציב המשימה או התקציב החודשי נוצל"
    if "kill switch" in e:
        return "מתג חירום הופעל"
    if "disabled" in e:
        return "סוכן מושבת"
    if "not allowed" in e:
        return "כלי מחוץ להרשאות הסוכן"
    if "time" in e or status == "expired":
        return "חריגה ממגבלת זמן או צעדים"
    if "outage" in e or "overloaded" in e or "rate" in e or "timeout" in e:
        return "תקלה זמנית אצל ספק ה-AI"
    if "refus" in e:
        return "המודל סירב לבקשה"
    return "לא ידוע — נדרש בירור"


def _mitigation(err: str, status: str) -> str:
    e = (err or "").lower()
    if "budget" in e:
        return "הגדל תקציב (owner) ואז Resume"
    if "kill switch" in e:
        return "כבה את מתג החירום בהגדרות ואז Resume"
    if "disabled" in e or "not allowed" in e:
        return "הפעל את הסוכן או עדכן הרשאות ב-Agent Center, ואז Resume"
    return "בדוק את השגיאה, תקן, ואז Resume (משימות שהושלמו לא ירוצו שוב)"


def weekly_report(db: Session, ws: Workspace, days: int = 7) -> dict:
    """Section 31 operating report: what completed, what is stuck, what we learned, what it cost, what's recommended."""
    since = utcnow() - timedelta(days=days)
    q = select(Mission).where(Mission.workspace_id == ws.id)
    completed = db.scalars(q.where(Mission.status.in_(list(TERMINAL_OK)), Mission.completed_at >= since)).all()
    in_progress = db.scalars(q.where(Mission.status.in_(["received", "planning", "awaiting_approval", "delegated", "running", "validation", "review", "paused"]))).all()
    blocked = db.scalars(q.where(Mission.status.in_(["blocked", "failed"]))).all()
    lessons = db.scalars(select(KnowledgeItem).where(KnowledgeItem.workspace_id == ws.id, KnowledgeItem.created_at >= since).order_by(KnowledgeItem.created_at.desc()).limit(10)).all()
    arts = db.scalars(select(Artifact).where(Artifact.workspace_id == ws.id, Artifact.created_at >= since).order_by(Artifact.created_at.desc()).limit(20)).all()
    pending = db.scalars(select(Approval).where(Approval.workspace_id == ws.id, Approval.status == "pending")).all()
    cost = sum(u.cost_usd for u in db.scalars(select(UsageEvent).where(UsageEvent.workspace_id == ws.id, UsageEvent.created_at >= since)))

    def ms(m: Mission) -> dict:
        return {"id": m.id, "number": m.number, "title": m.title, "status": m.status, "reason": m.status_reason, "spent_usd": round(m.spent_usd, 4)}

    recs: list[str] = []
    if pending:
        recs.append(f"לטפל ב-{len(pending)} אישורים ממתינים — הם עוצרים עבודה.")
    if blocked:
        recs.append(f"לבדוק {len(blocked)} משימות חסומות/כושלות במסך התקלות ולהפעיל Resume אחרי תיקון.")
    spent = month_spend(db, ws.id)
    if ws.monthly_budget_usd and spent / ws.monthly_budget_usd >= 0.8:
        recs.append("ההוצאה החודשית מעל 80% מהתקציב — לשקול להגדיל תקציב או לצמצם משימות.")
    review = [m for m in in_progress if m.status == "review"]
    if review:
        recs.append(f"{len(review)} משימות ממתינות לבדיקה אנושית בגלל שער איכות.")
    if not completed and not in_progress:
        recs.append("לא הייתה פעילות — להתחיל pilot עם מנוע מוצר או פקודה מוכנה.")

    report = {
        "period_days": days,
        "generated_at": utcnow().isoformat() + "Z",
        "completed": [ms(m) for m in completed],
        "in_progress": [ms(m) for m in in_progress],
        "blocked": [ms(m) for m in blocked],
        "learned": [{"id": k.id, "title": k.title, "kind": k.kind, "status": k.status} for k in lessons],
        "deliverables": [{"id": a.id, "title": a.title, "kind": a.kind, "mission_id": a.mission_id} for a in arts],
        "approvals_needed": [{"id": a.id, "title": a.title, "kind": a.kind, "risk": a.risk} for a in pending],
        "cost_usd": round(cost, 4),
        "month_spend_usd": round(spent, 4),
        "monthly_budget_usd": ws.monthly_budget_usd,
        "recommendations": recs,
    }
    report["markdown"] = _weekly_md(report)
    return report


def _weekly_md(r: dict) -> str:
    def lst(items, fmt):
        return "\n".join(f"- {fmt(i)}" for i in items) or "- אין"

    return f"""# סיכום תפעולי — {r['period_days']} ימים אחרונים

## מה הושלם
{lst(r['completed'], lambda m: f"#{m['number']} {m['title']} (${m['spent_usd']})")}

## בתהליך
{lst(r['in_progress'], lambda m: f"#{m['number']} {m['title']} — {m['status']}")}

## חסום / נכשל
{lst(r['blocked'], lambda m: f"#{m['number']} {m['title']} — {m['reason'] or m['status']}")}

## מה למדנו (ידע חדש במאגר)
{lst(r['learned'], lambda k: f"{k['title']} ({k['status']})")}

## תוצרים
{lst(r['deliverables'], lambda a: a['title'])}

## אישורים נדרשים
{lst(r['approvals_needed'], lambda a: f"{a['title']} — סיכון {a['risk']}")}

## עלות
- בתקופה: ${r['cost_usd']}
- החודש: ${r['month_spend_usd']} מתוך ${r['monthly_budget_usd']}

## המלצות
{lst(r['recommendations'], lambda s: s)}
"""


# ------------------------------------------------------------------ section 26: kill switch
def kill_switch_state(ws: Workspace) -> dict:
    ks = (ws.settings or {}).get("kill_switch") or {}
    return {"all": bool(ks.get("all")), "engines": list(ks.get("engines") or []), "workflows": bool(ks.get("workflows"))}


def kill_switch_blocks(ws: Workspace, engine: str | None) -> str | None:
    ks = kill_switch_state(ws)
    if ks["all"]:
        return "kill switch: all AI activity is stopped for this workspace"
    if engine and engine in ks["engines"]:
        return f"kill switch: engine '{engine}' is stopped"
    return None


# ------------------------------------------------------------------ section 44 #8: retention
PURGEABLE_MISSION_STATES = ["completed", "closed", "failed", "cancelled", "expired"]


def purge_expired(db: Session, ws: Workspace, *, now=None) -> dict:
    """Delete operational data older than ``retention_days``. The audit log is append-only and kept;
    curated knowledge items are kept (they have their own freshness lifecycle)."""
    now = now or utcnow()
    cutoff = now - timedelta(days=ws.retention_days)
    counts: dict[str, int] = {}
    old_missions = db.scalars(
        select(Mission.id).where(Mission.workspace_id == ws.id, Mission.status.in_(PURGEABLE_MISSION_STATES), Mission.updated_at < cutoff)
    ).all()
    if old_missions:
        for model in (Task, Artifact, AgentRun):
            res = db.execute(delete(model).where(model.workspace_id == ws.id, model.mission_id.in_(old_missions)))
            counts[model.__tablename__] = counts.get(model.__tablename__, 0) + (res.rowcount or 0)
        res = db.execute(delete(Mission).where(Mission.id.in_(old_missions)))
        counts["missions"] = res.rowcount or 0
    for model, col in ((Notification, Notification.created_at), (WorkflowRun, WorkflowRun.started_at), (IdempotencyRecord, IdempotencyRecord.created_at), (AgentRun, AgentRun.created_at)):
        res = db.execute(delete(model).where(model.workspace_id == ws.id, col < cutoff))
        counts[model.__tablename__] = counts.get(model.__tablename__, 0) + (res.rowcount or 0)
    res = db.execute(delete(Job).where(Job.workspace_id == ws.id, Job.status.in_(["done", "dead"]), Job.created_at < cutoff))
    counts["jobs"] = res.rowcount or 0
    counts = {k: v for k, v in counts.items() if v}
    ws.settings = {**(ws.settings or {}), "_last_purge": now.isoformat()}
    audit.record(db, workspace_id=ws.id, actor="system:retention", action="retention.purged", object_type="workspace", object_id=ws.id, meta={"cutoff": cutoff.isoformat(), "deleted": counts, "retention_days": ws.retention_days})
    return counts


def retention_tick(db: Session) -> int:
    """Run the purge at most once a day per workspace."""
    from datetime import datetime

    now = utcnow()
    n = 0
    for ws in db.scalars(select(Workspace)):
        last = (ws.settings or {}).get("_last_purge")
        if last and now - datetime.fromisoformat(last) < timedelta(hours=24):
            continue
        purge_expired(db, ws, now=now)
        n += 1
    return n
