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

`OI_SEC_USER_AGENT`: required for SEC requests, a name plus contact email
(SEC fair-access rule). `OI_STORE`: default original-store directory.
Model: `OI_MODEL_BASE_URL`, `OI_MODEL`, `OI_MODEL_API_KEY`, optional
`OI_MODEL_TIMEOUT`, `OI_MODEL_MAX_OUTPUT_TOKENS`, `OI_MODEL_PRICE_INPUT_PER_MTOK`,
`OI_MODEL_PRICE_OUTPUT_PER_MTOK`, `OI_MODEL_PRICES`, `OI_TRUSTED_MODEL_ENDPOINTS`, `OI_ALLOW_EXTERNAL_MODEL`
(see `.env.example`). Docker: see [docs/deployment.md](docs/deployment.md).

## Command line

```sh
uv run --locked open-intelligence --version
uv run --locked open-intelligence analyze-fixture --actor NAME [--pack ...] [--dataset ...] [--composition ...]
uv run --locked open-intelligence analyze-lei --actor NAME
uv run --locked open-intelligence analyze-sec --actor NAME --source FILE --source-id ID --sha256 HEX --byte-length N [--role-scope first|first-two]
uv run --locked open-intelligence persist-lei|read-stored-lei|delete-stored-lei --actor NAME --store DIR --storage-operation ID
```

The commands above are local demonstrations; see the README status section for
what they do and do not show. `--json` prints the full structured run record.

Entity store: `graph import|import-analysis|show|export-ftm|stats|revoke-source`
(parsed by `graph/cli.py`; see README "Entity store").

Source acquisition (network): `research`, `acquire`, `originals`, `dip`, `caselaw`, `lobby`; see the
README section "Search and download sources". They are parsed by
`acquisition/cli.py`; the old commands are unchanged.

## Code layout

```text
src/open_intelligence/
  acquisition/http.py    shared HTTPS fetcher: host allowlist, validated redirects
                         (credentials dropped on a host change), timeouts, bounded
                         retries, rate limit, size limit, SHA-256
  acquisition/gleif.py   GLEIF API connector (search, LEI lookup, parents/exceptions)
  acquisition/sec.py     SEC EDGAR connector (name list, submissions, filing documents)
  acquisition/dip.py     Bundestag DIP connector (title search, cursor pages, metadata/text/PDF)
  acquisition/caselaw.py federal decisions: NeuRIS API and rechtsprechung-im-internet.de (TOC + ZIP)
  acquisition/collect.py provider-neutral download/store loop (version check, dedup, keyword filter)
  acquisition/documents.py dip / caselaw commands
  acquisition/lobbyregister.py, lda.py, fara.py  official lobbying / foreign-agent register connectors
  acquisition/lobby.py   lobby de|us|fara commands
  acquisition/cli.py     research / acquire / originals commands
  ai/model.py            OpenAI-compatible chat adapter (configurable endpoint/model/key)
  ai/document.py         original -> text with a per-character map to original bytes
  ai/analyze.py          general extraction prompt, excerpts, coverage, budget
  ai/evidence.py         deterministic quotation verification against the original
  ai/support.py          model-based semantic-support check (separate prompt)
  ai/cli.py              analyze-original command
  graph/store.py         entity store: entities, relationships, assertions, statements
  graph/importers.py     GLEIF, SEC 13D XML and analysis-result importers
  graph/ftm.py           FtM export/import with OI sidecar; graph/ftm_schema.json (FtM subset)
  graph/offshore_leaks.py ICIJ Offshore Leaks CSV mapping
  graph/cli.py           graph command
  data/original_store.py durable original store: SQLite metadata + content-addressed
                         files, operator authority, source restrictions, verify, delete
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
- `.github/workflows/ftm-compat.yml` validates the FtM export with the real
  `followthemoney` package (installed only for the check) and checks the ICIJ
  Offshore Leaks CSV headers (`scripts/ftm_compat_check.py`).
- `.github/workflows/docker-live.yml` builds the image, acquires real SEC filings,
  removes/recreates containers, moves the store to another directory, verifies it
  and runs `analyze-original` with two models (`OI_MODEL_BASE_URL`,
  `OI_MODEL_API_KEY`, `OI_MODEL_A`, `OI_MODEL_B` repository secrets).
- `.github/workflows/lobby-pilot.yml` runs `scripts/lobby_pilot.py` with
  `examples/pilot-lobby-registers.json` (secrets `LOBBYREGISTER_API_KEY`,
  optional `LDA_API_KEY`), twice, and posts the inventory to the PR.
- `.github/workflows/source-pilot.yml` runs `scripts/source_pilot.py` with
  `examples/pilot-cum-cum.json` against DIP (secret `DIP_API_KEY`) and the
  court sources, twice, and posts the inventory to the PR.
- `.github/workflows/live-acquisition.yml` runs `scripts/live_acquisition_check.py`
  against the real GLEIF and SEC endpoints (manual dispatch, or on PRs that
  change acquisition code) and posts the result to the PR. It uses the
  `SEC_USER_AGENT` repository secret. To run it yourself:
  `OI_SEC_USER_AGENT="Org you@example.org" uv run python scripts/live_acquisition_check.py work/live/store work/live/summary.md`

## Documentation

Write a clear PR description. Update the README when user-visible behavior
changes. Add a short ADR only for real architectural changes. Do not commit
execution dumps or research protocols. The security and governance boundaries
in [AGENTS.md](AGENTS.md) still apply. Older reports are in
[docs/archive](docs/archive/README.md).
