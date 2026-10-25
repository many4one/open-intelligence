# Developing Open Intelligence MVP1

## Current development strategy

Follow [Investigation-Driven Development](docs/development/investigation-driven-development.md)
and the repository [Codex instructions](AGENTS.md). Significant implementation
work should advance a concrete investigative question or justified enabling
requirement, using the smallest compatible change to existing capabilities.
Accepted architecture, security boundaries and test coverage remain binding.

[Investigation 001](docs/investigations/INV-001-tether-devasini.md) is the current
research target. The bounded first-signature SEC role profile and its
[execution/validation report](docs/implementation/inv-001-01-sec-reported-role.md)
reuse original capture, Runtime, independent Core admission and original storage.
It is not general SEC ingestion or entity resolution. The original
MVP1 fixtures and increment-specific commands below remain technical validation
examples; they are not a completed SEC investigation or evidence of its usefulness.
MVP1-08 is now merged; historical increment statements describe their original
scope. Evaluate technical correctness and investigative usefulness separately.

The SEC commands require an explicit local `--source`, `--source-id`, expected
`--sha256` and `--byte-length`, plus `--actor`. Expected integrity values belong to
the caller's pre-execution mandate; the application does not read a research
reference. `analyze-sec` accepts paired `--store`/`--storage-operation` to retain
the original after a fulfilled Run. `read-stored-sec` uses the same version
bindings and storage arguments, without `--source`, to reprocess the original in
a new linked Run. Only original bytes/descriptive context persist, not Claims or
complete Run history. See the report for exact real-input commands and limits.
The [adversarial remediation record](docs/implementation/inv-001-01-remediation.md)
documents restriction carry-forward, the bounded affirmative occupation grammar,
exact `supports` Evidence contract and actual parser-version binding. Dates are
explicitly signature dates; equal event/signature dates are a supported-profile
restriction, not a general SEC validity requirement or a publication-date check.

Use `--role-scope first-two` with either SEC command to request the first two
corporate roles under the bounded joint-reporting profile; the default remains
`first`. The two-role mode has its own purpose binding. F1-only grants,
restrictions and retained originals do not silently authorize it. See the
[F2 implementation and execution report](docs/implementation/inv-001-02-sec-second-role.md)
for its supported designation/context, exact Evidence and reproduction commands.

Use `--role-scope first-two-and-purchase` for those roles plus one Item 3 reported
purchase. This is a separately purpose-bound, closed-context profile. F1/F2-only
authority and stored captures cannot authorize expansion. Source-derived share
count/class, purchase/agreement dates, successor qualification and par value
retain their exact meanings; no ownership percentage or control inference is
added. See the [F3 assessment/results](docs/implementation/inv-001-03-sec-reported-purchase.md)
and [production reproduction commands](docs/implementation/inv-001-03-execution/README.md).

The [IDD methodology study](docs/research/idd-methodology-study.md) evaluates the
strategy as an exploratory longitudinal case study, not a validated superior
method. Record its lightweight per-cycle observations, including missing data
and unsuccessful cycles. TDD, regression testing, BDD and acceptance testing
remain compatible; research recording must not delay necessary security fixes.

## Supported environment and installation

The initial supported environment is Linux with CPython **3.12.14** and
**uv 0.12.19**. Other Python 3.12 patch versions are permitted by the package
metadata but have not been verified. Other operating systems are untested.
Install that Python version and uv using their official distributions, then run
these commands from the repository root:

```sh
python3.12 --version
uv --version
uv sync --locked
```

`.python-version` selects the supported interpreter. `pyproject.toml` declares
the package, pinned build backend, console entry point and pytest development
dependency. Commit `uv.lock`: it records exact dependency versions and artifact
hashes. `uv sync --locked` checks that the lock agrees with the project and
synchronizes `.venv` without updating the resolution. The application pins `lxml==6.1.1` for LEI-CDF XSD validation; pytest and its
dependencies are development tools. The original synthetic profiles remain unchanged.

Initial setup may download Python and packages. No AI service, model, database,
account, container, GPU or paid infrastructure is needed. Once installed,
execution and tests require no network. To prevent automatic Python downloads
when provisioning an existing interpreter, set `UV_PYTHON_DOWNLOADS=never`.
In environments with a read-only home, set `UV_CACHE_DIR` to a writable directory,
such as `$PWD/work/uv-cache`, before running uv.

## Execute and test

```sh
uv run --locked open-intelligence
uv run --locked python -m open_intelligence
uv run --locked open-intelligence --version
uv run --locked pytest -q
```

Successful startup prints `Open Intelligence bootstrap ready.` to stdout and
one JSON diagnostic record to stderr, then exits 0. It performs no analysis.
Logs contain UTC timestamp, level, logger and message; there is no remote
telemetry or log file. Only the application's logger is configured.

The single setting is `OI_LOG_LEVEL`. Its default is `INFO`; accepted values
are `DEBUG`, `INFO`, `WARNING`, `ERROR` and `CRITICAL` (case-insensitive with
surrounding whitespace ignored). For example:

```sh
OI_LOG_LEVEL=WARNING uv run --locked open-intelligence
```

This suppresses the INFO startup diagnostic. Invalid or empty values produce a
configuration error on stderr and exit 2 before startup, without echoing the
supplied value. No `.env` file is loaded.

After installation, the following commands avoid uv resolution and download
checks entirely:

```sh
.venv/bin/open-intelligence
.venv/bin/python -m open_intelligence
.venv/bin/python -m pytest -q
```

The smoke tests invoke both installed entry points from outside the source tree
with `PYTHONPATH` removed. They check startup, JSON diagnostics, configuration,
invalid configuration and version output. They exercise no analytical behavior
and make no model-quality assertion.

## Deterministic foundation tests

```sh
uv run --locked pytest -q tests/test_foundation.py
```

These installed-package component tests exercise local byte capture, two explicit
fixture responses, independent Core admission and consumer-input eligibility.
They do not execute the first-analysis mandate as a Run, compare contradictions,
or invoke a model. The original two fixture files contain exactly the mandate's
single lines and final newlines. MVP1-05 extends the adapter to the explicit
bounded grammar below; unsupported inputs produce visible refusals. Pack, model and prompt
are explicitly inapplicable to this standalone test production.

Each boundary receives actual component/version and module-content digest,
operation identity, purpose and reconstructible configuration. Tests explicitly
supply actor/basis and exact component/operation/source-version grants through
`TestAuthorization`, plus source restrictions. Missing authority fails closed.
These trusted in-process fixtures do not authenticate a caller, implement Host
policy, or detect remote revocation. A caller must supply current grants and
restriction snapshots for each operation; earlier admission does not grant
continued use. Keep results and the source-reference snapshot together for
permitted inspection. The records are internal test artifacts, not an authorized
presentation or export API.

The [MVP1-02 implementation report](docs/implementation/mvp1-02-deterministic-foundation.md)
maps executed test functions to AC identifiers and lists the unimplemented
mandatory Run, policy, resource and assessment responsibilities. No runtime
dependency was added. Fixtures live in the repository; they are not bundled as
application runtime data.

## Deterministic Analysis Run

```sh
uv run --locked open-intelligence analyze-fixture --actor "your-local-operator-identity"
uv run --locked open-intelligence analyze-fixture --actor "your-local-operator-identity" --json
uv run --locked pytest -q tests/test_runtime.py
```

Supply the actual local operator identity. This command explicitly selects the
local GI fixture Pack under a named trusted local test grant; it does not
implement caller authentication. Both exact selected repository versions are required.
From another directory, pass `--fixture-root /path/to/open-intelligence`.
After installation `.venv/bin/open-intelligence analyze-fixture --actor ...`
executes without uv download checks. The default command still performs only
bootstrap startup; `--version` remains unchanged.

The baseline reports two attributed Claims (1998 and 2001), a potential
contradiction conditional on same-event meaning, and strict-consumer refusal.
Technical execution, mandate fulfillment, processing coverage, semantic support
and human review/acceptance are separate. Model/prompt are not applicable and
assessment/review are not performed. No founding year is selected as true.

Run/Step/Attempt history, actual grants/restrictions, component digests,
configuration, original bytes and resource consumption are inspectable with
`--json`, subject to current local permission. Mandatory records do not depend
on diagnostics. A fulfilled demonstration exits 0, an executed unfulfilled Run
exits 1, and missing CLI input/preflight refusal exits 2. Ctrl-C cancels execution
with attributable history. The supported deadline enforcement requires Linux
main-thread execution and an available POSIX timer.

See [the MVP1-03 report](docs/implementation/mvp1-03-deterministic-run.md) for
resource enforcement, exact AC-01–AC-18 evidence and the explicit partial and
unimplemented criteria. The foundation report remains historical component
scope; these complete Run tests do not establish real-model quality or a
production Host. No dependencies or packaging settings change.

## Reusable local components (MVP1-04)

```sh
uv run --locked open-intelligence analyze-fixture --actor "your-local-operator-identity" --pack founding-year
uv run --locked open-intelligence analyze-fixture --actor "your-local-operator-identity" --pack assertion-inventory --json
uv run --locked --offline pytest -q
```

These are the only accepted selection keys. Neither can name an import, download
code, register an extension, grant authority or declare Evaluation successful.
The inventory Pack uses the same bounded-grammar proposal producer, then reports the
two admitted assertions without a conflict, consistency or truth conclusion.
Its own inventory mandate and effective contracts are separately identified;
fulfilling it does not fulfill the founding-year contradiction mandate.

Trusted programmatic callers use `define_run(..., selection=...)` and supply an
independent current policy provider. For a material change to an existing Run,
use `reselect_run(prior_definition, selection=..., change_reason=...)`, obtain
current Host/harness authorization for that selection, and execute the new
linked definition. No results or Evaluation passes are copied. The CLI starts
an independent Run per invocation and offers no historical-Run store.

The small interface is in `analysis/contracts.py`; concrete bindings are in
`runtime/local_components.py`. Additions require source review and scoped tests.
The fixed two-source plan and resource ceilings remain. See the
[MVP1-04 report](docs/implementation/mvp1-04-reusable-components.md) for contracts,
acceptance evidence, architectural consistency and limitations.

## Reusable local input datasets (MVP1-05)

```sh
uv run --locked --offline open-intelligence analyze-fixture --actor "your-local-operator-identity" --dataset matching-years --pack founding-year
uv run --locked --offline open-intelligence analyze-fixture --actor "your-local-operator-identity" --dataset different-conflict --pack assertion-inventory --json
uv run --locked --offline pytest -q tests/test_local_datasets.py
```

`--dataset` accepts exactly `original-conflict` (1998/2001, the compatibility
default), `matching-years` (2010/2010), and `different-conflict` (1984/1987).
`--pack` is independent. All six combinations use the same Runtime and resource,
admission, current-use and presentation gates. The original fixtures are unchanged.
The matching comparison has kind `matching-assertions`; it establishes no source
independence, truth or assessed support. Inventory makes no pair assessment.

The only supported source is one exact ASCII line (also UTF-8):
`Example Company was founded in YYYY.` followed by one LF, where `YYYY` is four
digits from 1000 through 2999. No whitespace normalization, CRLF, extra sentences,
instructions, alternate subjects or arbitrary prose is accepted. The parser
reads validated captured bytes; dataset metadata and old response constants do
not supply extracted assertions. Both identical quotations still retain distinct
source identities and Claim/Evidence attribution.

Trusted definitions live in `runtime/local_datasets.py`; they bind identity,
version, exactly two relative source locations, SHA-256/length, representation,
purpose/restrictions, limitations and compatible producer contract. The CLI root
locates these reviewed bindings; it does not discover files. Dataset metadata
cannot select code, grant authority or widen restrictions. Runtime separately
checks it against the installed trusted mapping and current harness policy.

Programmatic callers select `define_run(..., dataset="matching-years",
selection="assertion-inventory")`. To change an existing Run's inputs, use
`reselect_dataset(prior_definition, dataset="different-conflict",
change_reason="reason for material input change")`, then supply current policy
for the new source versions. This creates a new linked identity/fingerprint,
rebuilds effective contracts and transfers no results or Evaluation status.
The pre-existing `requests=` hook remains exclusively for trusted linked
source-condition tests; changed versions receive a derived `controlled-...`
dataset version and cannot impersonate accepted version `1` or become a CLI key.
No persistent history store is provided. See the
[MVP1-05 report](docs/implementation/mvp1-05-reusable-inputs.md) for acceptance
mapping, architecture and limitations.

## Continuous integration

[CI](.github/workflows/ci.yml) runs on pushes to `feat/mvp1-01-bootstrap` and
`feat/mvp1-02-deterministic-foundation`, `feat/mvp1-03-deterministic-run`,
`feat/mvp1-04-reusable-components`, `feat/mvp1-05-reusable-inputs`,
`feat/mvp1-06-controlled-composition`, and pull requests targeting `main`.
It also declares `workflow_dispatch`; GitHub's
manual trigger becomes available when the workflow exists on the default branch.
The GitHub-hosted Ubuntu 24.04 job installs CPython 3.12.14 and uv 0.12.19, then
runs `uv sync --locked`, startup/version checks, both Pack demonstrations and all
six accepted dataset/Pack combinations,
`uv run --locked --offline pytest -q`, and `uv build`. Any failed command fails the job.

Actions are pinned to immutable commit SHAs with release-version comments.
The workflow uses only `contents: read`, disables persisted checkout credentials
and caching, and requires no repository secrets or external application services.
Builds are checked locally on the runner; nothing is deployed or published.
Before merging, inspect the **CI / Python validation** check for the exact commit
in the repository's Actions tab or pull request. A successful local test run
alone does not establish that GitHub CI passed. The pytest step includes the
deterministic component tests, whose success establishes only their documented
coverage. The Runtime suite adds complete bounded fixture workflow evidence;
neither suite establishes real-model quality or production Host security.

## Package boundaries

```text
src/open_intelligence/
  cli.py          application startup and argument handling
  config.py       operational environment settings
  logging.py      local JSON diagnostics
  core/           typed contracts, structural admission and input eligibility
  data/           bounded capture and original-byte reference resolution
  analysis/       fixture Packs and bounded LEI extraction/inspection
  runtime/        trusted profiles, shared scheduling, budgets, Attempts and permitted inspection
  lei_assets/     original official XML/ZIP, schemas and capture provenance
fixtures/mvp1/    synthetic originals defined by the first-analysis mandate
tests/            installed startup/CLI, component and bounded Run tests
```

Bootstrap startup imports no analytical boundary; the explicit analytical commands
load the bounded Runtime.
They are logical boundaries within one Python package. MVP1-02 adds narrow,
in-process structures and interfaces only. Core depends on a source-reference
protocol; it imports neither `data` nor `analysis`, and makes no founding-year
or semantic judgement. The bounded assertion grammar stays in `analysis` and
trusted dataset bindings stay in `runtime`. These component
contracts remain provisional fixture implementation details, not final platform
schemas. MVP1-04 binds two local Packs through the same boundary without a
general Pack lifecycle. Runtime selection stays in a fixed trusted mapping.

## Dependency changes and builds

Intentional dependency updates use `uv lock`, followed by `uv sync --locked`
and the relevant tests. Review and commit both metadata and lock changes.
Keep uv and the build backend pins aligned when deliberately upgrading them.
Reassess affected tests and the applicability of prior results under ADR-050;
smoke-test success cannot establish analytical or model quality.

```sh
uv build
```

Build outputs go to ignored `dist/`. Existing architecture records remain the
decision authority; [the bootstrap compliance report](docs/implementation/mvp1-01-bootstrap.md)
records scope and outstanding analytical prerequisites.

## Controlled composition (MVP1-06)

The two trusted frozen definitions in `runtime/compositions.py` extend the same
Runtime. `--composition sequential-review` performs comparison then an attributed
summary; `--composition branched-review` schedules independent source branches
and a comparison requiring both admitted Claims. All three accepted datasets are
compatible. Composition cannot change the Pack, source scope, purpose or limits.
These are internal reviewed definitions, not user-authored graphs or an extension API.

```sh
uv run --locked --offline pytest -q tests/test_compositions.py
for scenario in A B C; do
  uv run --locked --offline python scripts/demonstrate_compositions.py --actor YOUR_LOCAL_OPERATOR --scenario "$scenario"
done
uv build
bash scripts/check_installed_package.sh
```

A demonstrates actual comparison-to-summary consumption. B demonstrates distinct
source branches and validated fan-in. C binds an explicitly identified trusted
IO harness that fails source A; source B continues and dependent comparison is
blocked. C's expected PARTIAL_SUCCESS / unfulfilled result makes the demonstration
command exit 0. The normal CLI continues to exit 1 for an unfulfilled executed Run.
No new dataset or public fault-injection option is added.

Programmatic callers use `define_run(..., composition="sequential-review")` and
supply current Host/harness policy separately. `reselect_composition` creates a
fresh linked Run for a material workflow change; `reselect_dataset` preserves the
composition in its new linked Run. Neither copies outputs or verification.

The original ceiling remains two extraction requests, one Pack consumer request
(the legacy `comparison_requests` counter), six total adapter invocations including
summary and Retries, one Retry per request, 60 seconds, 16 KiB per component output,
and 1 MiB of retained history across the entire Run. Summary work uses remaining
invocation capacity; it cannot reserve or reset another budget. No parallelism,
partial analytical inputs, automatic recovery, dynamic expansion, persistence,
new authority or quality Evaluation is implemented.

CI runs the complete suite including bounded composition cases, all six
composition/dataset combinations, A/B/C demonstrations, and offline wheel/sdist
installation checks, preserving existing checks and pinned actions. The
[MVP1-06 report](docs/implementation/mvp1-06-controlled-composition.md) maps all
acceptance criteria to evidence and records architectural applicability and limits.

## Bounded LEI-CDF 3.1 analysis (MVP1-07)

Base: verified PR #18 merge `06c43378635eb062e93b239e34be4ba3c149e518`.
The official sample ZIP/PDF were supplied after the environment denied GLEIF
downloads. The user reported download on 2026-10-23 at 13:15 Europe/Berlin. The
schema was supplied as pasted XML; the pinned hash identifies that captured
text. Independently verified publisher-response byte identity and authenticity
are not established by that hash, the captured schema metadata or successful
XSD validation.
`lei_assets/provenance.json` records the complete acquisition and dependency basis.

```sh
uv sync --locked
uv run --locked --offline open-intelligence analyze-lei --actor YOUR_LOCAL_OPERATOR
uv run --locked --offline open-intelligence analyze-lei --actor YOUR_LOCAL_OPERATOR --json
uv run --locked --offline pytest -q
uv build --offline
bash scripts/check_installed_package.sh
```

`analyze-lei` uses packaged assets and needs no checkout/fixture path. It accepts
no arbitrary file, schema, URL or executable. Programmatic callers use
`define_lei_run` and supply current `PolicySnapshot` values separately;
`local_lei_policy` is the explicit local demonstration harness, not authentication.
`renew_lei_run` creates a fresh linked definition for material source/configuration
changes. Controlled negative-source variants are labeled synthetic and are not
unchanged GLEIF publications. The installed check first installs exact runtime
dependencies from the locked offline cache with `--no-install-project`, then
installs each built distribution outside the source tree. No network is used.

The XML profile is limited to 64 KiB, 20 records, depth 32, 10,000 elements,
64 KiB expanded text/attributes, 256 KiB conservative original-location mapping
cost and 10 seconds for the whole LEI Run. Batch proposals are at most 64 KiB;
individual proposals/analysis outputs at most
16 KiB. Validation consumes one of the same six adapter invocations; extraction
and inspection normally consume one each. Existing synthetic limits and all
previous tests remain unchanged. Full XSD validation precedes every proposal.
Only record-scoped failures permit independent continuation; global XML/XSD
failure, cancellation and exhausted budgets never admit unvalidated records.

CI runs the complete 564-case offline suite, genuine LEI text/JSON demonstrations
and fresh wheel/sdist executions alongside every existing check. The
[implementation report](docs/implementation/mvp1-07-lei-cdf-ingestion.md) records
source hashes, field semantics, authority/resource boundaries, acceptance evidence
and limitations. XSD validity is not full business-rule compliance or semantic
verification. No merge or MVP1-08 work is included.

Genuine cross-snapshot comparison for the same LEI is **not empirically
demonstrated**. The genuine end-to-end test expects no comparison pairs from
the single-snapshot corpus. The comparison-helper test copies and edits one
payload synthetically; it is not evidence from a second genuine snapshot.
