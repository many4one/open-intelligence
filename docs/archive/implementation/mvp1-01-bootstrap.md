# MVP1-01 bootstrap compliance report

## Review basis and prerequisite assessment

Reviewed remote `main` at `162e0558baf8abaa37090b2877dccf21a41a21bc`, the
architecture overview/roadmap, all three MVP1 documents, and relevant accepted
ADRs, particularly ADR-001/004, ADR-030/032, ADR-049/050 and ADR-055/056.
The repository previously contained documentation and no application project.

The architecture explicitly leaves languages, frameworks, databases, schemas,
models and runtimes unselected. Python is specified by the MVP1-01 task;
CPython 3.12, uv, its build backend, pytest and standard-library operational
configuration/logging are bounded implementation choices for this bootstrap,
not technology choices attributed to an existing ADR.

[The MVP1 prerequisite section](../../mvp1/README.md#before-the-first-implementation-increment)
still records A/B/C as Proposed and requires bounded analytical
producer/consumer contracts and concrete demonstration acceptance context.
D/E/F are Accepted only within their stated MVP1 scope. These prerequisites
remain unresolved and were reported before implementation. This task's explicit
bootstrap authorization is applied only to packaging, startup, operational
configuration/logging and tests. It does not approve A/B/C or establish readiness
for the first analytical increment. None of those proposed responsibilities is
used here; no analytical fixtures or deterministic AI adapter are introduced.

No critical architectural contradiction was found within this restricted
bootstrap scope. The wider architecture's open questions and readiness review
remain open. Existing architecture and MVP1 records are unchanged.

## Compliance

| Constraint | Bootstrap behavior |
| --- | --- |
| Core/data/analysis separation; ADR-001/004 | Separate documented packages; no analytical logic or General Intelligence in Core. Startup is application wiring outside these packages. |
| ADR-030 dependency/output contracts | No executable Analysis Step or consuming workflow exists, so no provisional analytical contract is invented or bypassed. |
| ADR-032 execution versus completeness | Exit 0 means only application startup. No Run outcome, analytical completion, evidential support, review or truth state is emitted. |
| ADR-049 scoped evaluation | Tests cover this installed bootstrap and operational configuration only. They establish no Pack, model or end-to-end analytical quality. |
| ADR-050 change-based reassessment | This is the initial bootstrap evidence; no prior quality claim is inherited. Future changes must assess relevant regression coverage and prior-result applicability. |
| ADR-055 independent local operation | Standard-library runtime; no external AI, database, cloud, registry, account or paid service. Initial dependency installation can require package access. |
| ADR-056 restricted diagnostics | Local stderr JSON for a static startup event. No environment dump, source content, prompt, credential collection, file logging or remote telemetry. Operational logs do not implement mandatory future analytical Provenance. |
| MVP1-D/E/F | Their demonstration, assessment and consumption semantics are preserved; no demonstration or knowledge admission is implemented or claimed. |

## Changed files

- `.gitignore`, `.python-version`, `pyproject.toml`, `uv.lock`: supported
  interpreter, package/build metadata, exact development resolution and local
  artifact exclusions.
- `src/open_intelligence/__init__.py`, `__main__.py`, `cli.py`, `config.py`,
  `logging.py`: package, executable startup, validated settings and diagnostics.
- `src/open_intelligence/{core,data,analysis}/__init__.py`: documented boundaries.
- `tests/test_smoke.py`: subprocess smoke tests of the installed application.
- `DEVELOPMENT.md`, this report, and a developer-guide link in the root README:
  installation, execution, testing, scope and compliance.

## Verification and limitations

See [the developer guide](../DEVELOPMENT-2026-10-25.md) for reproducible commands.
Completed on Linux with CPython 3.12.14 and uv 0.12.19:

| Command/check | Result |
| --- | --- |
| `uv sync --locked` | Installed project and exact development dependencies. |
| `uv run --locked open-intelligence` | Exit 0, expected stdout and JSON diagnostic. |
| `uv run --locked python -m open_intelligence` | Exit 0, expected stdout and JSON diagnostic. |
| `uv run --locked pytest -q` | 5 passed. |
| `uv build` | Source distribution and wheel built successfully. |
| `uv pip install --offline --python work/wheel-venv/bin/python --no-deps dist/open_intelligence-0.1.0-py3-none-any.whl` | Installed wheel in a separate empty virtual environment; both entry points executed from outside the project root; metadata confirms no runtime dependencies. |
| `UV_PROJECT_ENVIRONMENT=work/clean-venv uv sync --locked --offline --no-editable` | Fresh non-editable environment installed from cached dependencies without network. |
| `UV_PROJECT_ENVIRONMENT=work/clean-venv uv run --locked --offline --no-editable pytest -q` | 5 passed in the fresh environment. |
| `git diff --check` | No whitespace errors. |
| `git diff --exit-code 162e0558baf8abaa37090b2877dccf21a41a21bc -- docs/architecture docs/mvp1` | Existing architecture and MVP1 documents unchanged. |

`UV_CACHE_DIR` was set to a writable task-local cache and Python downloads were
disabled. The cache was excluded from distributions (inspected source archive);
the backend emits a precautionary warning when the cache is inside the project.
Runtime operation and tests have no service dependencies. Configuration changes
or packaging/toolchain upgrades require fresh checks appropriate to those changes.

No ingestion, persistent data, Claim/Evidence objects, Pack, model integration,
Runtime, analytical Provenance, evaluation framework or analytical workflow is
implemented. A/B/C disposition and the bounded mandate/contracts/fixture
conditions must be addressed before implementing responsibilities that need
them. Other operating systems and Python versions are unverified. No CI service
is configured. MVP1-02 is outside this change; nothing is merged into `main`.
