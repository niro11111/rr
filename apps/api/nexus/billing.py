"""Subscriptions through Stripe (Checkout + Customer Portal + signed webhooks).

Billing is off unless STRIPE_SECRET_KEY is set. Off = self-hosted mode: no plan limits, the owner's
own monthly AI budget is the only cap. On = every workspace has a plan (free until it subscribes) and
the plan caps AI spend per month and team size. Card data never touches NEXUS — Stripe hosts the
payment pages; NEXUS keeps only the customer/subscription ids and the plan.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time
from dataclasses import dataclass

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from nexus.models import Workspace

API = "https://api.stripe.com/v1"
TRANSPORT: httpx.BaseTransport | None = None  # tests inject a mock transport
SIGNATURE_TOLERANCE_S = 300


class BillingError(Exception):
    pass


@dataclass(frozen=True)
class Plan:
    key: str
    name: str
    ai_cap_usd: float  # monthly AI spend included
    max_members: int
    price_env: str = ""  # env var holding the Stripe Price id

    def public(self) -> dict:
        return {
            "key": self.key,
            "name": self.name,
            "ai_cap_usd": self.ai_cap_usd,
            "max_members": self.max_members,
            "purchasable": bool(self.price_env and os.environ.get(self.price_env)),
        }


PLANS: dict[str, Plan] = {
    "free": Plan("free", "Free", ai_cap_usd=5.0, max_members=2),
    "pro": Plan("pro", "Pro", ai_cap_usd=100.0, max_members=10, price_env="STRIPE_PRICE_PRO"),
    "business": Plan("business", "Business", ai_cap_usd=1000.0, max_members=50, price_env="STRIPE_PRICE_BUSINESS"),
}
INACTIVE = {"canceled", "unpaid", "incomplete_expired"}


def enabled() -> bool:
    return bool(os.environ.get("STRIPE_SECRET_KEY"))


def state(ws: Workspace) -> dict:
    return dict((ws.settings or {}).get("billing") or {})


def _save(ws: Workspace, st: dict) -> None:
    ws.settings = {**(ws.settings or {}), "billing": st}


def plan_of(ws: Workspace) -> Plan | None:
    """None when billing is off (self-hosted: unlimited)."""
    if not enabled():
        return None
    return PLANS.get(state(ws).get("plan", "free"), PLANS["free"])


def ai_cap(ws: Workspace) -> float:
    plan = plan_of(ws)
    return ws.monthly_budget_usd if plan is None else min(ws.monthly_budget_usd, plan.ai_cap_usd)


def member_limit(ws: Workspace) -> int | None:
    plan = plan_of(ws)
    return None if plan is None else plan.max_members


# ------------------------------------------------------------------ Stripe REST
def _stripe(path: str, data: dict) -> dict:
    key = os.environ.get("STRIPE_SECRET_KEY", "")
    if not key:
        raise BillingError("billing is not configured")
    with httpx.Client(transport=TRANSPORT, timeout=20.0) as c:
        r = c.post(f"{API}{path}", data=data, auth=(key, ""), headers={"Stripe-Version": "2024-06-20"})
    if r.status_code >= 400:
        try:
            msg = r.json().get("error", {}).get("message", "")
        except ValueError:
            msg = ""
        raise BillingError(f"stripe error {r.status_code}: {msg[:200]}")
    return r.json()


def checkout_url(ws: Workspace, plan_key: str, email: str, base_url: str) -> str:
    plan = PLANS.get(plan_key)
    price = os.environ.get(plan.price_env, "") if plan and plan.price_env else ""
    if not price:
        raise BillingError(f"plan '{plan_key}' is not for sale")
    st = state(ws)
    data = {
        "mode": "subscription",
        "line_items[0][price]": price,
        "line_items[0][quantity]": "1",
        "success_url": f"{base_url}/billing?status=success",
        "cancel_url": f"{base_url}/billing?status=cancelled",
        "client_reference_id": ws.id,
        "metadata[workspace_id]": ws.id,
        "metadata[plan]": plan_key,
        "subscription_data[metadata][workspace_id]": ws.id,
        "subscription_data[metadata][plan]": plan_key,
        "allow_promotion_codes": "true",
    }
    if st.get("customer"):
        data["customer"] = st["customer"]
    else:
        data["customer_email"] = email
    return _stripe("/checkout/sessions", data)["url"]


def portal_url(ws: Workspace, base_url: str) -> str:
    customer = state(ws).get("customer")
    if not customer:
        raise BillingError("no subscription yet")
    return _stripe("/billing_portal/sessions", {"customer": customer, "return_url": f"{base_url}/billing"})["url"]


# ------------------------------------------------------------------ webhooks
def verify_signature(payload: bytes, header: str, secret: str, now: float | None = None) -> bool:
    """Stripe-Signature: t=<ts>,v1=<hex hmac of "<ts>.<payload>">. Rejects stale timestamps (replay)."""
    parts: dict[str, list[str]] = {}
    for item in header.split(","):
        k, _, v = item.strip().partition("=")
        parts.setdefault(k, []).append(v)
    try:
        ts = int(parts.get("t", ["0"])[0])
    except ValueError:
        return False
    if abs((now or time.time()) - ts) > SIGNATURE_TOLERANCE_S:
        return False
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, sig) for sig in parts.get("v1", []))


def _plan_for_price(price_id: str) -> str | None:
    for p in PLANS.values():
        if p.price_env and os.environ.get(p.price_env) == price_id:
            return p.key
    return None


def _find_ws(db: Session, obj: dict) -> Workspace | None:
    ws_id = (obj.get("metadata") or {}).get("workspace_id") or obj.get("client_reference_id")
    if ws_id:
        return db.get(Workspace, ws_id)
    customer = obj.get("customer")
    if customer:
        for ws in db.scalars(select(Workspace)):
            if state(ws).get("customer") == customer:
                return ws
    return None


def apply_event(db: Session, event: dict) -> tuple[Workspace | None, str]:
    """Update the workspace's plan from one Stripe event. Returns (workspace, what happened)."""
    etype = event.get("type", "")
    obj = (event.get("data") or {}).get("object") or {}
    ws = _find_ws(db, obj)
    if ws is None:
        return None, "ignored: no workspace"
    st = state(ws)
    seen = st.get("events", [])
    if event.get("id") in seen:
        return ws, "duplicate"
    if etype == "checkout.session.completed":
        st.update(customer=obj.get("customer"), subscription=obj.get("subscription"), status="active")
        st["plan"] = (obj.get("metadata") or {}).get("plan") or st.get("plan", "free")
        outcome = f"subscribed: {st['plan']}"
    elif etype in ("customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"):
        status = "canceled" if etype.endswith("deleted") else obj.get("status", "")
        items = (obj.get("items") or {}).get("data") or []
        plan = _plan_for_price(((items[0] if items else {}).get("price") or {}).get("id", "")) or (obj.get("metadata") or {}).get("plan")
        st.update(customer=obj.get("customer") or st.get("customer"), subscription=obj.get("id"), status=status)
        st["current_period_end"] = obj.get("current_period_end")
        st["cancel_at_period_end"] = bool(obj.get("cancel_at_period_end"))
        st["plan"] = "free" if status in INACTIVE else (plan or st.get("plan", "free"))
        outcome = f"subscription {status}: {st['plan']}"
    elif etype == "invoice.payment_failed":
        st["status"] = "past_due"
        outcome = "payment failed"
    elif etype == "invoice.paid":
        if st.get("status") == "past_due":
            st["status"] = "active"
        outcome = "invoice paid"
    else:
        return ws, f"ignored: {etype}"
    st["events"] = [*seen, event.get("id")][-50:]
    _save(ws, st)
    return ws, outcome
