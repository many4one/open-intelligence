# Open Intelligence

Open Intelligence is being built as an open, general-purpose, AI-assisted
research platform. A user asks a research question; the system helps find and
retrieve sources, understand previously unseen documents, extract claims,
people, organizations, events and relationships, link them across sources,
reveal contradictions and gaps, and present results that can be checked against
the original sources.

Throughout, it must stay clear what a structured source reports, what a
document claims, what an AI interpreted and what is still an unverified
hypothesis. A quote found in the original shows what the source says, not
that it is true.

Typical uses: investigative journalism, research and civil-society
investigations, for example into financial networks, subsidies, political
influence or housing markets. Domain-specific capabilities are meant to come
from modular Intelligence Packs; the platform itself stays general.

## Parliamentary documents and court decisions

```sh
export DIP_API_KEY=...   # personal key from parlamentsdokumentation@bundestag.de, or the public key on dip.bundestag.de
uv run open-intelligence dip search "Cum-Cum" "Cum-Ex" --from 2015-01-01 --actor "your-name"
uv run open-intelligence dip acquire "Cum-Cum" "Cum-Ex" --max-documents 30 --actor "your-name"
uv run open-intelligence dip acquire --number 20/1234 --actor "your-name"
uv run open-intelligence caselaw search "Cum-Cum" --court BFH --actor "your-name"
uv run open-intelligence caselaw acquire "Cum-Ex" --from 2020-01-01 --max-documents 10 --actor "your-name"
uv run open-intelligence caselaw acquire --file-number "I R 88/13" --actor "your-name"
uv run open-intelligence caselaw acquire "Wertpapierleihe" --source rii --court "BFH 1. Senat" --from 2014-01-01 --actor "your-name"
python scripts/source_pilot.py examples/pilot-cum-cum.json STORE OUT   # query file -> stored originals + inventory
```

- Every term is searched as a phrase; several terms are combined with OR.
  `search` lists, `acquire` stores; `--max-documents` is a hard limit.
- **DIP** (`search.dip.bundestag.de/api/v1`, API key required): searches
  document titles (the API has no full-text search) and adds documents of
  procedures (Vorgänge) whose title matches, within a separate limit
  (`--procedure-documents`, default 10). Per document it stores the
  metadata response, DIP's full-text response when available, and the official
  PDF. `--updated-since` restricts to recently updated documents.
- **Court decisions**, `--source neuris` (default): the API of the
  Rechtsinformationsportal des Bundes (test phase, incomplete data set;
  full-text search, court, date, file number). Stores the metadata response and
  the LegalDocML XML. `--source rii`: rechtsprechung-im-internet.de has no
  search API; candidates come from its official table of contents
  (court, date, file number), terms are matched locally in the downloaded
  XML, and only matching decisions are stored. That site refuses many cloud
  networks.
- Decision date, document date, distribution date, record update and retrieval
  time are kept as separate fields.
- Repeated acquisition does not fetch a document part again while its source
  version marker is unchanged (DIP `aktualisiert`, RII `modified`). Parts
  without a marker (NeuRIS) are fetched again on every run; `--refresh`
  fetches everything again. Identical bytes are never stored twice; changed
  bytes become a new original. Keyword counts in the output are occurrences in the source
  text, not findings.
- Cite DIP as "Deutscher Bundestag/Bundesrat – DIP" with document type and number.
- The pilot exits with 0 (success), 2 (only optional sources failed), 3 (a
  required source failed) or 4 (failed). In the GitHub Actions pilot the store
  exists only on the ephemeral runner during the run; the artifact keeps the
  inventory and SQLite index for seven days, not the originals. A green run shows
  that storage works, not that a durable archive exists; durable storage needs a
  persistent `--store` (e.g. the Docker data volume on a server).

## Lobbying and foreign-agent registers

```sh
export LOBBYREGISTER_API_KEY=...   # required for the German register; LDA_API_KEY is optional
uv run open-intelligence lobby de search "Siemens" --actor "your-name"
uv run open-intelligence lobby de acquire "Siemens" --max-documents 10 --versions 1 --pdf --actor "your-name"
uv run open-intelligence lobby de acquire --number R001234 --actor "your-name"
uv run open-intelligence lobby us search "Microsoft" --actor "your-name"
uv run open-intelligence lobby us acquire "Microsoft" --year 2025 --type Q2 --max-documents 10 --actor "your-name"
uv run open-intelligence lobby us acquire --filing-id <UUID> --actor "your-name"
uv run open-intelligence lobby fara bulk --dataset registrants --dataset foreign-principals --actor "your-name"
uv run open-intelligence lobby fara search "Example Organization" --actor "your-name"   # local search in bulk data
uv run open-intelligence lobby fara acquire --registration-number 1234 --pdf 1 --actor "your-name"
uv run open-intelligence lobby fara list --status new --from 01-01-2026 --to 03-31-2026 --actor "your-name"
python scripts/lobby_pilot.py examples/pilot-lobby-registers.json STORE OUT
```

- Official interfaces, authentication, rate limits and storage rules:
  [docs/lobby-registers.md](docs/lobby-registers.md).
- The FARA API has no name search; `lobby fara search` searches the official
  bulk datasets stored locally and says so.
- Records are stored as served, with SHA-256 and the source's own dates and
  version markers; equal names across registers are never merged. A register
  entry is not a finding about a person or organisation.

## Read original PDFs with a model and check every quotation (experimental)

```sh
export OI_MODEL_BASE_URL=... OI_MODEL_API_KEY=...       # or a local server listed in OI_TRUSTED_MODEL_ENDPOINTS
uv run open-intelligence answer --actor NAME --run-config experiments/sanierung/phase-b/v1.1/run-config.json \
  --pdf-dir PDFS --passages-dir E8A_OUTPUT --out OUT --mode dry-run      # plan and costs, no model call
uv run open-intelligence answer ... --mode probe --allow-external        # one minimal request
uv run open-intelligence answer ... --mode run --allow-external          # all conditions under one cost ledger
```

- Model, request parameters, prices, total budget, conditions, repetitions, prompts and
  questions come from the run configuration (recorded with its SHA-256); only endpoint and key
  come from the environment. The PDFs must match the SHA-256 of the manifest, and an external
  endpoint is used only if every document's stored restrictions permit external processing.
- Every request is checked against one cost ledger before it is sent (worst case) and charged
  after it returns; earlier runs are carried over. The reported model must be exactly the
  configured one or its dated snapshot; a changed request parameter, a cut output or a
  server-side cut of the input stops the run.
- Every quotation of an answer is checked on its stated PDF page (`exact`, `normalized`,
  `loose`, `wrong_page`, `not_found`); numbers of the answer must occur in verified quotations.
  A found quotation shows that the page contains the text, not that the statement follows from
  it or is true.
- This is the runner of the architecture review's phase B
  ([docs/sanierung-2026-11/](docs/sanierung-2026-11/README.md),
  [method v1.1](experiments/sanierung/phase-b/v1.1/METHOD.md)); it does not change stored data
  or the `documents`/`report` commands. In GitHub Actions only the free dry run exists (label
  `run-phase-b-dry`); paid requests start only from
  [owner_run.sh](experiments/sanierung/phase-b/v1.1/owner-run/README.md), run by the owner with a
  key that is not stored in GitHub. A paid run needs `--source-commit` and `--expected-page-hashes`.

## Compare local and API models on the same documents (experimental)

`open-intelligence bench` runs the same documents, prompts, output schema, quotation checks
and metrics against a local model (Ollama, llama.cpp, MLX) or an API model. A local run sends
nothing off the machine. An API run needs `--allow-external`, `--max-cost-usd` and
`--confirm SEND`, and names the documents before anything is sent.

```sh
uv run open-intelligence bench hardware        # chip, memory, disk, fitting model sizes
uv run open-intelligence bench run --model mock-faulty --method analysis-full --doc 20/12988
uv run open-intelligence bench score RUN       # sources, coverage, operation
uv run --with streamlit==1.50.0 open-intelligence bench ui
```

Every quotation is resolved to byte offsets of a versioned text corpus
(`eval/bench/corpus/bt-cum-8-v1`, bound to the SHA-256 of the eight original PDFs); an
invented quotation is never accepted as a source. For questions, the result tells apart
evidence that was not given to the model from evidence the model did not use. No language
model has been run yet. Guide, model sizes, costs and release points:
[docs/modellvergleich.md](docs/modellvergleich.md).

Lokaler Browserstart mit Ollama, Bedienungsweg und bekannte Grenzen:
[Praktischer App-Test auf dem Mac](docs/local-test/README.md).

## Current status (October 2026)

**Early prototype.**

What exists and works (Python, tested, CI green):

- **Source acquisition from SEC EDGAR and GLEIF:** search by company name,
  look up by CIK or LEI, download original records and filing documents, and
  store them durably with SHA-256, source URL, retrieval time and source
  restrictions. See [Search and download sources](#search-and-download-sources).
- **Parliamentary documents (Bundestag DIP) and federal court decisions**
  (Rechtsinformationsportal des Bundes, rechtsprechung-im-internet.de): search
  by keyword, date, court or file number and store the originals without
  duplicates. See [Parliamentary documents and court decisions](#parliamentary-documents-and-court-decisions).
- **Lobbying registers** (Lobbyregister des Bundestages, U.S. LDA, U.S. FARA):
  search and store official register records. See
  [Lobbying and foreign-agent registers](#lobbying-and-foreign-agent-registers).
- **AI analysis of a stored original** with any OpenAI-compatible model:
  entities, relationships and claims, each with a quotation that is checked
  independently against the stored original. See
  [Analyze a stored original](#analyze-a-stored-original-with-an-ai-model).
- **Entity and relationship store** (SQLite) with FollowTheMoney export:
  every entity and relationship keeps the separate source assertions behind
  it; repeated imports add nothing; equal names are never merged. See
  [Entity store](#entity-store).
- **Docker** setup with a mounted data directory. See
  [docs/deployment.md](docs/deployment.md).
- Storage of source originals with SHA-256 integrity checks (SQLite), separated
  into a public area and private workspaces.
- Exact byte-offset references from every assertion to its original source.
- Quotation checks: an AI finding is imported into the entity store only if its
  quotation is confirmed again at the stated bytes of the stored original. This
  checks source integrity only; it does not establish that the evidence
  semantically supports the finding or that the finding is true.
- Safe XML processing (no external entities/DTDs, size and time limits).
- Each analysis file records the model, configuration and what was sent.

What does not exist yet: entity resolution beyond shared identifiers,
follow-up questions. See the
[remediation plan](docs/sanierungsplan.md) (German).

## Quick start

Requires Linux, Python 3.12 and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/many4one/open-intelligence.git
cd open-intelligence
uv sync --locked
uv run --locked pytest -q
```

Try it without network access: `uv run --locked python scripts/tether_graph_demo.py DIR`
stores retrieved SEC and GLEIF originals, builds the entity store and exports
FollowTheMoney. See [DEVELOPMENT.md](DEVELOPMENT.md) for details.

## Search and download sources

SEC requires a declared User-Agent with your name and contact email:

```sh
export OI_SEC_USER_AGENT="Your Organisation you@example.org"
```

```sh
# 1. Find candidates (nothing is downloaded except SEC's official name list)
uv run open-intelligence research "Company Name" --source all --actor "your-name"
uv run open-intelligence research --cik 320193 --form 10-K --actor "your-name"   # exact SEC lookup + filings
uv run open-intelligence research --lei 529900T8BM49AURSDO55 --actor "your-name"  # exact GLEIF lookup

# 2. Download and store originals for the company you chose
uv run open-intelligence acquire gleif <LEI> --actor "your-name"
uv run open-intelligence acquire sec <CIK> --form 10-K --max-filings 2 --actor "your-name"

# 3. Work with stored originals
uv run open-intelligence originals list --actor "your-name"
uv run open-intelligence originals show <ID> --actor "your-name"
uv run open-intelligence originals export <ID> --output copy.htm --actor "your-name"
uv run open-intelligence originals verify --actor "your-name"
uv run open-intelligence originals delete <ID> --confirm --actor "your-name"
```

- A name can match several companies. Candidates are listed, never chosen
  automatically; you acquire by LEI or CIK.
- GLEIF: the LEI record plus direct and ultimate parent information. A
  reported reporting exception (for example "natural persons") is stored as
  such; no parent is ever inferred.
- SEC: name search uses SEC's official `cik-lookup-data.txt` (cached in the
  store for 24 hours). The submissions API is CIK-based. Only the most recent
  filings listed by SEC (`filings.recent`) are offered.
- Originals are stored under `--store` (default `./open-intelligence-store`, or
  `$OI_STORE`): `index.sqlite3` for metadata and `objects/` for the bytes,
  addressed by SHA-256. Identical bytes are stored once per scope (see below);
  every retrieval is recorded. There is no automatic expiry.
- The output says clearly whether nothing was found, several candidates
  exist, the provider is unavailable or rate-limiting, a download failed, an
  original was stored, or identical bytes were already stored. Exit codes:
  0 success, 1 nothing found, 2 usage/authorization, 3 partial, 4 failed,
  5 integrity check failed.
- Stored data is what the registry or filer reports, not verified fact.

## Public area and private workspaces

```sh
uv run open-intelligence workspace create case-1 --actor "your-name"
uv run open-intelligence originals import notes.pdf --workspace case-1 --actor "your-name"
uv run open-intelligence acquire sec <CIK> --workspace case-1 --actor "your-name"
uv run open-intelligence analyze-original <ID> --workspace case-1 --actor "your-name"
uv run open-intelligence graph import <ID> --workspace case-1 --actor "your-name"
```

- Without `--workspace` every command works in the **public area** (the store
  root). Only the official public sources above can be stored there.
- A **workspace** (`<store>/workspaces/<id>/`) holds one private investigation:
  its own originals, analyses and entity graph. Local files can only be
  imported into a workspace. A workspace can use public originals as inputs;
  everything it derives stays in the workspace. It cannot see other
  workspaces, and the public area cannot see it. Identical bytes in two scopes
  are stored separately.
- Imported files may not be sent to external model services unless you import
  them with `--allow-external-processing`.
- Analysis files are imported into the graph only from the same scope's
  `analyses/` directory.
- Stores created before this version: their originals become
  `unclassified` and are not used. `originals classify-public` shows which can
  become public (trusted public source, unchanged restrictions, SHA-256
  verified); `--confirm` classifies them and records who did it, when and why.
  No bytes or metadata are changed.
- This separates data for **one local operator**. It is not access control:
  `--workspace` and `--actor` are not authentication, and anyone who can read
  the store directory can read every workspace. There is no multi-user or
  multi-tenant security.

## Search stored documents

```sh
uv run open-intelligence documents process --all --actor "your-name" [--workspace case-1]
uv run open-intelligence documents search 'Mueller "40 percent"' --actor "your-name" [--workspace case-1]
# optional: search by meaning with a local embedding model (CPU or Apple GPU)
uv run --group embeddings python scripts/fetch_embedding_model.py ~/oi-embedding-model   # once, Qwen3-Embedding-0.6B
export OI_EMBEDDING_MODEL=~/oi-embedding-model
uv run --group embeddings open-intelligence documents embed --actor "your-name"
uv run --group embeddings open-intelligence documents search 'Wer ist verantwortlich?' --mode hybrid --actor "your-name"
```

Local extraction (HTML/XML/text/JSON deterministic; PDF and DOCX with the optional Docling
group), structure-aware chunks and a SQLite FTS5 index per scope; optional semantic and
hybrid search with a local embedding model. Results are shown only
if their originals are still stored and permitted. Details, formats and the offline
Docling installation: [docs/documents.md](docs/documents.md).

Embedding compatibility checks the model files and the full profile (including prefixes
and token limit). The existing `digest` field keeps its file-digest meaning; `profile_digest`
is separate. Matching legacy indexes remain usable without migration. Replacing an
incompatible profile requires `documents embed --replace`; stale batches cannot write
vectors after a profile change or into a different chunk under a reused SQLite row ID.

## Write a cited report

```sh
export OI_MODEL_BASE_URL=http://localhost:11434/v1 OI_TRUSTED_MODEL_ENDPOINTS=http://localhost:11434/v1 OI_MODEL=<model>
uv run open-intelligence report "Was sind die bisherigen wichtigsten Ergebnisse zu Cum-Cum?" --actor "your-name"
```

Finds passages in the processed documents, lets a local (or rented) model extract statements with
verbatim quotations, checks every quotation against the source, has the model judge whether it
supports the statement, and writes a preliminary, single-source report (Markdown/HTML/JSON).
Only supported statements are used, and only text that cites them, adds no numbers and is judged
supported by the cited quotations is published; the rest is withheld (`--draft` relaxes the first
rule and marks the report). Reports are removed when their originals are deleted or no longer
permitted. Details and model setups (Mac, rented GPU): [docs/reports.md](docs/reports.md).

## Review results in the browser (optional, local)

```sh
# demo data: two fictional documents in the private workspace "review-demo"
uv run python scripts/review_demo.py --store open-intelligence-store --review-dir open-intelligence-review
uv run --with streamlit==1.50.0 python -m open_intelligence.review --workspace review-demo
# your own data: the store you acquired and processed (here the public area)
uv run --with streamlit==1.50.0 python -m open_intelligence.review --store open-intelligence-store
```

Opens http://127.0.0.1:8501 (local only; Streamlit is not a dependency of the platform).
Path: statement or search result → chunk with its neighbours and stored locations →
original (SHA-256 checked on read). Sources: full-text search, stored AI analyses
(`analyze-original`) and saved runs in `open-intelligence-review/runs/` (output of
`scripts/compare_search.py`, `documents search --json`, or a claims file). Every
quotation is checked against the original again when shown. Ratings
(relevant/partial/not relevant/unclear) are appended to
`open-intelligence-review/ratings.jsonl` per reviewer; an export writes only the chosen
fields with a SHA-256 manifest. The interface only reads the store and transmits nothing.

`scripts/compare_search.py` also records the actual authorized candidate lists of each
search, unrounded scores, the query-vector fingerprint, coverage, fusion losses and search
parameters. Index, vector and runtime fingerprints help compare runs without changing
their rankings. The helper embeds the supplied store when a model is given: use a copy.
Gold evaluation reports show one row per span–question pair, with question-specific ranks
and outcomes. Unique span counts and per-question recall units remain separate; historical
JSON `ranks` and `classification` fields are kept for restore compatibility. Use
`ranks_by_question` and `classification_by_question` for individual question analysis.

**Gold review** (page "Gold-Standard prüfen", `--gold eval/gold/v1`, no store needed): the
owner reviews the gold candidates and records draft decisions in the append-only file
`eval/gold-review/decisions.jsonl`. The gold files stay unchanged. "In GitHub sichern"
commits only that file to the branch `gold-review/owner`. In GitHub Codespaces it starts
by itself: [docs/gold-review-codespaces.md](docs/gold-review-codespaces.md).

## Analyze a stored original with an AI model

Configure an OpenAI-compatible endpoint (hosted API, or a vLLM/Ollama server):

```sh
export OI_MODEL_BASE_URL=https://api.example.com/v1
export OI_MODEL_API_KEY=...
uv run open-intelligence originals list --actor "your-name"
uv run open-intelligence analyze-original <ID> --model <model> --allow-external --assess-support --actor "your-name"
# long documents: continue the same analysis in bounded runs until coverage is complete
uv run open-intelligence analyze-original <ID> --model <model> --allow-external --max-chunks 8 --resume --actor "your-name"
```

- The original's SHA-256 is verified before every run; nothing is downloaded again.
- **Trust boundary:** only endpoints you list in `OI_TRUSTED_MODEL_ENDPOINTS`
  (comma-separated base URLs, matched by scheme, host, port and path) count as
  your own infrastructure, e.g. `http://localhost:11434/v1` or
  `http://gpu-box.<tailnet>.ts.net:8000/v1`. Every other endpoint is external,
  whatever its address: document text is sent only with `--allow-external`
  (or `OI_ALLOW_EXTERNAL_MODEL=1`) and only if the source restrictions permit
  external processing. Plain HTTP is allowed only for listed endpoints.
- Each finding has two separate statuses:
  - **Quotation:** `exact_in_original`, `found_in_extracted_text` (after markup
    removal and whitespace/quote normalization, re-checked on the original
    bytes) or `not_found`. Deterministic; shows only that the source contains
    the text.
  - **Semantic support** (`--assess-support`): `supported`, `unsupported`,
    `uncertain` or `not_assessed`. A second request with its own prompt shows a
    model the cited passage with context and the finding split into components
    (the principal statement and each attribute, such as a role, date, address
    or identifier). Each component gets its own verdict; the finding is
    `supported` only if all are, `unsupported` if any is, otherwise `uncertain`. This is a model judgment, not proof; the judging model
    is recorded (`--support-model`, default: the extraction model). Findings
    without a verified quotation are never assessed. `--max-support-checks`
    (default 40, 5 per request) bounds the extra calls.
- Long documents are split into excerpts. `--max-chunks` bounds one run,
  `--resume` continues the latest analysis with the same model and settings
  (missing and failed excerpts first). Progress is saved after every excerpt,
  so a later failure loses nothing. The report states coverage and missing
  excerpts.
- Costs: set `OI_MODEL_PRICES="gpt-5.4-mini=0.75/4.5,gpt-5.4=2.5/15"` (USD per
  million input/output tokens). Tokens and estimated costs are reported per model
  and separately for extraction and the support check, summed over all resumed
  runs; `--budget-usd` stops a run before the estimate would be exceeded.
- Results are saved as JSON under `<store>/analyses/`; `--json` prints them.
- `--actor` records who ran the command; it is not authentication.

## Entity store

```sh
uv run open-intelligence graph import <ID>... --actor "your-name"          # stored GLEIF/SEC 13D originals
uv run open-intelligence graph import-analysis <store>/analyses/<file>.json --actor "your-name"
uv run open-intelligence graph show Devasini --actor "your-name"           # [--json]
uv run open-intelligence graph export-ftm --output DIR --actor "your-name" # FtM JSON lines + OI sidecar
uv run open-intelligence graph revoke-source <sha256> --actor "your-name"
```

- Entities with a shared identifier (LEI, SEC CIK, ICIJ node id) are one entity;
  entities without one stay scoped to their source document. Equal names are
  shown as "possible same entity (NOT merged)".
- Each relationship lists every source assertion: original SHA-256, byte range
  or JSON pointer, exact quotation, extractor or model, support verdict.
  Conflicting values from different sources stay side by side.
- From AI analyses only findings whose quotation is confirmed again against
  the original at the stated byte range are imported; the analysis file's own
  `verified` flag is not trusted.
- `show` and `export-ftm` check the source restrictions of every contributing
  original in the original store (operations `read` and `reference`) and refuse
  the whole output if one is not permitted or no longer stored. `--actor` is
  not authentication.
- Demo without network: `python scripts/tether_graph_demo.py DIR`.
- Mapping, identity rules and what FtM cannot carry: [docs/ftm-mapping.md](docs/ftm-mapping.md).

## Repository layout

```text
src/open_intelligence/
  acquisition/ HTTPS fetcher, GLEIF, SEC, DIP and case-law connectors, CLI commands
  ai/         model adapter, document preparation, extraction, quotation checks
  graph/      entity/relationship store, importers, FollowTheMoney export
  core/       source versions, byte locations, operations, source restrictions
  data/       original store, public/private scopes, safe XML processing
  analysis/   SEC Schedule 13D signature roles (used by the SEC importer)
  documents/  extraction, chunking, full-text and semantic search
  review/     local review interface (read-only adapters, ratings; Streamlit optional)
fixtures/     test inputs (retrieved SEC/GLEIF originals, recorded source responses)
tests/        automated tests
docs/
  sanierungsplan.md   current plan and priorities
  architecture/       architecture descriptions and ADRs
  mvp1/               MVP1 decision records (historical; implementation removed)
  archive/            history of earlier phases (not current instructions)
```

## Documentation

- [Remediation plan](docs/sanierungsplan.md): current priorities and order.
- [Entity store and FtM mapping](docs/ftm-mapping.md).
- [Datashare integration assessment](docs/datashare-integration-assessment.md) (German): build-versus-integrate decision for ICIJ Datashare and FollowTheMoney.
- [Architecture overview](docs/architecture/README.md) and
  [architecture decisions (ADRs)](docs/architecture/decisions/README.md).
  ADRs for enabled capabilities (authorization, source restrictions, external
  AI processing, provenance, storage) remain binding; ADRs for capabilities not
  yet enabled are deferred, not weakened. See [AGENTS.md](AGENTS.md).
- [Archive](docs/archive/README.md): implementation reports, the
  Investigation-Driven Development phase, INV-001 research material and the
  previous README.
- [AGENTS.md](AGENTS.md): working rules for coding agents.

## License

[Apache License 2.0](LICENSE).

### Dokumentorientierte Segmentanalyse (experimentell)

Der neue Modus verarbeitet den vorhandenen Benchmark-Korpus:

```sh
uv run open-intelligence bench run --model gpt-oss-20b --method analysis-segments --doc 21/7322 --out work/phase2-final
```
 `analysis-full` und
`analysis-structured` behalten ihre bisherigen Prompts und ihr Verhalten.

Segmente enthalten unveränderten Text, stabile IDs, Seiten und exakte UTF-8-
Positionen im geprüften Extraktionstext; dies sind **keine PDF-Bytepositionen**.
Überschriften, vorherige Absätze, Sprecherhinweise und Tabellen werden als
heuristische Kontextreferenzen mitgegeben. Zusätzliche Zitate einer Aussage
werden separat geprüft und durch `bench show` angezeigt. `bench show --json`
zeigt alle Segmente, Kontextreferenzen, Prüfsummen und Belege. `bench estimate`
berücksichtigt den tatsächlich serialisierten Segmentkontext.

Die vier bisherigen Bewertungsdimensionen bleiben unverändert: Zusatzbelege
verbessern nicht nachträglich die Phase-1-Abdeckungsmetrik. Semantische Stützung
und unabhängige Bestätigung bleiben unbewertet. Große unteilbare Segmente werden
mit Fehlermeldung abgelehnt, niemals still gekürzt. Ergebnis und Grenzen:
[Phase-2-Auswertung](docs/phase2-segment-pipeline.md).

### Single API benchmark through GitHub Actions

Add the label `run-bench-api-single` to PR #88 on branch
`eval/local-vs-api-document-analysis` to authorize the `bench-api-single.yml`
workflow to send public corpus document 21/7322 to OpenAI (`gpt-5.1`,
`analysis-full`). It uses repository secret `OI_MODEL_API_KEY`, the catalogue's
fixed OpenAI endpoint, 32,000 maximum output tokens, and a USD 1.00 limit per run. It makes one generation
request without retries; rerunning an existing Actions run skips the paid job.
Removing and re-adding the label can incur another USD 1.00; this is not a
persistent account-wide budget. Inputs, outputs, provenance and the cost ledger
are kept in Actions artifact `bench-api-single-RUN_ID` for 30 days. Download it
before expiry. The existing phase-B workflow remains dry-run only. The known
page-transition verification bug still requires manual evidence inspection;
a successful job is not a semantic quality or truth assessment.

### Experimental source-grounded analysis review

Label `run-bench-api-review` on PR #88 starts one separate review of the successful
API analysis from Actions run 43884131587, with the input JSON pinned by SHA-256.
The existing adapter and cost ledger enforce a USD 1 limit with 32,000 maximum
output tokens. The reviewer receives the complete permitted original text and
proposed statements/summary, without the reference answers or prior review notes.
Its semantic assessments and revisions are model proposals, never independent
corroboration. Proposed evidence receives separate historical text-match and
strict verbatim/page/length checks. Input and previous ratings remain unchanged.
Artifact `bench-api-review-RUN_ID` retains the request, raw answer, checks and ledger
for 30 days. No automatic retry; each new label event can incur another USD 1.

### Zeilenverweise statt abgeschriebener Zitate (experimentell)

```sh
uv run open-intelligence bench run --model gpt-oss-20b --method analysis-lines --doc 21/7322
```

Das Modell sieht das Dokument mit Zeilennummern (`L17| …`) und nennt als Beleg nur
Zeilenbereiche. Zitat, Seite und Byte-Positionen schneidet der Code aus dem geprüften
Extraktionstext; ungültige Verweise werden abgelehnt und nach Grund gezählt. Exakte Belege
zeigen nur, dass die Zeilen in der Quelle stehen; semantische Stützung bleibt `not_assessed`,
die Zusammenfassung bleibt ungeprüfter Freitext. Ergebnis des ersten Vergleichs (exakte Belege,
aber weniger und weniger eigenständige Aussagen, kein Standard):
[docs/test1-zeilenverweise.md](docs/test1-zeilenverweise.md).

### Abschnittsweise belegte Aussagen (experimentell)

```sh
uv run open-intelligence bench run --model gpt-oss-20b --method analysis-sections --doc 21/7322
```

Ein Aufruf je inhaltlichem Abschnitt (aus der vorhandenen Segmentierung) mit getrennt gezeigtem
Kontext. Belege nur über Zeilenverweise im eigenen Abschnitt, vom Code geschnitten; Kontextstellen
werden getrennt gespeichert und nie zu Belegen. Aussagen werden mit Abschnitt zusammengeführt,
ohne Zusammenfassung; Aussagetexte sind KI-Vorschläge. Erster Vergleich: mehr wesentliche Inhalte
und wieder erfasste Forderungen, aber neue Sprecher- und Bedeutungsfehler und etwa vierfache
Laufzeit; kein Standard. Bericht: [docs/test2-abschnitte.md](docs/test2-abschnitte.md).
