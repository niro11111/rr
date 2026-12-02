# Architecture

## Shape

A **modular monolith**: one FastAPI service (`apps/api`) with clear internal modules, one background worker process running the same code, Postgres as the single source of truth, and a Next.js web app (`apps/web`) that talks only to its own origin (`/api/v1/*` is rewritten to the API, so the session cookie stays first-party).

```
browser ──► web (Next.js) ──rewrite──► api (FastAPI) ──► Postgres
                                         ▲                 ▲
                                worker ──┘ (jobs, scheduler)┘
                                         └──► Anthropic API (optional)
```

Why a monolith: one deployable, transactional consistency between missions/tasks/approvals/audit, and a job queue in the same database (no Redis/broker needed). Modules are separated so a component can be split out later.

## Modules (`apps/api/nexus`)

| Module | Responsibility |
|---|---|
| `core/missions.py` | Mission state machine. Every transition is validated and audited. |
| `core/orchestrator.py` | Planner → task execution → validation. Job handlers `plan_mission`, `run_mission`, `validate_mission`. |
| `core/jobs.py` | Durable DB-backed job queue: `SELECT … FOR UPDATE SKIP LOCKED`, retries with exponential backoff, dead-letter after `max_attempts`, stale-lock recovery, idempotency keys. |
| `core/approvals.py` | Approval requests bound to `sha256(kind|scope|canonical_json(payload))`, minimum role per kind, expiry. |
| `core/budget.py` | `metered_call` — the only path to a model: agent enabled? tools allowlisted? mission and monthly budget left? Records usage and cost. |
| `llm/` | Provider abstraction: `AnthropicProvider` (structured output, effort, web search, refusal fallbacks) and `OfflineProvider` (labeled demo). |
| `engines/registry.py` | Engines, ~54 agent roles, engine prompts, common rules. |
| `services/knowledge.py` | Ingest, chunk, provenance, versions, sensitivity, staleness, search. |
| `services/autoflow.py` | Workflow templates, dry-run gate, retry limits, auto-disable, scheduler tick. |
| `services/simulation.py` | Cash-flow projection, scenarios, sensitivity, Monte Carlo. |
| `services/opportunity.py` | Weighted scoring, pipeline stages, evidence-first gate. |
| `services/products.py` | Ten product engines (§10) as mission templates, playbooks (§31), natural-language intake (§30). |
| `services/insights.py` | Nexus Pulse: KPIs (§41), observability (§25), failure reports and kill switch (§26), weekly report (§31), retention purge. |
| `audit.py` | Append-only audit events + notification bus. |
| `api/` | HTTP routers; explicit serializers (ORM objects are never returned). |

## Mission lifecycle

```
received → planning → awaiting_approval → delegated → running ⇄ (per task) → validation → review | completed
                    ↘ blocked (budget/limits)   ↘ paused   ↘ failed (resume continues where it stopped)   ↘ cancelled / expired
```

* The orchestrator runs **one bounded step per job** and re-enqueues itself. That gives checkpoints, resumability, pause/cancel at any step, and per-step budget/time/step-limit checks.
* A task that fails transiently is retried up to `task_max_attempts`; completed tasks are never re-run on resume (acceptance test 9).
* Validation scores six quality dimensions (0–5). Low accuracy/safety or pending approvals send the mission to `review` instead of `completed`.

## Data

SQLAlchemy 2 models (`models.py`): users, workspaces, memberships, agents, missions, tasks, agent_runs, approvals, audit_events, integrations, documents, knowledge_items, usage_events, notifications, workflows, workflow_runs, artifacts (versioned by lineage), opportunities, simulations, jobs, idempotency_records. JSON columns use JSONB on Postgres. Tables are created on startup (`create_all`); add Alembic migrations before the first schema change in production.

## Events (§22)

Domain events (`MissionCreated`, `PlanApproved`, `TaskAssigned`, `TaskStarted`, `ArtifactCreated`, `ValidationFailed`, `ApprovalRequested`, `ApprovalGranted`, `WorkflowTriggered`, `CostLimitReached`, `MissionCompleted`) are written to the audit log in the same transaction as the change. `GET /api/v1/events?after=<timestamp>` serves them in the envelope `event_id, type, workspace_id, timestamp, actor, object_ref, schema_version, trace_id, data`. Consumers poll and must be idempotent on `event_id`.

## Scaling notes

* API and worker are stateless; run several workers — `SKIP LOCKED` makes job claiming safe.
* The in-memory rate limiter is per process; use a shared store (e.g. Redis) when running multiple API replicas.
* Knowledge search is portable term matching. For large vaults add `pgvector` embeddings behind `services/knowledge.search`.
