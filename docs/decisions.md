# Decisions taken for the open questions (Blueprint §44)

These are the defaults implemented. Each can be changed. Items marked **owner decision** need your input.

| # | Question | Default implemented | Change by |
|---|---|---|---|
| 1 | Single user or team? | Multi-user workspaces with roles. The first user is the owner. | Settings → members |
| 2 | Which AI provider/models? | Anthropic. High tier for planning/validation/complex work, low tier for routine tasks. Offline labeled demo when no key is set. | `.env` |
| 3 | Monthly budget? | $50 per workspace, $2 per mission. **Owner decision.** | Settings |
| 4 | Auto-approve plans? | Off. Every plan waits for approval. | Settings → auto-approve internal plans (low/medium risk only) |
| 5 | Which connectors first? | Anthropic only. Others are registry-only until adapters are built. **Owner decision:** pick the first 1–2 (GitHub, email, Slack…). | `docs/runbooks/integrations.md` |
| 6 | Knowledge search | Portable text search. Upgrade to pgvector when the vault grows. | `services/knowledge.py` |
| 7 | Hosting | Docker Compose on one host (Postgres, API, worker, web). | `docker-compose.yml` |
| 8 | Data retention | 365 days default. A daily purge deletes finished missions (tasks, artifacts, agent runs), notifications, workflow runs and finished jobs older than the limit. The audit log and curated knowledge are kept. **Owner decision** if storing regulated data. | Settings |
| 9 | Language | Hebrew RTL UI. Agents write prose in Hebrew and keep technical terms, code and URLs in English. | `engines/registry.py` COMMON_RULES |
| 10 | MFA / SSO | Not implemented (email + password + JWT). Recommended before team rollout. | future |
| 11 | Emergency stop | Kill switch per workspace, per engine, and for scheduled workflows (admin). Stopped missions become *blocked* and can be resumed. | Nexus Pulse → מתג חירום |
| 12 | Natural-language intake | Deterministic routing (keywords + playbooks + products), no model cost. The planner refines after the operator confirms. | `services/products.py` |
