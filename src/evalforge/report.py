"""Self-contained, escaped HTML reports without JavaScript or remote assets."""

from decimal import Decimal
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined


def write_report(result: dict, output: str | Path) -> Path:
    if not isinstance(result, dict) or result.get("kind") not in {"evaluation", "comparison"}:
        raise ValueError("Report kind must be evaluation or comparison")
    env = Environment(
        loader=FileSystemLoader(Path(__file__).with_name("templates")),
        autoescape=True,
        undefined=StrictUndefined,
    )
    env.filters["usd"] = lambda value: "unknown" if value is None else f"${Decimal(value):.8f}"
    env.filters["ms"] = lambda value: "unknown" if value is None else f"{value:.3f} ms"
    runs = [result["a"], result["b"]] if result["kind"] == "comparison" else [result]
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    html = env.get_template("report.html").render(result=result, runs=runs)
    output.write_text(html, encoding="utf-8")
    return output
