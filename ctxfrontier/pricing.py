"""Price table and cost function. Prices in USD per million tokens.

Source: Anthropic model/pricing reference as of 2026-11 (checked 2026-12-14).
VERIFY against https://platform.claude.com/docs/en/about-claude/pricing before a
real run; prices change. Claude Haiku 5.5 has a long-context tier: prompts over
100K input tokens cost 5x. The harness refuses prompts above that limit anyway.
"""
from __future__ import annotations

from .types import Usage

PRICES = {
    # model: (input, output, cache_read_multiplier, long_ctx_threshold, long_ctx_multiplier)
    "claude-haiku-5-5": (0.10, 0.50, 0.10, 100_000, 5.0),
    "claude-sonnet-5-5": (2.00, 10.00, 0.05, None, 1.0),
    "mock-model": (0.10, 0.50, 0.10, 100_000, 5.0),   # mirrors Haiku so mock spend is realistic
}
CACHE_WRITE_MULT_5M = 1.25
BATCH_DISCOUNT = 0.5


def cost_usd(model: str, usage: Usage, batch: bool = False) -> float:
    if model not in PRICES:
        raise KeyError(f"No price for model {model!r}; add it to pricing.PRICES")
    p_in, p_out, read_mult, thr, long_mult = PRICES[model]
    mult = 1.0
    if thr is not None and usage.total_input > thr:
        mult = long_mult
    c = (usage.input_tokens * p_in
         + usage.cache_creation_input_tokens * p_in * CACHE_WRITE_MULT_5M
         + usage.cache_read_input_tokens * p_in * read_mult
         + usage.output_tokens * p_out) * mult / 1e6
    return c * (BATCH_DISCOUNT if batch else 1.0)


def upper_bound_cost(model: str, input_tokens: int, max_tokens: int, batch: bool,
                     cache_write: bool = False) -> float:
    """Pessimistic cost of one call before it is made (all output tokens used,
    whole prompt written to cache if caching is on)."""
    u = Usage(input_tokens=0 if cache_write else input_tokens,
              cache_creation_input_tokens=input_tokens if cache_write else 0,
              output_tokens=max_tokens)
    return cost_usd(model, u, batch)
