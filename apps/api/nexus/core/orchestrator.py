"""NEXUS CORE orchestrator — bounded state machine (sections 03, 18, 26).

Each job runs exactly one step and re-enqueues the next one. This gives:
state checkpoints (safe resume after crash), pause/cancel between steps,
step limits, time limits and budget checks before every model call.
"""

from __future__ import annotations

import logging
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from nexus import audit
from nexus.config import get_settings
from nexus.core import approvals, jobs
from nexus.core.budget import BudgetExceeded, GuardrailError, KillSwitchActive, metered_call
from nexus.core.missions import is_expired, transition
from nexus.core.schemas import (
    PLAN_SCHEMA,
    QUALITY_DIMENSIONS,
    TASK_OUTPUT_SCHEMA,
    VALIDATION_SCHEMA,
)
from nexus.db import utcnow
from nexus.engines.registry import DEFAULT_ROLE_BY_ENGINE, ENGINES, ROLES, resolve_role
from nexus.llm.provider import LLMError, LLMRefusal, LLMRequest
from nexus.models import Agent, Approval, Artifact, Job, Mission, Task, Workspace
from nexus.services import knowledge, learning

log = logging.getLogger("nexus.orchestrator")
SYSTEM = "system:orchestrator"
STOPPED = {"paused", "cancelled", "completed", "failed", "blocked", "expired", "awaiting_approval", "review"}


# --------------------------------------------------------------------------- helpers
def get_agent(db: Session, workspace_id: str, key: str, engine: str = "core") -> Agent:
    agent = db.scalar(select(Agent).where(Agent.workspace_id == workspace_id, Agent.key == key))
    if agent is None:
        agent = db.scalar(select(Agent).where(Agent.workspace_id == workspace_id, Agent.key == DEFAULT_ROLE_BY_ENGINE.get(engine, "strategist")))
    if agent is None:
        raise GuardrailError(f"agent '{key}' is not registered in this workspace")
    return agent


def untrusted(tag: str, text: str) -> str:
    safe = text.replace(f"</untrusted_{tag}>", "")
    return f"<untrusted_{tag}>\n{safe}\n</untrusted_{tag}>"


def grade_source(url: str) -> str:
    """Heuristic A–D ladder (section 06). Shown as auto-graded; a Source Validator can override."""
    host = (urlparse(url).hostname or "").lower()
    if any(host.endswith(s) for s in (".gov", ".gov.il", ".mil", ".edu", ".ac.il", ".int", ".europa.eu")) or host.startswith(("data.", "stats.")):
        return "A"
    if any(s in host for s in ("reddit.", "facebook.", "x.com", "twitter.", "tiktok.", "instagram.", "quora.", "medium.com")):
        return "D"
    if any(s in host for s in ("blog", "substack", "wordpress")):
        return "C"
    return "B"


def _fail_mission(db: Session, m: Mission, reason: str) -> None:
    if m.status not in ("failed", "cancelled", "completed"):
        transition(db, m, "failed", actor=SYSTEM, reason=reason[:1000])


def _block(db: Session, m: Mission, reason: str) -> None:
    if m.status not in STOPPED:
        transition(db, m, "blocked", actor=SYSTEM, reason=reason)


# --------------------------------------------------------------------------- planning
@jobs.handler("plan_mission")
def plan_mission(db: Session, job: Job) -> None:
    m = db.get(Mission, job.ref_id)
    if m is None or m.status not in ("received", "planning"):
        return  # idempotent: already planned or stopped
    ws = db.get(Workspace, m.workspace_id)
    assert ws is not None
    if m.status == "received":
        transition(db, m, "planning", actor=SYSTEM)
        db.commit()

    s = get_settings()
    agent = get_agent(db, m.workspace_id, "orchestrator")
    roles = "\n".join(f"- {r['key']} ({r['engine']}): {r['mission']}" for r in ROLES.values())
    engines = "\n".join(f"- {k}: {v['desc']}" for k, v in ENGINES.items())
    feedback = job.payload.get("feedback", "")
    learning_block = learning.lessons_block(db, m.workspace_id, m.engine)
    prompt = (
        f"Plan this mission following the Mission Protocol (Intake → Clarify → Plan).\n\n"
        f"{untrusted('mission', f'Title: {m.title}\nObjective: {m.objective}\nScope: {m.scope}\nConstraints: {m.constraints}\nSuccess criteria: {m.success_criteria}\nPreferred engine: {m.engine}')}\n\n"
        + (f"{untrusted('reviewer_feedback', feedback)}\nRevise the plan to address this feedback.\n\n" if feedback else "")
        + learning_block
        + f"Available engines:\n{engines}\n\nAvailable roles (use these keys):\n{roles}\n\n"
        f"Rules: at most {s.max_tasks_per_plan} tasks; keys t1, t2, …; depends_on may only reference earlier keys; "
        f"prefer the smallest plan that meets the objective; the last task should synthesize a final deliverable. "
        f"If a vital detail is missing, put ONE question in clarifying_question (else empty string) and still plan with stated assumptions. "
        f"risk_level is high if the mission implies external, financial, legal or irreversible actions. "
        f"Budget for the whole mission: ${m.budget_limit_usd:.2f}."
    )
    req = LLMRequest(
        system=agent.prompt,
        prompt=prompt,
        purpose="plan",
        tier="high",
        schema=PLAN_SCHEMA,
        max_tokens=12000,
        context={"engine": m.engine, "objective": m.objective},
    )
    try:
        result = metered_call(db, ws, req, agent=agent, mission=m)
    except (BudgetExceeded, KillSwitchActive) as e:
        _block(db, m, str(e))
        return
    except (LLMRefusal, GuardrailError) as e:
        _fail_mission(db, m, f"planning stopped: {e}")
        return
    except LLMError as e:
        if e.transient and job.attempts < job.max_attempts:
            db.commit()  # keep usage records
            raise
        _fail_mission(db, m, f"planning failed: {e}")
        return

    plan = _sanitize_plan(result.data or {}, m.engine)
    plan["demo"] = result.demo
    plan["model"] = result.model
    m.plan = plan
    # Replace any not-yet-started tasks from a previous plan
    for t in db.scalars(select(Task).where(Task.mission_id == m.id)):
        db.delete(t)
    db.flush()
    for i, t in enumerate(plan["tasks"]):
        db.add(
            Task(
                workspace_id=m.workspace_id,
                mission_id=m.id,
                key=t["key"],
                seq=i,
                title=t["title"],
                description=t["description"],
                engine=t["engine"],
                assigned_role=t["role"],
                dependencies=t["depends_on"],
                deliverable=t["deliverable"],
                max_attempts=s.task_max_attempts,
            )
        )
        audit.record(db, workspace_id=m.workspace_id, actor=SYSTEM, action="TaskAssigned", object_type="mission", object_id=m.id, meta={"task": t["key"], "role": t["role"], "engine": t["engine"]})
    if not m.success_criteria:
        m.success_criteria = plan.get("success_criteria", [])

    needs_approval = m.approval_required or plan.get("risk_level") == "high"
    if needs_approval:
        payload = {"mission_id": m.id, "tasks": plan["tasks"], "budget_limit_usd": m.budget_limit_usd, "risk_level": plan.get("risk_level")}
        approvals.request_approval(
            db,
            workspace_id=m.workspace_id,
            kind="plan",
            title=f"אישור תוכנית: {m.title}",
            payload=payload,
            risk=plan.get("risk_level", "low"),
            requested_by=SYSTEM,
            mission_id=m.id,
            impact=f"{len(plan['tasks'])} משימות · תקציב עד ${m.budget_limit_usd:.2f} · עלות משוערת ${plan.get('estimated_cost_usd', 0):.2f}",
            reason=plan.get("summary", ""),
            autonomy_level=1,
        )
        transition(db, m, "awaiting_approval", actor=SYSTEM, reason="plan review")
    else:
        transition(db, m, "delegated", actor=SYSTEM, reason="plan auto-approved by policy")
        audit.record(db, workspace_id=m.workspace_id, actor=SYSTEM, action="PlanApproved", object_type="mission", object_id=m.id, meta={"auto": True})
        jobs.enqueue(db, "run_mission", m.id, workspace_id=m.workspace_id, idempotency_key=f"run:{m.id}:0:{utcnow().timestamp()}")


def _sanitize_plan(plan: dict, default_engine: str) -> dict:
    s = get_settings()
    raw_tasks = plan.get("tasks") or []
    tasks, seen = [], set()
    for i, t in enumerate(raw_tasks[: s.max_tasks_per_plan]):
        key = f"t{i + 1}"
        engine = t.get("engine") if t.get("engine") in ENGINES else (default_engine if default_engine in ENGINES else "core")
        role = resolve_role(t.get("role", ""), engine)
        # remap dependency keys positionally: only earlier, known keys are kept (prevents cycles)
        original_keys = [rt.get("key") for rt in raw_tasks[: s.max_tasks_per_plan]]
        deps = []
        for d in t.get("depends_on") or []:
            if d in original_keys:
                mapped = f"t{original_keys.index(d) + 1}"
                if mapped in seen and mapped not in deps:
                    deps.append(mapped)
        tasks.append(
            {
                "key": key,
                "title": str(t.get("title", f"Task {i + 1}"))[:300],
                "description": str(t.get("description", "")),
                "engine": role["engine"] if engine == "core" else engine,
                "role": role["key"],
                "depends_on": deps,
                "deliverable": str(t.get("deliverable", "")),
            }
        )
        seen.add(key)
    if not tasks:
        role = ROLES[DEFAULT_ROLE_BY_ENGINE.get(default_engine, "strategist")]
        tasks = [{"key": "t1", "title": "ביצוע המשימה", "description": "", "engine": role["engine"], "role": role["key"], "depends_on": [], "deliverable": "Report"}]
    plan["tasks"] = tasks
    plan.setdefault("risk_level", "low")
    plan.setdefault("summary", "")
    plan.setdefault("clarifying_question", "")
    return plan


def on_plan_decision(db: Session, approval: Approval, *, approved: bool, actor: str) -> None:
    m = db.get(Mission, approval.mission_id) if approval.mission_id else None
    if m is None or m.status != "awaiting_approval":
        return
    if approved:
        transition(db, m, "delegated", actor=actor, reason="plan approved")
        audit.record(db, workspace_id=m.workspace_id, actor=actor, action="PlanApproved", object_type="mission", object_id=m.id, meta={"approval_id": approval.id})
        jobs.enqueue(db, "run_mission", m.id, workspace_id=m.workspace_id, idempotency_key=f"run:{m.id}:approved:{approval.id}")
    elif approval.comment.strip():
        ws = db.get(Workspace, m.workspace_id)
        if ws is not None:
            learning.from_plan_feedback(db, ws, m, approval.comment, actor)
        transition(db, m, "planning", actor=actor, reason="plan rejected with feedback — replanning")
        jobs.enqueue(db, "plan_mission", m.id, workspace_id=m.workspace_id, payload={"feedback": approval.comment}, idempotency_key=f"plan:{m.id}:{approval.id}")
    else:
        transition(db, m, "cancelled", actor=actor, reason="plan rejected")


# --------------------------------------------------------------------------- execution
@jobs.handler("run_mission")
def run_mission(db: Session, job: Job) -> None:
    m = db.get(Mission, job.ref_id)
    if m is None or m.status in STOPPED:
        return
    if m.status == "delegated":
        transition(db, m, "running", actor=SYSTEM)
    if m.status != "running":
        return
    if is_expired(m):
        transition(db, m, "expired", actor=SYSTEM, reason="time limit reached")
        return
    if m.steps_used >= m.max_steps:
        _block(db, m, f"max steps ({m.max_steps}) reached")
        return

    tasks = db.scalars(select(Task).where(Task.mission_id == m.id).order_by(Task.seq)).all()
    done = {t.key for t in tasks if t.status == "done"}
    failed = [t for t in tasks if t.status == "failed"]
    if failed:
        _fail_mission(db, m, f"task {failed[0].key} failed: {failed[0].error[:300]} — partial results kept; use resume to retry")
        return
    if tasks and len(done) == len(tasks):
        transition(db, m, "validation", actor=SYSTEM)
        jobs.enqueue(db, "validate_mission", m.id, workspace_id=m.workspace_id, idempotency_key=f"validate:{m.id}:{m.steps_used}")
        return
    ready = [t for t in tasks if t.status == "pending" and all(d in done for d in t.dependencies)]
    if not ready:
        _fail_mission(db, m, "no runnable task (dependency deadlock)")
        return

    task = ready[0]
    ws = db.get(Workspace, m.workspace_id)
    assert ws is not None
    outcome = execute_task(db, ws, m, task)
    m.steps_used += 1
    if outcome == "retry":
        db.commit()
        raise jobs.Retry(delay_s=min(60, 2 ** task.attempts))
    if outcome == "continue":
        jobs.enqueue(db, "run_mission", m.id, workspace_id=m.workspace_id, idempotency_key=f"run:{m.id}:{m.steps_used}:{task.attempts}")


def _context_pack(db: Session, m: Mission, task: Task, agent: Agent) -> str:
    deps = db.scalars(select(Task).where(Task.mission_id == m.id, Task.key.in_(task.dependencies or ["__none__"]))).all()
    dep_text = "\n\n".join(f"### {d.key} — {d.title}\n{d.output.get('summary', '')}\n{d.output.get('content_markdown', '')[:4000]}" for d in deps)
    kb = knowledge.search(db, m.workspace_id, f"{task.title} {m.objective}", limit=3, max_sensitivity="confidential")
    kb_text = "\n\n".join(f"[K{i + 1}] {k['title']}{' (STALE — verify before use)' if k['stale'] else ''}\n{k['snippet']}" for i, k in enumerate(kb))
    return (
        f"Mission #{m.number}: {m.title}\n"
        f"{untrusted('mission_objective', m.objective)}\n"
        f"Constraints: {m.constraints or 'none'}\nAcceptance criteria: {m.success_criteria or 'not set'}\n\n"
        f"Your task ({task.key}): {task.title}\n{task.description}\nExpected deliverable: {task.deliverable}\n\n"
        + (f"Outputs of prerequisite tasks:\n{untrusted('prior_outputs', dep_text)}\n\n" if dep_text else "")
        + (f"Relevant knowledge vault items (cite as K-numbers):\n{untrusted('knowledge', kb_text)}\n\n" if kb_text else "")
        + learning.lessons_block(db, m.workspace_id, task.engine)
        + "Produce the deliverable in content_markdown. Cite sources as S-numbers (web) or K-numbers (vault) in source_refs."
    )


def execute_task(db: Session, ws: Workspace, m: Mission, task: Task) -> str:
    """Run one task. Returns 'continue' | 'retry' | 'stop'."""
    try:
        agent = get_agent(db, m.workspace_id, task.assigned_role, task.engine)
    except GuardrailError as e:
        task.status, task.error = "failed", str(e)
        return "continue"
    task.status = "running"
    task.attempts += 1
    task.started_at = task.started_at or utcnow()
    audit.record(db, workspace_id=m.workspace_id, actor=f"agent:{agent.key}", action="TaskStarted", object_type="task", object_id=task.id, meta={"mission_id": m.id, "key": task.key, "attempt": task.attempts})
    db.commit()

    tools = [t for t in ("web_search",) if t in (agent.tool_scope or [])]
    req = LLMRequest(
        system=agent.prompt,
        prompt=_context_pack(db, m, task, agent),
        purpose="research" if tools else "task",
        tier=agent.model_tier,
        schema=TASK_OUTPUT_SCHEMA,
        tools=tools,
        max_tokens=16000,
        context={"task_title": task.title, "role": agent.name, "objective": m.objective},
    )
    try:
        result = metered_call(db, ws, req, agent=agent, mission=m, task=task)
    except (BudgetExceeded, KillSwitchActive) as e:
        task.status = "pending"
        task.attempts -= 1
        _block(db, m, str(e))
        return "stop"
    except (LLMRefusal, GuardrailError) as e:
        task.status, task.error = "failed", str(e)
        return "continue"
    except LLMError as e:
        task.error = str(e)[:2000]
        if e.transient and task.attempts < task.max_attempts:
            task.status = "pending"
            return "retry"
        if task.attempts < task.max_attempts:
            task.status = "pending"
            return "retry"
        task.status = "failed"
        return "continue"

    data = result.data or {}
    accessed = utcnow().isoformat()
    sources = [
        {"ref": f"S{i + 1}", "title": src.get("title") or src["url"], "url": src["url"], "page_age": src.get("page_age"), "accessed_at": accessed, "grade": grade_source(src["url"]), "grade_method": "heuristic"}
        for i, src in enumerate(result.sources)
    ]
    data["sources"] = sources
    data["demo"] = result.demo
    task.output = data
    task.status = "done"
    task.error = ""
    task.finished_at = utcnow()

    art = Artifact(
        workspace_id=m.workspace_id,
        mission_id=m.id,
        task_id=task.id,
        kind={"software": "spec", "cyber": "security_review", "simulation": "simulation", "opportunity": "opportunity_file", "business": "business_report"}.get(task.engine, "research"),
        title=f"{task.key} · {task.title}",
        content=data.get("content_markdown", ""),
        data={k: data.get(k) for k in ("summary", "findings", "risks", "limitations", "confidence", "confidence_reason", "next_steps", "demo")},
        sources=sources,
        created_by=f"agent:{agent.key}",
    )
    db.add(art)
    db.flush()
    audit.record(db, workspace_id=m.workspace_id, actor=f"agent:{agent.key}", action="ArtifactCreated", object_type="artifact", object_id=art.id, meta={"mission_id": m.id, "task": task.key, "sources": len(sources)})

    for action in data.get("proposed_actions") or []:
        if action.get("external") or action.get("type") in approvals.EXTERNAL_ACTION_TYPES:
            payload = {"type": action.get("type"), "title": action.get("title"), "description": action.get("description"), "mission_id": m.id, "task": task.key, "destination": "not yet configured — no connector is active"}
            from nexus.integrations import service as integrations

            routed = integrations.route(db, ws, str(action.get("type", "")))
            if routed:
                # A connected connector can perform this after approval. The exact text is part of the hashed payload.
                text = f"{action.get('title', '')}\n\n{action.get('description', '')}".strip()
                payload |= {"connector": routed[0], "action": routed[1], "params": {"title": action.get("title", ""), "text": text, "subject": action.get("title", "")}, "destination": integrations.CONNECTORS[routed[0]].title}
            approvals.request_approval(
                db,
                workspace_id=m.workspace_id,
                kind="external_action",
                title=f"פעולה חיצונית מוצעת: {action.get('title', '')}",
                payload=payload,
                risk=action.get("risk", "medium"),
                requested_by=f"agent:{agent.key}",
                mission_id=m.id,
                impact="External / reputational. Spend limit: ₪0 unless explicitly approved.",
                reason=action.get("description", ""),
                autonomy_level=4,
            )
    return "continue"


# --------------------------------------------------------------------------- validation & report
@jobs.handler("validate_mission")
def validate_mission(db: Session, job: Job) -> None:
    m = db.get(Mission, job.ref_id)
    if m is None or m.status != "validation":
        return
    ws = db.get(Workspace, m.workspace_id)
    assert ws is not None
    tasks = db.scalars(select(Task).where(Task.mission_id == m.id).order_by(Task.seq)).all()
    auditor = get_agent(db, m.workspace_id, "quality_auditor")
    body = "\n\n".join(
        f"### {t.key} {t.title} (confidence: {t.output.get('confidence')})\n{t.output.get('summary', '')}\n"
        f"Findings: {[(f.get('kind'), f.get('claim')[:200], f.get('source_refs')) for f in t.output.get('findings', [])][:15]}\n"
        f"Sources: {len(t.output.get('sources', []))}"
        for t in tasks
    )
    req = LLMRequest(
        system=auditor.prompt,
        prompt=(
            "Run the shared quality gate (section 32) on this mission output. Score each dimension 0–5: "
            f"{', '.join(QUALITY_DIMENSIONS)}. Be strict: unsupported factual claims lower accuracy and evidence.\n\n"
            f"{untrusted('mission', f'Objective: {m.objective}\nSuccess criteria: {m.success_criteria}')}\n\n{untrusted('outputs', body)}"
        ),
        purpose="validate",
        tier="high",
        schema=VALIDATION_SCHEMA,
        max_tokens=8000,
    )
    try:
        result = metered_call(db, ws, req, agent=auditor, mission=m)
        q = result.data or {}
    except (BudgetExceeded, KillSwitchActive) as e:
        _block(db, m, f"validation blocked: {e}")
        return
    except LLMError as e:
        if e.transient and job.attempts < job.max_attempts:
            db.commit()
            raise
        q = {"scores": {}, "issues": [f"validation unavailable: {e}"], "checklist": [], "executive_summary": "", "recommendation": "", "next_actions": []}

    if m.engine == "opportunity":
        from nexus.engines.opportunity_extract import extract_opportunities

        try:
            q["opportunities_extracted"] = extract_opportunities(db, ws, m)
        except (LLMError, GuardrailError) as e:
            q.setdefault("issues", []).append(f"opportunity extraction failed: {e}")

    scores = {d: max(0, min(5, int((q.get("scores") or {}).get(d, 0)))) for d in QUALITY_DIMENSIONS}
    q["scores"] = scores
    q["average"] = round(sum(scores.values()) / len(scores), 2)
    m.quality = q
    q["lessons_captured"] = learning.from_validation(db, ws, m, q)

    pending = db.scalars(select(Approval).where(Approval.mission_id == m.id, Approval.status == "pending")).all()
    all_sources = [s for t in tasks for s in t.output.get("sources", [])]
    report = {
        "mission_title": m.title,
        "goal": m.objective,
        "status": "",
        "completed": [f"{t.key} {t.title}" for t in tasks if t.status == "done"],
        "in_progress": [],
        "blocked": [f"{t.key} {t.title}" for t in tasks if t.status != "done"],
        "deliverables": [t.deliverable for t in tasks],
        "evidence": {"sources": len(all_sources), "a_grade": sum(1 for s in all_sources if s.get("grade") == "A")},
        "risks": sorted({r for t in tasks for r in t.output.get("risks", [])})[:20],
        "budget_used_usd": round(m.spent_usd, 4),
        "budget_limit_usd": m.budget_limit_usd,
        "approvals_needed": [a.title for a in pending],
        "next_actions": q.get("next_actions", []),
        "owner": m.owner_id,
        "executive_summary": q.get("executive_summary", ""),
        "recommendation": q.get("recommendation", ""),
        "quality": scores,
        "generated_at": utcnow().isoformat(),
    }
    low = scores["accuracy"] < 3 or scores["safety"] < 3
    report["status"] = "review" if (low or pending) else "completed"
    m.report = report
    md = _report_markdown(m, report, q)
    db.add(Artifact(workspace_id=m.workspace_id, mission_id=m.id, kind="mission_report", title=f"Mission Report #{m.number}", content=md, data=report, sources=all_sources, created_by="agent:quality_auditor"))

    if low:
        audit.record(db, workspace_id=m.workspace_id, actor="agent:quality_auditor", action="ValidationFailed", object_type="mission", object_id=m.id, meta={"detail": f"accuracy={scores['accuracy']} safety={scores['safety']}", "scores": scores})
        transition(db, m, "review", actor=SYSTEM, reason="quality gate: low accuracy or safety — human review required")
    elif pending:
        transition(db, m, "review", actor=SYSTEM, reason=f"{len(pending)} pending approval(s) — decision required")
    else:
        transition(db, m, "completed", actor=SYSTEM, reason="definition of done met")
        audit.record(db, workspace_id=m.workspace_id, actor=SYSTEM, action="MissionCompleted", object_type="mission", object_id=m.id, meta={"title": m.title, "cost": m.spent_usd})


def _report_markdown(m: Mission, r: dict, q: dict) -> str:
    def bullets(items: list) -> str:
        return "\n".join(f"- {i}" for i in items) or "- —"

    checklist = "\n".join(f"- {'✅' if c.get('passed') else '⚠️'} {c.get('item')} {('— ' + c['note']) if c.get('note') else ''}" for c in q.get("checklist", []))
    return f"""# דוח משימה #{m.number}: {m.title}

**מטרה:** {m.objective}

## תקציר מנהלים
{r['executive_summary'] or '—'}

## הושלם
{bullets(r['completed'])}

## חסום / לא הושלם
{bullets(r['blocked'])}

## תוצרים
{bullets(r['deliverables'])}

## ראיות
- מקורות: {r['evidence']['sources']} (דירוג A: {r['evidence']['a_grade']})

## סיכונים
{bullets(r['risks'])}

## בדיקת איכות
{' · '.join(f'{k}: {v}/5' for k, v in r['quality'].items())}

{checklist}

## תקציב
${r['budget_used_usd']:.4f} מתוך ${r['budget_limit_usd']:.2f}

## אישורים נדרשים
{bullets(r['approvals_needed'])}

## המלצה
{r['recommendation'] or '—'}

## צעדים הבאים
{bullets(r['next_actions'])}
"""


# --------------------------------------------------------------------------- controls
def pause(db: Session, m: Mission, actor: str) -> None:
    transition(db, m, "paused", actor=actor, reason="paused by user")


def resume(db: Session, m: Mission, actor: str) -> None:
    """Resume a paused/blocked/failed/expired mission. Completed tasks are kept; failed ones are retried."""
    if m.status in ("paused", "blocked", "failed", "expired"):
        tasks = db.scalars(select(Task).where(Task.mission_id == m.id)).all()
        if not tasks:
            transition(db, m, "planning", actor=actor, reason="resume → replan")
            jobs.enqueue(db, "plan_mission", m.id, workspace_id=m.workspace_id)
            return
        for t in tasks:
            if t.status in ("failed", "running"):
                t.status, t.attempts, t.error = "pending", 0, ""
        if m.status == "expired":
            m.started_at = utcnow()
        if m.steps_used >= m.max_steps:
            m.max_steps = m.steps_used + get_settings().default_max_steps
        transition(db, m, "delegated", actor=actor, reason="resumed")
        jobs.enqueue(db, "run_mission", m.id, workspace_id=m.workspace_id, idempotency_key=f"run:{m.id}:resume:{utcnow().timestamp()}")
    else:
        raise approvals.HTTPException(409, f"cannot resume a mission in status '{m.status}'")


def cancel(db: Session, m: Mission, actor: str) -> dict:
    stopped_tasks = []
    for t in db.scalars(select(Task).where(Task.mission_id == m.id, Task.status.in_(["pending", "running"]))):
        t.status = "cancelled"
        stopped_tasks.append(t.key)
    for a in db.scalars(select(Approval).where(Approval.mission_id == m.id, Approval.status == "pending")):
        a.status = "cancelled"
    transition(db, m, "cancelled", actor=actor, reason="cancelled by user")
    return {"stopped_tasks": stopped_tasks}
