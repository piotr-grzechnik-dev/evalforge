import json

import pytest
from pydantic import ValidationError

from evalforge.providers import MockProvider
from evalforge.vectors import Matcher, VectorSuite, load_vectors, match_output, run_vectors


def suite(invoice, count=1):
    return VectorSuite(
        name="Examples",
        vectors=[
            {"id": f"case-{i}", "input": "Extract the invoice", "expected": invoice}
            for i in range(count)
        ],
    )


def test_ten_out_of_ten(invoice, reply):
    mock = MockProvider({f"case-{i}": [reply] for i in range(10)})
    result = run_vectors(suite(invoice, 10), mock)
    assert result["passed"] == result["total"] == 10
    assert len(mock.calls) == 10


def test_valid_contract_can_fail_golden(invoice, reply):
    expected = {**invoice, "seller": "Different seller"}
    result = run_vectors(suite(expected), MockProvider({"case-0": [reply]}))
    assert result["contract_valid"] == 1 and result["passed"] == 0
    assert "$.seller" in result["results"][0]["differences"][0]


def test_invalid_contract_never_passes_subset(invoice):
    vectors = VectorSuite(
        name="Empty subset",
        vectors=[
            {"id": "a", "input": "Extract", "expected": {}, "matcher": {"type": "fields-subset"}}
        ],
    )
    result = run_vectors(vectors, MockProvider({"a": [{"text": "{}", "finish_reason": "stop"}]}))
    assert result["passed"] == 0


@pytest.mark.parametrize(
    "actual,expected", [({"a": 1}, {"a": 1}), ({"a": [1, "two"]}, {"a": [1, "two"]})]
)
def test_exact_match(actual, expected):
    assert match_output(actual, expected, Matcher()) == []


@pytest.mark.parametrize(
    "actual,expected",
    [
        ({"a": True}, {"a": 1}),
        ({"a": "1"}, {"a": 1}),
        ({"a": 1, "b": 2}, {"a": 1}),
        ({}, {"a": None}),
        ({"a": [1, 2]}, {"a": [1]}),
        ({"a": float("inf")}, {"a": 1}),
    ],
)
def test_exact_mismatches(actual, expected):
    assert match_output(actual, expected, Matcher())


def test_nested_subset():
    assert not match_output(
        {"a": {"x": 1, "y": 2}, "b": 3}, {"a": {"x": 1}}, Matcher(type="fields-subset")
    )


@pytest.mark.parametrize("actual,passes", [(100.1, True), (100.4, False)])
def test_numeric_tolerance(actual, passes):
    errors = match_output(
        {"price": actual, "label": "x"},
        {"price": 100, "label": "x"},
        Matcher(type="numeric-tolerance", absolute=0.1, relative=0.001),
    )
    assert (not errors) == passes


def test_numeric_tolerance_does_not_ignore_text():
    assert match_output(
        {"x": "bad"}, {"x": "good"}, Matcher(type="numeric-tolerance", absolute=100.0)
    )


def test_load_json_subset_yaml(tmp_path, invoice):
    path = tmp_path / "vectors.yaml"
    path.write_text(suite(invoice).model_dump_json())
    assert load_vectors(path).vectors[0].expected == invoice


def test_general_yaml_error_explains_format(tmp_path):
    path = tmp_path / "vectors.yaml"
    path.write_text("name: unsupported YAML\n")
    with pytest.raises(ValueError, match="JSON syntax"):
        load_vectors(path)


def test_duplicate_ids_rejected(invoice):
    with pytest.raises(ValidationError, match="unique"):
        VectorSuite(name="Bad", vectors=[{"id": "same", "input": "x", "expected": invoice}] * 2)


def test_duplicate_json_keys_rejected(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text('{"name":"a","name":"b","vectors":[]}')
    with pytest.raises(ValueError):
        load_vectors(path)


def test_schema_error_does_not_hide_following_vector(invoice, reply):
    result = run_vectors(
        suite(invoice, 2),
        MockProvider(
            {
                "case-0": [{"text": json.dumps({"seller": "x"}), "finish_reason": "stop"}],
                "case-1": [reply],
            }
        ),
    )
    assert result["passed"] == 1 and result["total"] == 2
