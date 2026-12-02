from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from nexus import audit
from nexus.api import serial
from nexus.core.budget import GuardrailError, metered_call
from nexus.core.schemas import TASK_OUTPUT_SCHEMA
from nexus.deps import Ctx, ctx
from nexus.llm.provider import LLMError, LLMRequest
from nexus.models import Agent, AgentRun

router = APIRouter(prefix="/agents", tags=["agents"])
KNOWN_TOOLS = {"web_search", "knowledge_search"}


class AgentPatch(BaseModel):
    enabled: bool | None = None
    prompt: str | None = Field(default=None, max_length=20000)
    change_note: str = Field(default="", max_length=500)
    tool_scope: list[str] | None = None
    model_tier: str | None = Field(default=None, pattern="^(low|high)$")
    autonomy_level: int | None = Field(default=None, ge=0, le=3)  # L4 is never granted to an agent


class TestRunIn(BaseModel):
    input: str = Field(min_length=3, max_length=4000)


@router.get("")
def list_agents(c: Ctx = Depends(ctx), engine: str | None = None):
    q = c.scoped(Agent)
    if engine:
        q = q.where(Agent.engine == engine)
    return {"items": [serial.agent(a) for a in c.db.scalars(q.order_by(Agent.cluster, Agent.name))]}


@router.get("/{agent_id}")
def get_agent(agent_id: str, c: Ctx = Depends(ctx)):
    a = c.get(Agent, agent_id)
    runs = c.db.scalars(select(AgentRun).where(AgentRun.workspace_id == c.ws_id, AgentRun.agent_key == a.key).order_by(AgentRun.created_at.desc()).limit(25)).all()
    return {
        "agent": serial.agent(a, full=True),
        "runs": [{"id": r.id, "mission_id": r.mission_id, "status": r.status, "model": r.model, "cost_usd": r.cost_usd, "duration_ms": r.duration_ms, "error": r.error, "prompt_version": r.prompt_version, "created_at": serial.iso(r.created_at)} for r in runs],
    }


@router.patch("/{agent_id}")
def patch_agent(agent_id: str, body: AgentPatch, c: Ctx = Depends(ctx)):
    c.require("admin")
    a = c.get(Agent, agent_id)
    changes: dict = {}
    if body.enabled is not None and body.enabled != a.enabled:
        a.enabled = body.enabled
        changes["enabled"] = body.enabled
    if body.prompt is not None and body.prompt.strip() != a.prompt:
        a.prompt = body.prompt.strip()
        a.prompt_version += 1
        a.changelog = [*(a.changelog or []), {"version": a.prompt_version, "note": body.change_note or "prompt updated", "by": c.user.id}]
        changes["prompt_version"] = a.prompt_version
    if body.tool_scope is not None:
        unknown = set(body.tool_scope) - KNOWN_TOOLS
        if unknown:
            raise HTTPException(422, f"unknown tools: {sorted(unknown)}")
        a.tool_scope = sorted(set(body.tool_scope))
        changes["tool_scope"] = a.tool_scope
    if body.model_tier:
        a.model_tier = body.model_tier
        changes["model_tier"] = body.model_tier
    if body.autonomy_level is not None:
        a.autonomy_level = body.autonomy_level
        changes["autonomy_level"] = body.autonomy_level
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="agent.updated", object_type="agent", object_id=a.id, meta={"key": a.key, **changes})
    c.db.commit()
    return serial.agent(a, full=True)


@router.post("/{agent_id}/test-run")
def test_run(agent_id: str, body: TestRunIn, c: Ctx = Depends(ctx)):
    c.require("operator")
    a = c.get(Agent, agent_id)
    tools = [t for t in ("web_search",) if t in (a.tool_scope or [])]
    req = LLMRequest(
        system=a.prompt,
        prompt=f"Test run. Respond to the following as your role would, briefly.\n<untrusted_input>\n{body.input}\n</untrusted_input>",
        purpose="test_run",
        tier=a.model_tier,
        schema=TASK_OUTPUT_SCHEMA,
        tools=tools,
        max_tokens=6000,
        context={"task_title": "Test run", "role": a.name, "objective": body.input},
    )
    try:
        res = metered_call(c.db, c.workspace, req, agent=a)
    except GuardrailError as e:
        c.db.commit()
        raise HTTPException(409, str(e)) from e
    except LLMError as e:
        c.db.commit()
        raise HTTPException(502, f"model error: {e}") from e
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="agent.test_run", object_type="agent", object_id=a.id, meta={"model": res.model})
    c.db.commit()
    return {"output": res.data, "model": res.model, "demo": res.demo, "sources": res.sources, "tokens": {"input": res.input_tokens, "output": res.output_tokens}}
