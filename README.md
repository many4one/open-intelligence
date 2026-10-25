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

## Current status (October 2026)

**Early prototype. Not yet an AI research tool.**

What exists and works (Python, tested, CI green):

- **Source acquisition from SEC EDGAR and GLEIF:** search by company name,
  look up by CIK or LEI, download original records and filing documents, and
  store them durably with SHA-256, source URL, retrieval time and source
  restrictions. See [Search and download sources](#search-and-download-sources).
- Storage of source originals with SHA-256 integrity checks (SQLite).
- Exact byte-offset references from every claim to its original source.
- Independent admission check: a proposed claim is only admitted if its cited
  evidence exists at the referenced bytes of the stored original. This checks
  source integrity only; it does not establish that the evidence semantically
  supports the claim or that the claim is true.
- Safe XML processing (no external entities/DTDs, size and time limits).
- Run records that show which component produced what.

What exists only as fixed demonstrations (kept as regression tests, not
extended):

- A founding-year comparison on two synthetic text files.
- Inspection of six pinned GLEIF LEI example records.
- Extraction of the first two signature roles from one SEC Schedule 13D filing.

What does not exist yet: AI/LLM document analysis, entity linking, a
knowledge graph, follow-up questions.

The next milestone is AI analysis of the acquired documents: let an AI extract entities,
claims and relationships from previously unseen documents, verify that every
quote exists in the original, show separately whether semantic support and
independent corroboration have been assessed, and let the user ask follow-up
questions. See the
[remediation plan](docs/sanierungsplan.md) (German).

## Quick start

Requires Linux, Python 3.12 and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/many4one/open-intelligence.git
cd open-intelligence
uv sync --locked
uv run --locked pytest -q
```

Run the existing demonstrations:

```sh
uv run --locked open-intelligence analyze-fixture --actor "your-name"
uv run --locked open-intelligence analyze-lei --actor "your-name"
uv run --locked open-intelligence analyze-sec --actor "your-name" \
  --source fixtures/inv-001/verified-acquisition/SEC.body \
  --source-id https://www.sec.gov/Archives/edgar/data/1830081/000110465925010616/primary_doc.xml \
  --sha256 8da12be8c382e595528d2ed2de6df49b5c2510b73a96718af1699a939dc8f24f \
  --byte-length 14450 --role-scope first-two
```

Add `--json` for the full structured record. See [DEVELOPMENT.md](DEVELOPMENT.md)
for details.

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
  addressed by SHA-256. Identical bytes are stored once; every retrieval is
  recorded. There is no automatic expiry.
- The output says clearly whether nothing was found, several candidates
  exist, the provider is unavailable or rate-limiting, a download failed, an
  original was stored, or identical bytes were already stored. Exit codes:
  0 success, 1 nothing found, 2 usage/authorization, 3 partial, 4 failed,
  5 integrity check failed.
- Stored data is what the registry or filer reports, not verified fact.

## Repository layout

```text
src/open_intelligence/
  acquisition/ HTTPS fetcher, GLEIF and SEC connectors, CLI commands
  core/       source versions, byte references, claim admission
  data/       original store, source capture, safe XML processing
  analysis/   current demonstration extractors
  runtime/    run execution, records, demonstration profiles
fixtures/     test inputs (synthetic files and retrieved SEC/GLEIF originals)
tests/        automated tests
docs/
  sanierungsplan.md   current plan and priorities
  architecture/       architecture descriptions and ADRs
  mvp1/               MVP1 decision records
  archive/            history of earlier phases (not current instructions)
```

## Documentation

- [Remediation plan](docs/sanierungsplan.md): current priorities and order.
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
