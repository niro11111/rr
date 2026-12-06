"""Plans and subscription management (Stripe)."""

from __future__ import annotations

import json
import logging
import os

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from nexus import audit, billing, mailer
from nexus.core.budget import month_spend
from nexus.db import get_db
from nexus.deps import Ctx, ctx

router = APIRouter(prefix="/billing", tags=["billing"])
log = logging.getLogger("nexus.billing")


@router.get("")
def billing_status(c: Ctx = Depends(ctx)):
    plan = billing.plan_of(c.workspace)
    st = billing.state(c.workspace)
    return {
        "enabled": billing.enabled(),
        "plan": plan.public() if plan else None,
        "status": st.get("status") or ("active" if plan else "self_hosted"),
        "current_period_end": st.get("current_period_end"),
        "cancel_at_period_end": bool(st.get("cancel_at_period_end")),
        "has_customer": bool(st.get("customer")),
        "plans": [p.public() for p in billing.PLANS.values()],
        "usage": {
            "ai_spend_usd": round(month_spend(c.db, c.ws_id), 4),
            "ai_cap_usd": billing.ai_cap(c.workspace),
            "workspace_budget_usd": c.workspace.monthly_budget_usd,
        },
    }


class CheckoutIn(BaseModel):
    plan: str = Field(pattern="^(pro|business)$")


@router.post("/checkout")
def checkout(body: CheckoutIn, c: Ctx = Depends(ctx)):
    c.require("owner")
    try:
        url = billing.checkout_url(c.workspace, body.plan, c.user.email, mailer.public_url())
    except billing.BillingError as e:
        raise HTTPException(409, str(e)) from None
    audit.record(
        c.db,
        workspace_id=c.ws_id,
        actor=c.actor,
        action="billing.checkout_started",
        object_type="workspace",
        object_id=c.ws_id,
        meta={"plan": body.plan},
    )
    c.db.commit()
    return {"url": url}


@router.post("/portal")
def portal(c: Ctx = Depends(ctx)):
    c.require("owner")
    try:
        return {"url": billing.portal_url(c.workspace, mailer.public_url())}
    except billing.BillingError as e:
        raise HTTPException(409, str(e)) from None


@router.post("/webhook")
async def webhook(request: Request, db: Session = Depends(get_db)):
    """Stripe → NEXUS. Authenticated by the Stripe-Signature HMAC, not by a session."""
    secret = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
    payload = await request.body()
    if not secret or not billing.verify_signature(payload, request.headers.get("stripe-signature", ""), secret):
        raise HTTPException(400, "invalid signature")
    try:
        event = json.loads(payload)
    except ValueError:
        raise HTTPException(400, "invalid payload") from None
    ws, outcome = billing.apply_event(db, event)
    if ws is not None and outcome != "duplicate" and not outcome.startswith("ignored"):
        audit.record(
            db,
            workspace_id=ws.id,
            actor="system:stripe",
            action="billing.event",
            object_type="workspace",
            object_id=ws.id,
            meta={"type": event.get("type"), "outcome": outcome},
        )
        if outcome == "payment failed":
            audit.notify(
                db,
                ws.id,
                "billing.payment_failed",
                "התשלום על המנוי נכשל",
                "עדכן אמצעי תשלום כדי להמשיך בתוכנית הנוכחית.",
                severity="warning",
                link="/billing",
            )
        db.commit()
    log.info("stripe event %s → %s", event.get("type"), outcome)
    return {"received": True}
