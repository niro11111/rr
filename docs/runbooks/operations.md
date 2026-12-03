# Runbook: operations

## Deploy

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

* Database: `docker compose exec db pg_dump -U nexus nexus > nexus.sql`. Restore with `psql`.
* Uploaded files: the `storage` volume.

## Scaling

Run more `worker` replicas freely. Job claiming uses `SKIP LOCKED`. Before running several `api` replicas, move rate limiting to a shared store.

## Database migrations
Migrations run automatically when the API or worker starts. To change the schema: edit `nexus/models.py`, then
`cd apps/api && uv run python -m nexus.migrate revision "what changed"`, review the generated file in
`nexus/migrations/versions/`, and commit it. `uv run python -m nexus.migrate check` fails if models and migrations disagree.
Back up the database before deploying a release that contains a new migration.

