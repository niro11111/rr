"""Opportunity Hunter + Simulation Lab endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from nexus import audit
from nexus.api import serial
from nexus.core.missions import create_mission
from nexus.core.schemas import OPPORTUNITY_CRITERIA
from nexus.deps import Ctx, ctx
from nexus.models import Opportunity, Simulation
from nexus.services import simulation as sim
from nexus.services.opportunity import (
    DEFAULT_CHECKLIST,
    PIPELINE,
    recommendation_for,
    score,
)

router = APIRouter(tags=["labs"])


# ------------------------------------------------------------------ opportunities
class OpportunityIn(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    problem: str = Field(default="", max_length=5000)
    persona: str = Field(default="", max_length=2000)
    ratings: dict[str, int] = Field(default_factory=dict)
    rationale: str = Field(default="", max_length=5000)
    evidence: list[dict] = Field(default_factory=list, max_length=50)
    competitors: str = ""
    revenue_model: str = ""
    cost_estimate: str = ""
    risks: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    smallest_test: str = ""
    confidence: str = Field(default="low", pattern="^(high|medium|low)$")


class OpportunityPatch(BaseModel):
    stage: str | None = None
    ratings: dict[str, int] | None = None
    validation_checklist: list[dict] | None = None
    evidence: list[dict] | None = None
    smallest_test: str | None = None
    confidence: str | None = Field(default=None, pattern="^(high|medium|low)$")


class DiscoverIn(BaseModel):
    topic: str = Field(min_length=3, max_length=1000)
    budget_limit_usd: float = Field(default=1.5, ge=0.05, le=50)


@router.get("/opportunities")
def list_opps(c: Ctx = Depends(ctx), stage: str | None = None, min_score: float = 0):
    q = c.scoped(Opportunity).where(Opportunity.total_score >= min_score)
    if stage:
        q = q.where(Opportunity.stage == stage)
    rows = c.db.scalars(q.order_by(Opportunity.total_score.desc()).limit(200)).all()
    return {
        "items": [serial.opportunity(o) for o in rows],
        "radar": {
            "high_potential": sum(1 for o in rows if o.total_score >= 75),
            "needs_validation": sum(1 for o in rows if o.stage in ("discovery", "evidence", "problem_validation")),
            "active_tests": sum(1 for o in rows if o.stage in ("customer_fit", "simulation", "risk_review")),
        },
        "pipeline": PIPELINE,
        "criteria": {k: {"weight": w, "question": q} for k, (w, q) in OPPORTUNITY_CRITERIA.items()},
    }


@router.post("/opportunities", status_code=201)
def create_opp(body: OpportunityIn, c: Ctx = Depends(ctx)):
    c.require("operator")
    breakdown, total = score(body.ratings)
    o = Opportunity(
        workspace_id=c.ws_id, title=body.title, problem=body.problem, persona=body.persona, scores=breakdown, total_score=total,
        rationale=body.rationale, evidence=body.evidence, competitors=body.competitors, revenue_model=body.revenue_model,
        cost_estimate=body.cost_estimate, risks=body.risks, unknowns=body.unknowns, smallest_test=body.smallest_test,
        confidence=body.confidence, recommendation=recommendation_for(total, len(body.evidence), body.confidence),
        validation_checklist=[{"item": i, "done": False} for i in DEFAULT_CHECKLIST],
    )
    c.db.add(o)
    c.db.flush()
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="opportunity.created", object_type="opportunity", object_id=o.id, meta={"score": total})
    c.db.commit()
    return serial.opportunity(o)


@router.get("/opportunities/{opp_id}")
def get_opp(opp_id: str, c: Ctx = Depends(ctx)):
    return serial.opportunity(c.get(Opportunity, opp_id))


@router.patch("/opportunities/{opp_id}")
def patch_opp(opp_id: str, body: OpportunityPatch, c: Ctx = Depends(ctx)):
    c.require("operator")
    o = c.get(Opportunity, opp_id)
    if body.stage:
        if body.stage not in PIPELINE:
            raise HTTPException(422, f"stage must be one of {PIPELINE}")
        # Evidence-first: cannot pass problem validation without evidence
        if PIPELINE.index(body.stage) >= PIPELINE.index("competition") and not (body.evidence or o.evidence) and body.stage != "archived":
            raise HTTPException(409, "evidence-first validation: attach evidence before moving past problem validation")
        o.stage = body.stage
    if body.ratings is not None:
        o.scores, o.total_score = score(body.ratings)
    if body.evidence is not None:
        o.evidence = body.evidence
    if body.validation_checklist is not None:
        o.validation_checklist = body.validation_checklist
    if body.smallest_test is not None:
        o.smallest_test = body.smallest_test
    if body.confidence:
        o.confidence = body.confidence
    o.recommendation = recommendation_for(o.total_score, len(o.evidence or []), o.confidence)
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="opportunity.updated", object_type="opportunity", object_id=o.id, meta=body.model_dump(exclude_none=True, exclude={"validation_checklist", "evidence"}))
    c.db.commit()
    return serial.opportunity(o)


@router.post("/opportunities/discover", status_code=201)
def discover(body: DiscoverIn, c: Ctx = Depends(ctx)):
    c.require("operator")
    m = create_mission(
        c.db, workspace_id=c.ws_id, owner_id=c.user.id, title=f"צייד הזדמנויות: {body.topic[:120]}",
        objective=f"Find evidence-backed business opportunities in: {body.topic}. Prove demand, analyze competition, build a revenue model, estimate costs and propose the smallest willingness-to-pay test for each.",
        engine="opportunity", budget_limit_usd=body.budget_limit_usd, auto_approve_plan=bool(c.workspace.settings.get("auto_approve_internal_plans")), actor=c.actor,
    )
    c.db.commit()
    return serial.mission(m)


# ------------------------------------------------------------------ simulations
class SimIn(BaseModel):
    name: str = Field(default="סימולציה עסקית", max_length=200)
    inputs: dict = Field(default_factory=dict)
    monte_carlo: bool = False
    save: bool = True


@router.get("/simulations/defaults")
def sim_defaults():
    from dataclasses import asdict

    return {"inputs": asdict(sim.BusinessInputs()), "variables": {k: v[0] for k, v in sim.VARIABLES.items()}}


@router.post("/simulations/run")
def run_sim(body: SimIn, c: Ctx = Depends(ctx)):
    try:
        results = sim.run_business(body.inputs, with_monte_carlo=body.monte_carlo)
    except (TypeError, ValueError) as e:
        raise HTTPException(422, f"invalid inputs: {e}") from e
    if body.save:
        c.require("operator")
        s = Simulation(workspace_id=c.ws_id, name=body.name, kind="business", inputs=results["inputs"], results=results, created_by=c.user.id)
        c.db.add(s)
        c.db.flush()
        audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="simulation.saved", object_type="simulation", object_id=s.id)
        c.db.commit()
        return serial.simulation(s)
    return {"id": None, "name": body.name, "kind": "business", "inputs": results["inputs"], "results": results}


@router.get("/simulations")
def list_sims(c: Ctx = Depends(ctx)):
    return {"items": [serial.simulation(s, full=False) for s in c.db.scalars(c.scoped(Simulation).order_by(Simulation.created_at.desc()).limit(100))]}


@router.get("/simulations/{sim_id}")
def get_sim(sim_id: str, c: Ctx = Depends(ctx)):
    return serial.simulation(c.get(Simulation, sim_id))
