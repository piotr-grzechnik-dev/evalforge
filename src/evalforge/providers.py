"""A minimal synchronous provider protocol and local fixture implementation."""

import json
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Usage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cached_input_tokens: int = Field(default=0, ge=0)
    source: Literal["fixture", "provider_reported", "estimated"] = "provider_reported"

    @model_validator(mode="after")
    def cache_within_input(self):
        if self.cached_input_tokens > self.input_tokens:
            raise ValueError("Cached input cannot exceed total input")
        return self


class Response(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str
    finish_reason: Literal["stop", "length", "content_filter", "error"]
    usage: Usage | None = None


class ProviderError(RuntimeError):
    """A provider failed before returning a response."""


class LLMProvider(Protocol):
    name: str
    model: str

    def complete(self, prompt: str, *, case_id: str, attempt: int) -> Response: ...


class MockProvider:
    """Select an explicit response by case ID and zero-based attempt number.

    Exhausted fixtures raise an error instead of repeating an answer silently.
    Usage is always labelled fixture evidence, never actual model consumption.
    """

    def __init__(self, fixtures: str | Path | dict, *, model="fixture-v1", name="mock"):
        raw = (
            json.loads(Path(fixtures).read_text())
            if isinstance(fixtures, (str, Path))
            else fixtures
        )
        if not isinstance(raw, dict) or not raw:
            raise ValueError("Fixtures must be a non-empty object keyed by case ID")
        self.fixtures = {}
        for case, responses in raw.items():
            if not isinstance(case, str) or not isinstance(responses, list) or not responses:
                raise ValueError("Each fixture requires a string ID and a non-empty response list")
            self.fixtures[case] = [Response.model_validate(row) for row in responses]
        self.name, self.model, self.calls = name, model, []

    def complete(self, prompt: str, *, case_id: str, attempt: int) -> Response:
        self.calls.append({"case_id": case_id, "attempt": attempt, "prompt": prompt})
        if case_id not in self.fixtures or not 0 <= attempt < len(self.fixtures[case_id]):
            raise ProviderError(f"Fixture unavailable: {case_id}, attempt {attempt + 1}")
        response = self.fixtures[case_id][attempt].model_copy(deep=True)
        if response.usage:
            response.usage.source = "fixture"
        return response


class OpenAIProvider:
    """Extension stub. No network implementation, SDK, credentials or automatic fallback."""

    name = "openai"

    def __init__(self, model: str):
        self.model = model

    def complete(self, prompt: str, *, case_id: str, attempt: int) -> Response:
        raise NotImplementedError("Network adapter is intentionally not implemented")


class AnthropicProvider(OpenAIProvider):
    """Extension stub with the same normalized response contract."""

    name = "anthropic"
