"""The single gate every model call passes through (sections 19, 20, 25).

Enforces: agent enabled, tool allowlist, mission budget cap, workspace monthly cap.
Records: usage_events, agent_runs, mission/task spend.
"""

from __future__ import annotations

import time
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from nexus import audit
from nexus.config import get_settings
from nexus.db import utcnow
from nexus.llm.pricing import cost_usd, estimate_min_cost
from nexus.llm.provider import LLMRequest, LLMResult, get_provider
from nexus.models import Agent, AgentRun, Mission, Task, UsageEvent, Workspace


class GuardrailError(Exception):
    """A policy stopped the call. Never retried automatically."""


class BudgetExceeded(GuardrailError):
    pass


class ToolNotAllowed(GuardrailError):
    pass


class AgentDisabled(GuardrailError):
    pass


class KillSwitchActive(GuardrailError):
    """Section 26: an operator stopped AI activity for the workspace or an engine."""


def authorize_tools(agent: Agent, requested: list[str]) -> list[str]:
    """Allowlist check (acceptance test 3). Raises if any requested tool is outside the agent's scope."""
    allowed = set(agent.tool_scope or [])
    denied = [t for t in requested if t not in allowed]
    if denied:
        raise ToolNotAllowed(f"agent '{agent.key}' is not allowed to use: {', '.join(denied)}")
    return requested


def month_spend(db: Session, workspace_id: str) -> float:
    start = utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    total = db.scalar(select(func.coalesce(func.sum(UsageEvent.cost_usd), 0.0)).where(UsageEvent.workspace_id == workspace_id, UsageEvent.created_at >= start))
    return float(total or 0.0)


def check_budget(db: Session, workspace: Workspace, mission: Mission | None, req: LLMRequest) -> None:
    s = get_settings()
    model = s.model_high if req.tier == "high" else s.model_low
    estimate = estimate_min_cost(model, len(req.system) + len(req.prompt))
    if mission is not None and mission.spent_usd + estimate >= mission.budget_limit_usd:
        raise BudgetExceeded(f"mission budget cap reached (${mission.spent_usd:.4f} of ${mission.budget_limit_usd:.2f})")
    from nexus import billing

    cap = billing.ai_cap(workspace)
    if month_spend(db, workspace.id) + estimate >= cap:
        why = "plan limit" if cap < workspace.monthly_budget_usd else "workspace monthly budget"
        raise BudgetExceeded(f"{why} reached (${cap:.2f})")


def metered_call(
    db: Session,
    workspace: Workspace,
    req: LLMRequest,
    *,
    agent: Agent,
    mission: Mission | None = None,
    task: Task | None = None,
) -> LLMResult:
    from nexus.services.insights import kill_switch_blocks

    stopped = kill_switch_blocks(workspace, agent.engine) or (kill_switch_blocks(workspace, mission.engine) if mission is not None else None)
    if stopped:
        raise KillSwitchActive(stopped)
    if not agent.enabled:
        raise AgentDisabled(f"agent '{agent.key}' is disabled")
    authorize_tools(agent, req.tools)
    check_budget(db, workspace, mission, req)

    run = AgentRun(
        workspace_id=workspace.id,
        agent_key=agent.key,
        mission_id=mission.id if mission else None,
        task_id=task.id if task else None,
        input_ref=req.purpose,
        prompt_version=agent.prompt_version,
        status="running",
    )
    db.add(run)
    db.flush()
    started = time.monotonic()
    try:
        result = get_provider().complete(req)
    except Exception as e:
        run.status = "failed"
        run.error = str(e)[:2000]
        run.duration_ms = int((time.monotonic() - started) * 1000)
        db.flush()
        raise

    cost = cost_usd(result.model, result.input_tokens, result.output_tokens, result.cache_read_tokens, result.web_search_requests)
    run.status = "succeeded"
    run.model = result.model
    run.cost_usd = cost
    run.duration_ms = result.duration_ms or int((time.monotonic() - started) * 1000)
    run.usage = {"input": result.input_tokens, "output": result.output_tokens, "cache_read": result.cache_read_tokens, "web_search": result.web_search_requests}
    run.output_ref = f"stop_reason={result.stop_reason}"
    db.add(
        UsageEvent(
            workspace_id=workspace.id,
            mission_id=mission.id if mission else None,
            agent_key=agent.key,
            engine=agent.engine,
            provider=result.provider,
            model=result.model,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            cache_read_tokens=result.cache_read_tokens,
            tool="web_search" if result.web_search_requests else "",
            tool_calls=result.web_search_requests,
            duration_ms=run.duration_ms,
            cost_usd=cost,
        )
    )
    if mission is not None:
        mission.spent_usd = round(mission.spent_usd + cost, 6)
        if mission.spent_usd >= mission.budget_limit_usd:
            audit.record(db, workspace_id=workspace.id, actor="system:budget", action="CostLimitReached", object_type="mission", object_id=mission.id, meta={"detail": f"spent ${mission.spent_usd:.4f} of ${mission.budget_limit_usd:.2f}"})
    if task is not None:
        task.cost_usd = round(task.cost_usd + cost, 6)
    db.flush()
    return result


def usage_summary(db: Session, workspace_id: str, days: int = 30) -> dict:
    since = utcnow() - timedelta(days=days)
    base = select(UsageEvent).where(UsageEvent.workspace_id == workspace_id, UsageEvent.created_at >= since)
    events = db.scalars(base).all()
    by_model: dict[str, dict] = {}
    by_engine: dict[str, float] = {}
    by_day: dict[str, float] = {}
    by_mission: dict[str, float] = {}
    for e in events:
        m = by_model.setdefault(e.model, {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0})
        m["calls"] += 1
        m["input_tokens"] += e.input_tokens
        m["output_tokens"] += e.output_tokens
        m["cost_usd"] = round(m["cost_usd"] + e.cost_usd, 6)
        by_engine[e.engine or "other"] = round(by_engine.get(e.engine or "other", 0) + e.cost_usd, 6)
        day = e.created_at.strftime("%Y-%m-%d")
        by_day[day] = round(by_day.get(day, 0) + e.cost_usd, 6)
        if e.mission_id:
            by_mission[e.mission_id] = round(by_mission.get(e.mission_id, 0) + e.cost_usd, 6)
    return {
        "days": days,
        "total_usd": round(sum(e.cost_usd for e in events), 6),
        "calls": len(events),
        "by_model": by_model,
        "by_engine": by_engine,
        "by_day": dict(sorted(by_day.items())),
        "by_mission": by_mission,
    }
