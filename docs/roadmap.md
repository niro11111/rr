# MVP, roadmap, risks and KPIs (Blueprint §27–29, §39–42)

## MVP scope (§27) — status

| MVP item | Status | Where |
|---|---|---|
| Login + workspace | ✅ | `/login`, `api/auth.py` |
| Command dashboard | ✅ | `/` |
| Mission intake and planning | ✅ free text, form, playbooks, product engines | `/missions/new`, `/products` |
| Task list and status graph | ✅ | mission detail |
| Bounded core orchestrator | ✅ max steps, time limit, budget cap | `core/orchestrator.py` |
| Research engine with source citations | ✅ live when an API key with web search is set | `engines/registry.py` |
| Opportunity Hunter scoring | ✅ 100-point model, evidence gate | `/opportunities` |
| Knowledge Vault upload/search | ✅ | `/knowledge` |
| Approval queue | ✅ hash-bound | `/approvals` |
| Audit events | ✅ append-only + CSV + per-mission report | `/audit` |
| Cost tracking | ✅ + forecast + kill switch | `/audit`, `/pulse` |
| One scheduled workflow | ✅ daily digest after a successful test | `/autoflow` |

MVP acceptance (§27) is covered by `tests/test_acceptance.py` and `tests/test_flows.py`.

## Beyond MVP, already built

* Ten product engines (§10) as mission templates: `/products`.
* Nexus Pulse (§25, §41): KPIs, usage by model/engine/agent, tool errors and latency, job retries and dead letters, schedule drift, security events, budget forecast.
* Failure reports (§26) and kill switch per workspace / engine / workflows.
* Weekly operating report (§31), saved as a versioned artifact.
* Domain event feed (§22): `GET /api/v1/events`.
* Data retention purge (§44 #8), daily, audited.
* Artifact version comparison (§39).

## 30-day roadmap (§28) — mapped to this repository

| Days | Focus | State |
|---|---|---|
| 1–5 | Repo, auth, DB, design system, architecture, CI | done |
| 6–10 | Mission, tasks, orchestration, approval, audit | done |
| 11–15 | Research pipeline, citations, scoring, validation | done — verify with a live key |
| 16–20 | Business dashboard basics, knowledge ingestion/search | done |
| 21–25 | Software, Cyber, Simulation foundations | done (release gate, risk calculator, simulation lab) |
| 26–30 | End-to-end test, bug fixes, pilot review | **your pilot** — see below |

## Pilot (§42 steps 8–9)

1. Set `ANTHROPIC_API_KEY` and a monthly budget.
2. Run only three mission types for two weeks: **research**, **opportunity validation**, **software planning**.
3. Each Friday open **סיכום שבועי** and **Nexus Pulse → מדדי הצלחה**. Record the baseline.
4. Expand to the product engines only after quality, time, cost and failures are measured.

## Budget estimate (§29)

Indicative monthly cost for the MVP: **$40–300**. That covers hosting/database ($20–80), model APIs ($20–150), monitoring ($0–50), data services ($0–100+) and developer services ($0–50). It excludes labour and premium data. Controls in place: low-cost model by default, a high tier only for planning and validation, per-mission and monthly caps, cost forecast, and alerts at 50/80/100%.

## Risk register (§40) — mitigations implemented

| Risk | Mitigation in the system |
|---|---|
| Scope explosion | Modular monolith; products are templates over shared services, not separate apps |
| Model errors | Typed findings, source grades, quality gate (accuracy/safety < 3 → human review) |
| Integration/API change | Connectors show *connected* only after a real test; adapter checklist in `docs/runbooks/integrations.md` |
| Cost runaway | `metered_call` caps, monthly forecast, cost-watch workflow, kill switch |
| Agent loop | `max_steps`, `time_limit_s`, bounded retries, dead-letter queue |
| Data leakage | Workspace scoping on every query, sensitivity labels, secrets never returned, redacted logs |
| Prompt injection | `<untrusted_*>` wrapping for inputs, uploads and web content; agents cannot act externally |
| Autonomy creep | L4 never granted to agents; hash-bound approvals; audit of every decision |
| False opportunity | Evidence-first gate; "validated" only after customer test (KPI) |
| Over-engineering | Single deployable, DB queue (no broker), pgvector only when needed |

## KPIs (§41)

All nine KPIs are computed live at `GET /api/v1/metrics/kpis` and shown in **Nexus Pulse**:

mission completion · cycle time · accepted output · rework · evidence coverage · cost per mission · approval latency · workflow reliability · opportunity validation.
