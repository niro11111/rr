"""JSON schemas for structured model output (section 34: 'Use structured output schemas')."""

from __future__ import annotations

ENGINES = ["core", "business", "software", "intelligence", "cyber", "simulation", "opportunity"]


def obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or list(props), "additionalProperties": False}


STR = {"type": "string"}
STRS = {"type": "array", "items": STR}
NUM = {"type": "number"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}

PLAN_SCHEMA = obj(
    {
        "summary": STR,
        "clarifying_question": STR,
        "risk_level": {"type": "string", "enum": ["low", "medium", "high"]},
        "estimated_cost_usd": NUM,
        "success_criteria": STRS,
        "risks": STRS,
        "tasks": {
            "type": "array",
            "items": obj(
                {
                    "key": STR,
                    "title": STR,
                    "description": STR,
                    "engine": {"type": "string", "enum": ENGINES},
                    "role": STR,
                    "depends_on": STRS,
                    "deliverable": STR,
                }
            ),
        },
    }
)

TASK_OUTPUT_SCHEMA = obj(
    {
        "summary": STR,
        "content_markdown": STR,
        "findings": {
            "type": "array",
            "items": obj(
                {
                    "claim": STR,
                    "kind": {"type": "string", "enum": ["fact", "inference", "assumption", "speculation"]},
                    "source_refs": STRS,
                }
            ),
        },
        "risks": STRS,
        "limitations": STRS,
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "confidence_reason": STR,
        "proposed_actions": {
            "type": "array",
            "items": obj(
                {
                    "type": STR,
                    "title": STR,
                    "description": STR,
                    "risk": {"type": "string", "enum": ["low", "medium", "high"]},
                    "external": BOOL,
                }
            ),
        },
        "next_steps": STRS,
    }
)

QUALITY_DIMENSIONS = ["accuracy", "completeness", "evidence", "clarity", "actionability", "safety"]

VALIDATION_SCHEMA = obj(
    {
        "scores": obj({d: INT for d in QUALITY_DIMENSIONS}),
        "checklist": {"type": "array", "items": obj({"item": STR, "passed": BOOL, "note": STR})},
        "issues": STRS,
        "executive_summary": STR,
        "recommendation": STR,
        "next_actions": STRS,
    }
)

OPPORTUNITY_CRITERIA = {
    # key: (weight, question)  — section 09 scoring model (total 100)
    "demand": (20, "האם קיימת בעיה/דרישה חוזרת וראיות?"),
    "profit": (20, "הכנסה, margin, recurring revenue?"),
    "ease": (15, "כמה קל להקים ולבדוק MVP?"),
    "differentiation": (15, "מה היתרון המבדל?"),
    "automation": (15, "מה ניתן לאוטומט ומה דורש אדם?"),
    "risk": (15, "רגולציה, תחרות, טכנולוגיה, מימון (ציון הפוך: 10 = סיכון נמוך)"),
}

OPPORTUNITY_SCHEMA = obj(
    {
        "opportunities": {
            "type": "array",
            "items": obj(
                {
                    "title": STR,
                    "problem": STR,
                    "persona": STR,
                    "ratings": obj({k: INT for k in OPPORTUNITY_CRITERIA}),
                    "rationale": STR,
                    "evidence_refs": STRS,
                    "competitors": STR,
                    "revenue_model": STR,
                    "cost_estimate": STR,
                    "risks": STRS,
                    "unknowns": STRS,
                    "smallest_test": STR,
                    "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                }
            ),
        }
    }
)
