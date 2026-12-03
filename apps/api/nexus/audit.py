"""Audit trail + domain event bus (sections 20, 22).

Every state change emits a domain event. Events are persisted append-only in
``audit_events`` (event_id, workspace_id, timestamp, actor, object_ref,
schema_version, trace_id) and fan out to in-process subscribers (notifications).
"""

from __future__ import annotations

import contextvars
import logging
import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from nexus.models import AuditEvent, Notification
from nexus.security import redact

log = logging.getLogger("nexus.audit")

trace_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="")


def current_trace_id() -> str:
    tid = trace_id_var.get()
    if not tid:
        tid = uuid.uuid4().hex
        trace_id_var.set(tid)
    return tid


# Domain events from section 22
DOMAIN_EVENTS = {
    "MissionCreated",
    "PlanApproved",
    "TaskAssigned",
    "TaskStarted",
    "ArtifactCreated",
    "ValidationFailed",
    "ApprovalRequested",
    "ApprovalGranted",
    "WorkflowTriggered",
    "CostLimitReached",
    "MissionCompleted",
}

Subscriber = Callable[[Session, AuditEvent], None]
_subscribers: dict[str, list[Subscriber]] = {}


def subscribe(action: str, fn: Subscriber) -> None:
    _subscribers.setdefault(action, []).append(fn)


def record(
    db: Session,
    *,
    workspace_id: str | None,
    actor: str,
    action: str,
    object_type: str,
    object_id: str = "",
    meta: dict[str, Any] | None = None,
) -> AuditEvent:
    ev = AuditEvent(
        workspace_id=workspace_id,
        actor=actor,
        action=action,
        object_type=object_type,
        object_id=object_id or "",
        meta=redact(meta or {}),
        trace_id=current_trace_id(),
    )
    db.add(ev)
    db.flush()
    for fn in _subscribers.get(action, []):
        try:
            fn(db, ev)
        except Exception:  # subscribers must never break the producer
            log.exception("event subscriber failed for %s", action)
    return ev


def notify(
    db: Session,
    workspace_id: str,
    event: str,
    title: str,
    body: str = "",
    severity: str = "info",
    link: str = "",
    user_id: str | None = None,
) -> None:
    n = Notification(workspace_id=workspace_id, user_id=user_id, event=event, title=title, body=body, severity=severity, link=link)
    db.add(n)
    db.flush()
    # Forward to external channels the admin connected (Slack/Telegram/email/webhook) via the job queue.
    from nexus.integrations.service import dispatch

    try:
        dispatch(db, n)
    except Exception:  # delivery must never break the producer
        log.exception("notification dispatch failed")


def _on_approval_requested(db: Session, ev: AuditEvent) -> None:
    if ev.workspace_id:
        notify(db, ev.workspace_id, ev.action, "נדרש אישור: " + str(ev.meta.get("title", "")), severity="warning", link="/approvals")


def _on_cost_limit(db: Session, ev: AuditEvent) -> None:
    if ev.workspace_id:
        notify(db, ev.workspace_id, ev.action, "חריגת תקציב — המשימה נעצרה", str(ev.meta.get("detail", "")), "danger", f"/missions/{ev.object_id}")


def _on_mission_completed(db: Session, ev: AuditEvent) -> None:
    if ev.workspace_id:
        notify(db, ev.workspace_id, ev.action, "משימה הושלמה: " + str(ev.meta.get("title", "")), severity="success", link=f"/missions/{ev.object_id}")


def _on_validation_failed(db: Session, ev: AuditEvent) -> None:
    if ev.workspace_id:
        notify(db, ev.workspace_id, ev.action, "בדיקת איכות דורשת סקירה", str(ev.meta.get("detail", "")), "warning", f"/missions/{ev.object_id}")


subscribe("ApprovalRequested", _on_approval_requested)
subscribe("CostLimitReached", _on_cost_limit)
subscribe("MissionCompleted", _on_mission_completed)
subscribe("ValidationFailed", _on_validation_failed)
