"""Simulation Lab — section 08.

Three fixed scenarios (Optimistic / Base / Stress), sensitivity analysis and an optional
Monte Carlo run over triangular ranges. The point is to see "what happens if" under
explicit assumptions — not to predict the future.
"""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass

VARIABLES = {
    # key: (label, optimistic multiplier, stress multiplier, higher_is_better)
    "price": ("מחיר ליחידה/לקוח לחודש", 1.10, 0.85, True),
    "cac": ("עלות רכישת לקוח (CAC)", 0.80, 1.40, False),
    "churn_rate": ("נטישה חודשית", 0.75, 1.60, False),
    "organic_growth": ("צמיחה אורגנית חודשית", 1.40, 0.40, True),
    "cogs_pct": ("עלות משתנה (% מההכנסה)", 0.90, 1.20, False),
    "fixed_costs": ("הוצאות קבועות לחודש", 1.00, 1.15, False),
    "marketing_budget": ("תקציב שיווק לחודש", 1.00, 1.00, True),
}


@dataclass
class BusinessInputs:
    months: int = 18
    starting_cash: float = 50_000
    starting_customers: float = 20
    price: float = 150
    cac: float = 300
    churn_rate: float = 0.04
    organic_growth: float = 0.02
    cogs_pct: float = 0.2
    fixed_costs: float = 12_000
    marketing_budget: float = 3_000
    currency: str = "₪"

    def clamp(self) -> BusinessInputs:
        self.months = max(1, min(60, int(self.months)))
        self.churn_rate = max(0.0, min(1.0, self.churn_rate))
        self.cogs_pct = max(0.0, min(1.0, self.cogs_pct))
        self.cac = max(0.01, self.cac)
        for k in ("price", "fixed_costs", "marketing_budget", "starting_customers"):
            setattr(self, k, max(0.0, getattr(self, k)))
        return self


def project(inp: BusinessInputs) -> dict:
    customers, cash = inp.starting_customers, inp.starting_cash
    rows, break_even, runway_out = [], None, None
    for m in range(1, inp.months + 1):
        new = inp.marketing_budget / inp.cac + customers * inp.organic_growth
        customers = max(0.0, customers * (1 - inp.churn_rate) + new)
        revenue = customers * inp.price
        gross = revenue * (1 - inp.cogs_pct)
        opex = inp.fixed_costs + inp.marketing_budget
        net = gross - opex
        cash += net
        if break_even is None and net >= 0:
            break_even = m
        if runway_out is None and cash < 0:
            runway_out = m
        rows.append({"month": m, "customers": round(customers, 1), "revenue": round(revenue), "net": round(net), "cash": round(cash)})
    ltv = (inp.price * (1 - inp.cogs_pct) / inp.churn_rate) if inp.churn_rate > 0 else None
    return {
        "rows": rows,
        "final_cash": round(cash),
        "final_customers": round(customers, 1),
        "break_even_month": break_even,
        "cash_out_month": runway_out,
        "ltv": round(ltv) if ltv else None,
        "ltv_cac": round(ltv / inp.cac, 2) if ltv else None,
    }


def scenario_inputs(base: BusinessInputs, which: str) -> BusinessInputs:
    d = asdict(base)
    if which == "base":
        return BusinessInputs(**d)
    idx = 1 if which == "optimistic" else 2
    for key, spec in VARIABLES.items():
        d[key] = d[key] * spec[idx]
    return BusinessInputs(**d).clamp()


def sensitivity(base: BusinessInputs, delta: float = 0.2) -> list[dict]:
    ref = project(base)["final_cash"]
    out = []
    for key, (label, *_rest) in VARIABLES.items():
        d = asdict(base)
        lo, hi = dict(d), dict(d)
        lo[key] = d[key] * (1 - delta)
        hi[key] = d[key] * (1 + delta)
        low_cash = project(BusinessInputs(**lo).clamp())["final_cash"]
        high_cash = project(BusinessInputs(**hi).clamp())["final_cash"]
        out.append({"variable": key, "label": label, "minus": low_cash - ref, "plus": high_cash - ref, "swing": abs(high_cash - low_cash)})
    return sorted(out, key=lambda r: r["swing"], reverse=True)


def monte_carlo(base: BusinessInputs, runs: int = 1000, seed: int = 7) -> dict:
    rng = random.Random(seed)
    opt, stress = scenario_inputs(base, "optimistic"), scenario_inputs(base, "stress")
    finals, cash_out = [], 0
    for _ in range(max(100, min(runs, 5000))):
        d = asdict(base)
        for key in VARIABLES:
            a, b = sorted((getattr(stress, key), getattr(opt, key)))
            mode = min(max(getattr(base, key), a), b)
            d[key] = rng.triangular(a, b, mode) if b > a else mode
        res = project(BusinessInputs(**d).clamp())
        finals.append(res["final_cash"])
        cash_out += res["cash_out_month"] is not None
    finals.sort()
    n = len(finals)

    def pct(p: float) -> int:
        return int(finals[min(n - 1, int(p * n))])

    lo, hi = finals[0], finals[-1]
    bins = 20
    width = (hi - lo) / bins or 1
    hist = [0] * bins
    for f in finals:
        hist[min(bins - 1, int((f - lo) / width))] += 1
    return {
        "runs": n,
        "p10": pct(0.10),
        "p50": pct(0.50),
        "p90": pct(0.90),
        "prob_cash_out": round(cash_out / n, 3),
        "histogram": [{"from": round(lo + i * width), "count": c} for i, c in enumerate(hist)],
        "method": "Triangular distributions between stress and optimistic values, mode at base. Assumptions exercise, not a statistical forecast.",
    }


def run_business(raw: dict, *, with_monte_carlo: bool = False) -> dict:
    fields = BusinessInputs.__dataclass_fields__
    base = BusinessInputs(**{k: v for k, v in raw.items() if k in fields}).clamp()
    scenarios = {}
    for which in ("optimistic", "base", "stress"):
        si = scenario_inputs(base, which)
        scenarios[which] = {"inputs": asdict(si), **project(si)}
    sens = sensitivity(base)
    mc = monte_carlo(base) if with_monte_carlo else None
    stress = scenarios["stress"]
    base_r = scenarios["base"]
    risks = []
    if base_r["cash_out_month"]:
        risks.append({"risk": f"בתרחיש הבסיס המזומנים נגמרים בחודש {base_r['cash_out_month']}", "severity": "high"})
    if stress["cash_out_month"]:
        risks.append({"risk": f"בתרחיש הלחץ המזומנים נגמרים בחודש {stress['cash_out_month']}", "severity": "medium"})
    if base_r["ltv_cac"] is not None and base_r["ltv_cac"] < 3:
        risks.append({"risk": f"יחס LTV/CAC בבסיס {base_r['ltv_cac']} (נמוך מ-3)", "severity": "medium"})
    if not base_r["break_even_month"]:
        risks.append({"risk": "אין נקודת איזון בטווח הזמן שנבדק", "severity": "high"})
    top = sens[0]
    recommendation = (
        f"המשתנה המשפיע ביותר הוא '{top['label']}'. "
        + ("בתרחיש הבסיס יש נקודת איזון בחודש " + str(base_r["break_even_month"]) + ". " if base_r["break_even_month"] else "אין נקודת איזון בתרחיש הבסיס. ")
        + ("מומלץ להבטיח runway לתרחיש הלחץ לפני התחייבות." if stress["cash_out_month"] else "גם תרחיש הלחץ שורד את התקופה.")
    )
    return {
        "inputs": asdict(base),
        "scenarios": scenarios,
        "sensitivity": sens,
        "monte_carlo": mc,
        "risks": risks,
        "recommendation": recommendation,
        "decision_trigger": f"לבחון מחדש אם {top['label']} סוטה ביותר מ-20% מההנחה",
        "limitations": [
            "מודל דטרמיניסטי פשוט: אין עונתיות, אין מס ואין תשלומים נדחים",
            "ההנחות מוזנות ידנית — התוצאה טובה רק כמו ההנחות",
            "Monte Carlo מוצג כתרגיל הנחות ולא כתחזית סטטיסטית",
        ],
        "variables": {k: v[0] for k, v in VARIABLES.items()},
    }
