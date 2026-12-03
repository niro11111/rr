"""Live provider: Claude via the official Anthropic SDK.

- Adaptive thinking is always on for current models; depth is set with ``output_config.effort``.
- Structured output uses ``output_config.format`` (JSON schema).
- Research uses the server-side web search tool, then a second structured call to
  synthesize findings that cite the collected sources by index.
- Opus-family calls opt into server-side refusal fallbacks (``fallbacks="default"``).
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any

import anthropic

from nexus.config import get_settings
from nexus.llm.provider import (
    LLMError,
    LLMRefusal,
    LLMRequest,
    LLMResult,
    LLMTransientError,
)

FALLBACK_BETA = "server-side-fallback-2026-07-01"
FALLBACK_MODELS = ("claude-opus-5-5", "claude-opus-5", "claude-fable-5-2", "claude-fable-5-1", "claude-sonnet-5-5")
WEB_SEARCH_MODELS = ("claude-opus", "claude-sonnet", "claude-fable", "claude-mythos")


class AnthropicProvider:
    name = "anthropic"
    _instance: AnthropicProvider | None = None
    _lock = threading.Lock()

    def __init__(self) -> None:
        s = get_settings()
        self.client = anthropic.Anthropic(timeout=s.llm_timeout_s, max_retries=2)

    @classmethod
    def shared(cls) -> AnthropicProvider:
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    # ------------------------------------------------------------------ public
    def complete(self, req: LLMRequest) -> LLMResult:
        s = get_settings()
        model = s.model_high if req.tier == "high" else s.model_low
        wants_search = "web_search" in req.tools and s.enable_web_search
        if wants_search and not model.startswith(WEB_SEARCH_MODELS):
            model = s.model_high  # web search needs a model that supports it

        started = time.monotonic()
        totals = {"in": 0, "out": 0, "cache": 0, "search": 0}
        sources: list[dict] = []

        prompt = req.prompt
        if wants_search:
            _, search_content = self._call(
                model,
                req.system,
                [{"role": "user", "content": req.prompt}],
                req.max_tokens,
                req.effort or "medium",
                tools=[{"type": "web_search_20260209", "name": "web_search", "max_uses": s.web_search_max_uses}],
                totals=totals,
            )
            notes = "\n".join(b.text for b in search_content if b.type == "text")
            sources = _extract_sources(search_content)  # across every resumed (pause_turn) segment
            numbered = "\n".join(f"[S{i + 1}] {src['title']} — {src['url']} (page_age: {src.get('page_age') or 'n/a'})" for i, src in enumerate(sources))
            prompt = (
                f"{req.prompt}\n\n<research_notes>\n{notes}\n</research_notes>\n"
                f"<sources>\n{numbered or '(no sources were returned)'}\n</sources>\n"
                "Cite sources only by their S-number. Never invent a source that is not listed."
            )

        msg, _ = self._call(
            model,
            req.system,
            [{"role": "user", "content": prompt}],
            req.max_tokens,
            req.effort or ("medium" if req.tier == "high" else "low"),
            schema=req.schema,
            totals=totals,
        )
        text = "\n".join(b.text for b in msg.content if b.type == "text")
        data = None
        if req.schema:
            try:
                data = json.loads(text)
            except json.JSONDecodeError as e:
                raise LLMError(f"model returned invalid JSON: {e}") from e
        return LLMResult(
            text=text,
            data=data,
            model=msg.model,
            provider=self.name,
            input_tokens=totals["in"],
            output_tokens=totals["out"],
            cache_read_tokens=totals["cache"],
            web_search_requests=totals["search"],
            duration_ms=int((time.monotonic() - started) * 1000),
            stop_reason=msg.stop_reason or "",
            sources=sources,
        )

    def ping(self) -> dict:
        """Smallest real request: proves the key, model access and network path. Costs a fraction of a cent."""
        s = get_settings()
        started = time.monotonic()
        msg = self._send({"model": s.model_low, "max_tokens": 64, "output_config": {"effort": "low"}, "messages": [{"role": "user", "content": "Reply with the single word: ok"}]})
        return {"model": msg.model, "latency_ms": int((time.monotonic() - started) * 1000), "request_id": getattr(msg, "_request_id", None)}

    # ----------------------------------------------------------------- helpers
    def _call(self, model: str, system: str, messages: list[dict], max_tokens: int, effort: str, *, totals: dict, schema: dict | None = None, tools: list[dict] | None = None) -> tuple[Any, list[Any]]:
        """Send one request, resuming server-tool pauses. Returns the final message and all content blocks."""
        output_config: dict[str, Any] = {"effort": effort}
        if schema:
            output_config["format"] = {"type": "json_schema", "schema": schema}
        kwargs: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": list(messages),
            "output_config": output_config,
        }
        if tools:
            kwargs["tools"] = tools
        if model.startswith(FALLBACK_MODELS):
            kwargs["betas"] = [FALLBACK_BETA]
            kwargs["fallbacks"] = "default"

        msg = None
        content: list[Any] = []
        for _ in range(4):  # resume server-tool turns that pause (pause_turn)
            msg = self._send(kwargs)
            _accumulate(totals, msg.usage)
            content.extend(msg.content or [])
            if msg.stop_reason == "refusal":
                category = getattr(getattr(msg, "stop_details", None), "category", None)
                raise LLMRefusal(f"model declined the request (category: {category})")
            if msg.stop_reason != "pause_turn":
                break
            kwargs["messages"] = kwargs["messages"] + [{"role": "assistant", "content": msg.content}]
        if msg is not None and msg.stop_reason == "max_tokens" and schema:
            raise LLMError("output truncated at max_tokens")
        return msg, content

    def _send(self, kwargs: dict) -> Any:
        try:
            return self.client.beta.messages.create(**kwargs)
        except (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.InternalServerError) as e:
            raise LLMTransientError(f"{type(e).__name__}: {e}") from e
        except anthropic.APIStatusError as e:
            if e.status_code >= 500 or e.status_code in (408, 409, 429):
                raise LLMTransientError(f"HTTP {e.status_code}: {e.message}") from e
            raise LLMError(f"HTTP {e.status_code}: {e.message}") from e


def _accumulate(totals: dict, usage: Any) -> None:
    if usage is None:
        return
    totals["in"] += getattr(usage, "input_tokens", 0) or 0
    totals["out"] += getattr(usage, "output_tokens", 0) or 0
    totals["cache"] += getattr(usage, "cache_read_input_tokens", 0) or 0
    stu = getattr(usage, "server_tool_use", None)
    if stu is not None:
        totals["search"] += getattr(stu, "web_search_requests", 0) or 0


def _extract_sources(content: list[Any]) -> list[dict]:
    seen: set[str] = set()
    out: list[dict] = []
    for block in content:
        if block.type != "web_search_tool_result":
            continue
        results = block.content
        if not isinstance(results, list):  # error object, e.g. max_uses_exceeded
            continue
        for r in results:
            url = getattr(r, "url", "")
            if url and url not in seen:
                seen.add(url)
                out.append({"url": url, "title": getattr(r, "title", url), "page_age": getattr(r, "page_age", None)})
    return out
