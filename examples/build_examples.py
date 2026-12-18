"""Build fictional invoice fixtures and reproducible evaluation examples."""

import copy
import json
from pathlib import Path

from evalforge.compare import compare
from evalforge.contracts import RetryPolicy
from evalforge.providers import MockProvider
from evalforge.report import write_report
from evalforge.telemetry import Pricing, evaluate
from evalforge.vectors import load_vectors


def main():
    root = Path(__file__).resolve().parent
    vectors, a, b = [], {}, {}
    names = [
        "Example Studio",
        "Sample Bakery",
        "Fictional Design",
        "Demo Services",
        "Illustrative Books",
        "Sample Repairs",
        "Example Catering",
        "Demo Workshops",
        "Fictional Print",
        "Sample Ceramics",
    ]
    for i, seller in enumerate(names, 1):
        ident = f"invoice-{i:02}"
        net, tax = round(80 + i * 19.25, 2), round((80 + i * 19.25) * 0.23, 2)
        invoice = {
            "seller": seller,
            "invoice_number": f"DEMO-{i:03}",
            "currency": "PLN" if i % 3 else "EUR",
            "net": net,
            "tax": tax,
            "total": round(net + tax, 2),
            "due_date": f"2026-02-{10 + i:02}",
        }
        prompt = (
            f"Extract this fictional invoice into the invoice JSON schema.\n"
            f"Seller: {seller}\nDocument: {invoice['invoice_number']}\n"
            f"Net: {net:.2f} {invoice['currency']}\nTax: {tax:.2f}\n"
            f"Total: {invoice['total']:.2f}\nPayment due: {invoice['due_date']}"
        )
        matcher = {"type": "exact"}
        expected = dict(invoice)
        if i in (3, 6):
            matcher = {"type": "fields-subset"}
            expected = {key: invoice[key] for key in ("seller", "total", "due_date")}
        if i == 9:
            matcher = {"type": "numeric-tolerance", "absolute": 0.01, "relative": 0.0}
        vectors.append({"id": ident, "input": prompt, "expected": expected, "matcher": matcher})
        response = {
            "text": json.dumps(invoice),
            "finish_reason": "stop",
            "usage": {"input_tokens": 90 + i, "output_tokens": 55 + i, "source": "fixture"},
        }
        a[ident] = [response]
        b[ident] = [copy.deepcopy(response)]
        if i == 4:
            b[ident][0]["text"] = json.dumps({**invoice, "seller": "Incorrect extraction"})
        if i == 7:
            b[ident] = [{**copy.deepcopy(response), "finish_reason": "length"}] * 2
        if i == 9:
            b[ident].insert(0, {**copy.deepcopy(response), "text": "{invalid"})
    files = {
        "vectors.yaml": {
            "name": "Invoice extraction / quality study",
            "fixtures": "responses_a.json",
            "vectors": vectors,
        },
        "responses_a.json": a,
        "responses_b.json": b,
        "pricing.json": {"input_per_million": 1.0, "output_per_million": 4.0},
    }
    for label, rate in (("a", 1.0), ("b", 0.5)):
        files[f"{label}.yaml"] = {
            "provider": "mock",
            "model": f"fixture-{label}",
            "vectors": "vectors.yaml",
            "fixtures": f"responses_{label}.json",
            "retry": {"max_attempts": 2},
            "pricing": {"input_per_million": rate, "output_per_million": rate * 4},
        }
    for name, value in files.items():
        (root / name).write_text(json.dumps(value, indent=2) + "\n")
    suite = load_vectors(root / "vectors.yaml")
    result = evaluate(suite, MockProvider(a), pricing=Pricing(**files["pricing.json"]))
    comparison = compare(
        suite,
        MockProvider(a, model="fixture-a"),
        MockProvider(b, model="fixture-b"),
        pricing_a=Pricing(**files["a.yaml"]["pricing"]),
        pricing_b=Pricing(**files["b.yaml"]["pricing"]),
        policy_a=RetryPolicy(max_attempts=2),
        policy_b=RetryPolicy(max_attempts=2),
    )
    for name, value in (("example_run", result), ("example_comparison", comparison)):
        (root / f"{name}.json").write_text(json.dumps(value, indent=2) + "\n")
        write_report(value, root / f"{name}.html")
    print(
        f"Example: {result['passed']}/{result['total']}; "
        f"comparison B: {comparison['b']['passed']}/10"
    )


if __name__ == "__main__":
    main()
