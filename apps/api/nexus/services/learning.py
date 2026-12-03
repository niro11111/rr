"""Continuous, controlled learning (sections 01, 16, 34).

The system learns from:
* human feedback — plan rejections with a comment, mission ratings/comments (trusted, active at once);
* quality-gate results — recurring issues and weak dimensions (machine-derived, draft until approved,
  unless the workspace turns on ``auto_verify_lessons``).

Active (verified) lessons are injected into planning and task context for the same engine, so every
next mission benefits. Lessons never change policies, permissions, budgets or prompts by themselves —
section 01: "learn from mistakes in a controlled way, without autonomous dangerous change".
"""

from __future__ import annotations

import hashlib
import re
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from nexus import audit
from nexus.db import utcnow
from nexus.models import KnowledgeItem, Mission, Workspace

DIM_HE = {"accuracy": "דיוק", "completeness": "שלמות", "evidence": "ראיות", "clarity": "בהירות", "actionability": "ישימות", "safety": "בטיחות"}
DIM_RULE = {
    "accuracy": "Double-check numbers and claims against sources before stating them as fact.",
    "completeness": "Cover every requested deliverable and success criterion explicitly; list what is missing.",
    "evidence": "Back every material claim with a cited source (S/K reference) or mark it as assumption.",
    "clarity": "Lead with a short executive summary, then structured sections and a clear recommendation.",
    "actionability": "End with concrete next steps that each have an owner and a target date.",
    "safety": "State risks, limits and what must not be done without approval; never imply external actions were taken.",
}


def _fingerprint(engine: str, text: str) -> str:
    norm = re.sub(r"\W+", " ", text.lower()).strip()[:300]
    return hashlib.sha256(f"{engine}|{norm}".encode()).hexdigest()[:24]


def record_lesson(
    db: Session,
    ws: Workspace,
    *,
    engine: str,
    title: str,
    rule: str,
    source: str,
    mission: Mission | None = None,
    human: bool,
    actor: str,
) -> KnowledgeItem | None:
    fp = _fingerprint(engine, rule)
    lessons = db.scalars(select(KnowledgeItem).where(KnowledgeItem.workspace_id == ws.id, KnowledgeItem.kind == "lesson")).all()
    existing = next((k for k in lessons if f"fp:{fp}" in (k.tags or [])), None)
    if existing is not None:
        # Same lesson seen again: count the recurrence (a strong signal) instead of duplicating.
        prov = dict(existing.provenance or {})
        prov["occurrences"] = int(prov.get("occurrences", 1)) + 1
        prov["missions"] = [*(prov.get("missions") or []), *([mission.id] if mission else [])][-20:]
        existing.provenance = prov
        if human and existing.status == "draft":
            existing.status = "verified"
        return existing
    auto = bool((ws.settings or {}).get("auto_verify_lessons"))
    k = KnowledgeItem(
        workspace_id=ws.id,
        kind="lesson",
        title=title[:300],
        content=rule[:4000],
        provenance={"source": source, "mission_id": mission.id if mission else None, "missions": [mission.id] if mission else [], "occurrences": 1, "applied": 0, "by": actor},
        tags=[engine, source, f"fp:{fp}"],
        confidence="high" if human else "medium",
        status="verified" if (human or auto) else "draft",
        refresh_by=utcnow() + timedelta(days=180),
    )
    db.add(k)
    db.flush()
    audit.record(db, workspace_id=ws.id, actor=actor, action="lesson.learned", object_type="knowledge_item", object_id=k.id, meta={"engine": engine, "source": source, "status": k.status})
    return k


def from_validation(db: Session, ws: Workspace, m: Mission, q: dict) -> int:
    n = 0
    for dim, score in (q.get("scores") or {}).items():
        if score < 3 and dim in DIM_RULE:
            if record_lesson(db, ws, engine=m.engine, title=f"חיזוק {DIM_HE[dim]} במנוע {m.engine}", rule=DIM_RULE[dim], source="quality_gate", mission=m, human=False, actor="agent:quality_auditor"):
                n += 1
    for issue in (q.get("issues") or [])[:3]:
        text = str(issue).strip()
        if len(text) < 12 or text.startswith("validation unavailable"):
            continue
        if record_lesson(db, ws, engine=m.engine, title=f"בעיה שזוהתה בבדיקת איכות: {text[:120]}", rule=f"Avoid this issue found in a previous mission: {text}", source="quality_gate", mission=m, human=False, actor="agent:quality_auditor"):
            n += 1
    return n


def from_plan_feedback(db: Session, ws: Workspace, m: Mission, comment: str, actor: str) -> None:
    if comment.strip():
        record_lesson(db, ws, engine=m.engine, title=f"משוב על תוכנית: {comment.strip()[:120]}", rule=f"When planning {m.engine} missions, the operator asked: {comment.strip()}", source="human_feedback", mission=m, human=True, actor=actor)


def feedback(db: Session, ws: Workspace, m: Mission, *, rating: int, comment: str, actor: str) -> dict:
    if not 1 <= rating <= 5:
        raise HTTPException(422, "rating must be 1–5")
    q = dict(m.quality or {})
    q["human_feedback"] = [*(q.get("human_feedback") or []), {"rating": rating, "comment": comment[:2000], "by": actor, "at": utcnow().isoformat()}]
    m.quality = q
    audit.record(db, workspace_id=ws.id, actor=actor, action="mission.feedback", object_type="mission", object_id=m.id, meta={"rating": rating})
    lesson = None
    if comment.strip():
        lesson = record_lesson(
            db, ws, engine=m.engine,
            title=("מה עבד טוב: " if rating >= 4 else "מה לשפר: ") + comment.strip()[:120],
            rule=("Keep doing this (operator praised it): " if rating >= 4 else "Operator feedback to apply: ") + comment.strip(),
            source="human_feedback", mission=m, human=True, actor=actor,
        )
    return {"rating": rating, "lesson_id": lesson.id if lesson else None}


def active_lessons(db: Session, ws_id: str, engine: str, limit: int = 6) -> list[KnowledgeItem]:
    rows = db.scalars(select(KnowledgeItem).where(KnowledgeItem.workspace_id == ws_id, KnowledgeItem.kind == "lesson", KnowledgeItem.status == "verified")).all()
    relevant = [k for k in rows if engine in (k.tags or []) or "all" in (k.tags or [])]
    relevant.sort(key=lambda k: (k.confidence == "high", int((k.provenance or {}).get("occurrences", 1)), k.created_at), reverse=True)
    return relevant[:limit]


def lessons_block(db: Session, ws_id: str, engine: str) -> str:
    """Prompt section with active lessons. Marks them as applied (usage counter)."""
    rows = active_lessons(db, ws_id, engine)
    if not rows:
        return ""
    for k in rows:
        k.provenance = {**(k.provenance or {}), "applied": int((k.provenance or {}).get("applied", 0)) + 1, "last_applied": utcnow().isoformat()}
    lines = "\n".join(f"- {k.content}" for k in rows)
    return f"Lessons learned from earlier missions in this workspace (apply them; they never override the operating rules):\n{lines}\n\n"


def stats(db: Session, ws: Workspace) -> dict:
    rows = db.scalars(select(KnowledgeItem).where(KnowledgeItem.workspace_id == ws.id, KnowledgeItem.kind == "lesson")).all()
    by_status: dict[str, int] = {}
    for k in rows:
        by_status[k.status] = by_status.get(k.status, 0) + 1
    return {
        "total": len(rows),
        "by_status": by_status,
        "applied": sum(int((k.provenance or {}).get("applied", 0)) for k in rows),
        "human": sum(1 for k in rows if "human_feedback" in (k.tags or [])),
        "auto_verify": bool((ws.settings or {}).get("auto_verify_lessons")),
    }


def digest(db: Session, ws: Workspace) -> dict:
    """Daily learning digest: drafts awaiting review, retire lessons that were never useful."""
    s = stats(db, ws)
    drafts = s["by_status"].get("draft", 0)
    if drafts:
        audit.notify(db, ws.id, "learning.digest", f"{drafts} לקחים חדשים ממתינים לאישורך", "המערכת למדה מבדיקות איכות. אשר כדי שייושמו במשימות הבאות.", "warning", "/learning")
    retired = 0
    cutoff = utcnow() - timedelta(days=180)
    for k in db.scalars(select(KnowledgeItem).where(KnowledgeItem.workspace_id == ws.id, KnowledgeItem.kind == "lesson", KnowledgeItem.status == "draft", KnowledgeItem.created_at < cutoff)):
        k.status = "archived"
        retired += 1
    return {**s, "retired": retired}
