"""Ask NEXUS endpoints: grounded conversations, and launching a suggested mission (plan still needs approval)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from nexus import audit
from nexus.api import serial
from nexus.core.budget import GuardrailError
from nexus.core.missions import create_mission
from nexus.deps import Ctx, ctx
from nexus.llm.provider import LLMError
from nexus.models import AssistantThread
from nexus.security import action_limiter
from nexus.services import assistant

router = APIRouter(prefix="/assistant", tags=["assistant"])


def _thread_out(t: AssistantThread, full: bool = False) -> dict:
    out = {
        "id": t.id,
        "title": t.title,
        "cost_usd": round(t.cost_usd or 0, 4),
        "turns": len(t.messages or []) // 2,
        "updated_at": serial.iso(t.updated_at),
    }
    if full:
        out["messages"] = t.messages or []
    return out


def _own(c: Ctx, thread_id: str) -> AssistantThread:
    t = c.get(AssistantThread, thread_id)
    if t.user_id != c.user.id:
        raise HTTPException(404, "not found")
    return t


@router.get("/threads")
def list_threads(c: Ctx = Depends(ctx)):
    rows = c.db.scalars(
        c.scoped(AssistantThread).where(AssistantThread.user_id == c.user.id).order_by(AssistantThread.updated_at.desc()).limit(50)
    ).all()
    return {"items": [_thread_out(t) for t in rows]}


@router.get("/threads/{thread_id}")
def get_thread(thread_id: str, c: Ctx = Depends(ctx)):
    return _thread_out(_own(c, thread_id), full=True)


@router.delete("/threads/{thread_id}", status_code=204)
def delete_thread(thread_id: str, c: Ctx = Depends(ctx)):
    c.db.delete(_own(c, thread_id))
    c.db.commit()


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=4000)
    thread_id: str | None = None
    web: bool = False
    deep: bool = False


@router.post("/ask")
def ask(body: AskIn, c: Ctx = Depends(ctx)):
    c.require("operator")
    if not action_limiter.allow(f"ask:{c.user.id}"):
        raise HTTPException(429, "rate limit")
    if body.thread_id:
        t = _own(c, body.thread_id)
    else:
        t = AssistantThread(workspace_id=c.ws_id, user_id=c.user.id, messages=[])
        c.db.add(t)
        c.db.flush()
    try:
        reply = assistant.ask(c.db, c.workspace, t, body.question, web=body.web, deep=body.deep, actor=c.actor)
    except GuardrailError as e:
        c.db.commit()  # keep the usage record of anything that ran
        raise HTTPException(409, str(e)) from e
    except LLMError as e:
        c.db.commit()
        raise HTTPException(502, f"AI provider error: {e}") from e
    audit.record(
        c.db,
        workspace_id=c.ws_id,
        actor=c.actor,
        action="assistant.asked",
        object_type="assistant_thread",
        object_id=t.id,
        meta={"web": body.web, "deep": body.deep, "cost_usd": reply["cost_usd"], "sources": len(reply["sources"])},
    )
    c.db.commit()
    return {"thread": _thread_out(t), "reply": reply}


class LaunchIn(BaseModel):
    message_index: int = Field(ge=0)


@router.post("/threads/{thread_id}/launch", status_code=201)
def launch(thread_id: str, body: LaunchIn, c: Ctx = Depends(ctx)):
    """Turn a suggested mission into a real mission. The plan still waits for approval as usual."""
    c.require("operator")
    t = _own(c, thread_id)
    msgs = t.messages or []
    if body.message_index >= len(msgs) or not (msgs[body.message_index].get("suggested_mission")):
        raise HTTPException(422, "no suggested mission at this message")
    sm = msgs[body.message_index]["suggested_mission"]
    m = create_mission(
        c.db,
        workspace_id=c.ws_id,
        owner_id=c.user.id,
        title=sm["title"],
        objective=sm["objective"],
        engine=sm.get("engine", "core"),
        budget_limit_usd=float(c.workspace.settings.get("default_mission_budget_usd", 2.0)),
        auto_approve_plan=bool(c.workspace.settings.get("auto_approve_internal_plans")),
        source="assistant",
        actor=c.actor,
    )
    out = serial.mission(m, full=True)
    c.db.commit()
    return out
