# Developing Open Intelligence

Current priorities: [docs/sanierungsplan.md](docs/sanierungsplan.md).
Working rules for coding agents: [AGENTS.md](AGENTS.md).

## Environment

- Linux, CPython 3.12 (CI uses 3.12.14, pinned in `.python-version`)
- [uv](https://docs.astral.sh/uv/) 0.12.19 (CI version)

```sh
uv sync --locked          # install pinned dependencies into .venv
uv run --locked pytest -q # full offline test suite
uv build                  # wheel and sdist into dist/
```

If uv must not download Python, set `UV_PYTHON_DOWNLOADS=never`. With a
read-only home directory, set `UV_CACHE_DIR` to a writable path.

Dependency changes: edit `pyproject.toml`, run `uv lock`, then
`uv sync --locked` and the tests. Commit `pyproject.toml` and `uv.lock`
together.

## Configuration

`OI_LOG_LEVEL` (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`; default
`INFO`). Logs are JSON on stderr. No `.env` file is loaded.

## Command line

```sh
uv run --locked open-intelligence --version
uv run --locked open-intelligence analyze-fixture --actor NAME [--pack ...] [--dataset ...] [--composition ...]
uv run --locked open-intelligence analyze-lei --actor NAME
uv run --locked open-intelligence analyze-sec --actor NAME --source FILE --source-id ID --sha256 HEX --byte-length N [--role-scope first|first-two]
uv run --locked open-intelligence persist-lei|read-stored-lei|delete-stored-lei --actor NAME --store DIR --storage-operation ID
```

All commands are local demonstrations; see the README status section for what
they do and do not show. `--json` prints the full structured run record.

## Code layout

```text
src/open_intelligence/
  core/foundation.py     SourceVersion, SourceLocation, digests, grants
  core/admission.py      proposal validation against original bytes
  data/local_sources.py  original capture and byte-reference resolution
  data/persistence.py    SQLite original store with integrity checks
  data/lei_cdf.py        safe XML parser, byte mapping, LEI-CDF validation
  analysis/              demonstration extractors (founding year, LEI, SEC 13D roles)
  runtime/runner.py      run execution: preflight, steps, attempts, deadlines
  runtime/records.py     run records and canonical encoding
  runtime/*_profile.py   fixed demonstration profiles
  lei_assets/            pinned official GLEIF schemas and examples
```

Core does not import `data` or `analysis`. Keep that direction.

## Tests and CI

- `tests/` runs offline; network and model calls must be mocked.
- `fixtures/mvp1/` holds synthetic inputs, `fixtures/inv-001/` retrieved SEC and
  GLEIF originals with their acquisition manifests. Do not edit these bytes;
  tests check their hashes.
- `.github/workflows/ci.yml` runs smoke tests, demonstrations and the full suite
  on every pull request to `main`.
- `scripts/check_installed_package.sh` checks a built wheel/sdist offline.

## Documentation

Write a clear PR description. Update the README when user-visible behavior
changes. Add a short ADR only for real architectural changes. Do not commit
execution dumps or research protocols. The security and governance boundaries
in [AGENTS.md](AGENTS.md) still apply. Older reports are in
[docs/archive](docs/archive/README.md).
