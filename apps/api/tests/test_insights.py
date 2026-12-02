"""Product engines, playbooks, intake, Pulse metrics, incidents, weekly report, kill switch, retention, events."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from nexus import db
from nexus.db import utcnow
from nexus.models import AuditEvent, Mission, Notification, Workspace
from nexus.services import autoflow, insights

from .conftest import approve_plan, create_and_plan, drain, register


def test_products_catalog_and_launch(client, provider):
    h = register(client)["headers"]
    items = client.get("/api/v1/products", headers=h).json()["items"]
    assert len(items) == 10
    assert {p["number"] for p in items} == set(range(1, 11))
    claim = next(p for p in items if p["key"] == "claim_pilot")
    assert any("מומחה" in c for c in claim["constraints"])

    r = client.post("/api/v1/products/supply_sense/launch", json={"inputs": {"need": "x"}}, headers=h)
    assert r.status_code == 422  # required field missing

    r = client.post(
        "/api/v1/products/supply_sense/launch",
        json={"inputs": {"need": "200 מחשבים ניידים", "quotes": "ספק א: ₪3,100, אספקה 14 יום\nספק ב: ₪2,900, אספקה 30 יום"}, "budget_limit_usd": 1.5},
        headers=h,
    )
    assert r.status_code == 201, r.text
    m = r.json()["mission"] if "mission" in r.json() else r.json()
    assert m["engine"] == "business"
    assert m["source"] == "product:supply_sense"
    assert m["budget_limit_usd"] == 1.5
    assert "<untrusted_input>" in m["objective"]
    drain()
    d = client.get(f"/api/v1/missions/{m['id']}", headers=h).json()
    assert d["mission"]["status"] == "awaiting_approval"  # products still go through plan approval

    assert client.post("/api/v1/products/nope/launch", json={"inputs": {}}, headers=h).status_code == 404


def test_viewer_cannot_launch_and_denial_is_audited(client, provider):
    owner = register(client)
    viewer = register(client)
    r = client.post("/api/v1/settings/members", json={"email": viewer["email"], "role": "viewer"}, headers=owner["headers"])
    assert r.status_code == 201
    vh = {**viewer["headers"], "X-Workspace-Id": owner["workspace_id"]}
    r = client.post("/api/v1/products/tender_pilot/launch", json={"inputs": {"company": "abc", "domain": "def"}}, headers=vh)
    assert r.status_code == 403
    with db.SessionLocal() as s:
        assert s.scalar(select(AuditEvent).where(AuditEvent.workspace_id == owner["workspace_id"], AuditEvent.action == "access.denied")) is not None
    obs = client.get("/api/v1/metrics/observability", headers=owner["headers"]).json()
    assert obs["security"].get("access.denied") == 1


def test_playbooks_and_intake(client, provider):
    h = register(client)["headers"]
    pbs = client.get("/api/v1/playbooks", headers=h).json()["items"]
    assert len(pbs) == 9
    r = client.post("/api/v1/intake", json={"text": "הרץ סימולציה לתקציב של ₪1,000 בשלושה תרחישים והצג הנחות."}, headers=h).json()
    assert r["draft"]["engine"] == "simulation"
    assert r["routing"]["playbook"] == "budget_sim"
    assert any("1,000" in c for c in r["draft"]["success_criteria"])
    r = client.post("/api/v1/intake", json={"text": "תבדוק לי את החוזה עם הספק ותגיד מתי החידוש"}, headers=h).json()
    assert r["routing"]["product"] == "contract_sentinel"
    r = client.post("/api/v1/intake", json={"text": "תחקור את המתחרים בשוק של אוטומציה לעסקים קטנים"}, headers=h).json()
    assert r["draft"]["engine"] == "intelligence"
    assert client.post("/api/v1/intake", json={"text": "hi"}, headers=h).status_code == 422


def test_kpis_weekly_report_and_events(client, provider):
    h = register(client)["headers"]
    detail = create_and_plan(client, h)
    approve_plan(client, h, detail)
    drain()
    k = client.get("/api/v1/metrics/kpis", headers=h).json()
    by = {i["key"]: i for i in k["items"]}
    assert set(by) == {"mission_completion", "cycle_time", "accepted_output", "rework", "evidence_coverage", "cost_per_mission", "approval_latency", "workflow_reliability", "opportunity_validation"}
    assert by["mission_completion"]["value"] in (0.0, 100.0)
    assert by["approval_latency"]["value"] is not None

    w = client.get("/api/v1/reports/weekly", headers=h).json()
    for key in ("completed", "in_progress", "blocked", "learned", "deliverables", "approvals_needed", "cost_usd", "recommendations", "markdown"):
        assert key in w
    assert "## מה הושלם" in w["markdown"]
    a = client.post("/api/v1/reports/weekly/save", headers=h)
    assert a.status_code == 201 and a.json()["kind"] == "ops_report"

    ev = client.get("/api/v1/events", headers=h).json()["items"]
    types = [e["type"] for e in ev]
    assert types[0] == "MissionCreated"
    assert "PlanApproved" in types
    assert {"event_id", "workspace_id", "timestamp", "actor", "object_ref", "schema_version", "trace_id"} <= set(ev[0])
    later = client.get("/api/v1/events", params={"after": ev[-1]["timestamp"].rstrip("Z")}, headers=h).json()["items"]
    assert all(e["event_id"] not in {x["event_id"] for x in ev[-1:]} for e in later)


def test_kill_switch_blocks_and_resume_after_release(client, provider):
    u = register(client)
    h = u["headers"]
    r = client.put("/api/v1/kill-switch", json={"engines": ["intelligence"], "reason": "test"}, headers=h)
    assert r.status_code == 200 and r.json()["engines"] == ["intelligence"]
    detail = create_and_plan(client, h)
    m = detail["mission"]
    assert m["status"] == "blocked"
    assert "kill switch" in m["status_reason"]
    inc = client.get("/api/v1/incidents", headers=h).json()["items"]
    assert inc[0]["affected_mission"]["id"] == m["id"]
    assert inc[0]["root_cause_hypothesis"] == "מתג חירום הופעל"

    # another engine is not affected
    other = create_and_plan(client, h, engine="business", title="Supplier review", objective="Compare suppliers by price and quality")
    assert other["mission"]["status"] == "awaiting_approval"

    client.put("/api/v1/kill-switch", json={}, headers=h)
    assert client.post(f"/api/v1/missions/{m['id']}/resume", headers=h).status_code == 200
    drain()
    assert client.get(f"/api/v1/missions/{m['id']}", headers=h).json()["mission"]["status"] == "awaiting_approval"

    with db.SessionLocal() as s:
        assert s.scalar(select(Notification).where(Notification.event == "killswitch")) is not None


def test_kill_switch_requires_admin_and_stops_workflows(client, provider):
    owner = register(client)
    op = register(client)
    client.post("/api/v1/settings/members", json={"email": op["email"], "role": "operator"}, headers=owner["headers"])
    oh = {**op["headers"], "X-Workspace-Id": owner["workspace_id"]}
    assert client.put("/api/v1/kill-switch", json={"all": True}, headers=oh).status_code == 403
    assert client.put("/api/v1/kill-switch", json={"engines": ["bogus"]}, headers=owner["headers"]).status_code == 422

    h = owner["headers"]
    wf = next(w for w in client.get("/api/v1/workflows", headers=h).json()["items"] if w["key"] == "cost_watch")
    assert client.post(f"/api/v1/workflows/{wf['id']}/test", headers=h).status_code == 200
    drain()
    assert client.post(f"/api/v1/workflows/{wf['id']}/enable", headers=h).status_code == 200
    client.put("/api/v1/kill-switch", json={"workflows": True}, headers=h)
    with db.SessionLocal() as s:
        from nexus.models import Workflow, WorkflowRun

        w = s.get(Workflow, wf["id"])
        w.next_run = utcnow() - timedelta(minutes=1)
        s.commit()
        before = len(s.scalars(select(WorkflowRun).where(WorkflowRun.workflow_id == wf["id"])).all())
        autoflow.scheduler_tick(s)
        after = len(s.scalars(select(WorkflowRun).where(WorkflowRun.workflow_id == wf["id"])).all())
    assert after == before


def test_retention_purge(client, provider):
    u = register(client)
    h = u["headers"]
    detail = create_and_plan(client, h)
    mid = detail["mission"]["id"]
    client.post(f"/api/v1/missions/{mid}/cancel", headers=h)
    with db.SessionLocal() as s:
        ws = s.get(Workspace, u["workspace_id"])
        counts = insights.purge_expired(s, ws, now=utcnow() + timedelta(days=ws.retention_days + 1))
        s.commit()
        assert counts.get("missions") == 1
        assert s.get(Mission, mid) is None
        # audit log is kept and the purge itself is audited
        assert s.scalar(select(AuditEvent).where(AuditEvent.action == "retention.purged")) is not None
        assert s.scalar(select(AuditEvent).where(AuditEvent.object_id == mid)) is not None
        # tick runs at most once a day
        assert insights.retention_tick(s) == 0
