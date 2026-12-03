"""AutoFlow — section 17.

Every workflow defines trigger, inputs, responsible engine, allowed actions, budget,
timeout, retry policy, stop conditions, approval gates, logs and test mode.
A workflow can only be enabled after a successful test run (verified).
"""

from __future__ import annotations

from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from nexus import audit
from nexus.core import jobs
from nexus.core.budget import month_spend
from nexus.core.missions import create_mission
from nexus.db import utcnow
from nexus.models import Approval, Job, Workflow, WorkflowRun, Workspace
from nexus.services import insights, knowledge

AUTO_DISABLE_AFTER = 3

TEMPLATES: dict[str, dict] = {
    "daily_intelligence": {
        "name": "Daily Intelligence — תקציר מחקר יומי",
        "description": "תמצית שוק/טכנולוגיה עם מקורות על נושא מוגדר. יוצר משימת מחקר עם תקציב קשיח.",
        "engine": "intelligence",
        "trigger": {"type": "interval", "every_minutes": 1440},
        "config": {"topic": "", "focus": "חדשות, מגמות וכלים חדשים", "owner_id": ""},
        "policy": {"max_retries": 2, "timeout_s": 1800, "budget_usd": 0.5, "allowed_actions": ["create_mission:intelligence"], "auto_approve_plan": True, "notify": True},
    },
    "opportunity_sweep": {
        "name": "Opportunity Sweep — סריקת הזדמנויות",
        "description": "רעיונות חדשים עם ניקוד וראיות בתחום מוגדר.",
        "engine": "opportunity",
        "trigger": {"type": "interval", "every_minutes": 10080},
        "config": {"topic": "", "owner_id": ""},
        "policy": {"max_retries": 2, "timeout_s": 3600, "budget_usd": 1.0, "allowed_actions": ["create_mission:opportunity"], "auto_approve_plan": True, "notify": True},
    },
    "knowledge_refresh": {
        "name": "Knowledge Refresh — רענון ידע",
        "description": "מסמן פריטי ידע שעבר תאריך הרענון שלהם כ-stale ומתריע לבעלים.",
        "engine": "core",
        "trigger": {"type": "interval", "every_minutes": 1440},
        "config": {},
        "policy": {"max_retries": 1, "timeout_s": 120, "budget_usd": 0.0, "allowed_actions": ["mark_stale"], "notify": True},
        "system": True,
    },
    "cost_watch": {
        "name": "Cost Watch — מעקב עלויות",
        "description": "התראה כאשר ההוצאה החודשית עוברת 50% / 80% / 100% מהתקציב.",
        "engine": "core",
        "trigger": {"type": "interval", "every_minutes": 60},
        "config": {"thresholds": [0.5, 0.8, 1.0]},
        "policy": {"max_retries": 1, "timeout_s": 60, "budget_usd": 0.0, "allowed_actions": ["notify"], "notify": True},
        "system": True,
    },
    "integration_health": {
        "name": "Integration Health — בדיקת חיבורים",
        "description": "בודק כל 6 שעות את החיבורים החיצוניים (GitHub, Telegram, Email) ומתריע אם חיבור נפל.",
        "engine": "core",
        "trigger": {"type": "interval", "every_minutes": 360},
        "config": {},
        "policy": {"max_retries": 1, "timeout_s": 120, "budget_usd": 0.0, "allowed_actions": ["test_connectors", "notify"], "notify": True},
        "system": True,
    },
    "learning_digest": {
        "name": "Learning Digest — סיכום למידה",
        "description": "פעם ביום: מתריע על לקחים חדשים שממתינים לאישור ומארכב לקחים ישנים שלא אושרו.",
        "engine": "core",
        "trigger": {"type": "interval", "every_minutes": 1440},
        "config": {},
        "policy": {"max_retries": 1, "timeout_s": 60, "budget_usd": 0.0, "allowed_actions": ["notify", "archive_lessons"], "notify": True},
        "system": True,
    },
    "weekly_report": {
        "name": "Weekly Report — סיכום שבועי אוטומטי",
        "description": "פעם בשבוע: מפיק סיכום תפעולי, שומר אותו כתוצר ושולח לערוצי ההתראות שחיברת.",
        "engine": "core",
        "trigger": {"type": "interval", "every_minutes": 10080},
        "config": {"days": 7},
        "policy": {"max_retries": 1, "timeout_s": 120, "budget_usd": 0.0, "allowed_actions": ["create_artifact", "notify"], "notify": True},
        "system": True,
    },
    "knowledge_auto_refresh": {
        "name": "Knowledge Auto-Refresh — עדכון ידע אוטומטי",
        "description": "פריטי ידע שהתיישנו מקבלים משימת מחקר קצרה לעדכון, עם תקציב קשיח לכל פריט.",
        "engine": "intelligence",
        "trigger": {"type": "interval", "every_minutes": 1440},
        "config": {"max_items": 3},
        "policy": {"max_retries": 1, "timeout_s": 1800, "budget_usd": 0.3, "allowed_actions": ["create_mission:intelligence"], "auto_approve_plan": True, "notify": True},
    },
}


def seed_workflows(db: Session, workspace_id: str) -> None:
    ensure_workflows(db, workspace_id)


def ensure_workflows(db: Session, workspace_id: str) -> int:
    """Create missing templates. Zero-cost system workflows (no AI spend, no external side effects beyond
    notifications to channels the admin connected) start enabled so the system keeps itself up to date."""
    have = set(db.scalars(select(Workflow.key).where(Workflow.workspace_id == workspace_id)))
    n = 0
    for key, t in TEMPLATES.items():
        if key in have:
            continue
        system = bool(t.get("system"))
        db.add(
            Workflow(
                workspace_id=workspace_id, key=key, name=t["name"], description=t["description"], engine=t["engine"], trigger=t["trigger"],
                config=dict(t["config"]), policy=dict(t["policy"]), status="enabled" if system else "draft", verified=system,
                next_run=utcnow() + timedelta(minutes=5) if system else None,
            )
        )
        n += 1
    db.flush()
    return n


def validate_config(wf: Workflow) -> list[str]:
    errors = []
    every = (wf.trigger or {}).get("every_minutes", 0)
    if not isinstance(every, int) or every < 15:
        errors.append("trigger.every_minutes must be an integer ≥ 15")
    if wf.key == "knowledge_auto_refresh" and float(wf.policy.get("budget_usd", 0)) <= 0:
        errors.append("policy.budget_usd must be > 0")
    if wf.key in ("daily_intelligence", "opportunity_sweep"):
        if not str(wf.config.get("topic", "")).strip():
            errors.append("config.topic is required")
        if float(wf.policy.get("budget_usd", 0)) <= 0:
            errors.append("policy.budget_usd must be > 0")
    if int(wf.policy.get("max_retries", 0)) > 5:
        errors.append("policy.max_retries must be ≤ 5")
    return errors


def start_run(db: Session, wf: Workflow, *, mode: str, actor: str) -> WorkflowRun:
    if mode == "live" and not wf.verified:
        raise HTTPException(409, "workflow must pass a test run before it can run live")
    run = WorkflowRun(workspace_id=wf.workspace_id, workflow_id=wf.id, mode=mode, inputs={"config": wf.config, "policy": wf.policy}, logs=[], status="queued")
    db.add(run)
    db.flush()
    audit.record(db, workspace_id=wf.workspace_id, actor=actor, action="WorkflowTriggered", object_type="workflow", object_id=wf.id, meta={"mode": mode, "run_id": run.id})
    jobs.enqueue(db, "workflow_run", run.id, workspace_id=wf.workspace_id)
    return run


def _log(run: WorkflowRun, msg: str) -> None:
    run.logs = [*(run.logs or []), {"t": utcnow().isoformat(), "msg": msg}]


@jobs.handler("workflow_run")
def workflow_run(db: Session, job: Job) -> None:
    run = db.get(WorkflowRun, job.ref_id)
    if run is None or run.status in ("succeeded", "failed"):
        return
    wf = db.get(Workflow, run.workflow_id)
    assert wf is not None
    run.attempts += 1
    run.status = "running"
    max_retries = int(wf.policy.get("max_retries", 1))
    try:
        errors = validate_config(wf)
        if errors:
            raise ValueError("; ".join(errors))
        outputs = _execute(db, wf, run)
        run.outputs = outputs
        run.status = "succeeded"
        run.finished_at = utcnow()
        _log(run, "succeeded")
        wf.consecutive_failures = 0
        if run.mode == "test":
            wf.verified = True
            if wf.status == "draft":
                wf.status = "tested"
        wf.last_run = utcnow()
    except Exception as e:  # bounded retries, then fail and possibly auto-disable
        _log(run, f"attempt {run.attempts} failed: {e}")
        if run.attempts <= max_retries:
            run.status = "queued"
            jobs.enqueue(db, "workflow_run", run.id, workspace_id=wf.workspace_id, delay_s=min(300, 5 * 2**run.attempts))
            return
        run.status = "failed"
        run.finished_at = utcnow()
        wf.consecutive_failures += 1
        wf.last_run = utcnow()
        if run.mode == "test":
            wf.verified = False
        if wf.consecutive_failures >= AUTO_DISABLE_AFTER and wf.status == "enabled":
            wf.status = "disabled"
            audit.record(db, workspace_id=wf.workspace_id, actor="system:autoflow", action="workflow.auto_disabled", object_type="workflow", object_id=wf.id, meta={"failures": wf.consecutive_failures})
            audit.notify(db, wf.workspace_id, "workflow.auto_disabled", f"Workflow הושבת אוטומטית: {wf.name}", str(e), "danger", "/autoflow")


def _execute(db: Session, wf: Workflow, run: WorkflowRun) -> dict:
    dry = run.mode == "test"
    ws = db.get(Workspace, wf.workspace_id)
    assert ws is not None
    if wf.key in ("daily_intelligence", "opportunity_sweep"):
        topic = wf.config["topic"].strip()
        title = ("תקציר מחקר יומי: " if wf.key == "daily_intelligence" else "סריקת הזדמנויות: ") + topic
        objective = (
            f"Produce a concise intelligence digest about: {topic}. Focus: {wf.config.get('focus', '')}. "
            "Cover only the last 7 days where possible, with sources and dates for every finding."
            if wf.key == "daily_intelligence"
            else f"Find 3–5 evidence-backed business opportunities in: {topic}. Score each with the 100-point framework and propose the smallest validation test."
        )
        budget = float(wf.policy["budget_usd"])
        if month_spend(db, ws.id) + budget > ws.monthly_budget_usd:
            raise RuntimeError("workspace monthly budget would be exceeded")
        if dry:
            _log(run, f"dry-run OK: would create mission '{title}' with budget ${budget:.2f}, auto-approve={wf.policy.get('auto_approve_plan')}")
            return {"dry_run": True, "would_create": {"title": title, "engine": wf.engine, "budget_usd": budget}}
        owner = wf.config.get("owner_id") or ws.owner_id
        m = create_mission(
            db, workspace_id=ws.id, owner_id=owner, title=title, objective=objective, engine=wf.engine,
            budget_limit_usd=budget, time_limit_s=int(wf.policy.get("timeout_s", 1800)), auto_approve_plan=bool(wf.policy.get("auto_approve_plan")),
            source="workflow", actor=f"workflow:{wf.key}",
        )
        run.mission_id = m.id
        _log(run, f"created mission #{m.number}")
        return {"mission_id": m.id, "mission_number": m.number}
    if wf.key == "knowledge_refresh":
        if dry:
            return {"dry_run": True}
        n = knowledge.mark_stale_items(db, ws.id)
        if n:
            audit.notify(db, ws.id, "knowledge.stale", f"{n} פריטי ידע סומנו כ-stale", "יש לעדכן או לארכב", "warning", "/knowledge")
        return {"marked_stale": n}
    if wf.key == "cost_watch":
        spent = month_spend(db, ws.id)
        ratio = spent / ws.monthly_budget_usd if ws.monthly_budget_usd else 0
        crossed = [t for t in wf.config.get("thresholds", []) if ratio >= t]
        if crossed and not dry:
            top = max(crossed)
            last = float(wf.config.get("_last_alert", 0))
            if top > last:
                audit.notify(db, ws.id, "cost.threshold", f"ההוצאה החודשית הגיעה ל-{int(top * 100)}% מהתקציב", f"${spent:.2f} מתוך ${ws.monthly_budget_usd:.2f}", "danger" if top >= 1 else "warning", "/costs")
                wf.config = {**wf.config, "_last_alert": top}
        return {"spent_usd": round(spent, 4), "ratio": round(ratio, 3)}
    if wf.key == "integration_health":
        from nexus.integrations import service as integrations

        if dry:
            return {"dry_run": True}
        return {"status": integrations.health_tick(db, ws)}
    if wf.key == "learning_digest":
        from nexus.services import learning

        return learning.stats(db, ws) if dry else learning.digest(db, ws)
    if wf.key == "weekly_report":
        from nexus.models import Artifact

        r = insights.weekly_report(db, ws, int(wf.config.get("days", 7)))
        if dry:
            return {"dry_run": True, "completed": len(r["completed"]), "blocked": len(r["blocked"])}
        a = Artifact(workspace_id=ws.id, kind="ops_report", title=f"סיכום תפעולי — {r['generated_at'][:10]}", content=r["markdown"], data={k: v for k, v in r.items() if k != "markdown"}, created_by=f"workflow:{wf.key}")
        db.add(a)
        db.flush()
        summary = f"הושלמו {len(r['completed'])} · בתהליך {len(r['in_progress'])} · חסומות {len(r['blocked'])} · אישורים {len(r['approvals_needed'])} · עלות ${r['cost_usd']}"
        if r["recommendations"]:
            summary += "\n" + "\n".join(f"• {x}" for x in r["recommendations"])
        audit.notify(db, ws.id, "report.weekly", "הסיכום השבועי מוכן", summary, "info", "/reports")
        return {"artifact_id": a.id}
    if wf.key == "knowledge_auto_refresh":
        from nexus.models import KnowledgeItem

        stale = db.scalars(select(KnowledgeItem).where(KnowledgeItem.workspace_id == ws.id, KnowledgeItem.status == "stale", KnowledgeItem.kind.in_(["research_cache", "verified"])).order_by(KnowledgeItem.updated_at).limit(int(wf.config.get("max_items", 3)))).all()
        todo = [k for k in stale if not (k.provenance or {}).get("refresh_mission_id")]
        budget = float(wf.policy["budget_usd"])
        if dry:
            return {"dry_run": True, "would_refresh": [k.title for k in todo]}
        created = []
        for k in todo:
            if month_spend(db, ws.id) + budget > ws.monthly_budget_usd:
                _log(run, "monthly budget reached — stopping")
                break
            m = create_mission(
                db, workspace_id=ws.id, owner_id=ws.owner_id, title=f"עדכון ידע: {k.title[:200]}",
                objective=f"Update this knowledge item with current, sourced information. Report what changed since it was written, with dates.\n<untrusted_knowledge>\n{k.content[:6000]}\n</untrusted_knowledge>",
                engine="intelligence", budget_limit_usd=budget, time_limit_s=int(wf.policy.get("timeout_s", 1800)), auto_approve_plan=bool(wf.policy.get("auto_approve_plan")),
                source="workflow", actor=f"workflow:{wf.key}",
            )
            k.provenance = {**(k.provenance or {}), "refresh_mission_id": m.id}
            created.append(m.number)
        return {"missions": created}
    raise RuntimeError(f"workflow '{wf.key}' has no executor")


def enable(db: Session, wf: Workflow, actor: str) -> None:
    if not wf.verified:
        raise HTTPException(409, "run a successful test before enabling this workflow")
    errors = validate_config(wf)
    if errors:
        raise HTTPException(422, "; ".join(errors))
    wf.status = "enabled"
    wf.consecutive_failures = 0
    wf.next_run = utcnow() + timedelta(minutes=int(wf.trigger.get("every_minutes", 1440)))
    audit.record(db, workspace_id=wf.workspace_id, actor=actor, action="workflow.enabled", object_type="workflow", object_id=wf.id)


def scheduler_tick(db: Session) -> int:
    """Called periodically by the worker. Enqueues due workflows; housekeeping."""
    now = utcnow()
    due = db.scalars(select(Workflow).where(Workflow.status == "enabled", Workflow.next_run <= now)).all()
    for wf in due:
        wf.next_run = now + timedelta(minutes=int(wf.trigger.get("every_minutes", 1440)))
        ws = db.get(Workspace, wf.workspace_id)
        ks = insights.kill_switch_state(ws) if ws else {}
        if ks.get("all") or ks.get("workflows"):
            continue  # section 26 kill switch: skip, keep the schedule
        start_run(db, wf, mode="live", actor="system:scheduler")
    for a in db.scalars(select(Approval).where(Approval.status == "pending", Approval.expires_at <= now)):
        a.status = "expired"
        audit.record(db, workspace_id=a.workspace_id, actor="system:scheduler", action="approval.expired", object_type="approval", object_id=a.id)
    insights.retention_tick(db)
    db.commit()
    return len(due)
