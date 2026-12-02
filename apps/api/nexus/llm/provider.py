"""Provider-agnostic LLM interface used by every engine.

Engines never talk to an SDK directly: they build an ``LLMRequest`` and go through
``nexus.core.budget.metered_call`` which enforces budgets, the tool allowlist and
records usage. Swapping providers is a one-line change in ``get_provider``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Protocol

from nexus.config import get_settings


@dataclass
class LLMRequest:
    system: str
    prompt: str
    purpose: str  # plan|task|research|validate|opportunity|test_run|digest
    tier: str = "low"  # low|high  (cost policy, section 25)
    schema: dict | None = None  # JSON schema for structured output
    tools: list[str] = field(default_factory=list)  # logical tool names, already allowlist-checked
    max_tokens: int = 8000
    effort: str | None = None
    context: dict[str, Any] = field(default_factory=dict)  # used by the offline provider


@dataclass
class LLMResult:
    text: str
    data: dict | None
    model: str
    provider: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    web_search_requests: int = 0
    duration_ms: int = 0
    stop_reason: str = "end_turn"
    sources: list[dict] = field(default_factory=list)
    demo: bool = False


class LLMError(Exception):
    transient = False


class LLMTransientError(LLMError):
    transient = True


class LLMRefusal(LLMError):
    pass


class Provider(Protocol):
    name: str

    def complete(self, req: LLMRequest) -> LLMResult: ...


_override: Provider | None = None


def set_provider(p: Provider | None) -> None:
    """Test hook / runtime override."""
    global _override
    _override = p


def _has_anthropic_credentials() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def get_provider() -> Provider:
    if _override is not None:
        return _override
    mode = get_settings().ai_provider
    if mode == "anthropic" or (mode == "auto" and _has_anthropic_credentials()):
        from nexus.llm.anthropic_provider import AnthropicProvider

        return AnthropicProvider.shared()
    from nexus.llm.offline import OfflineProvider

    return OfflineProvider()


def provider_status() -> dict:
    p = get_provider()
    s = get_settings()
    return {
        "provider": p.name,
        "live": p.name == "anthropic",
        "model_high": s.model_high,
        "model_low": s.model_low,
        "web_search": s.enable_web_search and p.name == "anthropic",
    }
