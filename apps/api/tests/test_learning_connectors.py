"""Continuous learning, automatic workflows and real connectors (with mocked transports)."""

from __future__ import annotations

import json

import httpx
import pytest
from sqlalchemy import select

from nexus import db
from nexus.integrations import connectors
from nexus.models import Artifact, AuditEvent, KnowledgeItem

from .conftest import approve_plan, create_and_plan, drain, register


@pytest.fixture
def http(monkeypatch):
    """Capture outbound HTTP calls and answer like the real providers."""
    calls: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        host, path = req.url.host, req.url.path
        if host == "api.telegram.org":
            if path.endswith("/getMe"):
                return httpx.Response(200, json={"ok": True, "result": {"username": "nexus_bot"}})
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 7}})
        if host == "api.github.com":
            if path == "/user":
                return httpx.Response(200, json={"login": "owner"})
            if path.endswith("/issues") and req.method == "POST":
                return httpx.Response(201, json={"number": 12, "html_url": "https://github.com/o/r/issues/12"})
        if host == "hooks.example.com":
            return httpx.Response(200, json={})
        return httpx.Response(404)

    monkeypatch.setattr(connectors, "TRANSPORT", httpx.MockTransport(handler))
    return calls


def _integration(client, h, provider):
    return next(i for i in client.get("/api/v1/integrations", headers=h).json()["items"] if i["provider"] == provider)


# ------------------------------------------------------------------ learning
def test_lessons_from_validation_feedback_and_rejection_are_applied(client, provider):
    h = register(client)["headers"]
    detail = create_and_plan(client, h)
    approve_plan(client, h, detail)
    drain()
    mid = detail["mission"]["id"]

    lessons = client.get("/api/v1/learning", headers=h).json()
    drafts = [x for x in lessons["items"] if x["status"] == "draft"]
    assert drafts, "quality gate (evidence=1) should produce draft lessons"
    assert all(x["source"] == "quality_gate" for x in drafts)

    # Machine lessons are not applied until a person approves them.
    provider.calls.clear()
    m2 = create_and_plan(client, h, title="Second scan", objective="Research competitors in AI automation for small businesses")
    plan_prompt = next(c.prompt for c in provider.calls if c.purpose == "plan")
    assert "Lessons learned" not in plan_prompt

    ev = next(x for x in drafts if "cited source" in x["rule"])
    assert client.patch(f"/api/v1/learning/{ev['id']}", json={"status": "verified"}, headers=h).status_code == 200

    # Human feedback is active immediately.
    r = client.post(f"/api/v1/missions/{mid}/feedback", json={"rating": 2, "comment": "תמיד לכלול טבלת השוואה בין מתחרים"}, headers=h)
    assert r.status_code == 201 and r.json()["lesson_id"]

    # Rejecting a plan with a comment teaches the planner too.
    pa = next(a for a in m2["approvals"] if a["kind"] == "plan")
    provider.calls.clear()
    client.post(f"/api/v1/approvals/{pa['id']}/reject", json={"action_hash": pa["action_hash"], "comment": "להתמקד רק בשוק הישראלי"}, headers=h)
    drain()
    plan_prompt = next(c.prompt for c in provider.calls if c.purpose == "plan")
    assert "Lessons learned" in plan_prompt
    assert "טבלת השוואה" in plan_prompt
    assert "בשוק הישראלי" in plan_prompt
    assert "cited source" in plan_prompt

    stats = client.get("/api/v1/learning", headers=h).json()["stats"]
    assert stats["applied"] >= 3 and stats["human"] >= 2


def test_recurring_lesson_is_counted_not_duplicated(client, provider):
    h = register(client)["headers"]
    for i in range(2):
        d = create_and_plan(client, h, title=f"Scan {i}")
        approve_plan(client, h, d)
        drain()
    items = client.get("/api/v1/learning", headers=h).json()["items"]
    ev = [x for x in items if "cited source" in x["rule"]]
    assert len(ev) == 1 and ev[0]["occurrences"] == 2


def test_auto_verify_setting_and_manual_rule(client, provider):
    h = register(client)["headers"]
    assert client.put("/api/v1/learning/settings", json={"auto_verify_lessons": True}, headers=h).status_code == 200
    d = create_and_plan(client, h)
    approve_plan(client, h, d)
    drain()
    items = client.get("/api/v1/learning", headers=h).json()["items"]
    assert items and all(x["status"] == "verified" for x in items)
    r = client.post("/api/v1/learning", json={"engine": "all", "rule": "Always state the currency of every amount"}, headers=h)
    assert r.status_code == 201


# ------------------------------------------------------------------ automatic workflows
def test_system_workflows_start_enabled_and_ai_ones_stay_draft(client, provider):
    h = register(client)["headers"]
    wfs = {w["key"]: w for w in client.get("/api/v1/workflows", headers=h).json()["items"]}
    for key in ("integration_health", "learning_digest", "weekly_report", "cost_watch", "knowledge_refresh"):
        assert wfs[key]["status"] == "enabled", key
    for key in ("knowledge_auto_refresh", "daily_intelligence", "opportunity_sweep"):
        assert wfs[key]["status"] == "draft", key


# ------------------------------------------------------------------ connectors
def test_telegram_notifications_and_approved_action(client, provider, http, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    h = register(client)["headers"]
    tg = _integration(client, h, "telegram")
    assert tg["adapter"]["secret_env"] == "TELEGRAM_BOT_TOKEN" and tg["has_credential"]

    r = client.post(f"/api/v1/integrations/{tg['id']}/test", headers=h).json()
    assert r["status"] == "connected", r
    assert client.patch(f"/api/v1/integrations/{tg['id']}/config", json={"values": {"chat_id": "42", "notify": True, "min_severity": "warning"}}, headers=h).status_code == 200

    # A plan approval request is a warning → delivered to Telegram through the job queue.
    http.clear()
    create_and_plan(client, h)
    drain()
    sent = [json.loads(c.content) for c in http if c.url.path.endswith("/sendMessage")]
    assert any("נדרש אישור" in s["text"] and s["chat_id"] == "42" for s in sent)
    assert "123:abc" not in json.dumps(sent)

    # Outbound action: draft → approval → executed only after approval with the exact hash.
    a = client.post(f"/api/v1/integrations/{tg['id']}/actions", json={"action": "send_message", "title": "עדכון ללקוח", "params": {"text": "שלום, הדוח מוכן"}}, headers=h).json()
    assert a["kind"] == "external_action" and a["status"] == "pending"
    http.clear()
    drain()
    assert not any(json.loads(c.content).get("text") == "שלום, הדוח מוכן" for c in http if c.url.path.endswith("/sendMessage"))
    assert client.post(f"/api/v1/approvals/{a['id']}/approve", json={"action_hash": "0" * 64}, headers=h).status_code == 409
    assert client.post(f"/api/v1/approvals/{a['id']}/approve", json={"action_hash": a["action_hash"]}, headers=h).status_code == 200
    drain()
    texts = [json.loads(c.content).get("text") for c in http if c.url.path.endswith("/sendMessage")]
    assert texts.count("שלום, הדוח מוכן") == 1
    with db.SessionLocal() as s:
        assert s.scalar(select(AuditEvent).where(AuditEvent.action == "integration.action_executed", AuditEvent.object_id == a["id"])) is not None


def test_weekly_report_workflow_is_always_delivered(client, provider, http, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    h = register(client)["headers"]
    tg = _integration(client, h, "telegram")
    client.post(f"/api/v1/integrations/{tg['id']}/test", headers=h)
    client.patch(f"/api/v1/integrations/{tg['id']}/config", json={"values": {"chat_id": "42", "notify": True, "min_severity": "danger"}}, headers=h)
    wf = next(w for w in client.get("/api/v1/workflows", headers=h).json()["items"] if w["key"] == "weekly_report")
    http.clear()
    assert client.post(f"/api/v1/workflows/{wf['id']}/run", headers=h).status_code == 200
    drain()
    with db.SessionLocal() as s:
        assert s.scalar(select(Artifact).where(Artifact.kind == "ops_report")) is not None
    assert any("הסיכום השבועי מוכן" in json.loads(c.content)["text"] for c in http if c.url.path.endswith("/sendMessage"))


def test_github_issue_from_agent_proposal_route_and_health(client, provider, http, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_x")
    h = register(client)["headers"]
    gh = _integration(client, h, "github")
    assert client.post(f"/api/v1/integrations/{gh['id']}/test", headers=h).json()["status"] == "connected"
    assert client.patch(f"/api/v1/integrations/{gh['id']}/config", json={"values": {"notify": True}}, headers=h).status_code == 422
    client.patch(f"/api/v1/integrations/{gh['id']}/config", json={"values": {"default_repo": "o/r"}}, headers=h)
    a = client.post(f"/api/v1/integrations/{gh['id']}/actions", json={"action": "create_issue", "title": "Bug report", "params": {"title": "Login fails", "text": "steps…"}}, headers=h).json()
    client.post(f"/api/v1/approvals/{a['id']}/approve", json={"action_hash": a["action_hash"]}, headers=h)
    drain()
    posts = [c for c in http if c.method == "POST" and c.url.path == "/repos/o/r/issues"]
    assert len(posts) == 1 and posts[0].headers["authorization"] == "Bearer ghp_x"

    # token revoked → scheduled health check marks it and alerts
    def deny(req):
        return httpx.Response(401)

    monkeypatch.setattr(connectors, "TRANSPORT", httpx.MockTransport(deny))
    from nexus.integrations import service
    from nexus.models import Notification, Workspace

    with db.SessionLocal() as s:
        ws = s.scalars(select(Workspace)).first()
        assert service.health_tick(s, ws)["github"] == "error"
        s.commit()
        assert s.scalar(select(Notification).where(Notification.event == "integration.down")) is not None


def test_webhook_signature_and_slack_url_validation(client, provider, http, monkeypatch):
    monkeypatch.setenv("NEXUS_WEBHOOK_URL", "https://hooks.example.com/n")
    monkeypatch.setenv("NEXUS_WEBHOOK_URL_SECRET", "s3cret")
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://evil.example.com/x")
    h = register(client)["headers"]
    wh = _integration(client, h, "webhook")
    assert client.post(f"/api/v1/integrations/{wh['id']}/test", headers=h).json()["status"] == "connected"
    import hashlib
    import hmac

    req = http[-1]
    assert req.headers["x-nexus-signature"] == "sha256=" + hmac.new(b"s3cret", req.content, hashlib.sha256).hexdigest()
    sl = client.post(f"/api/v1/integrations/{_integration(client, h, 'slack')['id']}/test", headers=h).json()
    assert sl["status"] != "connected" and "hooks.slack.com" in sl["last_error"]


def test_email_with_fake_smtp(client, provider, monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, host, port):
            self.host = host

        def login(self, u, p):
            assert (u, p) == ("me@x.com", "pw")

        def send_message(self, msg):
            sent.append(msg)

        def quit(self):
            pass

    monkeypatch.setattr(connectors, "SMTP_FACTORY", FakeSMTP)
    monkeypatch.setenv("SMTP_URL", "smtp://me%40x.com:pw@smtp.example.com:587")
    h = register(client)["headers"]
    em = _integration(client, h, "email_smtp")
    assert client.post(f"/api/v1/integrations/{em['id']}/test", headers=h).json()["status"] == "connected"
    assert not sent  # the test never sends mail
    client.patch(f"/api/v1/integrations/{em['id']}/config", json={"values": {"from": "nexus@x.com", "to": "me@x.com", "notify": True}}, headers=h)
    assert client.post(f"/api/v1/integrations/{em['id']}/test-notification", headers=h).status_code == 200
    assert sent and sent[0]["To"] == "me@x.com"


def test_viewer_cannot_configure_and_secrets_never_returned(client, provider, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "999:secret-token")
    owner = register(client)
    v = register(client)
    client.post("/api/v1/settings/members", json={"email": v["email"], "role": "viewer"}, headers=owner["headers"])
    vh = {**v["headers"], "X-Workspace-Id": owner["workspace_id"]}
    tg = _integration(client, owner["headers"], "telegram")
    assert client.patch(f"/api/v1/integrations/{tg['id']}/config", json={"values": {"chat_id": "1"}}, headers=vh).status_code == 403
    assert client.post(f"/api/v1/integrations/{tg['id']}/test", headers=vh).status_code == 403
    body = client.get("/api/v1/integrations", headers=owner["headers"]).text
    assert "secret-token" not in body
    with db.SessionLocal() as s:
        assert not s.scalars(select(KnowledgeItem)).all()
