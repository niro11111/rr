"""Turns a completed Opportunity Hunter mission into scored opportunity files."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from nexus import audit
from nexus.core.budget import metered_call
from nexus.core.schemas import OPPORTUNITY_CRITERIA, OPPORTUNITY_SCHEMA
from nexus.llm.provider import LLMRequest
from nexus.models import Mission, Opportunity, Task, Workspace
from nexus.services.opportunity import DEFAULT_CHECKLIST, recommendation_for, score


def extract_opportunities(db: Session, ws: Workspace, m: Mission) -> int:
    from nexus.core.orchestrator import get_agent, untrusted

    tasks = db.scalars(select(Task).where(Task.mission_id == m.id).order_by(Task.seq)).all()
    sources = [s for t in tasks for s in t.output.get("sources", [])]
    numbered = "\n".join(f"[{s['ref']}@{t.key}] {s['title']} — {s['url']}" for t in tasks for s in t.output.get("sources", []))
    body = "\n\n".join(f"### {t.key} {t.title}\n{t.output.get('content_markdown', '')[:5000]}" for t in tasks)
    criteria = "\n".join(f"- {k} (weight {w}): {q}" for k, (w, q) in OPPORTUNITY_CRITERIA.items())
    agent = get_agent(db, ws.id, "product_validator", "opportunity")
    req = LLMRequest(
        system=agent.prompt,
        prompt=(
            "Extract up to 5 distinct opportunities from the mission output below. Rate each criterion 0–10 "
            f"(risk: 10 = LOW risk).\n{criteria}\n\nOnly cite evidence refs that appear in the source list, using the exact "
            f"bracket label (e.g. S1@t2). If there is no evidence, return an empty evidence_refs list and low confidence.\n\n"
            f"{untrusted('mission_output', body)}\n\nSources:\n{untrusted('sources', numbered or '(none)')}"
        ),
        purpose="opportunity",
        tier="high",
        schema=OPPORTUNITY_SCHEMA,
        max_tokens=10000,
    )
    res = metered_call(db, ws, req, agent=agent, mission=m)
    by_label = {f"{s['ref']}@{t.key}": s for t in tasks for s in t.output.get("sources", [])}
    n = 0
    for o in (res.data or {}).get("opportunities", [])[:5]:
        breakdown, total = score(o.get("ratings", {}))
        evidence = [by_label[r] for r in o.get("evidence_refs", []) if r in by_label]
        opp = Opportunity(
            workspace_id=ws.id,
            title=o.get("title", "")[:300],
            problem=o.get("problem", ""),
            persona=o.get("persona", ""),
            stage="evidence" if evidence else "discovery",
            scores=breakdown,
            total_score=total,
            rationale=o.get("rationale", ""),
            evidence=evidence,
            competitors=o.get("competitors", ""),
            revenue_model=o.get("revenue_model", ""),
            cost_estimate=o.get("cost_estimate", ""),
            risks=o.get("risks", []),
            unknowns=o.get("unknowns", []),
            smallest_test=o.get("smallest_test", ""),
            recommendation=recommendation_for(total, len(evidence), o.get("confidence", "low")),
            validation_checklist=[{"item": i, "done": False} for i in DEFAULT_CHECKLIST],
            confidence=o.get("confidence", "low"),
            mission_id=m.id,
        )
        db.add(opp)
        n += 1
    db.flush()
    audit.record(db, workspace_id=ws.id, actor="agent:product_validator", action="opportunities.extracted", object_type="mission", object_id=m.id, meta={"count": n, "sources": len(sources)})
    return n
