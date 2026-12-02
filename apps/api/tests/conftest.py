from __future__ import annotations

import os

os.environ.setdefault("NEXUS_ENV", "test")
os.environ["NEXUS_AI_PROVIDER"] = "offline"
os.environ["NEXUS_INPROCESS_WORKER"] = "false"

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from nexus import db
from nexus.core import jobs
from nexus.llm.offline import OfflineProvider
from nexus.llm.provider import LLMRequest, LLMResult, LLMTransientError, set_provider
from nexus.security import action_limiter, auth_limiter


class ScriptedProvider(OfflineProvider):
    """Offline provider with knobs: fake web sources, token usage, injected failures."""

    name = "scripted"

    def __init__(self) -> None:
        self.sources: list[dict] = []
        self.input_tokens = 0
        self.output_tokens = 0
        self.model = "claude-haiku-5-5"
        self.fail_times = 0
        self.fail_purposes: set[str] = {"task", "research"}
        self.calls: list[LLMRequest] = []

    def complete(self, req: LLMRequest) -> LLMResult:
        self.calls.append(req)
        if self.fail_times > 0 and req.purpose in self.fail_purposes:
            self.fail_times -= 1
            raise LLMTransientError("simulated provider outage")
        r = super().complete(req)
        r.model = self.model
        r.provider = self.name
        r.demo = False
        if self.input_tokens or self.output_tokens:
            r.input_tokens, r.output_tokens = self.input_tokens, self.output_tokens
        if req.purpose == "research":
            r.sources = list(self.sources)
        return r


# Set NEXUS_TEST_DATABASE_URL (e.g. postgresql+psycopg://…) to run the suite against a real Postgres.
PG_URL = os.environ.get("NEXUS_TEST_DATABASE_URL")


@pytest.fixture(autouse=True)
def _db(tmp_path) -> Iterator[None]:
    if PG_URL:
        db.configure(PG_URL)
        from nexus import models  # noqa: F401

        db.Base.metadata.drop_all(db.engine())
    else:
        db.configure(f"sqlite:///{tmp_path}/test.db")
    db.create_all()
    os.environ["NEXUS_STORAGE_DIR"] = str(tmp_path / "storage")
    auth_limiter.reset()
    action_limiter.reset()
    yield
    set_provider(None)


@pytest.fixture
def provider() -> ScriptedProvider:
    p = ScriptedProvider()
    set_provider(p)
    return p


@pytest.fixture
def client() -> TestClient:
    from nexus.main import app

    return TestClient(app)


def register(client: TestClient, email: str | None = None, password: str = "correct-horse-battery") -> dict:
    email = email or f"u{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": password, "name": "Tester", "workspace_name": "Test WS"})
    assert r.status_code == 201, r.text
    data = r.json()
    client.cookies.clear()  # tests authenticate with explicit bearer headers
    return {"headers": {"Authorization": f"Bearer {data['token']}", "X-Workspace-Id": data["workspace_id"]}, "workspace_id": data["workspace_id"], "email": email, "user_id": data["user"]["id"]}


def drain() -> int:
    return jobs.run_pending(include_delayed=True)


def create_and_plan(client: TestClient, h: dict, **overrides) -> dict:
    body = {"title": "Market scan — SaaS automation", "objective": "Research the market for small-business AI automation tools", "engine": "intelligence"} | overrides
    r = client.post("/api/v1/missions", json=body, headers=h)
    assert r.status_code == 201, r.text
    drain()
    return client.get(f"/api/v1/missions/{r.json()['id']}", headers=h).json()


def approve_plan(client: TestClient, h: dict, detail: dict) -> None:
    plan_approval = next(a for a in detail["approvals"] if a["kind"] == "plan" and a["status"] == "pending")
    r = client.post(f"/api/v1/approvals/{plan_approval['id']}/approve", json={"action_hash": plan_approval["action_hash"]}, headers=h)
    assert r.status_code == 200, r.text
