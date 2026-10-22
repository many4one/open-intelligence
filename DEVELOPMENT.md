# Developing the MVP1-01 bootstrap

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
synchronizes `.venv` without updating the resolution. The application uses only
the standard library; pytest and its dependencies are development tools.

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

## Continuous integration

[CI](.github/workflows/ci.yml) runs on pushes to `feat/mvp1-01-bootstrap` and
pull requests targeting `main`. It also declares `workflow_dispatch`; GitHub's
manual trigger becomes available when the workflow exists on the default branch.
The GitHub-hosted Ubuntu 24.04 job installs CPython 3.12.14 and uv 0.12.19, then
runs `uv sync --locked`, both entry-point commands above, `uv run --locked pytest
-q`, and `uv build`. Any failed command fails the job.

Actions are pinned to immutable commit SHAs with release-version comments.
The workflow uses only `contents: read`, disables persisted checkout credentials
and caching, and requires no repository secrets or external application services.
Builds are checked locally on the runner; nothing is deployed or published.
Before merging, inspect the **CI / Python bootstrap** check for the exact commit
in the repository's Actions tab or pull request. A successful local test run
alone does not establish that GitHub CI passed.

## Package boundaries

```text
src/open_intelligence/
  cli.py          application startup and argument handling
  config.py       operational environment settings
  logging.py      local JSON diagnostics
  core/           reserved domain-neutral engine/information-model boundary
  data/           reserved source/data-handling boundary
  analysis/       reserved analytical capability boundary
tests/            installed-application smoke tests
```

The three boundary packages contain only documentation. Startup lives outside
them and imports none of them. They are logical boundaries within one Python
package, not services. Add behavior only under a separately scoped task and
applicable accepted decisions; do not put General Intelligence in the Core.
No contracts, schemas, repositories, provider interfaces or plugin mechanisms
are invented by this bootstrap.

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
