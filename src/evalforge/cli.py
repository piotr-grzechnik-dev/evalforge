"""Run local fixtures, compare configurations and render saved results."""

import argparse
import json
import sys
from pathlib import Path
from typing import Literal

from jinja2 import TemplateError
from pydantic import BaseModel, ConfigDict, Field

from evalforge import __version__
from evalforge.compare import compare, comparison_table
from evalforge.contracts import RetryPolicy, strict_json
from evalforge.providers import MockProvider
from evalforge.report import write_report
from evalforge.telemetry import Pricing, evaluate
from evalforge.vectors import load_vectors


class RunConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    provider: Literal["mock"] = "mock"
    model: str = "fixture-v1"
    vectors: str = "vectors.yaml"
    fixtures: str = "responses_a.json"
    pricing: Pricing | None = None
    retry: RetryPolicy = Field(default_factory=RetryPolicy)


def _config(path):
    raw = Path(path).read_text(encoding="utf-8-sig")
    strict_json(raw)
    return RunConfig.model_validate_json(raw)


def _save(result, directory):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "results.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    write_report(result, directory / "report.html")
    print(f"HTML: {directory / 'report.html'}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="evalforge", description=__doc__)
    parser.add_argument("--version", action="version", version=f"evalforge {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Evaluate golden vectors with local responses")
    run.add_argument("vectors", type=Path)
    run.add_argument("--provider", choices=["mock"], default="mock")
    run.add_argument("--fixtures", type=Path)
    run.add_argument("--pricing", type=Path)
    run.add_argument("--max-attempts", type=int, default=1)
    run.add_argument("--estimate-tokens", action="store_true")
    run.add_argument("--out", type=Path, default=Path("results/run"))
    ab = commands.add_parser("compare", help="Run two configurations against the same vectors")
    ab.add_argument("a", type=Path)
    ab.add_argument("b", type=Path)
    ab.add_argument("--out", type=Path, default=Path("results/compare"))
    ab.add_argument("--fail-on-regression", action="store_true")
    report = commands.add_parser("report", help="Render a saved JSON result as HTML")
    report.add_argument("result", nargs="?", type=Path, default=Path("results/run/results.json"))
    report.add_argument("--out", type=Path, default=Path("results/report.html"))
    args = parser.parse_args(argv)
    try:
        if args.command == "report":
            result = strict_json(args.result.read_text())
            write_report(result, args.out)
            print(f"HTML: {args.out}")
            return 0
        if args.command == "run":
            suite = load_vectors(args.vectors)
            fixtures = args.fixtures or args.vectors.parent / suite.fixtures
            rates = Pricing.model_validate_json(args.pricing.read_text()) if args.pricing else None
            result = evaluate(
                suite,
                MockProvider(fixtures),
                pricing=rates,
                policy=RetryPolicy(max_attempts=args.max_attempts),
                estimate_missing=args.estimate_tokens,
            )
            print(f"Golden vectors: {result['passed']}/{result['total']}")
            for row in result["results"]:
                print(f"{'PASS' if row['passed'] else 'FAIL'} {row['id']}")
            _save(result, args.out)
            return 0 if result["passed"] == result["total"] else 1
        a, b = _config(args.a), _config(args.b)
        suite = load_vectors(args.a.parent / a.vectors)
        other = load_vectors(args.b.parent / b.vectors)
        if suite.model_dump(exclude={"fixtures"}) != other.model_dump(exclude={"fixtures"}):
            raise ValueError("A/B configurations must reference the same golden suite")
        result = compare(
            suite,
            MockProvider(args.a.parent / a.fixtures, model=a.model),
            MockProvider(args.b.parent / b.fixtures, model=b.model),
            pricing_a=a.pricing,
            pricing_b=b.pricing,
            policy_a=a.retry,
            policy_b=b.retry,
        )
        print(comparison_table(result))
        _save(result, args.out)
        regressions = any(row["change"] == "regressed" for row in result["rows"])
        return int(args.fail_on_regression and regressions)
    except (ValueError, OSError, TypeError, KeyError, TemplateError) as exc:
        print(f"evalforge: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
