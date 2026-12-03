"""Ask NEXUS assistant, and the live Anthropic provider against a fake SDK client."""

from __future__ import annotations

from types import SimpleNamespace as NS

import pytest
from sqlalchemy import select

from nexus import db
from nexus.llm import anthropic_provider
from nexus.llm.provider import LLMRefusal, LLMRequest
from nexus.models import AgentRun, KnowledgeItem, Mission

from .conftest import register

H = "/api/v1"


def _seed_knowledge(ws_id: str) -> None:
    with db.SessionLocal() as s:
        s.add(KnowledgeItem(workspace_id=ws_id, kind="verified", title="מחירון ספקי ענן 2026", content="ספק א גובה 120 שקל לחודש לשרת קטן. ספק ב גובה 95 שקל.", status="verified", tags=[]))
        s.commit()


def test_assistant_answers_from_workspace_with_citations(client):
    h = register(client)
    _seed_knowledge(h["workspace_id"])
    r = client.post(f"{H}/assistant/ask", json={"question": "כמה עולה שרת קטן אצל ספק ענן?"}, headers=h["headers"])
    assert r.status_code == 200, r.text
    reply = r.json()["reply"]
    assert reply["sources"] and reply["sources"][0]["ref"] == "K1" and reply["sources"][0]["type"] == "knowledge"
    tid = r.json()["thread"]["id"]
    # follow-up in the same thread keeps history
    r2 = client.post(f"{H}/assistant/ask", json={"question": "ומה לגבי ספק ב?", "thread_id": tid}, headers=h["headers"]).json()
    assert r2["thread"]["turns"] == 2
    full = client.get(f"{H}/assistant/threads/{tid}", headers=h["headers"]).json()
    assert [m["role"] for m in full["messages"]] == ["user", "assistant", "user", "assistant"]
    with db.SessionLocal() as s:
        runs = s.scalars(select(AgentRun).where(AgentRun.workspace_id == h["workspace_id"], AgentRun.input_ref == "assistant")).all()
        assert len(runs) == 2  # every answer is metered like any other agent call


def test_assistant_suggests_and_launches_mission_that_needs_approval(client):
    h = register(client)
    r = client.post(f"{H}/assistant/ask", json={"question": "מה גודל השוק לרחפני משלוחים בישראל?"}, headers=h["headers"]).json()
    assert r["reply"]["suggested_mission"]
    tid = r["thread"]["id"]
    m = client.post(f"{H}/assistant/threads/{tid}/launch", json={"message_index": 1}, headers=h["headers"])
    assert m.status_code == 201, m.text
    with db.SessionLocal() as s:
        mission = s.get(Mission, m.json()["id"])
        assert mission.source == "assistant" and mission.approval_required
    assert client.post(f"{H}/assistant/threads/{tid}/launch", json={"message_index": 0}, headers=h["headers"]).status_code == 422


def test_assistant_guardrails_privacy_and_budget(client):
    owner = register(client)
    other = register(client)
    r = client.post(f"{H}/assistant/ask", json={"question": "שאלה פרטית"}, headers=owner["headers"]).json()
    # another user's thread is invisible, even inside their own workspace view
    assert client.get(f"{H}/assistant/threads/{r['thread']['id']}", headers=other["headers"]).status_code == 404
    client.put(f"{H}/kill-switch", json={"all": True}, headers=owner["headers"])
    assert client.post(f"{H}/assistant/ask", json={"question": "עוד שאלה"}, headers=owner["headers"]).status_code == 409


# ---------------------------------------------------------------- live provider contract (fake SDK client)
class FakeMessages:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def create(self, **kw):
        self.calls.append(kw)
        return self.responses.pop(0)


def _usage(i=100, o=50):
    return NS(input_tokens=i, output_tokens=o, cache_read_input_tokens=0, server_tool_use=None)


@pytest.fixture
def live(monkeypatch):
    def make(responses):
        p = anthropic_provider.AnthropicProvider.__new__(anthropic_provider.AnthropicProvider)
        fake = FakeMessages(responses)
        p.client = NS(beta=NS(messages=fake))
        return p, fake

    return make


def test_live_provider_request_shape_and_structured_output(live):
    p, fake = live([NS(content=[NS(type="text", text='{"answer": "ok"}')], model="claude-opus-5-5", stop_reason="end_turn", usage=_usage())])
    res = p.complete(LLMRequest(system="sys", prompt="hi", purpose="task", tier="high", schema={"type": "object"}))
    assert res.data == {"answer": "ok"} and res.input_tokens == 100
    kw = fake.calls[0]
    assert kw["model"] == "claude-opus-5-5"
    assert kw["output_config"]["format"]["type"] == "json_schema" and kw["output_config"]["effort"] == "medium"
    assert kw["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert kw["fallbacks"] == "default" and "server-side-fallback-2026-07-01" in kw["betas"]
    assert "thinking" not in kw and "temperature" not in kw  # rejected on current models


def test_live_provider_web_search_pause_turn_and_refusal(live):
    search_result = NS(type="web_search_tool_result", content=[NS(url="https://gov.il/x", title="Gov", page_age="2026-11-01")])
    p, fake = live([
        NS(content=[search_result], model="claude-opus-5-5", stop_reason="pause_turn", usage=_usage()),
        NS(content=[NS(type="text", text="notes")], model="claude-opus-5-5", stop_reason="end_turn", usage=_usage()),
        NS(content=[NS(type="text", text='{"x": 1}')], model="claude-opus-5-5", stop_reason="end_turn", usage=_usage()),
    ])
    res = p.complete(LLMRequest(system="s", prompt="q", purpose="research", tools=["web_search"], schema={"type": "object"}))
    assert fake.calls[0]["tools"][0]["type"] == "web_search_20260209"
    assert len(fake.calls[1]["messages"]) == 2  # paused turn resumed with the assistant content
    assert "[S1]" in fake.calls[2]["messages"][0]["content"]
    assert res.sources == [{"url": "https://gov.il/x", "title": "Gov", "page_age": "2026-11-01"}]
    p2, _ = live([NS(content=[], model="claude-opus-5-5", stop_reason="refusal", stop_details=NS(category="cyber"), usage=_usage())])
    with pytest.raises(LLMRefusal):
        p2.complete(LLMRequest(system="s", prompt="q", purpose="task", tier="high"))
