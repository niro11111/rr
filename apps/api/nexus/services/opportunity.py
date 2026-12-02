"""Opportunity Hunter — section 09. 100-point scoring model and pipeline."""

from __future__ import annotations

from nexus.core.schemas import OPPORTUNITY_CRITERIA

PIPELINE = [
    "discovery", "evidence", "problem_validation", "competition", "customer_fit",
    "business_case", "simulation", "risk_review", "decision", "build", "launch", "archived",
]

DEFAULT_CHECKLIST = [
    "Problem statement + customer persona",
    "Evidence links, freshness, confidence",
    "Competitor landscape and alternatives",
    "Revenue model and price hypothesis",
    "Cost-to-build, cost-to-run, operational effort",
    "Risk register and unknowns",
    "Smallest test to validate demand",
    "Score, rationale, recommendation",
]


def score(ratings: dict) -> tuple[dict, float]:
    """Each criterion is rated 0–10 and weighted (20/20/15/15/15/15). Risk is pre-inverted (10 = low risk)."""
    out, total = {}, 0.0
    for key, (weight, _q) in OPPORTUNITY_CRITERIA.items():
        r = max(0, min(10, int(ratings.get(key, 0) or 0)))
        pts = round(r / 10 * weight, 1)
        out[key] = {"rating": r, "weight": weight, "points": pts}
        total += pts
    return out, round(total, 1)


def recommendation_for(total: float, evidence_count: int, confidence: str) -> str:
    if evidence_count == 0:
        return "לא לקדם לפני איסוף ראיות — הניקוד אינו מבוסס"
    if total >= 75 and confidence != "low":
        return "פוטנציאל גבוה — להריץ את הניסוי הקטן ביותר לבדיקת נכונות לשלם"
    if total >= 60:
        return "פוטנציאל בינוני — לאמת ביקוש ומודל הכנסה לפני השקעה"
    return "פוטנציאל נמוך — לארכב או לחזור עם ראיות חדשות"
