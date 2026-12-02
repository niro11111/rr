"""Approval & autonomy policy — section 19.

L0 Observe · L1 Draft · L2 Sandbox · L3 Reversible (pre-approved scope) · L4 External action (human, every time).

An approval binds to the *exact payload*: the stored hash is recomputed at decision
time and must equal the hash the approver saw. Any change to the payload voids it.
"""

from __future__ import annotations

from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from nexus import audit
from nexus.db import utcnow
from nexus.models import Approval
from nexus.security import payload_hash, role_at_least

AUTONOMY_LEVELS = {
    0: ("L0 — Observe", "קריאה, סיכום, ניתוח", "אין שינוי"),
    1: ("L1 — Draft", "יצירת טיוטות, תוכניות, קוד בסביבת עבודה", "אין פרסום/שליחה"),
    2: ("L2 — Sandbox", "בדיקות, סימולציות, הרצות מוגבלות", "isolated, resource limits"),
    3: ("L3 — Reversible", "פעולות פנימיות הפיכות שאושרו מראש", "scope, logs, limits"),
    4: ("L4 — External action", "שליחה, פרסום, רכישה, deployment, commitments", "אישור אנושי לכל פעולה"),
}

# Action types that always require explicit human approval (section 19)
EXTERNAL_ACTION_TYPES = {
    "send_message", "send_email", "publish", "purchase", "payment", "trade", "commitment",
    "deploy", "deploy_production", "release", "change_permissions", "delete", "share_sensitive", "change_retention",
}

DEFAULT_TTL = {"plan": timedelta(days=7), "external_action": timedelta(hours=72), "deployment": timedelta(hours=24), "spend": timedelta(hours=24)}
MIN_ROLE = {"plan": "operator", "external_action": "admin", "deployment": "admin", "spend": "owner"}


def request_approval(
    db: Session,
    *,
    workspace_id: str,
    kind: str,
    title: str,
    payload: dict,
    risk: str,
    requested_by: str,
    mission_id: str | None = None,
    impact: str = "",
    reason: str = "",
    autonomy_level: int = 4,
) -> Approval:
    a = Approval(
        workspace_id=workspace_id,
        mission_id=mission_id,
        kind=kind,
        title=title[:300],
        payload=payload,
        action_hash=payload_hash(kind, mission_id, payload),
        risk=risk,
        impact=impact,
        reason=reason,
        autonomy_level=autonomy_level,
        min_role=MIN_ROLE.get(kind, "admin"),
        requested_by=requested_by,
        expires_at=utcnow() + DEFAULT_TTL.get(kind, timedelta(hours=24)),
    )
    db.add(a)
    db.flush()
    audit.record(db, workspace_id=workspace_id, actor=requested_by, action="ApprovalRequested", object_type="approval", object_id=a.id, meta={"title": a.title, "kind": kind, "risk": risk, "hash": a.action_hash})
    return a


def expire_if_needed(db: Session, a: Approval) -> None:
    if a.status == "pending" and a.expires_at <= utcnow():
        a.status = "expired"
        audit.record(db, workspace_id=a.workspace_id, actor="system", action="approval.expired", object_type="approval", object_id=a.id)
        db.flush()


def decide(db: Session, a: Approval, *, approve: bool, presented_hash: str, user_id: str, role: str, comment: str = "") -> Approval:
    expire_if_needed(db, a)
    if a.status != "pending":
        raise HTTPException(409, f"approval is {a.status}")
    if not role_at_least(role, a.min_role):
        raise HTTPException(403, f"approving '{a.kind}' requires role '{a.min_role}' or higher")
    current = payload_hash(a.kind, a.mission_id, a.payload)
    if approve and (presented_hash != a.action_hash or current != a.action_hash):
        audit.record(db, workspace_id=a.workspace_id, actor=f"user:{user_id}", action="approval.hash_mismatch", object_type="approval", object_id=a.id, meta={"presented": presented_hash, "stored": a.action_hash, "current": current})
        raise HTTPException(409, "payload hash mismatch — the action changed since it was reviewed; re-review required")
    a.status = "approved" if approve else "rejected"
    a.approver_id = user_id
    a.comment = comment[:2000]
    a.decided_at = utcnow()
    audit.record(db, workspace_id=a.workspace_id, actor=f"user:{user_id}", action="ApprovalGranted" if approve else "approval.rejected", object_type="approval", object_id=a.id, meta={"kind": a.kind, "hash": a.action_hash, "comment": comment})
    db.flush()
    return a
