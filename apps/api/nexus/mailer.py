"""Transactional email (verification, password reset) over the SMTP connector settings.

Sending is best effort: when SMTP_URL / NEXUS_MAIL_FROM are not configured the message is
logged as skipped and callers carry on — the product still works, users just get no email.
"""

from __future__ import annotations

import logging
import os

log = logging.getLogger("nexus.mail")


def public_url(path: str = "") -> str:
    return os.environ.get("NEXUS_PUBLIC_URL", "http://localhost:3000").rstrip("/") + path


def send(to: str, subject: str, text: str) -> bool:
    from nexus.integrations.connectors import CONNECTORS, ConnectorError

    try:
        CONNECTORS["email_smtp"]._send({"from": os.environ.get("NEXUS_MAIL_FROM", "")}, to, subject, text)  # type: ignore[attr-defined]
        return True
    except ConnectorError as e:
        log.warning("email to user not sent (%s): %s", subject, e)
        return False
