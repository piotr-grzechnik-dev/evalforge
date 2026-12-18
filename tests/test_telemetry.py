import json

import pytest
from pydantic import ValidationError

from evalforge.compare import compare, comparison_table
from evalforge.contracts import RetryPolicy
from evalforge.providers import MockProvider, Usage
from evalforge.telemetry import Pricing, calculate_cost, estimate_tokens, evaluate, percentile
from evalforge.vectors import VectorSuite


def suite(invoice):
    return VectorSuite(
        name="Invoice", vectors=[{"id": "a", "input": "Extract", "expected": invoice}]
    )


def test_cost_accounts_for_cache_once():
    usage = Usage(input_tokens=1000, cached_input_tokens=400, output_tokens=500)
    rates = Pricing(input_per_million=2.0, output_per_million=8.0, cached_input_per_million=0.5)
    assert calculate_cost(usage, rates) == "0.0054000000"


def test_missing_cache_price_stays_unknown():
    usage = Usage(input_tokens=1000, cached_input_tokens=1, output_tokens=500)
    assert calculate_cost(usage, Pricing(input_per_million=2.0, output_per_million=8.0)) is None


def test_unknown_usage_not_zero():
    assert calculate_cost(None, Pricing(input_per_million=2.0, output_per_million=8.0)) is None


@pytest.mark.parametrize("value", [-1.0, float("nan"), float("inf")])
def test_bad_pricing(value):
    with pytest.raises(ValidationError):
        Pricing(input_per_million=value, output_per_million=1.0)


def test_token_estimate_labelled(invoice, reply):
    result = evaluate(
        suite(invoice),
        MockProvider({"a": [reply]}),
        estimate_missing=True,
        pricing=Pricing(input_per_million=1.0, output_per_million=2.0),
    )
    assert result["telemetry"]["usage_sources"] == ["estimated"]
    assert result["calls"][0]["usage"]["input_tokens"] == estimate_tokens("Extract")


def test_fixture_usage_is_not_real_usage(invoice, reply):
    reply["usage"] = {"input_tokens": 30, "output_tokens": 20}
    result = evaluate(suite(invoice), MockProvider({"a": [reply]}))
    assert result["telemetry"]["usage_sources"] == ["fixture"]
    assert result["mode"] == "fixture"
    assert result["telemetry"]["cost_usd"] is None


def test_latency_uses_call_and_pipeline_boundaries(invoice, reply):
    ticks = iter([1.0, 1.01, 1.06, 1.09])
    result = evaluate(suite(invoice), MockProvider({"a": [reply]}), clock=lambda: next(ticks))
    assert result["calls"][0]["latency_ms"] == pytest.approx(50)
    assert result["telemetry"]["pipeline_latency_ms"] == pytest.approx(90)


def test_retries_are_counted_and_charged(invoice, reply):
    reply["usage"] = {"input_tokens": 100, "output_tokens": 50}
    bad = {**reply, "finish_reason": "length"}
    result = evaluate(
        suite(invoice),
        MockProvider({"a": [bad, reply]}),
        policy=RetryPolicy(max_attempts=2),
        pricing=Pricing(input_per_million=1.0, output_per_million=2.0),
    )
    assert result["passed"] == 1
    assert result["telemetry"]["calls"] == 2
    assert result["telemetry"]["cost_usd"] == "0.0004000000"


def test_failed_transport_has_unknown_cost(invoice, reply):
    mock = MockProvider({"another": [reply]})
    result = evaluate(
        suite(invoice),
        mock,
        estimate_missing=True,
        pricing=Pricing(input_per_million=1.0, output_per_million=2.0),
    )
    assert result["telemetry"]["unknown_cost_calls"] == 1
    assert result["telemetry"]["cost_usd"] is None


def test_percentiles_are_defined_for_small_samples():
    assert percentile([], 0.95) is None
    assert percentile([4], 0.95) == 4
    assert percentile([0, 10], 0.95) == 9.5


def test_comparison_same_inputs_and_deltas(invoice, reply):
    a = MockProvider({"a": [reply]}, model="a")
    bad = {**reply, "text": json.dumps({**invoice, "seller": "Incorrect"})}
    b = MockProvider({"a": [bad]}, model="b")
    result = compare(suite(invoice), a, b)
    assert a.calls[0]["prompt"] == b.calls[0]["prompt"]
    assert result["deltas_b_minus_a"]["passed"] == -1
    assert result["deltas_b_minus_a"]["pass_rate_percentage_points"] == -100
    assert result["deltas_b_minus_a"]["cost_usd"] is None
    assert "regressed" in comparison_table(result)
    assert len(result["dataset_sha256"]) == 64
