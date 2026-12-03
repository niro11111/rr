"""Offline demo provider.

Runs the whole system end-to-end with no external calls and no cost. Output is
deterministic and *clearly labeled as demo*. It never fabricates sources or
facts: research findings are marked as assumptions with no sources.
"""

from __future__ import annotations

import json
import time

from nexus.core.schemas import OPPORTUNITY_CRITERIA, QUALITY_DIMENSIONS
from nexus.llm.provider import LLMRequest, LLMResult

DEMO = "[מצב דמו — אין חיבור למודל AI. התוכן הוא תבנית להמחשת הזרימה בלבד]"

ENGINE_TEMPLATES: dict[str, list[tuple[str, str, str, str]]] = {
    # engine: [(key, title, role, deliverable)]
    "intelligence": [
        ("t1", "הגדרת שאלת המחקר, היקף ומגבלות", "market_researcher", "Research brief"),
        ("t2", "איסוף מקורות ובדיקת אמינות", "source_validator", "Source list graded A–D"),
        ("t3", "ניתוח ממצאים והשוואה", "data_analyst", "Findings with evidence"),
        ("t4", "סיכום, רמת ביטחון והמלצה", "report_writer", "Research report"),
    ],
    "opportunity": [
        ("t1", "איתור בעיות וצרכים חוזרים", "demand_analyst", "Problem list"),
        ("t2", "ניתוח תחרות וחלופות", "gap_analyst", "Competitor landscape"),
        ("t3", "מודל הכנסה ואומדן עלויות", "business_model_designer", "Business case"),
        ("t4", "ניקוד, סיכונים וניסוי ולידציה", "product_validator", "Scored opportunity file"),
    ],
    "business": [
        ("t1", "איסוף והגדרת נתוני מקור ו-KPI", "cfo_analyst", "KPI definitions"),
        ("t2", "ניתוח מגמות וחריגות", "revenue_auditor", "Trends & anomalies"),
        ("t3", "המלצות לפי השפעה/מאמץ/סיכון", "business_strategist", "Action plan"),
    ],
    "software": [
        ("t1", "Discovery: בעיה, משתמשים ומדדי הצלחה", "product_manager", "Problem statement"),
        ("t2", "Requirements: PRD ו-acceptance criteria", "business_analyst", "PRD"),
        ("t3", "Architecture: רכיבים, API ומודל נתונים", "architect", "System design + ADR"),
        ("t4", "Threat model ותוכנית בדיקות", "security_engineer", "Threat model + test plan"),
    ],
    "cyber": [
        ("t1", "מיפוי נכסים והיקף בדיקה מורשה", "vulnerability_manager", "Asset inventory"),
        ("t2", "Threat modeling וסקירת תצורה", "appsec", "Threat model"),
        ("t3", "דירוג סיכונים ותוכנית remediation", "incident_responder", "Remediation plan"),
    ],
    "simulation": [
        ("t1", "הגדרת משתנים והנחות", "scenario_designer", "Assumptions table"),
        ("t2", "הרצת שלושה תרחישים", "financial_modeler", "Scenario results"),
        ("t3", "ניתוח רגישות והמלצה", "sensitivity_analyst", "Sensitivity + recommendation"),
    ],
}
ENGINE_TEMPLATES["core"] = ENGINE_TEMPLATES["intelligence"]


class OfflineProvider:
    name = "offline"

    def complete(self, req: LLMRequest) -> LLMResult:
        started = time.monotonic()
        builder = getattr(self, f"_{req.purpose}", self._task)
        data = builder(req)
        text = json.dumps(data, ensure_ascii=False) if req.schema else str(data)
        return LLMResult(
            text=text,
            data=data if req.schema else None,
            model="offline-demo",
            provider=self.name,
            input_tokens=len(req.system + req.prompt) // 4,
            output_tokens=len(text) // 4,
            duration_ms=int((time.monotonic() - started) * 1000),
            demo=True,
        )

    # ---------------------------------------------------------------- purposes
    def _plan(self, req: LLMRequest) -> dict:
        engine = req.context.get("engine", "core")
        tmpl = ENGINE_TEMPLATES.get(engine, ENGINE_TEMPLATES["core"])
        tasks = []
        for i, (key, title, role, deliverable) in enumerate(tmpl):
            tasks.append(
                {
                    "key": key,
                    "title": title,
                    "description": f"{title} עבור: {req.context.get('objective', '')[:200]}",
                    "engine": "intelligence" if engine == "core" else engine,
                    "role": role,
                    "depends_on": [tmpl[i - 1][0]] if i else [],
                    "deliverable": deliverable,
                }
            )
        return {
            "summary": f"{DEMO} תוכנית בת {len(tasks)} שלבים לפי Mission Protocol.",
            "clarifying_question": "",
            "risk_level": "low",
            "estimated_cost_usd": 0.0,
            "success_criteria": ["התוצר עונה על המטרה וה-scope", "כל טענה מסומנת כעובדה/הסקה/הנחה", "יש צעד הבא ובעלים"],
            "risks": ["מצב דמו: אין מקורות חיים — הממצאים הם הנחות בלבד"],
            "tasks": tasks,
        }

    def _task(self, req: LLMRequest) -> dict:
        title = req.context.get("task_title", "משימה")
        role = req.context.get("role", "agent")
        return {
            "summary": f"{DEMO} {title} — בוצע על ידי {role}.",
            "content_markdown": (
                f"## {title}\n\n{DEMO}\n\n"
                f"**מטרה:** {req.context.get('objective', '')}\n\n"
                "כאשר מוגדר מפתח API, סוכן זה יפיק כאן תוכן אמיתי לפי ה-prompt של התפקיד, "
                "עם הפרדה בין עובדות, הסקות והנחות, ומקורות מצוטטים."
            ),
            "findings": [
                {"claim": "זהו פלט דמו; לא נאספו נתונים אמיתיים.", "kind": "assumption", "source_refs": []},
            ],
            "risks": ["אין לקבל החלטות על בסיס פלט דמו"],
            "limitations": ["מצב offline — ללא מודל וללא חיפוש רשת"],
            "confidence": "low",
            "confidence_reason": "פלט תבניתי ללא מקורות",
            "proposed_actions": [],
            "next_steps": ["הגדר ANTHROPIC_API_KEY והרץ את המשימה מחדש"],
        }

    def _assistant(self, req: LLMRequest) -> dict:
        refs = req.context.get("refs", {})
        found = [f"- {r['title']} [{k}]" for k, r in list(refs.items())[:4]]
        body = "\n".join(found) if found else "לא נמצא בסביבת העבודה מידע שקשור לשאלה."
        return {
            "answer_markdown": f"{DEMO} זו תשובת הדגמה. מה שמצאתי בסביבת העבודה:\n{body}\n\nעם מפתח API אמיתי תתקבל כאן תשובה מנומקת עם ציטוטים.",
            "citations": list(refs)[:4],
            "confidence": "low",
            "follow_ups": ["מה המקורות החסרים כדי לענות בביטחון?"],
            "suggested_mission": {"title": f"מחקר: {req.context.get('question', '')[:80]}", "objective": req.context.get("question", ""), "engine": "intelligence"} if not found else None,
        }

    def _research(self, req: LLMRequest) -> dict:
        return self._task(req)

    def _validate(self, req: LLMRequest) -> dict:
        return {
            "scores": {d: (3 if d != "evidence" else 1) for d in QUALITY_DIMENSIONS},
            "checklist": [
                {"item": "האם התוצר עונה על המטרה וה-scope?", "passed": True, "note": "מבנה תואם"},
                {"item": "האם כל עובדה קריטית מגובה מקור?", "passed": False, "note": "מצב דמו — אין מקורות"},
                {"item": "האם יש next step ובעלים?", "passed": True, "note": ""},
            ],
            "issues": ["פלט דמו ללא ראיות"],
            "executive_summary": f"{DEMO} המשימה עברה את כל שלבי ה-Mission Protocol.",
            "recommendation": "להריץ במצב חי עם מפתח API לקבלת תוצר אמיתי.",
            "next_actions": ["הגדרת מפתח API", "הרצה חוזרת"],
        }

    def _opportunity(self, req: LLMRequest) -> dict:
        return {
            "opportunities": [
                {
                    "title": f"{DEMO} הזדמנות לדוגמה",
                    "problem": "בעיה לדוגמה — יש לאמת מול לקוחות",
                    "persona": "בעל עסק קטן",
                    "ratings": {k: 5 for k in OPPORTUNITY_CRITERIA},
                    "rationale": "ניקוד ניטרלי במצב דמו",
                    "evidence_refs": [],
                    "competitors": "לא נבדק",
                    "revenue_model": "לא נבדק",
                    "cost_estimate": "לא נבדק",
                    "risks": ["אין ראיות"],
                    "unknowns": ["הכל"],
                    "smallest_test": "5 שיחות עם לקוחות פוטנציאליים",
                    "confidence": "low",
                }
            ]
        }

    def _test_run(self, req: LLMRequest) -> dict:
        return self._task(req)
