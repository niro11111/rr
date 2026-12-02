"""USD per 1M tokens. Keep in sync with provider pricing; used for cost tracking and budget caps."""

from __future__ import annotations

PRICES: dict[str, tuple[float, float]] = {
    "claude-fable-5-2": (8.0, 40.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-opus-5": (5.0, 25.0),
    "claude-opus-4-8": (5.0, 25.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-sonnet-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
    "offline-demo": (0.0, 0.0),
}
CACHE_READ_FACTOR = 0.05  # cache reads bill at ~5% of input for current models
WEB_SEARCH_USD_PER_CALL = 0.01  # $10 / 1000 searches
DEFAULT_PRICE = (5.0, 25.0)  # conservative for unknown models


def cost_usd(model: str, input_tokens: int, output_tokens: int, cache_read_tokens: int = 0, web_searches: int = 0) -> float:
    inp, out = PRICES.get(model, DEFAULT_PRICE)
    return round(
        (input_tokens * inp + output_tokens * out + cache_read_tokens * inp * CACHE_READ_FACTOR) / 1_000_000
        + web_searches * WEB_SEARCH_USD_PER_CALL,
        6,
    )


def estimate_min_cost(model: str, prompt_chars: int) -> float:
    """Lower bound used before a call: the prompt alone (≈4 chars/token)."""
    inp, _ = PRICES.get(model, DEFAULT_PRICE)
    return prompt_chars / 4 * inp / 1_000_000
