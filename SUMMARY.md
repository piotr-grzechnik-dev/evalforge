# Build log

This project starts from an empty directory. Implementation is independent, with
local deterministic fixtures and no network model calls. Milestones are executed
in order; an incomplete gate prevents starting the next milestone.

## M1: Providers and contracts

Date: **2026-12-17**. Status: **implementation prepared, verification blocked**.

Prepared:

- A synchronous provider protocol, a file-backed deterministic MockProvider,
  explicit fixture exhaustion and usage provenance.
- Optional provider extension stubs without network implementations.
- A strict invoice schema, duplicate-key/non-finite JSON rejection and mandatory
  successful completion. Truncated responses are invalid even if their text is
  independently valid JSON.
- Bounded retry/reject policy with explicit reasons and attempt history.
- Unit tests for valid/invalid output, strict completion, retry limits, fixtures
  and usage metadata. English source, MIT license and package configuration.

Checks so far:

- Ruff check: **passed** using the already installed development tool.
- Python 3.11 syntax parsing: **passed**.
- pytest: **not run**, required packages are not installed in this project's
  virtual environment. No passing test result is claimed.
- Package installation from the agent environment failed. The owner was asked
  to install pydantic, Jinja2, pytest, Ruff and setuptools into `.venv` using the
  local terminal. No model/API requests were attempted.

M1 gate remains **pending**. M2, M3 and M4 have not started. The next project
must wait until this project's four milestones are completed.

### M1 verification completed

**2026-12-17 20:40 UTC:** dependencies are installed. `pytest -q`: **28 passed
in 0.24 s**. `ruff check .`: **passed**. Environment: Python 3.14.8,
pydantic 2.14.4, Jinja2 3.1.6, pytest 9.2.0. No network model calls.
The earlier dependency blocker is resolved. **M1 gate passed; M2 may begin.**

## M2: Golden vectors and matchers

Completed **2026-12-17 20:42 UTC**. `pytest -q`: **48 passed in 0.09 s**;
`ruff check .`: **passed**.

Added validated suites with unique IDs, a synchronous runner, per-attempt
outcomes and exact, recursive fields-subset and numeric-tolerance matchers.
Contract validity is independent of semantic correctness. A valid schema can
still fail a golden vector; an invalid contract cannot pass an empty subset.
Tests include a 10/10 run, malformed schemas, duplicate IDs, nested values,
boolean/number distinction and continuation after a rejected vector.

Format decision: files use JSON syntax, also a valid YAML 1.2 subset, including
files named `.yaml`. General YAML features are rejected with an explicit error.
This preserves the requested dependency boundary without an ad hoc YAML parser.
Numeric tolerance is absolute + relative × abs(expected); arrays preserve shape
and order. **M2 gate passed; M3 may begin.**

## M3: Telemetry and comparison

Completed **2026-12-17 20:45 UTC**. `pytest -q`: **61 passed in 0.10 s**;
`ruff check .`: **passed**.

Added per-call/pipeline wall-clock latency, descriptive p50/p95, reported/fixture/
estimated token provenance and configured USD-per-million accounting. Cached
tokens are included in input totals once, then priced separately. Missing usage
or cache pricing stays unknown; known subtotals are retained without disguising
unknown total cost as zero. Every retry is included in accounting.

A/B runs share a single suite and dataset hash. Reports include per-vector
regressions/improvements and B-minus-A quality, cost and latency differences.
Tests verify hand-calculated cache pricing, retry costs, unknown transport costs,
clock boundaries and matching inputs across configurations.

Limits: character-count estimates are not tokenizer output. Mock timings measure
local fixture execution, not hosted model performance. Configured costs are
modelled amounts, not invoices. **M3 gate passed; M4 may begin.**

## M4: CLI, reports, examples and publication files

Completed **2026-12-17 20:49 UTC**. **M4 gate passed.**

- Self-contained escaped Jinja2 HTML reports for evaluations and comparisons.
- CLI run/compare/report commands with documented exit codes and regression gate.
- Ten fictional invoice vectors, two fixture configurations, illustrative rates,
  committed JSON/HTML example reports and an actual browser screenshot.
- English README with installation, interpretation, extension points and limits.
- `pytest -q`: **68 passed in 0.19 s** in the project environment.
- `ruff check .` and `git diff --check`: **passed**.
- Fresh macOS virtual environment, standard build isolation and editable install
  using original locally cached dependency wheels: **passed**. No packages were
  downloaded by the agent. Tests in that environment with the source-path
  shortcut disabled: **68 passed in 0.58 s**. Ruff also passed.
- Installed `evalforge run examples/vectors.yaml --provider mock`: **10/10**,
  JSON and HTML generated. Comparison fixture: A **10/10**, B **8/10**.
- Python 3.11 syntax parsing passed; runtime tests used Python 3.14.8 only.
- Browser-rendered report visually reviewed. Local file navigation and serving
  were restricted, so the exact generated HTML was loaded into a blank browser
  document and captured. No external report assets or network model calls.
- Scoped scan of source, tests, examples and documentation found no legacy
  project references, private filesystem paths or secret-like API key strings.

All four milestones are complete. Remaining limits are explicit: general YAML
is unsupported; service adapters are stubs; fixture usage is illustrative; mock
latencies are not model benchmarks. This is a local Git repository and release
archive, not a published GitHub repository. No remote was configured or pushed.

## Release preparation, 2026-12-18

- Added GitHub Actions CI for Python 3.11 and 3.12 on Ubuntu, with editable
  installation, pytest and Ruff. Added Ruff to the development extra.
- Added the CI badge, project rationale, author link placeholder and release
  changelog. Standardized MIT wording and local-file ignore rules.
- Re-ran the exact CI install/test/lint commands locally: editable install
  passed, **68 tests passed** in 0.26 seconds, Ruff passed.
- Local runtime: macOS, Python 3.14.8, pytest 9.2.0, Ruff 0.17.8. Installation
  used the existing environment and cached build wheel with networking disabled.
  Python 3.11/3.12 and hosted CI runs remain to be verified on GitHub.
- CI YAML parsed successfully with Ruby Psych; triggers, permissions, matrix
  and run commands were checked. No application, fixture or test logic changed.
- Publication scan: zero matches for excluded project references, private
  absolute paths, common credential formats, private keys or credentials in URLs.
  Scope: 33 UTF-8 files among 34 tracked/new deliverables, excluding ignored
  dependencies, caches and Git metadata. This is a scoped scan, not a guarantee
  that every possible secret format can be recognized.
- Replace `piotr-grzechnik-dev` and `https://github.com/piotr-grzechnik-dev` before publishing. No repository
  was pushed and no hosted CI result is claimed.

Recorded at: 2026-12-18T05:49:35+00:00.
