# Runbook: integrations

NEXUS shows a connector as **connected** only after a real test succeeds. There are no simulated "active" connections.

## Anthropic (AI engine) — supported now

1. Create an API key in the Anthropic Console.
2. Set `ANTHROPIC_API_KEY` for **both** the `api` and `worker` services (`.env` with docker compose).
3. Optional: `NEXUS_MODEL_HIGH`, `NEXUS_MODEL_LOW`, `NEXUS_ENABLE_WEB_SEARCH=true|false`.
4. Restart, then open **Integrations → Anthropic → Test connection**. The header badge switches from *מצב הדגמה* to *AI מחובר*.
5. Set a workspace monthly budget in **Settings** before running real missions.

Web search must be enabled for your organization in the Anthropic Console for research tasks to use live sources.

## External connectors (working adapters)

Set the env var in `.env` (it is passed to both `api` and `worker`), restart, then open **Integrations → the connector → הגדרות ופעולות**.

| Connector | Env var | UI settings | Test | Can notify | Actions |
|---|---|---|---|---|---|
| Webhook (Make/Zapier/any) | `NEXUS_WEBHOOK_URL` (+ optional `NEXUS_WEBHOOK_URL_SECRET` for HMAC) | — | **sends** a test event | yes | `trigger_workflow` |
| n8n | `N8N_WEBHOOK_URL` (+ optional `N8N_WEBHOOK_URL_SECRET`) | — | **sends** a test event | yes | `trigger_workflow` |
| Slack | `SLACK_WEBHOOK_URL` (must start `https://hooks.slack.com/`) | — | **sends** a test message | yes | `send_message` |
| Telegram | `TELEGRAM_BOT_TOKEN` (from @BotFather) | `chat_id` | `getMe` (read-only) | yes | `send_message` |
| Email | `SMTP_URL` = `smtp://user:app-password@host:587` | `from`, `to` | SMTP login only | yes | `send_email` |
| GitHub | `GITHUB_TOKEN` (fine-grained, Issues R/W) | `default_repo` | `GET /user` | no | `create_issue` |

Webhook bodies are JSON `{event, title, body, link, sent_at}`; with a secret, header `X-Nexus-Signature: sha256=<hmac of body>`.
Set `NEXUS_PUBLIC_URL` so links in notifications point at your deployment.

### Notifications to external channels
Tick **שלח התראות** on a connected channel and pick a minimum severity. Every in-app notification at or above it is queued as a
`deliver_notification` job (3 attempts with backoff, then dead-letter). The weekly report is always delivered to enabled channels.
Enabling a channel is a standing admin approval for *notifications only*; it never authorizes other actions.

### Outbound actions
Agents may propose an external action in a mission; NEXUS routes it to the first **connected** connector that supports it and
creates an `external_action` approval. Operators can also draft one from the connector panel. Execution happens only after an
admin approves; the payload hash is re-verified at execution time and the kill switch is checked. A failed external action is
**not** retried automatically; it is audited and you are notified.

### Automatic health checks
The `integration_health` system workflow tests every connector with a credential every 6 hours (skipping those whose only test
is sending a message). A connector that drops from connected raises a `danger` notification.

## Inbound webhooks (external → NEXUS)
Integrations → **חיבורים נכנסים** (admin). Each hook has one fixed action:
- `mission` — creates a mission in the chosen engine. The plan **always** waits for approval; the body is wrapped as untrusted input.
- `knowledge` — adds a *draft* knowledge item for review.
- `notify` — raises a notification (forwarded to enabled channels).

```bash
curl -X POST https://<your-host>/api/v1/hooks/in/<hook-id> \
  -H "Content-Type: application/json" -H "X-Nexus-Token: nxh_..." \
  -d '{"title":"New lead","text":"...","priority":"high","idempotency_key":"crm-123"}'
```
Fields: `title`, `text` (or `message`/`body`; otherwise the whole JSON is used), `priority`, `severity` and `link` (notify), `idempotency_key`
(or `Idempotency-Key` header). Limits: JSON only, 64 KB, 30 calls/min per hook, daily limit per hook (default 20). Missions are
refused with 423 while the kill switch covers the engine. The token is shown once; rotate it if it leaks. Every call is audited (`hook.received`).

## Registry-only providers
WhatsApp Business, Meta Ads, Google Analytics, invoicing, CRM, SIEM and vulnerability scanners appear in the registry without
an adapter. Use the generic webhook connector + n8n/Make to reach them until a native adapter exists.

### Adding an adapter
1. Subclass `Connector` in `nexus/integrations/connectors.py`; the credential comes from an env var named in `secret_env`. Never store raw secrets in the database.
2. Implement `test()` (read-only where the API allows), `notify()` if it is a channel, and `run()` for a minimal action set with least-privilege scopes.
3. Register it in `CONNECTORS` and, if agents may propose it, in `ACTION_ROUTES`.
4. Execution stays behind the approved `external_action` job; every call is audited (`integration.*`).
5. Add tests with `connectors.TRANSPORT = httpx.MockTransport(...)`.
