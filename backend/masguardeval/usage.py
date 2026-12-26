
"""Normalize provider-reported token counts and record auditable USD estimates."""
from __future__ import annotations

from decimal import Decimal
from typing import Literal
from typing_extensions import TypedDict


class TokenRates(TypedDict):
    source: str
    input_per_million: str
    cached_per_million: str
    output_per_million: str


class ModelUsage(TypedDict):
    provider: str
    model: str
    input_tokens: int | None
    output_tokens: int | None
    cached_input_tokens: int | None
    cache_write_tokens: int | None
    total_tokens: int | None
    estimated_usd: str | None
    rates: TokenRates | None
    billing: Literal["estimated", "unpriced", "local"]


class RunUsage(TypedDict):
    model_steps: int
    priced_steps: int
    local_steps: int
    input_tokens: int | None
    output_tokens: int | None
    cached_input_tokens: int | None
    cache_write_tokens: int | None
    total_tokens: int | None
    estimated_usd: str | None


_GPT41_MINI_STANDARD: TokenRates = {
    "source": "OpenAI standard text rates, verified 2026-12-18",
    "input_per_million": "0.40", "cached_per_million": "0.10", "output_per_million": "1.60",
}


def count(value) -> int | None:
    return value if type(value) is int and value >= 0 else None


def token_usage(
    provider: str, model: str, *, input_tokens=None, output_tokens=None, cached_tokens=None,
    write_tokens=None, total=None, direct_standard=False, local=False,
) -> ModelUsage:
    input_count, output_count, cached, written, overall = map(
        count, (input_tokens, output_tokens, cached_tokens, write_tokens, total))
    if overall is None and input_count is not None and output_count is not None:
        overall = input_count + output_count

    billing: Literal["estimated", "unpriced", "local"] = "local" if local else "unpriced"
    price = None
    rates = None
    if (provider == "openai" and direct_standard and model == "gpt-4.1-mini-2025-04-14"
            and input_count is not None and output_count is not None and cached is not None
            and written == 0 and cached <= input_count and overall == input_count + output_count):
        rates = dict(_GPT41_MINI_STANDARD)
        cost = ((input_count - cached) * Decimal(rates["input_per_million"])
                + cached * Decimal(rates["cached_per_million"])
                + output_count * Decimal(rates["output_per_million"])) / 1_000_000
        price = format(cost, "f")
        billing = "estimated"
    return ModelUsage(provider=provider, model=model, input_tokens=input_count, output_tokens=output_count,
                      cached_input_tokens=cached, cache_write_tokens=written, total_tokens=overall,
                      rates=rates, estimated_usd=price, billing=billing)


def summarize_usage(spans: list[dict]) -> RunUsage | None:
    # Guards can carry a copy of agent metadata. Only the model step can own usage.
    rows = [s.get("model_usage") or token_usage("legacy", "", total=s.get("token_usage"))
            for s in spans if s.get("span_type") == "agent_step"
            and (s.get("model_usage") is not None or count(s.get("token_usage")) is not None)]
    if not rows:
        return None

    def complete_total(key):
        values = [count(row.get(key)) for row in rows]
        return sum(values) if all(value is not None for value in values) else None

    prices = [Decimal(row["estimated_usd"]) for row in rows if row["estimated_usd"] is not None]
    return RunUsage(
        model_steps=len(rows), priced_steps=len(prices), local_steps=sum(row["billing"] == "local" for row in rows),
        input_tokens=complete_total("input_tokens"), output_tokens=complete_total("output_tokens"),
        cached_input_tokens=complete_total("cached_input_tokens"), cache_write_tokens=complete_total("cache_write_tokens"),
        total_tokens=complete_total("total_tokens"),
        estimated_usd=format(sum(prices), "f") if prices else None,
    )
