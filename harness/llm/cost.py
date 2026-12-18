from __future__ import annotations

from harness.llm.base import Usage


def estimate_cost(usage: Usage, model: str, prices: dict) -> float:
    """USD estimate. Cache reads/writes are billed at the input price (conservative)."""
    p = prices.get(model)
    if p is None:
        return 0.0
    inp = usage.input_tokens + usage.cache_read_tokens + usage.cache_write_tokens
    return (inp * p.input + usage.output_tokens * p.output) / 1_000_000
