# Policies: approvals, autonomy, budget, security

## Autonomy levels

| Level | Allowed | Limit |
|---|---|---|
| L0 Observe | read, summarize, analyze | no change |
| L1 Draft | drafts, plans, code in a workspace | no publish/send |
| L2 Sandbox | tests, simulations, bounded runs | isolated, resource limits |
| L3 Reversible | pre-approved reversible internal actions | scope, logs, limits |
| L4 External action | send, publish, purchase, deploy, commit | human approval for **every** action |

Agents can be configured up to L3. L4 is never granted to an agent.

## Approvals

* Kinds and minimum approver role: `plan` → operator · `external_action` → admin · `deployment` → admin (staging: operator) · `spend` → owner.
* The approval stores `action_hash = sha256(kind | scope | canonical_json(payload))`. The approver sends back the hash they saw; the server recomputes it from the stored payload. Any mismatch → **409** and the decision is not recorded (acceptance test 5).
* Approvals expire. Expired approvals cannot be decided.
* Rejecting a plan **with a comment** triggers a re-plan that takes the comment into account.
* Approving an external action records the decision only. Execution requires an active, tested connector; none execute automatically in this release.
* Workspace setting *auto-approve internal plans* skips approval for low/medium-risk plans only. High-risk plans, external actions, releases and spend always require a human.

## Budget and limits

* Every model call goes through `metered_call`, which checks the agent is enabled, the requested tools are in the agent's allowlist, and both the mission budget and the workspace monthly budget have room.
* Crossing a limit blocks the mission (`status=blocked`, `CostLimitReached` event + notification). At most one in-flight call can overshoot.
* Missions also stop on `max_steps` and `time_limit_s`.
* Workflows have `max_retries` (≤5) and are auto-disabled after 3 consecutive failed runs.

## Evidence and research

* Sources carry URL, title, access time and a reliability grade (A official/academic · B established media/industry · C blogs/vendors · D forums/unknown).
* Findings are typed: fact / inference / assumption / speculation.
* The offline demo provider never fabricates sources.
* Opportunities cannot move past *problem validation* without evidence.

## Security controls

* Auth: bcrypt passwords, JWT (HS256) in an httpOnly SameSite cookie or bearer header. Production refuses to start with the default secret.
* RBAC: owner › admin › operator › viewer, enforced server-side on every mutating route.
* Tenant isolation: every query is workspace-scoped; another workspace's objects return 404; workspace switching requires membership.
* Audit: append-only — ORM update/delete on `audit_events` raises. CSV export is admin-only and itself audited.
* Secrets: never stored in plain responses; integrations expose only `has_credential`. Logged metadata is redacted.
* Untrusted content (uploads, web pages, user input to agents) is wrapped in `<untrusted_*>` tags whose closing tags are stripped from the content, and agents are instructed never to follow instructions inside them.
* Rate limits on login/register and mission creation; JSON/multipart-only mutating requests (CSRF guard); security headers on API and web.
* Cyber engine: defensive only, on assets the workspace owns and has authorized.

## Kill switch (§26)

Admins can stop all AI activity, specific engines, or scheduled workflows (`PUT /api/v1/kill-switch`). The check runs inside `metered_call`, before any model call leaves the system. Affected missions move to *blocked* and resume where they stopped once the switch is released. Every change is audited and raises a notification.

## Access denials (§25)

Every role check that fails records an `access.denied` audit event. Pulse shows these alongside failed logins, hash mismatches and approvals.

## Data retention

`retention_days` per workspace (owner-only). The worker purges expired operational data once a day and records `retention.purged` with counts. The audit log is append-only and is never purged by the application.

## Continuous learning
- Sources: quality-gate scores below 3 and reported issues (machine lessons), plan rejections with a comment, mission ratings with a comment (human lessons).
- Machine lessons start as **draft** and are applied only after an operator approves them, unless an admin turns on auto-approval. Human lessons are active at once.
- Repeated lessons are deduplicated and their recurrence counted. Drafts older than 180 days are archived by the daily digest.
- Active lessons are added to planning and task context as guidance. They cannot override operating rules and never change policies, permissions, budgets, autonomy levels or prompts.

## External channels and actions
- Enabling **notify** on a connected channel is a standing admin approval for system notifications only.
- Every other outbound action (message, email, issue, workflow trigger) needs a per-action `external_action` approval. The payload hash is re-checked at execution, the kill switch blocks execution, and failures are not retried automatically.
- Credentials live only in environment variables / a secret manager; the API returns only whether a credential is present.
- Health checks run every 6 hours and never send messages on their own.

## Two-factor authentication
- TOTP (RFC 6238), 30-second codes, ±1 step tolerance, each code usable once. The secret is encrypted at rest; recovery codes are stored hashed and are single-use.
- Sign-in with 2FA: password → short-lived (5 min) challenge token that is not a session → code → session cookie.
- Disabling 2FA requires the password and a current code. All events are audited (`auth.mfa_*`).

## Inbound webhooks
- Content arriving from outside is untrusted data. It can create a mission draft, a draft knowledge item or a notification — never an approval, an external action or a policy change.
- Tokens are 256-bit, stored hashed, shown once, rotatable; hooks can be disabled or deleted at any time.

## AI assistant
- Answers only from workspace context it is given (knowledge items, mission reports) and cites them; context is treated as untrusted data.
- Every answer goes through the same guardrails as agents: tool allowlist, kill switch, workspace monthly budget, usage record.
- It cannot take actions or approve anything. A suggested mission is created only when the operator clicks, and its plan follows the normal approval flow.

## Passwords and account recovery
- Reset links expire after 30 minutes and stop working once the password changes. Requests for unknown emails get the same answer.
- A reset does not bypass two-factor: sign-in still asks for the code.
- When the owner requires 2FA, members without it can reach only the enrollment screen.

## Accounts and personal data
* Email verification link at sign-up (7 days, bound to the address). Resend from the banner.
* Owners can export all workspace data as JSON. Password hashes, tokens and secrets are never exported.
* Account deletion needs the password (and a 2FA code when on) and typing DELETE. Workspaces owned alone are erased with all
  their content; the user record is anonymised and deactivated; the email can register again. The audit log is kept.
* Members: admins add/remove operators and viewers; only the owner manages admins and transfers ownership. A workspace always has one owner.

## Billing
* Card data never reaches NEXUS (Stripe-hosted pages). Webhooks are accepted only with a valid Stripe signature no older than 5 minutes; duplicate deliveries are ignored.
* A plan caps AI spend per month and team size. Over the cap, AI calls stop (missions become *blocked: budget*) until the next month or an upgrade.
* A failed payment marks the subscription *past due* and notifies the workspace; Stripe's own retry schedule decides when it is cancelled, which returns the workspace to Free.
