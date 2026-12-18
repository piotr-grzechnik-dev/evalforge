"""Strict structured completion and bounded retry decisions."""

import json
from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from evalforge.providers import LLMProvider, ProviderError, Response


class Invoice(BaseModel):
    """The example task's complete output schema; missing fields stay invalid."""

    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    seller: str = Field(min_length=1)
    invoice_number: str = Field(min_length=1)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    net: float = Field(ge=0)
    tax: float = Field(ge=0)
    total: float = Field(ge=0)
    due_date: date

    @model_validator(mode="after")
    def amounts_reconcile(self):
        if abs(self.net + self.tax - self.total) > 0.010000001:
            raise ValueError("net + tax must equal total within 0.01")
        return self


def strict_json(content: str):
    """Reject non-standard constants and duplicate keys before schema validation."""

    def pairs(values):
        result = {}
        for key, value in values:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    def constant(value):
        raise ValueError(f"Non-finite JSON constant: {value}")

    return json.loads(content, object_pairs_hook=pairs, parse_constant=constant)


@dataclass
class Validation:
    accepted: bool
    reason: str
    value: dict | None = None
    errors: list[str] = field(default_factory=list)


def validate_response(response: Response, schema: type[BaseModel] = Invoice) -> Validation:
    if response.finish_reason != "stop":
        reason = "truncated" if response.finish_reason == "length" else "incomplete"
        return Validation(False, reason, errors=[f"finish_reason={response.finish_reason}"])
    try:
        strict_json(response.text)
    except (ValueError, TypeError) as exc:
        return Validation(False, "json", errors=[str(exc)])
    try:
        value = schema.model_validate_json(response.text, strict=True)
    except ValidationError as exc:
        errors = [
            f"{'.'.join(map(str, row['loc'])) or '$'}: {row['type']}"
            for row in exc.errors(include_input=False, include_context=False)
        ]
        return Validation(False, "schema", errors=errors)
    return Validation(True, "accepted", value=value.model_dump(mode="json"))


class RetryPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    max_attempts: int = Field(default=1, ge=1, le=5)
    retry_reasons: tuple[str, ...] = ("json", "schema", "truncated")

    @model_validator(mode="after")
    def allowed_reasons(self):
        if set(self.retry_reasons) - {"json", "schema", "truncated"}:
            raise ValueError("Retries may target json, schema or truncated responses only")
        return self


@dataclass
class Attempt:
    number: int
    prompt: str
    response: Response | None
    validation: Validation


@dataclass
class ContractRun:
    accepted: bool
    value: dict | None
    attempts: list[Attempt]


def run_contract(
    provider: LLMProvider,
    prompt: str,
    *,
    case_id: str,
    schema: type[BaseModel] = Invoice,
    policy: RetryPolicy | None = None,
) -> ContractRun:
    policy = policy or RetryPolicy()
    attempts = []
    request = prompt
    for ordinal in range(policy.max_attempts):
        try:
            response = provider.complete(request, case_id=case_id, attempt=ordinal)
        except ProviderError as exc:
            validation = Validation(False, "provider_error", errors=[str(exc)])
            attempts.append(Attempt(ordinal + 1, request, None, validation))
            break
        validation = validate_response(response, schema)
        attempts.append(Attempt(ordinal + 1, request, response, validation))
        if validation.accepted:
            return ContractRun(True, validation.value, attempts)
        if validation.reason not in policy.retry_reasons:
            break
        request = (
            prompt
            + "\nReturn one complete JSON object matching the required schema. "
            + "Previous response was rejected: "
            + validation.reason
            + "."
        )
    return ContractRun(False, None, attempts)
