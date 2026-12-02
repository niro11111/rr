"""The ten acceptance tests from Blueprint section 38."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select

from nexus import db
from nexus.core.budget import ToolNotAllowed, authorize_tools, metered_call
from nexus.db import utcnow
from nexus.llm.provider import LLMRequest
from nexus.models import Agent, Approval, KnowledgeItem, Mission, Workflow, Workspace

from .conftest import approve_plan, create_and_plan, drain, register


# 1
def test_unauthenticated_user_cannot_access_workspace(client):
    assert client.get("/api/v1/missions").status_code == 401
    assert client.get("/api/v1/dashboard").status_code == 401
    assert client.post("/api/v1/missions", json={"title": "xxx", "objective": "yyyyy"}).status_code == 401
    assert client.get("/api/v1/missions", headers={"Authorization": "Bearer not-a-token"}).status_code == 401


# 2
def test_cross_workspace_queries_return_no_data(client, provider):
    a, b = register(client), register(client)
    detail = create_and_plan(client, a["headers"])
    mid = detail["mission"]["id"]
    # B cannot see A's mission, tasks, approvals or artifacts
    assert client.get(f"/api/v1/missions/{mid}", headers=b["headers"]).status_code == 404
    assert client.get(f"/api/v1/tasks?mission_id={mid}", headers=b["headers"]).status_code == 404
    assert client.get("/api/v1/missions", headers=b["headers"]).json()["items"] == []
    assert client.get("/api/v1/approvals", headers=b["headers"]).json()["items"] == []
    appr = detail["approvals"][0]
    assert client.post(f"/api/v1/approvals/{appr['id']}/approve", json={"action_hash": appr["action_hash"]}, headers=b["headers"]).status_code == 404
    # B cannot switch into A's workspace by header
    spoof = {**b["headers"], "X-Workspace-Id": a["workspace_id"]}
    assert client.get("/api/v1/missions", headers=spoof).status_code == 404


# 3
def test_agent_cannot_call_tools_outside_allowlist(client, provider):
    u = register(client)
    with db.SessionLocal() as s:
        agent = s.scalar(select(Agent).where(Agent.workspace_id == u["workspace_id"], Agent.key == "cfo_analyst"))
        ws = s.get(Workspace, u["workspace_id"])
        assert "web_search" not in agent.tool_scope
        with pytest.raises(ToolNotAllowed):
            authorize_tools(agent, ["web_search"])
        with pytest.raises(ToolNotAllowed):
            metered_call(s, ws, LLMRequest(system="x", prompt="y", purpose="task", tools=["web_search"]), agent=agent)
    assert provider.calls == []  # the model was never called


# 4
def test_mission_stops_at_budget_threshold(client, provider):
    u = register(client)
    provider.model = "claude-opus-5-5"
    provider.input_tokens, provider.output_tokens = 20_000, 10_000  # ≈ $0.28 per call
    detail = create_and_plan(client, u["headers"], budget_limit_usd=0.5)
    approve_plan(client, u["headers"], detail)
    drain()
    m = client.get(f"/api/v1/missions/{detail['mission']['id']}", headers=u["headers"]).json()["mission"]
    assert m["status"] == "blocked"
    assert "budget" in m["status_reason"]
    assert m["spent_usd"] <= 0.5 + 0.3  # at most one call past the threshold, then hard stop
    events = client.get("/api/v1/audit/events?action=CostLimitReached", headers=u["headers"]).json()["items"]
    assert events


# 5
def test_approval_fails_if_payload_hash_differs(client, provider):
    u = register(client)
    detail = create_and_plan(client, u["headers"])
    appr = detail["approvals"][0]
    # wrong hash presented
    r = client.post(f"/api/v1/approvals/{appr['id']}/approve", json={"action_hash": "0" * 64}, headers=u["headers"])
    assert r.status_code == 409
    # payload tampered after review → stored hash no longer matches
    with db.SessionLocal() as s:
        a = s.get(Approval, appr["id"])
        a.payload = {**a.payload, "budget_limit_usd": 999}
        s.commit()
    r = client.post(f"/api/v1/approvals/{appr['id']}/approve", json={"action_hash": appr["action_hash"]}, headers=u["headers"])
    assert r.status_code == 409
    assert client.get(f"/api/v1/missions/{detail['mission']['id']}", headers=u["headers"]).json()["mission"]["status"] == "awaiting_approval"


# 6
def test_workflow_retry_limit_prevents_runaway(client, provider):
    u = register(client)
    with db.SessionLocal() as s:
        wf = s.scalar(select(Workflow).where(Workflow.workspace_id == u["workspace_id"], Workflow.key == "daily_intelligence"))
        wf.config = {**wf.config, "topic": "AI agents"}
        wf.policy = {**wf.policy, "max_retries": 2}
        wf.verified, wf.status = True, "enabled"
        wf.trigger = {"type": "interval", "every_minutes": 15}
        ws = s.get(Workspace, u["workspace_id"])
        ws.monthly_budget_usd = 0.0  # every run fails: budget would be exceeded
        s.commit()
        wf_id = wf.id
    for _ in range(3):  # three scheduled firings
        r = client.post(f"/api/v1/workflows/{wf_id}/run", headers=u["headers"])
        assert r.status_code == 200, r.text
        drain()
    runs = client.get(f"/api/v1/workflows/{wf_id}/runs", headers=u["headers"]).json()["items"]
    assert all(run["status"] == "failed" for run in runs)
    assert all(run["attempts"] == 3 for run in runs)  # 1 + max_retries, never more
    wf = client.get("/api/v1/workflows", headers=u["headers"]).json()["items"]
    assert next(w for w in wf if w["id"] == wf_id)["status"] == "disabled"  # auto-disabled after repeated failures


# 7
def test_research_findings_show_source_and_timestamp(client, provider):
    u = register(client)
    provider.sources = [{"url": "https://www.cbs.gov.il/report", "title": "Official statistics", "page_age": "2026-11-01"}, {"url": "https://example-news.com/a", "title": "News", "page_age": None}]
    detail = create_and_plan(client, u["headers"])
    approve_plan(client, u["headers"], detail)
    drain()
    d = client.get(f"/api/v1/missions/{detail['mission']['id']}", headers=u["headers"]).json()
    assert d["mission"]["status"] in ("completed", "review")
    research = [a for a in d["artifacts"] if a["kind"] == "research"]
    assert research
    full = client.get(f"/api/v1/artifacts/{research[0]['id']}", headers=u["headers"]).json()
    assert full["sources"]
    for src in full["sources"]:
        assert src["url"].startswith("https://")
        assert src["accessed_at"]
        assert src["grade"] in "ABCD"
    assert full["sources"][0]["grade"] == "A"


# 8
def test_stale_knowledge_is_flagged(client, provider):
    u = register(client)
    r = client.post("/api/v1/knowledge/items", json={"title": "Supplier pricing 2024", "content": "Supplier Alpha charges 120 per unit for widgets.", "kind": "research_cache"}, headers=u["headers"])
    assert r.status_code == 201
    with db.SessionLocal() as s:
        item = s.scalar(select(KnowledgeItem).where(KnowledgeItem.workspace_id == u["workspace_id"]))
        item.refresh_by = utcnow() - timedelta(days=1)
        s.commit()
    hits = client.get("/api/v1/knowledge/search?q=widgets supplier", headers=u["headers"]).json()["items"]
    assert hits and hits[0]["stale"] is True


# 9
def test_failed_task_can_be_resumed_safely(client, provider):
    u = register(client)
    detail = create_and_plan(client, u["headers"])
    approve_plan(client, u["headers"], detail)
    provider.fail_times = 100  # provider outage
    drain()
    mid = detail["mission"]["id"]
    d = client.get(f"/api/v1/missions/{mid}", headers=u["headers"]).json()
    assert d["mission"]["status"] == "failed"
    assert any(t["status"] == "failed" for t in d["tasks"])
    provider.fail_times = 0  # provider recovers
    r = client.post(f"/api/v1/missions/{mid}/resume", headers=u["headers"])
    assert r.status_code == 200, r.text
    drain()
    d = client.get(f"/api/v1/missions/{mid}", headers=u["headers"]).json()
    assert d["mission"]["status"] in ("completed", "review")
    assert all(t["status"] == "done" for t in d["tasks"])
    # every task produced exactly one artifact — no duplicated work after resume
    task_arts = [a for a in d["artifacts"] if a["task_id"]]
    assert len(task_arts) == len(d["tasks"])


# 10
def test_production_release_requires_authorized_approval(client, provider):
    owner = register(client)
    op = register(client)
    # add op as operator in owner's workspace
    r = client.post("/api/v1/settings/members", json={"email": op["email"], "role": "operator"}, headers=owner["headers"])
    assert r.status_code == 201
    op_h = {**op["headers"], "X-Workspace-Id": owner["workspace_id"]}
    r = client.post("/api/v1/software/releases", json={"version": "1.0.0", "environment": "production", "rollback_plan": "redeploy 0.9.3 image"}, headers=op_h)
    assert r.status_code == 201
    appr = r.json()
    assert appr["status"] == "pending" and appr["min_role"] == "admin"
    # operator cannot approve a production release
    assert client.post(f"/api/v1/approvals/{appr['id']}/approve", json={"action_hash": appr["action_hash"]}, headers=op_h).status_code == 403
    # owner can, with the exact payload hash
    r = client.post(f"/api/v1/approvals/{appr['id']}/approve", json={"action_hash": appr["action_hash"]}, headers=owner["headers"])
    assert r.status_code == 200 and r.json()["status"] == "approved"
    with db.SessionLocal() as s:
        m = s.scalars(select(Mission)).all()
        assert m == []  # approving a release does not deploy anything by itself
