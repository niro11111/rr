# Runbook: operations

## Deploy (production, one server)

1. A Linux server with Docker, a domain whose DNS A record points at it, ports 80 and 443 open.
2. `cp .env.example .env` and set at least `NEXUS_DOMAIN`, `NEXUS_JWT_SECRET` (`openssl rand -hex 32`), `POSTGRES_PASSWORD`,
   `ANTHROPIC_API_KEY`, `SMTP_URL` + `NEXUS_MAIL_FROM`, and `NEXT_PUBLIC_COMPANY_NAME` / `NEXT_PUBLIC_CONTACT_EMAIL` for the legal pages.
3. `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`
   * Caddy gets the TLS certificate automatically and is the only public service.
   * `NEXUS_ENV=production`, secure cookies, CORS and the public URL are set by the overlay.
   * The `backup` service dumps the database and uploaded files every 24 hours into `./backups` (kept 14 days).
4. Register the first user (the owner). Set the monthly AI budget in Settings, turn on two-factor, and consider "require 2FA".
5. Optional: billing (below) and `SENTRY_DSN` for error monitoring.

### Deploy (development / single machine without TLS)

1. `cp .env.example .env` and set:
   * `NEXUS_ENV=production`
   * `NEXUS_JWT_SECRET` from `openssl rand -hex 32` (the API refuses to start with the default)
   * `NEXUS_COOKIE_SECURE=true` behind HTTPS
   * `POSTGRES_PASSWORD`
   * `ANTHROPIC_API_KEY` (optional)
2. `docker compose up -d --build`
3. Terminate TLS at a reverse proxy in front of `web:3000`. Only `web` needs to be public; keep `api:8000` internal.
4. Register the first user. That user becomes the owner. Set the monthly budget in Settings.

## Health

* `GET /api/v1/health` returns database status and AI provider status.
* `api` has a container healthcheck. `worker` logs to stdout.

## Common incidents

| Symptom | Check | Action |
|---|---|---|
| Missions stuck in *planning*/*running* | Is the worker running? Check `jobs` rows with `status='queued'` | Start or restart the worker. Stale locks are recovered automatically. |
| Mission *blocked: budget* | Mission budget or monthly budget reached | Raise the budget (owner), then **Resume**. |
| Mission *failed* after provider errors | `jobs.last_error`, AgentRun errors | Fix the cause (key, quota), then **Resume**. Completed tasks are not re-run. |
| Workflow disabled automatically | 3 consecutive failed runs | Fix the config, run a **test**, then enable again. |
| Approval returns 409 | Payload changed after review, or wrong hash | Review the current payload and decide again. |

## Backup and restore

* Automatic in production: the `backup` service runs `scripts/backup.sh` daily (custom-format `pg_dump`, verified with
  `pg_restore --list`, plus a tarball of uploaded files). Copy `./backups` off the server, or set `BACKUP_S3_URI` where the aws CLI exists.
* Manual: `DATABASE_URL=postgresql://nexus:…@host:5432/nexus BACKUP_DIR=./backups STORAGE_DIR=… scripts/backup.sh`
* Restore: stop `api` and `worker`, then
  `DATABASE_URL=… scripts/restore.sh backups/nexus-<time>.dump [backups/storage-<time>.tar.gz]` (asks for `yes`), start again.
  Migrations bring an older dump up to date on start.
* **Test a restore every month** into a scratch database. A backup you have never restored is not a backup.

## Billing (Stripe)

Off unless `STRIPE_SECRET_KEY` is set (self-hosted mode: no plans, only the owner's AI budget). To sell subscriptions:
1. In Stripe create two recurring Prices (Pro, Business) and put their ids in `STRIPE_PRICE_PRO` / `STRIPE_PRICE_BUSINESS`.
2. Add a webhook endpoint `https://<domain>/api/v1/billing/webhook` with events `checkout.session.completed`,
   `customer.subscription.created|updated|deleted`, `invoice.paid`, `invoice.payment_failed`; put its signing secret in `STRIPE_WEBHOOK_SECRET`.
3. Turn on the Customer Portal in Stripe (plan changes, cancellation, invoices, payment method).
4. Test with test-mode keys and card 4242 4242 4242 4242 before switching to live keys.
Plan limits (AI spend per month, members) live in `nexus/billing.py` → `PLANS`. The effective AI cap is the lower of the plan and the owner's budget.

## Monitoring

* `GET /api/v1/health` for uptime checks (point an external monitor such as UptimeRobot or Better Stack at `https://<domain>/api/v1/health`).
* `SENTRY_DSN` turns on error reporting for API and worker. Headers, cookies, request bodies, user identity and secret-looking
  keys are stripped before sending (`nexus/observability.py`). `SENTRY_TRACES_SAMPLE_RATE` (default 0) adds performance traces.
* Nexus Pulse shows errors, latency, spend and security events inside the product.

## Capacity (measured)

`scripts/loadtest.py` against Postgres on a 4-CPU machine (load generator and database on the same machine), mixed read traffic
(dashboard, missions, approvals, knowledge search, notifications, me), 0 errors in all runs:

| Setup | Throughput | p50 | p95 |
|---|---|---|---|
| 1 API process, 20 concurrent | 124 req/s | 143 ms | 305 ms |
| 4 API processes, 40 concurrent | 282 req/s | 85 ms | 445 ms |

An idle request takes 4–20 ms; latency under load is queueing on CPU. One server with 2–4 API processes covers hundreds of
active users. AI calls are the real bottleneck and run on the worker, not in requests.

## Scaling

Run more `worker` replicas freely. Job claiming uses `SKIP LOCKED`. More API processes on one server: raise `--workers`
(rate limits are per process, so the effective limit grows with it). Before running `api` on several servers, move rate limiting
to a shared store (Redis). `NEXUS_DB_POOL_SIZE` / `NEXUS_DB_MAX_OVERFLOW` size the connection pool per process (default 10 + 20).

## Database migrations
Migrations run automatically when the API or worker starts. To change the schema: edit `nexus/models.py`, then
`cd apps/api && uv run python -m nexus.migrate revision "what changed"`, review the generated file in
`nexus/migrations/versions/`, and commit it. `uv run python -m nexus.migrate check` fails if models and migrations disagree.
Back up the database before deploying a release that contains a new migration.

