import json

import pytest
from pydantic import ValidationError

from evalforge.contracts import RetryPolicy, run_contract, validate_response
from evalforge.providers import MockProvider, ProviderError, Response, Usage


def test_accept_valid_reply(reply, invoice):
    result = run_contract(MockProvider({"a": [reply]}), "Extract", case_id="a")
    assert result.accepted and result.value == invoice


@pytest.mark.parametrize("reason", ["length", "content_filter", "error"])
def test_strict_completion_even_when_json_is_valid(reply, reason):
    reply["finish_reason"] = reason
    result = run_contract(MockProvider({"a": [reply]}), "Extract", case_id="a")
    assert not result.accepted and result.value is None


@pytest.mark.parametrize(
    "payload",
    ['{"total":', "```json\n{}\n```", '{"x":1,"x":2}', '{"x":NaN}', '{"x":Infinity}', "plain text"],
)
def test_invalid_json_rejected(payload):
    result = validate_response(Response(text=payload, finish_reason="stop"))
    assert not result.accepted and result.reason == "json"


@pytest.mark.parametrize(
    "change",
    [
        {"currency": "pln"},
        {"total": 999.0},
        {"net": "100"},
        {"seller": ""},
        {"net": -1.0},
        {"extra": 1},
        {"due_date": "2026-02-30"},
    ],
)
def test_schema_rejected(invoice, change):
    result = validate_response(
        Response(text=json.dumps({**invoice, **change}), finish_reason="stop")
    )
    assert not result.accepted and result.reason == "schema"


def test_missing_field_rejected(invoice):
    invoice.pop("seller")
    assert not validate_response(Response(text=json.dumps(invoice), finish_reason="stop")).accepted


def test_retry_then_accept(reply):
    mock = MockProvider({"a": [{"text": "{", "finish_reason": "length"}, reply]})
    result = run_contract(mock, "Extract", case_id="a", policy=RetryPolicy(max_attempts=2))
    assert result.accepted and len(result.attempts) == 2
    assert "truncated" in mock.calls[1]["prompt"]


def test_retry_limit():
    mock = MockProvider({"a": [{"text": "bad", "finish_reason": "stop"}] * 4})
    result = run_contract(mock, "Extract", case_id="a", policy=RetryPolicy(max_attempts=3))
    assert not result.accepted and len(mock.calls) == 3


def test_policy_can_reject_without_retry(reply):
    reply["finish_reason"] = "length"
    mock = MockProvider({"a": [reply]})
    result = run_contract(
        mock, "Extract", case_id="a", policy=RetryPolicy(max_attempts=2, retry_reasons=())
    )
    assert len(result.attempts) == 1


def test_missing_fixture_is_not_retried():
    mock = MockProvider({"a": [{"text": "{}", "finish_reason": "stop"}]})
    result = run_contract(mock, "Extract", case_id="absent", policy=RetryPolicy(max_attempts=3))
    assert result.attempts[0].validation.reason == "provider_error"
    assert len(mock.calls) == 1


def test_fixture_file_and_usage_source(tmp_path, reply):
    reply["usage"] = {"input_tokens": 30, "output_tokens": 15, "cached_input_tokens": 10}
    path = tmp_path / "fixtures.json"
    path.write_text(json.dumps({"a": [reply]}))
    mock = MockProvider(path)
    response = mock.complete("Extract", case_id="a", attempt=0)
    assert response.usage.source == "fixture"
    response.usage.input_tokens = 999
    assert mock.complete("Extract", case_id="a", attempt=0).usage.input_tokens == 30


def test_exhausted_fixture(reply):
    with pytest.raises(ProviderError):
        MockProvider({"a": [reply]}).complete("Extract", case_id="a", attempt=1)


@pytest.mark.parametrize(
    "args",
    [
        {"input_tokens": -1, "output_tokens": 0},
        {"input_tokens": 1, "output_tokens": 0, "cached_input_tokens": 2},
        {"input_tokens": True, "output_tokens": 0},
    ],
)
def test_bad_token_counts(args):
    with pytest.raises(ValidationError):
        Usage(**args)


def test_bad_retry_policy():
    with pytest.raises(ValidationError):
        RetryPolicy(max_attempts=9)
    with pytest.raises(ValidationError):
        RetryPolicy(retry_reasons=("provider_error",))
