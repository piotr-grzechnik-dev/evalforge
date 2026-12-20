# evalforge

[![CI](https://github.com/piotr-grzechnik-dev/evalforge/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/piotr-grzechnik-dev/evalforge/actions/workflows/ci.yml)

**Small, inspectable evaluations for structured LLM output.**

Golden vectors establish what a pipeline should return. Pydantic contracts check
whether its output is usable. Telemetry accounts for every attempt, including
retries. A/B comparisons expose improvements, regressions and cost differences
on the same inputs.

The included invoice extraction example runs entirely on local response fixtures.
It requires no API key, account or network connection.

![Evaluation report preview](examples/report-preview.png)

[Example evaluation](examples/example_run.html) ·
[Example comparison](examples/example_comparison.html) · [Build log](SUMMARY.md)

## Why this exists

A plausible answer is not enough to establish that an LLM pipeline works.
Evalforge keeps output contracts, semantic expectations and the cost of retries
visible together, using small examples that can run entirely offline.

## Install

Python 3.11 or newer. Tested on macOS with Python 3.14.8.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
pytest -q
ruff check .
```

Runtime dependencies are Pydantic and Jinja2. Pytest and Ruff are included in
the `dev` extra.

## Run with Docker

From the repository root, on a machine with Docker and BuildKit:

```bash
docker build -t evalforge:local .
mkdir -p out && docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD/out:/out" evalforge:local run examples/vectors.yaml --provider mock --out /out
```

Open `out/report.html`; `out/results.json` contains the same evaluation data.
The included inputs and responses are fictional. No provider key is needed.
Building downloads Python and dependencies; the mock evaluation needs no network.
`--out` is a directory for `run`, not an HTML filename.

The equivalent one-shot Compose demo uses the image built above:

```bash
mkdir -p out && LOCAL_UID="$(id -u)" LOCAL_GID="$(id -g)" docker compose run --rm demo
```

Create `out` first: Compose intentionally refuses to create the bind source.
Use an ordinary non-root host account. Passing its UID/GID avoids Linux permission
errors; without an override the image and Compose use UID/GID 10001. Compose
disables the runtime network, makes the root filesystem read-only, provides a
temporary `/tmp` and writes only the report outputs to the host mount. This is a
CLI job that exits after completion, not a web server. Compose does not restart it.

For your own dataset, mount a directory read-only and keep output separate:

```bash
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD/my-data:/input:ro" -v "$PWD/out:/out" evalforge:local run /input/vectors.yaml --provider mock --out /out
```

The existing `my-data` directory must contain the vector file and its referenced
mock response fixtures. Other CLI commands, including `compare` and `report`,
work through the same entrypoint. Write their results under `/out` too.

The CI `docker` job builds the image, runs this Compose demo and checks a real HTML
report plus `10/10` in the generated JSON. Image execution has not been verified
in the local offline development environment; the first hosted CI run after
publication supplies that evidence. No image is published to a registry.

See the [Polish Docker walkthrough](docs/DOCKER_LEKCJA.md) and the
[independent January exercise](docs/ZADANIE_STYCZEN.md).

## Quickstart

```bash
evalforge run examples/vectors.yaml --provider mock
```

This prints `Golden vectors: 10/10` and writes `results/run/results.json` and
`results/run/report.html`. Open the HTML file directly in your browser.
Costs remain `unknown` until you supply rates:

```bash
evalforge run examples/vectors.yaml --provider mock --pricing examples/pricing.json
evalforge compare examples/a.yaml examples/b.yaml
evalforge report results/compare/results.json --out results/comparison.html
```

Configuration A passes **10/10**; B passes **8/10**. B deliberately includes a
semantically incorrect seller, two truncated responses and one repaired JSON
response. All attempts appear in telemetry. Example rates are fictional USD
prices per million tokens, not current prices of any service.

Use `--fail-on-regression` on `compare` for a quality gate. Exit codes: `0` for
a successful command, `1` for failed vectors or an enabled regression gate,
`2` for invalid input/configuration. A comparison without the gate returns `0`
even when it reports regressions. Use `evalforge --help` and subcommand help.

## Data format

**All configuration and vector files use JSON syntax.** Files named `.yaml`
contain the JSON subset of YAML 1.2. General YAML syntax, anchors and tags are not
supported. This avoids adding a YAML dependency or maintaining a partial parser.

```json
{
  "name": "Invoice extraction",
  "fixtures": "responses_a.json",
  "vectors": [{
    "id": "example-01",
    "input": "Invoice text goes here",
    "expected": {"seller": "Example Studio"},
    "matcher": {"type": "fields-subset"}
  }]
}
```

The default contract requires `seller`, `invoice_number`, `currency`, `net`,
`tax`, `total`, and an ISO `due_date`. Amounts must be nonnegative and total must
equal net plus tax within 0.01. Unknown fields, duplicate JSON keys, non-finite
numbers and invalid types are rejected. This illustrative schema does not model
credit notes or jurisdiction-specific invoicing rules.

Matchers:

| Matcher | Meaning |
| --- | --- |
| `exact` | Same object keys, array order and values. Booleans are not numbers. |
| `fields-subset` | Recursively check expected object fields; allow additional fields. Arrays retain their length and order. |
| `numeric-tolerance` | Exact structure with numeric error at most `absolute + relative × abs(expected)`. |

A valid contract is necessary but does not establish semantic correctness.
Conversely, an invalid contract cannot pass a permissive matcher.

## Completion and retries

Only `finish_reason="stop"` is complete. Truncation invalidates a response even
when its text happens to parse. The default CLI run makes one attempt. Set
`--max-attempts 2` to permit repair of configured validation failures. The limit
is five attempts; provider failures are recorded and rejected without automatic
retry. Fixtures explicitly enumerate responses per attempt and never silently
repeat their final response.

## Telemetry you can interpret

- `fixture`, `provider_reported` and `estimated` usage are distinct. Fixture
  tokens are supplied test values, not actual paid consumption.
- Missing token usage or applicable prices produce unknown total cost. A known
  subtotal remains available; unknown amounts are not converted to zero.
- Cached input tokens are a subset of input tokens, not additional input.
- Optional `--estimate-tokens` uses characters divided by four, rounded up.
  This is a rough estimate, not model tokenizer output.
- Costs include failed validation and retries when usage is available. Configured
  prices yield modelled amounts, not invoices.
- Per-call and pipeline latency use a monotonic wall clock. Local mock timings
  measure fixture execution, not hosted model speed. p50/p95 are descriptive
  sample statistics. A/B runs are sequential, not a controlled latency benchmark.

## Python extension points

Implement the synchronous `LLMProvider` protocol with `name`, `model`, and
`complete(prompt, *, case_id, attempt) -> Response`. Supply genuine finish and
usage metadata. Raise `ProviderError` for a failed call. `run_contract` accepts a
custom Pydantic schema; `evaluate` and `compare` compose the included invoice
runner. The CLI currently supports mock providers and the invoice contract only.
OpenAI and Anthropic classes are explicit, non-networked extension stubs and
raise `NotImplementedError`; they are not functioning service integrations.

See the small modules under `src/evalforge` and tests for runnable API examples.

## Design decisions

- Explicit contracts and semantic matchers serve different purposes.
- A single shared vector suite and its hash make A/B inputs auditable.
- Synchronous calls keep attempt order and accounting easy to inspect.
- JSON artifacts are portable; no database, plugin registry or web server.
- HTML is self-contained, escapes untrusted content and has no JavaScript or
  remote assets. Do not publish reports containing confidential inputs.
- No real API calls run in tests or examples. All sample businesses are fictional.

Regenerate the example JSON/HTML artifacts with:

```bash
python examples/build_examples.py
```

Fixture outcomes are deterministic. Measured latency values vary between runs;
the committed screenshot captures one actual report rendering.

## License

[MIT](LICENSE), copyright © 2026 Piotr Grzechnik.

## About the author

**Piotr Grzechnik, AI Solutions Architect.**

[LinkedIn](https://github.com/piotr-grzechnik-dev)
