# Runbook: integrations

NEXUS shows a connector as **connected** only after a real test succeeds. There are no simulated "active" connections.

## Anthropic (AI engine) — supported now

1. Create an API key in the Anthropic Console.
2. Set `ANTHROPIC_API_KEY` for **both** the `api` and `worker` services (`.env` with docker compose).
3. Optional: `NEXUS_MODEL_HIGH`, `NEXUS_MODEL_LOW`, `NEXUS_ENABLE_WEB_SEARCH=true|false`.
4. Restart, then open **Integrations → Anthropic → Test connection**. The header badge switches from *מצב הדגמה* to *AI מחובר*.
5. Set a workspace monthly budget in **Settings** before running real missions.

Web search must be enabled for your organization in the Anthropic Console for research tasks to use live sources.

## Other connectors — registry only in this release

GitHub, n8n, SMTP email, Slack, Telegram, WhatsApp Business, Meta Ads, Google Analytics, invoicing, CRM, SIEM, vulnerability scanner.

They appear in the registry with requested scopes, but **no adapter executes actions yet**. Approved external actions are recorded with destination "not yet configured".

### Adding an adapter

1. Store the credential in your secret manager. Reference it from `Integration.secret_ref` (e.g. `env:GITHUB_TOKEN`). Never store raw secrets in the database.
2. Implement `test()` (read-only health check) and the minimal action set with least-privilege scopes.
3. Wire execution **only** behind an approved `external_action` / `deployment` approval, re-verifying the payload hash at execution time.
4. Log every call to the audit trail (`integration.*` actions) and redact secrets.
5. Add tests: a denied call without approval, a hash mismatch, and a successful approved call.
