"""Error monitoring. Sentry is used only when SENTRY_DSN is set; nothing is sent otherwise.

Before an event leaves the server, credentials and personal data are stripped: request
headers/cookies/body, user identity, and any value whose key looks like a secret.
"""

from __future__ import annotations

import logging
import os

log = logging.getLogger("nexus")
_SECRET_KEYS = ("authorization", "cookie", "password", "token", "secret", "api_key", "apikey", "email")


def _scrub(obj):
    if isinstance(obj, dict):
        return {k: ("[filtered]" if any(s in str(k).lower() for s in _SECRET_KEYS) else _scrub(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_scrub(v) for v in obj]
    return obj


def before_send(event: dict, _hint: dict | None = None) -> dict:
    req = event.get("request")
    if isinstance(req, dict):
        for k in ("headers", "cookies", "data", "query_string", "env"):
            req.pop(k, None)
    event.pop("user", None)
    return _scrub(event)


def init(component: str) -> bool:
    dsn = os.environ.get("SENTRY_DSN", "")
    if not dsn:
        return False
    import sentry_sdk

    from nexus.config import get_settings

    sentry_sdk.init(
        dsn=dsn,
        environment=get_settings().env,
        release=os.environ.get("NEXUS_RELEASE") or None,
        traces_sample_rate=float(os.environ.get("SENTRY_TRACES_SAMPLE_RATE", "0") or 0),
        before_send=before_send,
    )
    sentry_sdk.set_tag("component", component)
    log.info("error monitoring on (%s)", component)
    return True
