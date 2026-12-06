"""Accounts (verification, team, export, erasure) and billing."""

from __future__ import annotations

import re

from sqlalchemy import func, select

from nexus import db
from nexus.models import AuditEvent, KnowledgeItem, Membership, User, Workspace

from .conftest import create_and_plan, drain, register
from .test_hooks_mfa import FakeSMTP

H = "/api/v1"


def _smtp(monkeypatch):
    from nexus.integrations import connectors

    monkeypatch.setenv("SMTP_URL", "smtp://u:p@smtp.example.com:587")
    monkeypatch.setenv("NEXUS_MAIL_FROM", "nexus@example.com")
    monkeypatch.setattr(connectors, "SMTP_FACTORY", FakeSMTP)
    FakeSMTP.sent = []


def test_email_verification_link(client, monkeypatch):
    _smtp(monkeypatch)
    h = register(client)
    assert len(FakeSMTP.sent) == 1  # sent at sign-up
    me = client.get(f"{H}/auth/me", headers=h["headers"]).json()
    assert me["user"]["email_verified"] is False
    token = re.search(r"verify=([\w.\-]+)", FakeSMTP.sent[0].get_content()).group(1)
    assert client.post(f"{H}/auth/email/verify", json={"token": token + "x"}).status_code == 400
    assert client.post(f"{H}/auth/email/verify", json={"token": token}).json() == {"verified": True}
    assert client.get(f"{H}/auth/me", headers=h["headers"]).json()["user"]["email_verified"] is True
    assert client.post(f"{H}/auth/email/resend", headers=h["headers"]).json() == {"verified": True, "sent": False}


def test_signup_works_without_mail_configured(client, monkeypatch):
    monkeypatch.delenv("SMTP_URL", raising=False)
    h = register(client)
    assert client.post(f"{H}/auth/email/resend", headers=h["headers"]).json() == {"verified": False, "sent": False}


def _add(ws_id: str, user_id: str, role: str) -> None:
    with db.SessionLocal() as s:
        s.add(Membership(user_id=user_id, workspace_id=ws_id, role=role))
        s.commit()


def test_member_roles_and_ownership_transfer(client):
    owner = register(client)
    admin = register(client)
    _add(owner["workspace_id"], admin["user_id"], "admin")
    ah = {**admin["headers"], "X-Workspace-Id": owner["workspace_id"]}
    # admins cannot hand out ownership or touch the owner
    assert client.patch(f"{H}/settings/members/{admin['user_id']}", json={"role": "owner"}, headers=ah).status_code == 403
    assert client.delete(f"{H}/settings/members/{owner['user_id']}", headers=ah).status_code == 409
    assert client.patch(f"{H}/settings/members/{owner['user_id']}", json={"role": "viewer"}, headers=owner["headers"]).status_code == 409
    # owner transfers ownership; previous owner becomes admin
    assert client.patch(f"{H}/settings/members/{admin['user_id']}", json={"role": "owner"}, headers=owner["headers"]).status_code == 200
    with db.SessionLocal() as s:
        ws = s.get(Workspace, owner["workspace_id"])
        assert ws.owner_id == admin["user_id"]
        roles = dict(s.execute(select(Membership.user_id, Membership.role).where(Membership.workspace_id == ws.id)).all())
    assert roles == {admin["user_id"]: "owner", owner["user_id"]: "admin"}
    # new owner removes the old one
    assert client.delete(f"{H}/settings/members/{owner['user_id']}", headers=ah).status_code == 204


def test_export_has_data_but_no_secrets(client):
    h = register(client)
    client.post(f"{H}/knowledge/items", json={"title": "Pricing note", "content": "Our price is 49 ILS", "kind": "verified"}, headers=h["headers"])
    client.post(f"{H}/hooks", json={"name": "n8n", "action": "notify"}, headers=h["headers"])
    r = client.get(f"{H}/settings/export", headers=h["headers"])
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert any(i["title"] == "Pricing note" for i in data["tables"]["knowledge_items"])
    assert data["tables"]["inbound_hooks"] and all(not any("hash" in k or "token" in k for k in row) for row in data["tables"]["inbound_hooks"])


def test_export_owner_only(client):
    owner = register(client)
    viewer = register(client)
    _add(owner["workspace_id"], viewer["user_id"], "admin")
    r = client.get(f"{H}/settings/export", headers={**viewer["headers"], "X-Workspace-Id": owner["workspace_id"]})
    assert r.status_code == 403


def test_account_deletion_erases_owned_workspace(client):
    h = register(client)
    client.post(f"{H}/knowledge/items", json={"title": "Secret plan", "content": "launch in March", "kind": "verified"}, headers=h["headers"])
    create_and_plan(client, h["headers"])
    drain()
    client.post(f"{H}/assistant/ask", json={"question": "What is the plan?"}, headers=h["headers"])
    bad = client.post(f"{H}/auth/account/delete", json={"password": "wrong-password", "confirm": "DELETE"}, headers=h["headers"])
    assert bad.status_code == 401
    assert client.post(f"{H}/auth/account/delete", json={"password": "correct-horse-battery", "confirm": "nope"}, headers=h["headers"]).status_code == 422
    r = client.post(f"{H}/auth/account/delete", json={"password": "correct-horse-battery", "confirm": "DELETE"}, headers=h["headers"])
    assert r.status_code == 200, r.text
    with db.SessionLocal() as s:
        assert s.get(Workspace, h["workspace_id"]) is None
        assert s.scalar(select(func.count()).select_from(KnowledgeItem).where(KnowledgeItem.workspace_id == h["workspace_id"])) == 0
        u = s.get(User, h["user_id"])
        assert not u.is_active and u.email.endswith("@deleted.invalid") and u.name == ""
        # the append-only audit log keeps the record of the deletion
        assert s.scalar(select(AuditEvent).where(AuditEvent.action == "auth.account_deleted", AuditEvent.object_id == h["user_id"]))
    assert client.get(f"{H}/auth/me", headers=h["headers"]).status_code == 401
    assert client.post(f"{H}/auth/login", json={"email": h["email"], "password": "correct-horse-battery"}).status_code == 401
    # the address can be used again
    assert client.post(f"{H}/auth/register", json={"email": h["email"], "password": "correct-horse-battery"}).status_code == 201


def test_account_deletion_blocked_while_others_share_the_workspace(client):
    owner = register(client)
    member = register(client)
    _add(owner["workspace_id"], member["user_id"], "operator")
    r = client.post(f"{H}/auth/account/delete", json={"password": "correct-horse-battery", "confirm": "DELETE"}, headers=owner["headers"])
    assert r.status_code == 409 and "transfer ownership" in r.text
    # a plain member can leave: their own (empty) workspace is erased, the shared one stays
    assert client.post(f"{H}/auth/account/delete", json={"password": "correct-horse-battery", "confirm": "DELETE"}, headers=member["headers"]).status_code == 200
    with db.SessionLocal() as s:
        assert s.get(Workspace, owner["workspace_id"]) is not None
        assert s.get(Workspace, member["workspace_id"]) is None


# ------------------------------------------------------------------ billing
def _sign(payload: bytes, secret: str, ts: int | None = None) -> str:
    import hashlib
    import hmac
    import time

    ts = ts or int(time.time())
    return f"t={ts},v1=" + hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()


def _stripe_env(monkeypatch):
    import httpx

    from nexus import billing

    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_dummy")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test")
    monkeypatch.setenv("STRIPE_PRICE_PRO", "price_pro")
    monkeypatch.setenv("STRIPE_PRICE_BUSINESS", "price_biz")
    calls: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        if req.url.path.endswith("/checkout/sessions"):
            return httpx.Response(200, json={"id": "cs_1", "url": "https://checkout.stripe.com/c/cs_1"})
        if req.url.path.endswith("/billing_portal/sessions"):
            return httpx.Response(200, json={"url": "https://billing.stripe.com/p/1"})
        return httpx.Response(404, json={"error": {"message": "nope"}})

    monkeypatch.setattr(billing, "TRANSPORT", httpx.MockTransport(handler))
    return calls


def _event(client, ev: dict, secret: str = "whsec_test", **kw):
    import json

    payload = json.dumps(ev).encode()
    return client.post(f"{H}/billing/webhook", content=payload, headers={"Content-Type": "application/json", "Stripe-Signature": _sign(payload, secret, **kw)})


def test_billing_off_means_self_hosted_without_limits(client, monkeypatch):
    monkeypatch.delenv("STRIPE_SECRET_KEY", raising=False)
    h = register(client)
    b = client.get(f"{H}/billing", headers=h["headers"]).json()
    assert b["enabled"] is False and b["plan"] is None and b["status"] == "self_hosted"
    assert b["usage"]["ai_cap_usd"] == b["usage"]["workspace_budget_usd"]
    assert client.post(f"{H}/billing/checkout", json={"plan": "pro"}, headers=h["headers"]).status_code == 409


def test_checkout_webhook_upgrades_plan(client, monkeypatch):
    from urllib.parse import parse_qs

    calls = _stripe_env(monkeypatch)
    h = register(client)
    b = client.get(f"{H}/billing", headers=h["headers"]).json()
    assert b["plan"]["key"] == "free" and b["usage"]["ai_cap_usd"] == 5.0
    r = client.post(f"{H}/billing/checkout", json={"plan": "pro"}, headers=h["headers"])
    assert r.json()["url"].startswith("https://checkout.stripe.com/")
    sent = parse_qs(calls[0].content.decode())
    assert sent["line_items[0][price]"] == ["price_pro"] and sent["client_reference_id"] == [h["workspace_id"]]
    assert calls[0].headers["authorization"].startswith("Basic ")
    # unsigned / wrongly signed / stale events are rejected
    ev = {"id": "evt_1", "type": "checkout.session.completed", "data": {"object": {"client_reference_id": h["workspace_id"], "customer": "cus_1", "subscription": "sub_1", "metadata": {"plan": "pro"}}}}
    assert _event(client, ev, secret="whsec_wrong").status_code == 400
    assert _event(client, ev, ts=1).status_code == 400
    assert _event(client, ev).status_code == 200
    assert _event(client, ev).status_code == 200  # duplicate delivery is harmless
    b = client.get(f"{H}/billing", headers=h["headers"]).json()
    assert b["plan"]["key"] == "pro" and b["status"] == "active" and b["has_customer"]
    assert b["usage"]["ai_cap_usd"] == 50.0  # plan allows 100, the owner's own budget (50) is lower
    assert client.post(f"{H}/billing/portal", headers=h["headers"]).json()["url"].startswith("https://billing.stripe.com/")
    # subscription moved to business through the portal, then cancelled
    sub = {"id": "sub_1", "customer": "cus_1", "status": "active", "items": {"data": [{"price": {"id": "price_biz"}}]}, "metadata": {}}
    _event(client, {"id": "evt_2", "type": "customer.subscription.updated", "data": {"object": sub}})
    assert client.get(f"{H}/billing", headers=h["headers"]).json()["plan"]["key"] == "business"
    _event(client, {"id": "evt_3", "type": "invoice.payment_failed", "data": {"object": {"customer": "cus_1"}}})
    assert client.get(f"{H}/billing", headers=h["headers"]).json()["status"] == "past_due"
    notes = client.get(f"{H}/notifications", headers=h["headers"]).json()["items"]
    assert any(n["title"] == "התשלום על המנוי נכשל" for n in notes)
    _event(client, {"id": "evt_4", "type": "customer.subscription.deleted", "data": {"object": {**sub, "status": "canceled"}}})
    assert client.get(f"{H}/billing", headers=h["headers"]).json()["plan"]["key"] == "free"


def test_plan_limits_ai_spend_and_team_size(client, monkeypatch):
    from nexus.core.budget import BudgetExceeded, check_budget
    from nexus.llm.provider import LLMRequest

    _stripe_env(monkeypatch)
    h = register(client)
    with db.SessionLocal() as s:
        ws = s.get(Workspace, h["workspace_id"])
        from nexus.models import UsageEvent

        s.add(UsageEvent(workspace_id=ws.id, cost_usd=5.0, model="claude-haiku-5-5", input_tokens=1, output_tokens=1))
        s.commit()
        try:
            check_budget(s, ws, None, LLMRequest(system="s", prompt="p", purpose="task"))
            raise AssertionError("free plan cap should block")
        except BudgetExceeded as e:
            assert "plan limit" in str(e)
    second = register(client)
    third = register(client)
    assert client.post(f"{H}/settings/members", json={"email": second["email"], "role": "operator"}, headers=h["headers"]).status_code == 201
    r = client.post(f"{H}/settings/members", json={"email": third["email"], "role": "operator"}, headers=h["headers"])
    assert r.status_code == 402 and "2 members" in r.text
    # only the owner can buy
    ah = {**second["headers"], "X-Workspace-Id": h["workspace_id"]}
    assert client.post(f"{H}/billing/checkout", json={"plan": "pro"}, headers=ah).status_code == 403


def test_error_reports_carry_no_credentials_or_personal_data():
    from nexus.observability import before_send

    ev = {
        "request": {"url": "https://x/api/v1/auth/login", "headers": {"Authorization": "Bearer abc"}, "cookies": {"nexus_session": "s"}, "data": {"password": "p"}},
        "user": {"email": "a@b.c"},
        "extra": {"api_key": "sk-1", "nested": [{"token": "t", "ok": 1}], "count": 3},
    }
    out = before_send(ev)
    assert out["request"] == {"url": "https://x/api/v1/auth/login"} and "user" not in out
    assert out["extra"] == {"api_key": "[filtered]", "nested": [{"token": "[filtered]", "ok": 1}], "count": 3}


def test_search_handles_hebrew_prefixes_and_ranks_coverage(client):
    from nexus.services.knowledge import search, stem

    assert stem("והשוק") == "שוק" and stem("בשוק") == "שוק" and stem("שוק") == "שוק" and stem("prices") == "price"
    h = register(client)
    notes = [
        ("גודל השוק בישראל", "השוק הישראלי לאוטומציה לעסקים קטנים מוערך ב-200 מיליון ש״ח."),
        ("מחירון", "המחיר החודשי הוא 49 ש״ח לעסק."),
        ("שוק שוק שוק", "שוק שוק שוק שוק שוק"),
    ]
    for title, content in notes:
        client.post(f"{H}/knowledge/items", json={"title": title, "content": content}, headers=h["headers"])
    with db.SessionLocal() as s:
        hits = search(s, h["workspace_id"], "מה גודל בשוק לאוטומציה")
    assert hits and hits[0]["title"] == "גודל השוק בישראל"  # covers more of the question than the spammy note
    assert "מחירון" not in [x["title"] for x in hits]
