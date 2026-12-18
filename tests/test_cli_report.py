import json
from pathlib import Path

from evalforge.cli import main
from evalforge.providers import MockProvider
from evalforge.report import write_report
from evalforge.telemetry import evaluate
from evalforge.vectors import VectorSuite

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_required_cli_example(tmp_path, capsys):
    assert (
        main(["run", str(EXAMPLES / "vectors.yaml"), "--provider", "mock", "--out", str(tmp_path)])
        == 0
    )
    assert "10/10" in capsys.readouterr().out
    assert (tmp_path / "report.html").is_file()
    assert json.loads((tmp_path / "results.json").read_text())["passed"] == 10


def test_compare_and_regression_exit(tmp_path, capsys):
    args = ["compare", str(EXAMPLES / "a.yaml"), str(EXAMPLES / "b.yaml"), "--out", str(tmp_path)]
    assert main(args) == 0
    assert "regressed" in capsys.readouterr().out
    assert main([*args, "--fail-on-regression"]) == 1


def test_render_saved_report(tmp_path):
    assert (
        main(["report", str(EXAMPLES / "example_run.json"), "--out", str(tmp_path / "report.html")])
        == 0
    )


def test_missing_file_error(tmp_path, capsys):
    assert main(["run", str(tmp_path / "missing.yaml")]) == 2
    assert "error" in capsys.readouterr().err


def test_invalid_saved_report(tmp_path):
    source = tmp_path / "bad.json"
    source.write_text('{"kind":"unknown"}')
    assert main(["report", str(source), "--out", str(tmp_path / "out.html")]) == 2


def test_report_escapes_text(tmp_path, invoice, reply):
    title = '<script>alert("unsafe")</script>'
    suite = VectorSuite(name=title, vectors=[{"id": "a", "input": "x", "expected": invoice}])
    result = evaluate(suite, MockProvider({"a": [reply]}))
    html = write_report(result, tmp_path / "report.html").read_text()
    assert title not in html
    assert "&lt;script&gt;" in html
    assert "unknown" in html and "fixture" in html


def test_compare_rejects_different_datasets(tmp_path):
    original = json.loads((EXAMPLES / "vectors.yaml").read_text())
    original["vectors"][0]["input"] += " changed"
    (tmp_path / "changed.json").write_text(json.dumps(original))
    config = {"vectors": "changed.json", "fixtures": str(EXAMPLES / "responses_b.json")}
    (tmp_path / "b.json").write_text(json.dumps(config))
    assert (
        main(
            [
                "compare",
                str(EXAMPLES / "a.yaml"),
                str(tmp_path / "b.json"),
                "--out",
                str(tmp_path / "out"),
            ]
        )
        == 2
    )
