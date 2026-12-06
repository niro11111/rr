# Decisions taken for the open questions (Blueprint §44)

These are the defaults implemented. Each can be changed. Items marked **owner decision** need your input.

| # | Question | Default implemented | Change by |
|---|---|---|---|
| 1 | Single user or team? | Multi-user workspaces with roles. The first user is the owner. | Settings → members |
| 2 | Which AI provider/models? | Anthropic. High tier for planning/validation/complex work, low tier for routine tasks. Offline labeled demo when no key is set. | `.env` |
| 3 | Monthly budget? | $50 per workspace, $2 per mission. **Owner decision.** | Settings |
| 4 | Auto-approve plans? | Off. Every plan waits for approval. | Settings → auto-approve internal plans (low/medium risk only) |
| 5 | Which connectors first? | Working adapters: Anthropic, webhook, n8n, Slack, Telegram, SMTP email, GitHub. Others are registry-only (reach them through webhook + n8n/Make). **Owner decision:** which channels receive notifications. | `docs/runbooks/integrations.md` |
| 6 | Knowledge search | Portable ranked search (BM25, Hebrew prefix-aware, title boost, verified lift, stale cut). Upgrade to embeddings/pgvector when the vault grows past tens of thousands of items. | `services/knowledge.py` |
| 7 | Hosting | Docker Compose on one host (Postgres, API, worker, web). | `docker-compose.yml` |
| 8 | Data retention | 365 days default. A daily purge deletes finished missions (tasks, artifacts, agent runs), notifications, workflow runs and finished jobs older than the limit. The audit log and curated knowledge are kept. **Owner decision** if storing regulated data. | Settings |
| 9 | Language | Hebrew RTL UI. Agents write prose in Hebrew and keep technical terms, code and URLs in English. | `engines/registry.py` COMMON_RULES |
| 10 | MFA / SSO | TOTP two-factor per user (authenticator app + 8 single-use recovery codes), optional. SSO not implemented. **Owner decision:** require it for every member. | Settings → אבטחת החשבון |
| 11 | Emergency stop | Kill switch per workspace, per engine, and for scheduled workflows (admin). Stopped missions become *blocked* and can be resumed. | Nexus Pulse → מתג חירום |
| 12 | Natural-language intake | Deterministic routing (keywords + playbooks + products), no model cost. The planner refines after the operator confirms. | `services/products.py` |
| 13 | Continuous learning | Lessons from quality gates (draft until approved) and from human feedback (active at once) are injected into later plans and tasks of the same engine. Auto-approval of machine lessons is off. Lessons never change policy, permissions, budgets or prompts. | Learning page |
| 14 | Automatic updates | System workflows run on their own: knowledge freshness, cost watch, integration health (6h), learning digest (daily), weekly report. AI-spending knowledge auto-refresh is a draft until enabled. Dependencies update via weekly Dependabot PRs that CI tests and a human merges. | AutoFlow, `.github/dependabot.yml` |
| 15 | Inbound events | Authenticated inbound webhooks per workspace: create mission (plan waits for approval), draft knowledge, or notify. | Integrations → חיבורים נכנסים |
| 16 | Ask NEXUS assistant | Grounded Q&A over the vault and mission reports, citations required, metered like any agent call (cheap model by default; "deep" uses the strong model; optional web search). It never acts; it may suggest a mission whose plan still needs approval. Conversations are private to their author. | Ask NEXUS |
| 17 | Schema migrations | Alembic, run automatically at API/worker start (advisory-locked on Postgres). Databases created before migrations are stamped at the baseline after adding missing tables. | `nexus/migrate.py` |
| 18 | Account recovery | Password reset by email (30-minute link bound to the current password, single use; same answer for unknown emails). Owner can require 2FA for every member. | Login → שכחתי סיסמה · Settings |
| 19 | Email verification | Sent at sign-up (7-day link bound to the address). Not required to use the product; a banner asks until verified. **Owner decision:** make it mandatory. | Banner · Login |
| 20 | Billing | Stripe Checkout + Customer Portal + signed webhooks. Off unless keys are set. Plans: Free ($5 AI/month, 2 members), Pro ($100, 10), Business ($1,000, 50). **Owner decision:** prices in Stripe, plan limits in `nexus/billing.py`. | Billing page |
| 21 | Account deletion & export | Owner can download a full JSON export (no secrets). Any user can delete their account: workspaces they own alone are erased; shared ones need an ownership transfer first. The audit log is kept. | Settings → הנתונים שלך |
| 22 | Error monitoring | Sentry, only when `SENTRY_DSN` is set, with personal data and secrets stripped before sending. | `nexus/observability.py` |
| 23 | Production hosting | One server: Docker Compose + Caddy (automatic HTTPS) + daily verified backups. The web app can alternatively be hosted on Vercel with the API elsewhere. | `docker-compose.prod.yml` |
| 24 | Legal pages | Terms and privacy templates written to match what the system actually does. **Owner decision:** company details and a lawyer's review before launch. | `/terms`, `/privacy` |
