"""Measured local latency and explicitly qualified token/cost accounting."""

import math
import time
from dataclasses import asdict, dataclass
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from evalforge.contracts import RetryPolicy
from evalforge.providers import MockProvider, ProviderError, Usage
from evalforge.vectors import run_vectors


class Pricing(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    input_per_million: float = Field(ge=0)
    output_per_million: float = Field(ge=0)
    cached_input_per_million: float | None = Field(default=None, ge=0)


def estimate_tokens(text: str) -> int:
    """Coarse characters/4 heuristic, NOT a tokenizer or a billing measurement."""
    return math.ceil(len(text) / 4)


def calculate_cost(usage: Usage | None, pricing: Pricing | None) -> str | None:
    if usage is None or pricing is None:
        return None
    if usage.cached_input_tokens and pricing.cached_input_per_million is None:
        return None
    cache_rate = pricing.cached_input_per_million or 0
    amount = (
        Decimal(usage.input_tokens - usage.cached_input_tokens)
        * Decimal(str(pricing.input_per_million))
        + Decimal(usage.cached_input_tokens) * Decimal(str(cache_rate))
        + Decimal(usage.output_tokens) * Decimal(str(pricing.output_per_million))
    ) / 1_000_000
    return format(amount, ".10f")


@dataclass
class CallMetric:
    case_id: str
    attempt: int
    latency_ms: float
    outcome: str
    usage: dict | None
    cost_usd: str | None


class MeasuredProvider:
    def __init__(self, provider, pricing=None, *, estimate_missing=False, clock=time.perf_counter):
        self.provider, self.pricing = provider, pricing
        self.name, self.model = provider.name, provider.model
        self.estimate_missing, self.clock, self.calls = estimate_missing, clock, []

    def complete(self, prompt, *, case_id, attempt):
        start = self.clock()
        try:
            response = self.provider.complete(prompt, case_id=case_id, attempt=attempt)
        except ProviderError:
            self.calls.append(
                CallMetric(
                    case_id,
                    attempt + 1,
                    (self.clock() - start) * 1000,
                    "provider_error",
                    None,
                    None,
                )
            )
            raise
        latency = (self.clock() - start) * 1000
        usage = response.usage
        if usage is None and self.estimate_missing:
            usage = Usage(
                input_tokens=estimate_tokens(prompt),
                output_tokens=estimate_tokens(response.text),
                source="estimated",
            )
        self.calls.append(
            CallMetric(
                case_id,
                attempt + 1,
                latency,
                response.finish_reason,
                usage.model_dump() if usage else None,
                calculate_cost(usage, self.pricing),
            )
        )
        return response


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    location = (len(ordered) - 1) * fraction
    lower, upper = math.floor(location), math.ceil(location)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (location - lower)


def summarize(calls: list[CallMetric], elapsed_ms: float) -> dict:
    unknown_cost = sum(row.cost_usd is None for row in calls)
    known_cost = sum(
        (Decimal(row.cost_usd) for row in calls if row.cost_usd is not None), Decimal(0)
    )
    known_usage = [row.usage for row in calls if row.usage is not None]
    return {
        "calls": len(calls),
        "pipeline_latency_ms": elapsed_ms,
        "call_latency_total_ms": sum(row.latency_ms for row in calls),
        "call_latency_p50_ms": percentile([row.latency_ms for row in calls], 0.50),
        "call_latency_p95_ms": percentile([row.latency_ms for row in calls], 0.95),
        "input_tokens_known": sum(row["input_tokens"] for row in known_usage),
        "output_tokens_known": sum(row["output_tokens"] for row in known_usage),
        "unknown_usage_calls": len(calls) - len(known_usage),
        "usage_sources": sorted({row["source"] for row in known_usage}),
        "cost_usd": None if unknown_cost else format(known_cost, ".10f"),
        "known_cost_subtotal_usd": format(known_cost, ".10f"),
        "unknown_cost_calls": unknown_cost,
    }


def evaluate(
    suite, provider, *, policy=None, pricing=None, estimate_missing=False, clock=time.perf_counter
):
    measured = MeasuredProvider(provider, pricing, estimate_missing=estimate_missing, clock=clock)
    start = clock()
    result = run_vectors(suite, measured, policy=policy)
    elapsed_ms = (clock() - start) * 1000
    result.update(
        {
            "kind": "evaluation",
            "schema_version": 1,
            "mode": "fixture" if isinstance(provider, MockProvider) else "custom",
            "policy": (policy or RetryPolicy()).model_dump(mode="json"),
            "pricing": pricing.model_dump() if pricing else None,
            "telemetry": summarize(measured.calls, elapsed_ms),
            "calls": [asdict(row) for row in measured.calls],
        }
    )
    return result
