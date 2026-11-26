# Developing Open Intelligence

Current goal and priorities: [docs/plan.md](docs/plan.md). Frozen components: [docs/eingefroren.md](docs/eingefroren.md).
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

HTTPS certificates are verified against the operating system's trust store
(`src/open_intelligence/tls.py`, package `truststore`): the macOS keychain, the
Windows store, or the distribution's CA bundle on Linux and in the Docker image.
No `SSL_CERT_FILE` setting is needed; verification is never switched off.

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
uv run --locked open-intelligence          # checks configuration, prints "bootstrap ready"
```

The earlier demonstration commands (`analyze-fixture`, `analyze-lei`,
`analyze-sec`, `persist-lei`, `read-stored-lei`, `delete-stored-lei`) and their
runtime were removed; connectors, `originals`, `analyze-original` and `graph`
replace them.

Entity store: `graph import|import-analysis|show|export-ftm|stats|revoke-source`
(parsed by `graph/cli.py`; see README "Entity store").

Source acquisition (network): `research`, `acquire`, `originals`, `dip`, `caselaw`, `lobby`; see the
README section "Search and download sources". They are parsed by
`acquisition/cli.py`; `originals` and `workspace create|list` by
`acquisition/originals_cli.py`.

Shared conventions are in `cli_common.py`: exit codes (0 success, 1 nothing found,
2 usage/authorization, 3 partial, 4 failed, 5 integrity), the common options
`--actor`, `--store`, `--workspace`, `--json`, the operator authority and the trusted
scope context. `tests/cli_contract.json` records every command, option, default and
choice; `tests/test_cli_contract.py` fails on any unintended change. After a deliberate
CLI change, regenerate it with `python tests/cli_contract.py > tests/cli_contract.json`.

AI analysis: `analyze-original` (parsed by `ai/cli.py`).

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
  acquisition/sources.py trusted public sources: restrictions, terms, names
  acquisition/cli.py     research / acquire commands, parser of all source commands
  acquisition/originals_cli.py originals / workspace commands (adapter of imports.py and deletion.py)
  acquisition/deletion.py deleting an original with everything derived from it, in every affected scope
  acquisition/imports.py import core for a chosen file: rules, provenance, type by content
  ai/model.py            OpenAI-compatible chat adapter (kept for C2; no active caller today)
  ai/document.py         original -> text with a per-character map to original bytes
  ai/analyze.py          general extraction prompt, excerpts, coverage, budget (frozen)
  ai/evidence.py         byte-level quotation verification against the original (kept)
  ai/support.py          model-based semantic-support check (frozen)
  ai/cli.py              analyze-original command (frozen)
  graph/store.py         entity store: entities, relationships, assertions, statements
  graph/importers.py     GLEIF, SEC 13D XML and analysis-result importers
  graph/ftm.py           FtM export/import with OI sidecar; graph/ftm_schema.json (FtM subset)
  graph/offshore_leaks.py ICIJ Offshore Leaks CSV mapping
  graph/cli.py           graph command (graph/ is kept without an active user, docs/eingefroren.md)
  cli_common.py          exit codes, common options, operator authority, scope context
  documents/             extraction, chunking, FTS5 index per scope, embeddings, documents command
  documents/source_text.py text of a stored original, quote lookup in a text (one module for all callers)
  cases/                 cases: members, how each was found, collection, reports, packages, case command
  comparison/            comparison orders, Verlauf per Vorschrift, static HTML pages (KERN), compare command
  knowledge/             knowledge store, articles, marks, export, knowledge command (ADR-068)
  redaktion/             local editorial workplace (Starlette, Jinja2, KERN), redaktion command
  reports/               store.py: revocation of stored reports (active); pipeline, rendering, report command (frozen)
  cli.py                 entry point and dispatch
  data/original_store.py durable original store: SQLite metadata + content-addressed
                         files, operator authority, source restrictions, scope, verify, delete
  data/scope.py          public area and private workspaces (trusted scope context; stores and indexes
                         are reached through it)
  data/protection.py     protection levels and the one authorization for every way out (ADR-071)
  data/xml_safe.py       safe XML parser and original byte mapping
  core/foundation.py     SourceVersion, SourceLocation, digests, operations, restrictions
  analysis/sec_role.py   SEC Schedule 13D signature roles, used by graph/importers.py
```

Core does not import `data` or `analysis`. Keep that direction.

## Tests and CI

- `tests/` runs offline; network and model calls must be mocked.
- `fixtures/inv-001/` holds retrieved SEC and GLEIF originals with their
  acquisition manifests, `fixtures/sources/` recorded source responses. Do not
  edit these bytes; tests check their hashes.
- `.github/workflows/ci.yml` runs smoke tests and the full suite on every pull
  request to `main`; it sends no requests to external sources.
- Workflows that send requests to real external sources or models start **only
  manually** (Actions → workflow → Run workflow), never on pull requests:
  `docker-live`, `live-acquisition`, `lobby-pilot`, `source-pilot`, `ftm-compat`.
  A test (`tests/test_deployment_files.py`) keeps it that way.
- `scripts/check_installed_package.sh` checks a built wheel/sdist offline.
- `.github/workflows/ftm-compat.yml` validates the FtM export with the real
  `followthemoney` package (installed only for the check) and checks the ICIJ
  Offshore Leaks CSV headers (`scripts/ftm_compat_check.py`).
- `.github/workflows/docker-live.yml` builds the image, acquires real SEC filings,
  removes/recreates containers, moves the store to another directory, verifies it
  and runs `analyze-original` with two models (`OI_MODEL_BASE_URL`,
  `OI_MODEL_API_KEY`, `OI_MODEL_A`, `OI_MODEL_B` repository secrets; deleted on
  2026-11-17, so the analysis step currently has no model and fails).
- `.github/workflows/lobby-pilot.yml` runs `scripts/lobby_pilot.py` with
  `examples/pilot-lobby-registers.json` (secrets `LOBBYREGISTER_API_KEY`,
  optional `LDA_API_KEY`), twice.
- `.github/workflows/source-pilot.yml` runs `scripts/source_pilot.py` with
  `examples/pilot-cum-cum.json` against DIP (secret `DIP_API_KEY`) and the
  court sources, twice.
- `.github/workflows/live-acquisition.yml` runs `scripts/live_acquisition_check.py`
  against the real GLEIF and SEC endpoints. It uses the
  `SEC_USER_AGENT` repository secret. To run it yourself:
  `OI_SEC_USER_AGENT="Org you@example.org" uv run python scripts/live_acquisition_check.py work/live/store work/live/summary.md`

## Documentation

Write a clear PR description. Update the README when user-visible behavior
changes. Add a short ADR only for real architectural changes. Do not commit
execution dumps or research protocols. The security and governance boundaries
in [AGENTS.md](AGENTS.md) still apply. Older reports are in
[docs/archive](docs/archive/README.md).
