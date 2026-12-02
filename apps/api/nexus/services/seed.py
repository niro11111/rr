"""Workspace bootstrap: agents, workflow templates, integration registry."""

from __future__ import annotations

from sqlalchemy.orm import Session

from nexus.engines.registry import ROLES, build_prompt
from nexus.models import Agent, Integration, Membership, User, Workspace
from nexus.services.autoflow import seed_workflows

# Section 24 — integration registry. Nothing is connected until tested and approved.
INTEGRATIONS = [
    ("anthropic", "ai_models", "api_key", ["messages", "web_search"]),
    ("github", "repositories", "oauth", ["repo:read", "pull_requests"]),
    ("n8n", "automation", "webhook", ["workflow:trigger"]),
    ("email_smtp", "communication", "api_key", ["send:drafts_only"]),
    ("slack", "communication", "oauth", ["chat:write"]),
    ("telegram", "communication", "api_key", ["bot:send"]),
    ("whatsapp_business", "communication", "api_key", ["messages:send"]),
    ("meta_ads", "marketing", "oauth", ["ads:read"]),
    ("google_analytics", "business", "oauth", ["analytics:read"]),
    ("invoicing", "business", "api_key", ["invoices:read"]),
    ("crm", "business", "oauth", ["contacts:read"]),
    ("siem", "cyber", "api_key", ["alerts:read"]),
    ("vulnerability_scanner", "cyber", "api_key", ["findings:read"]),
]


def seed_agents(db: Session, workspace_id: str) -> None:
    for role in ROLES.values():
        db.add(
            Agent(
                workspace_id=workspace_id,
                key=role["key"],
                name=role["name"],
                cluster=role["cluster"],
                engine=role["engine"],
                mission=role["mission"],
                scope=role["mission"],
                out_of_scope="Any external action; any system not explicitly authorized.",
                tool_scope=list(role["tool_scope"]),
                prompt=build_prompt(role),
                model_tier=role["model_tier"],
                autonomy_level=1,
                changelog=[{"version": 1, "note": "seeded from blueprint registry"}],
            )
        )


def seed_integrations(db: Session, workspace_id: str) -> None:
    import os

    for provider, category, auth, scopes in INTEGRATIONS:
        status = "not_connected"
        if provider == "anthropic" and (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
            status = "connected"
        db.add(Integration(workspace_id=workspace_id, provider=provider, category=category, auth_type=auth, requested_scopes=scopes, status=status, secret_ref="env:ANTHROPIC_API_KEY" if provider == "anthropic" else ""))


def create_workspace(db: Session, user: User, name: str) -> Workspace:
    ws = Workspace(
        name=name,
        owner_id=user.id,
        settings={"auto_approve_internal_plans": False, "default_mission_budget_usd": 2.0, "allowed_research_domains": [], "blocked_research_domains": []},
    )
    db.add(ws)
    db.flush()
    db.add(Membership(user_id=user.id, workspace_id=ws.id, role="owner"))
    seed_agents(db, ws.id)
    seed_workflows(db, ws.id)
    seed_integrations(db, ws.id)
    db.flush()
    return ws
