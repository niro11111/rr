"""Connector registry per workspace, health checks, notification delivery and approved action execution."""

from __future__ import annotations

import logging

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from nexus import audit
from nexus.core import jobs
from nexus.db import utcnow
from nexus.integrations.connectors import ACTION_ROUTES, CONNECTORS, ConnectorError
from nexus.models import Approval, Integration, Job, Notification, Workspace
from nexus.security import payload_hash

log = logging.getLogger("nexus.integrations")

SEVERITY_RANK = {"info": 0, "success": 0, "warning": 1, "danger": 2}


def config(ws: Workspace, provider: str) -> dict:
    return dict(((ws.settings or {}).get("connectors") or {}).get(provider) or {})


def set_config(ws: Workspace, provider: str, values: dict) -> dict:
    conn = CONNECTORS[provider]
    allowed = {f.key for f in conn.config_fields} | {"notify", "min_severity"}
    clean = {k: v for k, v in values.items() if k in allowed}
    if "min_severity" in clean and clean["min_severity"] not in SEVERITY_RANK:
        raise HTTPException(422, "min_severity must be info|warning|danger")
    if clean.get("notify") and not conn.can_notify:
        raise HTTPException(422, f"{provider} cannot be a notification channel")
    all_cfg = dict((ws.settings or {}).get("connectors") or {})
    all_cfg[provider] = {**all_cfg.get(provider, {}), **clean}
    ws.settings = {**(ws.settings or {}), "connectors": all_cfg}
    return all_cfg[provider]


def ensure_registry(db: Session, ws_id: str) -> None:
    """Add connectors introduced after the workspace was created; fill default secret references."""
    rows = {i.provider: i for i in db.scalars(select(Integration).where(Integration.workspace_id == ws_id))}
    for provider, conn in CONNECTORS.items():
        i = rows.get(provider)
        if i is None:
            db.add(Integration(workspace_id=ws_id, provider=provider, category="automation" if provider in ("webhook", "n8n") else ("repositories" if provider == "github" else "communication"), auth_type="api_key", requested_scopes=list(conn.actions), secret_ref=f"env:{conn.secret_env}"))
        elif not i.secret_ref:
            i.secret_ref = f"env:{conn.secret_env}"
    db.flush()


def test(db: Session, ws: Workspace, i: Integration, actor: str) -> Integration:
    conn = CONNECTORS.get(i.provider)
    i.last_test = utcnow()
    if conn is None:
        i.status = "not_connected"
        i.last_error = "No adapter for this provider yet (registry only)."
        return i
    before = i.status
    try:
        detail = conn.test(config(ws, i.provider))
        i.status, i.last_error, i.last_health = "connected", "", utcnow()
        i.granted_scopes = list(conn.actions) + (["notify"] if conn.can_notify else [])
    except ConnectorError as e:
        i.status, i.last_error, detail = "error" if before == "connected" else "not_connected", str(e), str(e)
    except Exception as e:
        log.exception("connector test failed")
        i.status, i.last_error, detail = "error", f"unexpected error: {type(e).__name__}", ""
    audit.record(db, workspace_id=ws.id, actor=actor, action="integration.tested", object_type="integration", object_id=i.id, meta={"provider": i.provider, "status": i.status, "detail": detail[:200]})
    if before == "connected" and i.status != "connected":
        audit.notify(db, ws.id, "integration.down", f"החיבור ל-{conn.title} נכשל", i.last_error, "danger", "/integrations")
    return i


def health_tick(db: Session, ws: Workspace) -> dict:
    """Scheduled health check for connectors that have a credential present."""
    out = {}
    for i in db.scalars(select(Integration).where(Integration.workspace_id == ws.id)):
        conn = CONNECTORS.get(i.provider)
        if conn is None or conn.test_sends_message or not conn.public()["secret_present"]:
            continue  # never spam channels whose only test is sending a message
        test(db, ws, i, "system:health")
        out[i.provider] = i.status
    return out


# ------------------------------------------------------------------ notifications to external channels
ALWAYS_DELIVER = {"report.weekly"}


def channels(db: Session, ws: Workspace, severity: str, event: str = "") -> list[str]:
    rank = 9 if event in ALWAYS_DELIVER else SEVERITY_RANK.get(severity, 0)
    out = []
    for provider, cfg in ((ws.settings or {}).get("connectors") or {}).items():
        if not cfg.get("notify") or provider not in CONNECTORS:
            continue
        if rank < SEVERITY_RANK.get(cfg.get("min_severity", "warning"), 1):
            continue
        i = db.scalar(select(Integration).where(Integration.workspace_id == ws.id, Integration.provider == provider))
        if i is not None and i.status == "connected":
            out.append(provider)
    return out


def dispatch(db: Session, n: Notification) -> None:
    ws = db.get(Workspace, n.workspace_id)
    if ws is None:
        return
    for provider in channels(db, ws, n.severity, n.event):
        j = jobs.enqueue(db, "deliver_notification", n.id, workspace_id=ws.id, payload={"provider": provider}, idempotency_key=f"notify:{n.id}:{provider}")
        if j is not None:
            j.max_attempts = 3


@jobs.handler("deliver_notification")
def deliver_notification(db: Session, job: Job) -> None:
    n = db.get(Notification, job.ref_id)
    ws = db.get(Workspace, job.workspace_id) if job.workspace_id else None
    provider = job.payload.get("provider", "")
    if n is None or ws is None or provider not in CONNECTORS:
        return
    try:
        CONNECTORS[provider].notify(config(ws, provider), n.title, n.body, n.link)
    except ConnectorError as e:
        audit.record(db, workspace_id=ws.id, actor="system:notify", action="integration.delivery_failed", object_type="notification", object_id=n.id, meta={"provider": provider, "error": str(e), "attempt": job.attempts})
        db.commit()
        raise  # retried with backoff, dead-lettered after max_attempts
    audit.record(db, workspace_id=ws.id, actor="system:notify", action="integration.delivered", object_type="notification", object_id=n.id, meta={"provider": provider})


# ------------------------------------------------------------------ approved external actions
def route(ws_db: Session, ws: Workspace, action_type: str) -> tuple[str, str] | None:
    """Pick the first *connected* connector able to perform an agent-proposed action type."""
    for provider, action in ACTION_ROUTES.get(action_type, []):
        i = ws_db.scalar(select(Integration).where(Integration.workspace_id == ws.id, Integration.provider == provider))
        if i is not None and i.status == "connected":
            return provider, action
    return None


def on_approved(db: Session, a: Approval) -> None:
    if a.kind == "external_action" and a.payload.get("connector"):
        jobs.enqueue(db, "execute_action", a.id, workspace_id=a.workspace_id, idempotency_key=f"exec:{a.id}")


@jobs.handler("execute_action")
def execute_action(db: Session, job: Job) -> None:
    a = db.get(Approval, job.ref_id)
    if a is None or a.status != "approved":
        return
    ws = db.get(Workspace, a.workspace_id)
    assert ws is not None
    # Re-verify the exact payload at execution time (section 19).
    if payload_hash(a.kind, a.mission_id, a.payload) != a.action_hash:
        audit.record(db, workspace_id=ws.id, actor="system:executor", action="approval.hash_mismatch", object_type="approval", object_id=a.id, meta={"stage": "execution"})
        return
    from nexus.services.insights import kill_switch_state

    if kill_switch_state(ws)["all"]:
        audit.record(db, workspace_id=ws.id, actor="system:executor", action="integration.action_blocked", object_type="approval", object_id=a.id, meta={"reason": "kill switch"})
        return
    provider, action = a.payload["connector"], a.payload["action"]
    i = db.scalar(select(Integration).where(Integration.workspace_id == ws.id, Integration.provider == provider))
    if i is None or i.status != "connected" or provider not in CONNECTORS:
        audit.record(db, workspace_id=ws.id, actor="system:executor", action="integration.action_failed", object_type="approval", object_id=a.id, meta={"provider": provider, "error": "connector not connected"})
        audit.notify(db, ws.id, "integration.action_failed", f"הפעולה '{a.title}' לא בוצעה", "המחבר אינו מחובר", "danger", "/integrations")
        return
    try:
        result = CONNECTORS[provider].run(action, dict(a.payload.get("params") or {}), config(ws, provider))
    except ConnectorError as e:
        audit.record(db, workspace_id=ws.id, actor="system:executor", action="integration.action_failed", object_type="approval", object_id=a.id, meta={"provider": provider, "action": action, "error": str(e)})
        audit.notify(db, ws.id, "integration.action_failed", f"הפעולה '{a.title}' נכשלה", str(e), "danger", "/approvals")
        return  # no automatic retry for external side effects: a human decides
    audit.record(db, workspace_id=ws.id, actor="system:executor", action="integration.action_executed", object_type="approval", object_id=a.id, meta={"provider": provider, "action": action, "result": result})
    audit.notify(db, ws.id, "integration.action_executed", f"בוצע: {a.title}", f"{CONNECTORS[provider].title}", "success", "/approvals")


def request_action(db: Session, ws: Workspace, provider: str, action: str, params: dict, *, title: str, requested_by: str, mission_id: str | None = None, risk: str = "medium"):
    from nexus.core.approvals import request_approval

    conn = CONNECTORS.get(provider)
    if conn is None or action not in conn.actions:
        raise HTTPException(422, "unsupported connector action")
    payload = {"connector": provider, "action": action, "params": params, "destination": conn.title}
    return request_approval(db, workspace_id=ws.id, kind="external_action", title=title, payload=payload, risk=risk, requested_by=requested_by, mission_id=mission_id, impact=f"{conn.actions[action]} דרך {conn.title}", reason="פעולה חיצונית — דורשת אישור אנושי לכל פעולה (L4)")
