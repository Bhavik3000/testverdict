"""Turn token counts into dollars."""

from __future__ import annotations

from dataclasses import dataclass

from testverdict.errors import TestverdictError


@dataclass(frozen=True)
class Price:
    """Dollars per million tokens."""

    input: float
    output: float
    cache_write: float
    cache_read: float


# Source: https://platform.claude.com/docs/en/about-claude/pricing (checked 2026-12-28).
# Haiku 5.5 costs more above 100,000 prompt tokens; see LONG_PROMPT_PRICES.
PRICES = {
    "claude-opus-5-6": Price(4.00, 20.00, 5.00, 0.20),
    "claude-sonnet-5-6": Price(2.00, 10.00, 2.50, 0.10),
    "claude-haiku-5-5": Price(0.10, 0.50, 0.125, 0.01),
}
LONG_PROMPT_TOKENS = 100_000
LONG_PROMPT_PRICES = {"claude-haiku-5-5": Price(0.50, 2.50, 0.625, 0.05)}


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0

    @property
    def prompt_tokens(self) -> int:
        return self.input_tokens + self.cache_write_tokens + self.cache_read_tokens


def price_for(model: str, prompt_tokens: int) -> Price:
    if model not in PRICES:
        known = ", ".join(PRICES)
        raise TestverdictError(
            f"No price is known for {model}, so its cost can't be capped. Use one of: {known}."
        )
    if prompt_tokens > LONG_PROMPT_TOKENS and model in LONG_PROMPT_PRICES:
        return LONG_PROMPT_PRICES[model]
    return PRICES[model]


def cost(model: str, usage: Usage) -> float:
    price = price_for(model, usage.prompt_tokens)
    return (
        usage.input_tokens * price.input
        + usage.output_tokens * price.output
        + usage.cache_write_tokens * price.cache_write
        + usage.cache_read_tokens * price.cache_read
    ) / 1_000_000


def affordable_output_tokens(model: str, prompt_tokens: int, budget: float) -> int:
    """How many output tokens fit in the budget once the prompt is paid for.

    Assumes the whole prompt is written to the cache, the most it can cost.
    """
    price = price_for(model, prompt_tokens)
    left = budget - prompt_tokens * price.cache_write / 1_000_000
    return max(0, int(left * 1_000_000 / price.output))
