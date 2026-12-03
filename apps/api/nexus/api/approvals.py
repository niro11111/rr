from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from nexus.api import serial
from nexus.core import approvals as policy
from nexus.core import orchestrator
from nexus.deps import Ctx, ctx
from nexus.integrations import service as integrations
from nexus.models import Approval

router = APIRouter(prefix="/approvals", tags=["approvals"])


class DecisionIn(BaseModel):
    action_hash: str = Field(default="", max_length=64)
    comment: str = Field(default="", max_length=2000)


@router.get("")
def list_approvals(c: Ctx = Depends(ctx), status: str | None = "pending", limit: int = 100):
    q = c.scoped(Approval)
    if status:
        q = q.where(Approval.status.in_(status.split(",")))
    rows = c.db.scalars(q.order_by(Approval.created_at.desc()).limit(min(limit, 500))).all()
    for a in rows:
        policy.expire_if_needed(c.db, a)
    c.db.commit()
    return {"items": [serial.approval(a) for a in rows], "levels": {k: {"name": v[0], "actions": v[1], "limit": v[2]} for k, v in policy.AUTONOMY_LEVELS.items()}}


@router.get("/{approval_id}")
def get_approval(approval_id: str, c: Ctx = Depends(ctx)):
    return serial.approval(c.get(Approval, approval_id))


def _decide(approval_id: str, body: DecisionIn, c: Ctx, approve: bool):
    c.require("operator")
    a = c.get(Approval, approval_id)
    policy.decide(c.db, a, approve=approve, presented_hash=body.action_hash, user_id=c.user.id, role=c.role, comment=body.comment)
    if a.kind == "plan":
        orchestrator.on_plan_decision(c.db, a, approved=approve, actor=c.actor)
    if approve and a.kind == "external_action":
        # Executed by the worker through a connected connector; the payload hash is re-verified there.
        integrations.on_approved(c.db, a)
    c.db.commit()
    return serial.approval(a)


@router.post("/{approval_id}/approve")
def approve(approval_id: str, body: DecisionIn, c: Ctx = Depends(ctx)):
    return _decide(approval_id, body, c, True)


@router.post("/{approval_id}/reject")
def reject(approval_id: str, body: DecisionIn, c: Ctx = Depends(ctx)):
    return _decide(approval_id, body, c, False)
