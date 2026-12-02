"""Explicit serializers — never return ORM objects directly (avoids leaking secrets/hashes)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from nexus.models import (
    Agent,
    Approval,
    Artifact,
    AuditEvent,
    Integration,
    Mission,
    Notification,
    Opportunity,
    Simulation,
    Task,
    Workflow,
    WorkflowRun,
)


def iso(d: datetime | None) -> str | None:
    return d.isoformat() + "Z" if d else None


def mission(m: Mission, *, full: bool = False) -> dict[str, Any]:
    out = {
        "id": m.id,
        "number": m.number,
        "title": m.title,
        "objective": m.objective,
        "engine": m.engine,
        "status": m.status,
        "status_reason": m.status_reason,
        "priority": m.priority,
        "budget_limit_usd": m.budget_limit_usd,
        "spent_usd": round(m.spent_usd, 6),
        "steps_used": m.steps_used,
        "max_steps": m.max_steps,
        "source": m.source,
        "confidence": (m.quality or {}).get("average"),
        "created_at": iso(m.created_at),
        "updated_at": iso(m.updated_at),
        "started_at": iso(m.started_at),
        "completed_at": iso(m.completed_at),
    }
    if full:
        out |= {
            "scope": m.scope,
            "constraints": m.constraints,
            "success_criteria": m.success_criteria,
            "deliverables": m.deliverables,
            "time_limit_s": m.time_limit_s,
            "autonomy_level": m.autonomy_level,
            "approval_required": m.approval_required,
            "plan": m.plan,
            "report": m.report,
            "quality": m.quality,
            "owner_id": m.owner_id,
        }
    return out


def task(t: Task) -> dict[str, Any]:
    return {
        "id": t.id,
        "mission_id": t.mission_id,
        "key": t.key,
        "seq": t.seq,
        "title": t.title,
        "description": t.description,
        "engine": t.engine,
        "assigned_role": t.assigned_role,
        "dependencies": t.dependencies,
        "deliverable": t.deliverable,
        "status": t.status,
        "attempts": t.attempts,
        "max_attempts": t.max_attempts,
        "error": t.error,
        "cost_usd": round(t.cost_usd, 6),
        "summary": (t.output or {}).get("summary", ""),
        "confidence": (t.output or {}).get("confidence"),
        "started_at": iso(t.started_at),
        "finished_at": iso(t.finished_at),
    }


def approval(a: Approval) -> dict[str, Any]:
    return {
        "id": a.id,
        "mission_id": a.mission_id,
        "kind": a.kind,
        "title": a.title,
        "action_hash": a.action_hash,
        "payload": a.payload,
        "risk": a.risk,
        "impact": a.impact,
        "reason": a.reason,
        "autonomy_level": a.autonomy_level,
        "min_role": a.min_role,
        "requested_by": a.requested_by,
        "approver_id": a.approver_id,
        "status": a.status,
        "comment": a.comment,
        "expires_at": iso(a.expires_at),
        "decided_at": iso(a.decided_at),
        "created_at": iso(a.created_at),
    }


def artifact(a: Artifact, *, full: bool = True) -> dict[str, Any]:
    out = {
        "id": a.id,
        "mission_id": a.mission_id,
        "task_id": a.task_id,
        "kind": a.kind,
        "title": a.title,
        "version": a.version,
        "lineage_id": a.lineage_id,
        "sources_count": len(a.sources or []),
        "created_by": a.created_by,
        "created_at": iso(a.created_at),
        "confidence": (a.data or {}).get("confidence"),
        "demo": bool((a.data or {}).get("demo")),
    }
    if full:
        out |= {"content": a.content, "data": a.data, "sources": a.sources}
    return out


def agent(a: Agent, *, full: bool = False) -> dict[str, Any]:
    out = {
        "id": a.id,
        "key": a.key,
        "name": a.name,
        "cluster": a.cluster,
        "engine": a.engine,
        "mission": a.mission,
        "tool_scope": a.tool_scope,
        "model_tier": a.model_tier,
        "autonomy_level": a.autonomy_level,
        "prompt_version": a.prompt_version,
        "enabled": a.enabled,
        "budget_usd": a.budget_usd,
        "timeout_s": a.timeout_s,
        "max_retries": a.max_retries,
        "updated_at": iso(a.updated_at),
    }
    if full:
        out |= {"prompt": a.prompt, "scope": a.scope, "out_of_scope": a.out_of_scope, "changelog": a.changelog}
    return out


def audit_event(e: AuditEvent) -> dict[str, Any]:
    return {
        "id": e.id,
        "actor": e.actor,
        "action": e.action,
        "object_type": e.object_type,
        "object_id": e.object_id,
        "timestamp": iso(e.timestamp),
        "metadata": e.meta,
        "trace_id": e.trace_id,
    }


def notification(n: Notification) -> dict[str, Any]:
    return {"id": n.id, "event": n.event, "title": n.title, "body": n.body, "severity": n.severity, "link": n.link, "read": n.read_state, "created_at": iso(n.created_at)}


def integration(i: Integration) -> dict[str, Any]:
    return {
        "id": i.id,
        "provider": i.provider,
        "category": i.category,
        "auth_type": i.auth_type,
        "requested_scopes": i.requested_scopes,
        "granted_scopes": i.granted_scopes,
        "status": i.status,
        "environment": i.environment,
        "has_credential": bool(i.secret_ref),  # never expose the secret itself
        "last_health": iso(i.last_health),
        "last_test": iso(i.last_test),
        "last_error": i.last_error,
    }


def workflow(w: Workflow) -> dict[str, Any]:
    return {
        "id": w.id,
        "key": w.key,
        "name": w.name,
        "description": w.description,
        "engine": w.engine,
        "trigger": w.trigger,
        "config": {k: v for k, v in (w.config or {}).items() if not k.startswith("_")},
        "policy": w.policy,
        "status": w.status,
        "verified": w.verified,
        "consecutive_failures": w.consecutive_failures,
        "last_run": iso(w.last_run),
        "next_run": iso(w.next_run),
    }


def workflow_run(r: WorkflowRun) -> dict[str, Any]:
    return {"id": r.id, "mode": r.mode, "status": r.status, "attempts": r.attempts, "outputs": r.outputs, "logs": r.logs, "mission_id": r.mission_id, "started_at": iso(r.started_at), "finished_at": iso(r.finished_at)}


def opportunity(o: Opportunity) -> dict[str, Any]:
    return {
        "id": o.id,
        "title": o.title,
        "problem": o.problem,
        "persona": o.persona,
        "stage": o.stage,
        "scores": o.scores,
        "total_score": o.total_score,
        "rationale": o.rationale,
        "evidence": o.evidence,
        "competitors": o.competitors,
        "revenue_model": o.revenue_model,
        "cost_estimate": o.cost_estimate,
        "risks": o.risks,
        "unknowns": o.unknowns,
        "smallest_test": o.smallest_test,
        "recommendation": o.recommendation,
        "validation_checklist": o.validation_checklist,
        "confidence": o.confidence,
        "mission_id": o.mission_id,
        "created_at": iso(o.created_at),
        "updated_at": iso(o.updated_at),
    }


def simulation(s: Simulation, *, full: bool = True) -> dict[str, Any]:
    out = {"id": s.id, "name": s.name, "kind": s.kind, "created_at": iso(s.created_at)}
    if full:
        out |= {"inputs": s.inputs, "results": s.results}
    else:
        base = (s.results or {}).get("scenarios", {}).get("base", {})
        out |= {"final_cash": base.get("final_cash"), "break_even_month": base.get("break_even_month")}
    return out
