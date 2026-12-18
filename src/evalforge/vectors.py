"""Golden vectors, explicit matchers and a synchronous evaluation runner."""

import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from evalforge.contracts import Invoice, RetryPolicy, run_contract, strict_json
from evalforge.providers import LLMProvider


class Matcher(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    type: Literal["exact", "fields-subset", "numeric-tolerance"] = "exact"
    absolute: float = Field(default=0.0, ge=0)
    relative: float = Field(default=0.0, ge=0)


class GoldenVector(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    input: str = Field(min_length=1)
    expected: dict[str, Any]
    matcher: Matcher = Field(default_factory=Matcher)


class VectorSuite(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1)
    fixtures: str = "responses_a.json"
    vectors: list[GoldenVector] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_ids(self):
        ids = [row.id for row in self.vectors]
        if len(set(ids)) != len(ids):
            raise ValueError("Golden vector IDs must be unique")
        return self


def load_vectors(path: str | Path) -> VectorSuite:
    """Accept JSON syntax in .json or .yaml files (JSON is a YAML 1.2 subset).

    General YAML features are intentionally not parsed; no YAML dependency is
    required and loading documents never executes constructors.
    """
    source = Path(path).read_text(encoding="utf-8-sig")
    try:
        strict_json(source)
    except ValueError as exc:
        raise ValueError("Use JSON syntax in vector/config files, including .yaml files") from exc
    return VectorSuite.model_validate_json(source)


def match_output(actual: Any, expected: Any, matcher: Matcher) -> list[str]:
    """Return mismatches. Object subsets recurse; arrays always retain exact shape."""
    errors = []

    def compare(value, wanted, path):
        if isinstance(wanted, dict):
            if not isinstance(value, dict):
                errors.append(f"{path}: expected an object")
                return
            extra = value.keys() - wanted.keys()
            if matcher.type != "fields-subset" and extra:
                errors.append(f"{path}: unexpected fields {sorted(extra)}")
            for key, child in wanted.items():
                if key not in value:
                    errors.append(f"{path}.{key}: missing field")
                else:
                    compare(value[key], child, f"{path}.{key}")
        elif isinstance(wanted, list):
            if not isinstance(value, list) or len(value) != len(wanted):
                errors.append(f"{path}: array shape differs")
                return
            for i, (child, target) in enumerate(zip(value, wanted, strict=True)):
                compare(child, target, f"{path}[{i}]")
        elif type(wanted) in (int, float):
            if type(value) not in (int, float) or not math.isfinite(value):
                errors.append(f"{path}: expected a finite number")
            elif matcher.type == "numeric-tolerance":
                bound = matcher.absolute + matcher.relative * abs(wanted)
                if abs(value - wanted) > bound:
                    errors.append(
                        f"{path}: {value!r} differs from {wanted!r} (tolerance {bound:g})"
                    )
            elif value != wanted:
                errors.append(f"{path}: {value!r} != {wanted!r}")
        elif type(value) is not type(wanted) or value != wanted:
            errors.append(f"{path}: {value!r} != {wanted!r}")

    compare(actual, expected, "$")
    return errors


@dataclass
class VectorResult:
    id: str
    passed: bool
    contract_valid: bool
    actual: dict | None
    expected: dict
    matcher: dict
    differences: list[str]
    attempts: list[dict]


def run_vectors(
    suite: VectorSuite,
    provider: LLMProvider,
    *,
    schema: type[BaseModel] = Invoice,
    policy: RetryPolicy | None = None,
) -> dict:
    """Evaluate every vector once, with bounded retries inside its contract run."""
    results = []
    for vector in suite.vectors:
        run = run_contract(provider, vector.input, case_id=vector.id, schema=schema, policy=policy)
        differences = (
            match_output(run.value, vector.expected, vector.matcher)
            if run.accepted
            else [f"Contract rejected: {run.attempts[-1].validation.reason}"]
        )
        attempts = [
            {
                "number": row.number,
                "accepted": row.validation.accepted,
                "reason": row.validation.reason,
                "errors": row.validation.errors,
            }
            for row in run.attempts
        ]
        results.append(
            VectorResult(
                vector.id,
                not differences,
                run.accepted,
                run.value,
                vector.expected,
                vector.matcher.model_dump(),
                differences,
                attempts,
            )
        )
    return {
        "suite": suite.name,
        "provider": provider.name,
        "model": provider.model,
        "total": len(results),
        "passed": sum(r.passed for r in results),
        "contract_valid": sum(r.contract_valid for r in results),
        "results": [asdict(r) for r in results],
    }
