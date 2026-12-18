"""Evaluate one immutable suite through two provider/configuration choices."""

import hashlib
import json
from decimal import Decimal

from evalforge.telemetry import evaluate


def compare(
    suite,
    provider_a,
    provider_b,
    *,
    pricing_a=None,
    pricing_b=None,
    policy_a=None,
    policy_b=None,
    estimate_missing=False,
):
    left = evaluate(
        suite, provider_a, pricing=pricing_a, policy=policy_a, estimate_missing=estimate_missing
    )
    right = evaluate(
        suite, provider_b, pricing=pricing_b, policy=policy_b, estimate_missing=estimate_missing
    )
    a_cost, b_cost = left["telemetry"]["cost_usd"], right["telemetry"]["cost_usd"]
    rows = [
        {
            "id": a["id"],
            "a_passed": a["passed"],
            "b_passed": b["passed"],
            "change": "same"
            if a["passed"] == b["passed"]
            else ("improved" if b["passed"] else "regressed"),
            "a_differences": a["differences"],
            "b_differences": b["differences"],
        }
        for a, b in zip(left["results"], right["results"], strict=True)
    ]
    digest = hashlib.sha256(json.dumps(suite.model_dump(), sort_keys=True).encode()).hexdigest()
    return {
        "kind": "comparison",
        "schema_version": 1,
        "suite": suite.name,
        "dataset_sha256": digest,
        "a": left,
        "b": right,
        "rows": rows,
        "deltas_b_minus_a": {
            "passed": right["passed"] - left["passed"],
            "pass_rate_percentage_points": 100 * (right["passed"] - left["passed"]) / left["total"],
            "cost_usd": (
                format(Decimal(b_cost) - Decimal(a_cost), ".10f")
                if a_cost is not None and b_cost is not None
                else None
            ),
            "pipeline_latency_ms": (
                right["telemetry"]["pipeline_latency_ms"] - left["telemetry"]["pipeline_latency_ms"]
            ),
        },
    }


def comparison_table(result):
    lines = ["CASE                 A       B       CHANGE"]
    for row in result["rows"]:
        lines.append(
            f"{row['id']:<20} {'PASS' if row['a_passed'] else 'FAIL':<7} "
            f"{'PASS' if row['b_passed'] else 'FAIL':<7} {row['change']}"
        )
    return "\n".join(lines)
