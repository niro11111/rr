"""Data model — Blueprint section 21 plus supporting tables (jobs, artifacts, opportunities, simulations).

Every tenant-owned table carries ``workspace_id``. All reads go through
``nexus.deps.scoped()`` which enforces workspace isolation.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column

from nexus.db import Base, JSONType, new_id, utcnow


def _id() -> Mapped[str]:
    return mapped_column(String(36), primary_key=True, default=new_id)


def _ws() -> Mapped[str]:
    return mapped_column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime, default=utcnow, index=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = _id()
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    password_hash: Mapped[str] = mapped_column(String(200))
    identity_provider_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)
    profile: Mapped[dict] = mapped_column(JSONType, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = _created()


class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[str] = _id()
    name: Mapped[str] = mapped_column(String(200))
    owner_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"))
    settings: Mapped[dict] = mapped_column(JSONType, default=dict)
    monthly_budget_usd: Mapped[float] = mapped_column(Float, default=50.0)
    locale: Mapped[str] = mapped_column(String(10), default="he")
    retention_days: Mapped[int] = mapped_column(Integer, default=365)
    created_at: Mapped[datetime] = _created()


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("user_id", "workspace_id"),)
    id: Mapped[str] = _id()
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    workspace_id: Mapped[str] = _ws()
    role: Mapped[str] = mapped_column(String(20), default="owner")  # owner|admin|operator|viewer
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = _created()


class Agent(Base):
    """A logical role (section 12). Agents are roles, not separate models."""

    __tablename__ = "agents"
    __table_args__ = (UniqueConstraint("workspace_id", "key"),)
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    key: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(120))
    cluster: Mapped[str] = mapped_column(String(40))
    engine: Mapped[str] = mapped_column(String(40))
    mission: Mapped[str] = mapped_column(Text, default="")
    scope: Mapped[str] = mapped_column(Text, default="")
    out_of_scope: Mapped[str] = mapped_column(Text, default="")
    tool_scope: Mapped[list] = mapped_column(JSONType, default=list)
    prompt: Mapped[str] = mapped_column(Text, default="")
    prompt_version: Mapped[int] = mapped_column(Integer, default=1)
    model_tier: Mapped[str] = mapped_column(String(10), default="low")  # low|high
    autonomy_level: Mapped[int] = mapped_column(Integer, default=1)
    budget_usd: Mapped[float] = mapped_column(Float, default=0.5)
    timeout_s: Mapped[int] = mapped_column(Integer, default=300)
    max_retries: Mapped[int] = mapped_column(Integer, default=2)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    changelog: Mapped[list] = mapped_column(JSONType, default=list)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Mission(Base):
    __tablename__ = "missions"
    __table_args__ = (UniqueConstraint("workspace_id", "number"),)
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(300))
    objective: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text, default="")
    constraints: Mapped[list] = mapped_column(JSONType, default=list)
    priority: Mapped[str] = mapped_column(String(10), default="normal")  # low|normal|high|urgent
    owner_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"))
    engine: Mapped[str] = mapped_column(String(40), default="core")
    status: Mapped[str] = mapped_column(String(30), default="received", index=True)
    status_reason: Mapped[str] = mapped_column(Text, default="")
    budget_limit_usd: Mapped[float] = mapped_column(Float, default=2.0)
    spent_usd: Mapped[float] = mapped_column(Float, default=0.0)
    time_limit_s: Mapped[int] = mapped_column(Integer, default=3600)
    max_steps: Mapped[int] = mapped_column(Integer, default=12)
    steps_used: Mapped[int] = mapped_column(Integer, default=0)
    success_criteria: Mapped[list] = mapped_column(JSONType, default=list)
    deliverables: Mapped[list] = mapped_column(JSONType, default=list)
    approval_required: Mapped[bool] = mapped_column(Boolean, default=True)
    autonomy_level: Mapped[int] = mapped_column(Integer, default=1)
    plan: Mapped[dict] = mapped_column(JSONType, default=dict)
    report: Mapped[dict] = mapped_column(JSONType, default=dict)
    quality: Mapped[dict] = mapped_column(JSONType, default=dict)
    source: Mapped[str] = mapped_column(String(40), default="user")  # user|workflow|playbook
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    mission_id: Mapped[str] = mapped_column(String(36), ForeignKey("missions.id", ondelete="CASCADE"), index=True)
    parent_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    key: Mapped[str] = mapped_column(String(40))
    seq: Mapped[int] = mapped_column(Integer, default=0)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    engine: Mapped[str] = mapped_column(String(40))
    assigned_role: Mapped[str] = mapped_column(String(80))
    dependencies: Mapped[list] = mapped_column(JSONType, default=list)  # list of task keys
    deliverable: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    output: Mapped[dict] = mapped_column(JSONType, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = _created()
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AgentRun(Base):
    __tablename__ = "agent_runs"
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    agent_key: Mapped[str] = mapped_column(String(80), index=True)
    mission_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    task_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    input_ref: Mapped[str] = mapped_column(Text, default="")
    output_ref: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="running")
    model: Mapped[str] = mapped_column(String(80), default="")
    prompt_version: Mapped[int] = mapped_column(Integer, default=1)
    usage: Mapped[dict] = mapped_column(JSONType, default=dict)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = _created()


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    mission_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(30))  # plan|external_action|deployment|spend
    title: Mapped[str] = mapped_column(String(300))
    action_hash: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSONType, default=dict)
    risk: Mapped[str] = mapped_column(String(20), default="low")  # low|medium|high|critical
    impact: Mapped[str] = mapped_column(Text, default="")
    reason: Mapped[str] = mapped_column(Text, default="")
    autonomy_level: Mapped[int] = mapped_column(Integer, default=1)
    min_role: Mapped[str] = mapped_column(String(20), default="operator")
    requested_by: Mapped[str] = mapped_column(String(120))
    approver_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    comment: Mapped[str] = mapped_column(Text, default="")
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = _created()


class AuditEvent(Base):
    """Append-only. Updates/deletes are blocked at the ORM layer (and by DB trigger on Postgres)."""

    __tablename__ = "audit_events"
    id: Mapped[str] = _id()
    workspace_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    actor: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(80), index=True)
    object_type: Mapped[str] = mapped_column(String(40))
    object_id: Mapped[str] = mapped_column(String(36), default="")
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    meta: Mapped[dict] = mapped_column("metadata", JSONType, default=dict)
    trace_id: Mapped[str] = mapped_column(String(64), default="")
    schema_version: Mapped[int] = mapped_column(Integer, default=1)


@event.listens_for(AuditEvent, "before_update")
def _block_audit_update(*_):
    raise PermissionError("audit_events is append-only")


@event.listens_for(AuditEvent, "before_delete")
def _block_audit_delete(*_):
    raise PermissionError("audit_events is append-only")


class Integration(Base):
    __tablename__ = "integrations"
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    provider: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(40))
    auth_type: Mapped[str] = mapped_column(String(30), default="api_key")
    requested_scopes: Mapped[list] = mapped_column(JSONType, default=list)
    granted_scopes: Mapped[list] = mapped_column(JSONType, default=list)
    status: Mapped[str] = mapped_column(String(20), default="not_connected")
    environment: Mapped[str] = mapped_column(String(20), default="production")
    rate_limit: Mapped[str] = mapped_column(String(80), default="")
    secret_ref: Mapped[str] = mapped_column(String(200), default="")  # reference only, never the secret
    last_health: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_test: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    owner_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    enabled_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = _created()


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    title: Mapped[str] = mapped_column(String(300))
    storage_ref: Mapped[str] = mapped_column(String(500), default="")
    mime: Mapped[str] = mapped_column(String(100), default="text/plain")
    size: Mapped[int] = mapped_column(Integer, default=0)
    checksum: Mapped[str] = mapped_column(String(64), default="")
    version: Mapped[int] = mapped_column(Integer, default=1)
    meta: Mapped[dict] = mapped_column("metadata", JSONType, default=dict)
    classification: Mapped[str] = mapped_column(String(20), default="internal")  # public|internal|confidential|restricted
    source: Mapped[str] = mapped_column(String(300), default="upload")
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = _created()


class KnowledgeItem(Base):
    __tablename__ = "knowledge_items"
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    document_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=True)
    kind: Mapped[str] = mapped_column(String(30), default="verified")
    title: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text)
    provenance: Mapped[dict] = mapped_column(JSONType, default=dict)
    tags: Mapped[list] = mapped_column(JSONType, default=list)
    confidence: Mapped[str] = mapped_column(String(10), default="medium")
    sensitivity: Mapped[str] = mapped_column(String(20), default="internal")
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|verified|stale|archived
    owner_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    refresh_by: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class UsageEvent(Base):
    __tablename__ = "usage_events"
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    mission_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    agent_key: Mapped[str] = mapped_column(String(80), default="")
    engine: Mapped[str] = mapped_column(String(40), default="")
    provider: Mapped[str] = mapped_column(String(40), default="")
    model: Mapped[str] = mapped_column(String(80))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0)
    tool: Mapped[str] = mapped_column(String(80), default="")
    tool_calls: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = _created()


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    channel: Mapped[str] = mapped_column(String(20), default="in_app")
    event: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[str] = mapped_column(String(10), default="info")
    link: Mapped[str] = mapped_column(String(300), default="")
    read_state: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _created()


class Workflow(Base):
    __tablename__ = "workflows"
    __table_args__ = (UniqueConstraint("workspace_id", "key"),)
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    key: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    engine: Mapped[str] = mapped_column(String(40), default="intelligence")
    trigger: Mapped[dict] = mapped_column(JSONType, default=dict)  # {"type":"interval","every_minutes":1440}
    config: Mapped[dict] = mapped_column(JSONType, default=dict)
    policy: Mapped[dict] = mapped_column(JSONType, default=dict)  # max_retries, timeout_s, budget_usd, allowed_actions
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|tested|enabled|disabled
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    last_run: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    next_run: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = _created()


class WorkflowRun(Base):
    __tablename__ = "workflow_runs"
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    workflow_id: Mapped[str] = mapped_column(String(36), ForeignKey("workflows.id", ondelete="CASCADE"), index=True)
    mode: Mapped[str] = mapped_column(String(10), default="live")  # test|live
    inputs: Mapped[dict] = mapped_column(JSONType, default=dict)
    outputs: Mapped[dict] = mapped_column(JSONType, default=dict)
    logs: Mapped[list] = mapped_column(JSONType, default=list)
    status: Mapped[str] = mapped_column(String(20), default="running")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    mission_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    started_at: Mapped[datetime] = _created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Artifact(Base):
    __tablename__ = "artifacts"
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    mission_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    task_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    kind: Mapped[str] = mapped_column(String(40), default="report")
    title: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text, default="")
    data: Mapped[dict] = mapped_column(JSONType, default=dict)
    sources: Mapped[list] = mapped_column(JSONType, default=list)
    version: Mapped[int] = mapped_column(Integer, default=1)
    lineage_id: Mapped[str] = mapped_column(String(36), default=new_id)  # groups versions
    sensitivity: Mapped[str] = mapped_column(String(20), default="internal")
    created_by: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = _created()


class Opportunity(Base):
    __tablename__ = "opportunities"
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    title: Mapped[str] = mapped_column(String(300))
    problem: Mapped[str] = mapped_column(Text, default="")
    persona: Mapped[str] = mapped_column(Text, default="")
    stage: Mapped[str] = mapped_column(String(30), default="discovery")
    scores: Mapped[dict] = mapped_column(JSONType, default=dict)
    total_score: Mapped[float] = mapped_column(Float, default=0.0)
    rationale: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[list] = mapped_column(JSONType, default=list)
    competitors: Mapped[str] = mapped_column(Text, default="")
    revenue_model: Mapped[str] = mapped_column(Text, default="")
    cost_estimate: Mapped[str] = mapped_column(Text, default="")
    risks: Mapped[list] = mapped_column(JSONType, default=list)
    unknowns: Mapped[list] = mapped_column(JSONType, default=list)
    smallest_test: Mapped[str] = mapped_column(Text, default="")
    recommendation: Mapped[str] = mapped_column(Text, default="")
    validation_checklist: Mapped[list] = mapped_column(JSONType, default=list)
    confidence: Mapped[str] = mapped_column(String(10), default="low")
    mission_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Simulation(Base):
    __tablename__ = "simulations"
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(30), default="business")
    inputs: Mapped[dict] = mapped_column(JSONType, default=dict)
    results: Mapped[dict] = mapped_column(JSONType, default=dict)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = _created()


class Job(Base):
    """Durable background job (mission planning/execution, workflow runs). Dead-letter after max_attempts."""

    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_ready", "status", "run_after"),)
    id: Mapped[str] = _id()
    workspace_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    kind: Mapped[str] = mapped_column(String(40))
    ref_id: Mapped[str] = mapped_column(String(36))
    payload: Mapped[dict] = mapped_column(JSONType, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|running|done|failed|dead
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5)
    run_after: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    locked_by: Mapped[str] = mapped_column(String(80), default="")
    last_error: Mapped[str] = mapped_column(Text, default="")
    idempotency_key: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True)
    created_at: Mapped[datetime] = _created()


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"
    __table_args__ = (UniqueConstraint("workspace_id", "key"),)
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    key: Mapped[str] = mapped_column(String(120))
    endpoint: Mapped[str] = mapped_column(String(200))
    response: Mapped[dict] = mapped_column(JSONType, default=dict)
    created_at: Mapped[datetime] = _created()


class InboundHook(Base):
    """Authenticated inbound webhook: lets an external service (n8n, Make, Zapier, a form, a monitor) push work in."""

    __tablename__ = "inbound_hooks"
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    name: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(20), default="notify")  # mission|knowledge|notify
    engine: Mapped[str] = mapped_column(String(40), default="core")
    token_hash: Mapped[str] = mapped_column(String(64), index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    daily_limit: Mapped[int] = mapped_column(Integer, default=20)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"))
    uses: Mapped[int] = mapped_column(Integer, default=0)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    recent: Mapped[list] = mapped_column(JSONType, default=list)  # [{at, key, result, ref}] newest last, max 50
    created_at: Mapped[datetime] = _created()


class AssistantThread(Base):
    """A conversation with Ask NEXUS (grounded Q&A over the workspace)."""

    __tablename__ = "assistant_threads"
    id: Mapped[str] = _id()
    workspace_id: Mapped[str] = _ws()
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300), default="")
    messages: Mapped[list] = mapped_column(JSONType, default=list)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

