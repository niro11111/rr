"""Real connector adapters (section 24).

Rules:
* Secrets live in the environment / secret manager. The database stores only a reference (``env:NAME``).
* ``test()`` is a health check. Read-only where the provider allows it (GitHub, Telegram, SMTP).
  Webhook-style channels (Slack, generic webhook) can only be verified by sending a test message.
* Notifications go to channels an admin configured with ``notify`` on. That configuration is the
  standing approval for the workspace's own channels (section 11: "email/chat only after connection").
* Every other outbound action runs only from an approved ``external_action`` whose payload hash is
  re-verified at execution time.
* Error messages never include secrets or URLs.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import smtplib
import ssl
from collections.abc import Callable
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Any
from urllib.parse import unquote, urlparse

import httpx

TIMEOUT = 10.0
# Test hook: set to an httpx.MockTransport to intercept HTTP calls.
TRANSPORT: httpx.BaseTransport | None = None
# Test hook: replace the SMTP client factory.
SMTP_FACTORY: Callable[[str, int], Any] | None = None


class ConnectorError(Exception):
    """A safe-to-display connector failure (no secrets)."""


def _client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT, transport=TRANSPORT, follow_redirects=False)


def _secret(env: str) -> str:
    v = os.environ.get(env, "").strip()
    if not v:
        raise ConnectorError(f"environment variable {env} is not set on the API and worker")
    return v


def _check(r: httpx.Response, what: str) -> httpx.Response:
    if r.status_code >= 400:
        raise ConnectorError(f"{what} failed: HTTP {r.status_code}")
    return r


@dataclass
class ConfigField:
    key: str
    label: str
    required: bool = False
    placeholder: str = ""


@dataclass
class Connector:
    provider: str
    title: str
    secret_env: str
    description: str
    config_fields: list[ConfigField] = field(default_factory=list)
    actions: dict[str, str] = field(default_factory=dict)  # action -> Hebrew label
    can_notify: bool = True
    test_sends_message: bool = False

    # implemented per connector
    def test(self, cfg: dict) -> str:  # pragma: no cover - interface
        raise NotImplementedError

    def notify(self, cfg: dict, title: str, body: str, link: str) -> None:  # pragma: no cover
        raise NotImplementedError

    def run(self, action: str, params: dict, cfg: dict) -> dict:
        raise ConnectorError(f"action '{action}' is not supported by {self.provider}")

    def public(self) -> dict:
        return {
            "provider": self.provider,
            "title": self.title,
            "secret_env": self.secret_env,
            "description": self.description,
            "config_fields": [f.__dict__ for f in self.config_fields],
            "actions": self.actions,
            "can_notify": self.can_notify,
            "test_sends_message": self.test_sends_message,
            "secret_present": bool(os.environ.get(self.secret_env)),
        }


def _text(title: str, body: str, link: str, base_url: str = "") -> str:
    parts = [f"INSTINCT NEXUS · {title}"]
    if body:
        parts.append(body)
    if link:
        parts.append((os.environ.get("NEXUS_PUBLIC_URL", base_url).rstrip("/") + link) if (os.environ.get("NEXUS_PUBLIC_URL") or base_url) else link)
    return "\n".join(parts)


# ------------------------------------------------------------------ generic webhook (n8n / Make / Zapier)
class WebhookConnector(Connector):
    def _post(self, payload: dict) -> None:
        url = _secret(self.secret_env)
        if not url.startswith("https://") and not url.startswith("http://localhost") and not url.startswith("http://n8n"):
            raise ConnectorError("webhook URL must use https")
        data = json.dumps(payload, ensure_ascii=False).encode()
        headers = {"Content-Type": "application/json", "User-Agent": "instinct-nexus"}
        signing = os.environ.get(self.secret_env + "_SECRET", "")
        if signing:
            headers["X-Nexus-Signature"] = "sha256=" + hmac.new(signing.encode(), data, hashlib.sha256).hexdigest()
        with _client() as c:
            _check(c.post(url, content=data, headers=headers), "webhook")

    def test(self, cfg: dict) -> str:
        self._post({"type": "nexus.ping", "message": "connection test"})
        return "webhook accepted a test event"

    def notify(self, cfg: dict, title: str, body: str, link: str) -> None:
        self._post({"type": "nexus.notification", "title": title, "body": body, "link": link})

    def run(self, action: str, params: dict, cfg: dict) -> dict:
        if action != "trigger_workflow":
            return super().run(action, params, cfg)
        self._post({"type": "nexus.action", "action": action, "params": params})
        return {"delivered": True}


# ------------------------------------------------------------------ Slack (incoming webhook)
class SlackConnector(Connector):
    def _send(self, text: str) -> None:
        url = _secret(self.secret_env)
        if not url.startswith("https://hooks.slack.com/"):
            raise ConnectorError("SLACK_WEBHOOK_URL must be a https://hooks.slack.com/ URL")
        with _client() as c:
            _check(c.post(url, json={"text": text}), "slack")

    def test(self, cfg: dict) -> str:
        self._send("INSTINCT NEXUS · בדיקת חיבור ✓")
        return "test message posted"

    def notify(self, cfg: dict, title: str, body: str, link: str) -> None:
        self._send(_text(title, body, link))

    def run(self, action: str, params: dict, cfg: dict) -> dict:
        if action != "send_message":
            return super().run(action, params, cfg)
        self._send(str(params.get("text", ""))[:3500])
        return {"delivered": True}


# ------------------------------------------------------------------ Telegram bot
class TelegramConnector(Connector):
    def _api(self, method: str, **data: Any) -> dict:
        token = _secret(self.secret_env)
        with _client() as c:
            r = _check(c.post(f"https://api.telegram.org/bot{token}/{method}", json=data or None), f"telegram {method}")
        body = r.json()
        if not body.get("ok"):
            raise ConnectorError(f"telegram {method} failed")
        return body.get("result", {})

    def test(self, cfg: dict) -> str:
        me = self._api("getMe")
        return f"bot @{me.get('username', '?')} is reachable"

    def _chat(self, cfg: dict) -> str:
        chat = str(cfg.get("chat_id", "")).strip()
        if not chat:
            raise ConnectorError("config chat_id is required")
        return chat

    def notify(self, cfg: dict, title: str, body: str, link: str) -> None:
        self._api("sendMessage", chat_id=self._chat(cfg), text=_text(title, body, link)[:4000])

    def run(self, action: str, params: dict, cfg: dict) -> dict:
        if action != "send_message":
            return super().run(action, params, cfg)
        res = self._api("sendMessage", chat_id=self._chat(cfg), text=str(params.get("text", ""))[:4000])
        return {"message_id": res.get("message_id")}


# ------------------------------------------------------------------ Email (SMTP)
class EmailConnector(Connector):
    def _conn(self):
        u = urlparse(_secret(self.secret_env))  # smtp://user:pass@host:587  or smtps://…:465
        if u.scheme not in ("smtp", "smtps") or not u.hostname:
            raise ConnectorError("SMTP_URL must look like smtp://user:password@host:587")
        port = u.port or (465 if u.scheme == "smtps" else 587)
        try:
            if SMTP_FACTORY is not None:
                s = SMTP_FACTORY(u.hostname, port)
            elif u.scheme == "smtps":
                s = smtplib.SMTP_SSL(u.hostname, port, timeout=TIMEOUT, context=ssl.create_default_context())
            else:
                s = smtplib.SMTP(u.hostname, port, timeout=TIMEOUT)
                s.starttls(context=ssl.create_default_context())
            if u.username:
                s.login(unquote(u.username), unquote(u.password or ""))
        except (OSError, smtplib.SMTPException) as e:
            raise ConnectorError(f"smtp connection failed: {type(e).__name__}") from None
        return s

    def test(self, cfg: dict) -> str:
        s = self._conn()
        s.quit()
        return "SMTP login succeeded (no email sent)"

    def _send(self, cfg: dict, to: str, subject: str, text: str) -> None:
        sender = str(cfg.get("from", "")).strip()
        if not sender or not to:
            raise ConnectorError("config 'from' and a recipient are required")
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = sender, to, subject[:200]
        msg.set_content(text)
        s = self._conn()
        try:
            s.send_message(msg)
        finally:
            s.quit()

    def notify(self, cfg: dict, title: str, body: str, link: str) -> None:
        self._send(cfg, str(cfg.get("to", "")).strip(), f"NEXUS · {title}", _text(title, body, link))

    def run(self, action: str, params: dict, cfg: dict) -> dict:
        if action != "send_email":
            return super().run(action, params, cfg)
        self._send(cfg, str(params.get("to") or cfg.get("to", "")).strip(), str(params.get("subject", "NEXUS")), str(params.get("text", "")))
        return {"delivered": True}


# ------------------------------------------------------------------ GitHub
class GitHubConnector(Connector):
    def _req(self, method: str, path: str, **kw: Any) -> httpx.Response:
        token = _secret(self.secret_env)
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "instinct-nexus"}
        with _client() as c:
            return _check(c.request(method, f"https://api.github.com{path}", headers=headers, **kw), f"github {method} {path.split('?')[0]}")

    def test(self, cfg: dict) -> str:
        login = self._req("GET", "/user").json().get("login", "?")
        return f"authenticated as {login}"

    def notify(self, cfg: dict, title: str, body: str, link: str) -> None:
        raise ConnectorError("GitHub is not a notification channel")

    def _repo(self, params: dict, cfg: dict) -> str:
        repo = str(params.get("repo") or cfg.get("default_repo") or "").strip()
        if repo.count("/") != 1:
            raise ConnectorError("repo must be owner/name (set default_repo in the connector config)")
        return repo

    def run(self, action: str, params: dict, cfg: dict) -> dict:
        if action == "create_issue":
            repo = self._repo(params, cfg)
            r = self._req("POST", f"/repos/{repo}/issues", json={"title": str(params.get("title", ""))[:250], "body": str(params.get("text", ""))[:60000]})
            d = r.json()
            return {"number": d.get("number"), "url": d.get("html_url")}
        return super().run(action, params, cfg)

    def read_issues(self, cfg: dict, limit: int = 20) -> list[dict]:
        repo = self._repo({}, cfg)
        rows = self._req("GET", f"/repos/{repo}/issues?state=open&per_page={limit}").json()
        return [{"number": i["number"], "title": i["title"], "url": i["html_url"], "updated_at": i["updated_at"]} for i in rows if "pull_request" not in i]


CONNECTORS: dict[str, Connector] = {
    c.provider: c
    for c in [
        WebhookConnector("webhook", "Webhook (n8n / Make / Zapier)", "NEXUS_WEBHOOK_URL", "שולח אירועים והתראות ל-URL שלך. כך מחברים כל שירות שיש לו אוטומציה: n8n, Make, Zapier ועוד. חתימת HMAC אופציונלית ב-NEXUS_WEBHOOK_URL_SECRET.", actions={"trigger_workflow": "הפעלת תהליך אוטומציה"}, test_sends_message=True),
        WebhookConnector("n8n", "n8n", "N8N_WEBHOOK_URL", "Webhook node של n8n. חתימת HMAC אופציונלית ב-N8N_WEBHOOK_URL_SECRET.", actions={"trigger_workflow": "הפעלת workflow ב-n8n"}, test_sends_message=True),
        SlackConnector("slack", "Slack", "SLACK_WEBHOOK_URL", "Incoming Webhook לערוץ Slack.", actions={"send_message": "שליחת הודעה לערוץ"}, test_sends_message=True),
        TelegramConnector("telegram", "Telegram", "TELEGRAM_BOT_TOKEN", "בוט טלגרם (צור ב-@BotFather). שלח לבוט הודעה ושים את ה-chat id בהגדרות.", config_fields=[ConfigField("chat_id", "Chat ID", True, "123456789")], actions={"send_message": "שליחת הודעה"}),
        EmailConnector("email_smtp", "Email (SMTP)", "SMTP_URL", "שרת SMTP. דוגמה: smtp://user:app-password@smtp.gmail.com:587", config_fields=[ConfigField("from", "כתובת שולח", True, "nexus@example.com"), ConfigField("to", "נמען להתראות", True, "me@example.com")], actions={"send_email": "שליחת אימייל"}),
        GitHubConnector("github", "GitHub", "GITHUB_TOKEN", "Fine-grained token עם הרשאת Issues לריפו הרצוי.", config_fields=[ConfigField("default_repo", "ריפו ברירת מחדל", False, "owner/repo")], actions={"create_issue": "פתיחת Issue"}, can_notify=False),
    ]
}

# Which connector actions satisfy an agent-proposed action type.
ACTION_ROUTES = {
    "send_message": [("slack", "send_message"), ("telegram", "send_message")],
    "send_email": [("email_smtp", "send_email")],
    "create_issue": [("github", "create_issue")],
    "trigger_workflow": [("n8n", "trigger_workflow"), ("webhook", "trigger_workflow")],
    "publish": [("webhook", "trigger_workflow")],
}
