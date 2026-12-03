"""Estimate standard Responses token cost for the pinned model."""

from decimal import Decimal
from typing import Final

GPT_54_MINI_SNAPSHOT: Final = "gpt-5.4-mini-2026-03-17"
_INPUT_USD_PER_MILLION = Decimal("0.75")
_CACHED_INPUT_USD_PER_MILLION = Decimal("0.075")
_OUTPUT_USD_PER_MILLION = Decimal("4.50")


def estimate_gpt_54_mini_cost(
    input_tokens: int, cached_input_tokens: int, output_tokens: int
) -> Decimal:
    """Apply the published GPT-5.4 mini model-page rates recorded on 2026-12-03.

    Args:
        input_tokens:
            Total provider-reported input tokens.
        cached_input_tokens:
            Cached tokens included in the input total.
        output_tokens:
            Total output tokens, including reasoning tokens.

    Returns:
        Estimated cost in US dollars.
    """

    uncached_input_tokens = max(input_tokens - cached_input_tokens, 0)
    return (
        Decimal(uncached_input_tokens) * _INPUT_USD_PER_MILLION
        + Decimal(cached_input_tokens) * _CACHED_INPUT_USD_PER_MILLION
        + Decimal(output_tokens) * _OUTPUT_USD_PER_MILLION
    ) / Decimal(1_000_000)
