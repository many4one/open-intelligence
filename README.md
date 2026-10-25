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

What does not exist yet: network retrieval, AI/LLM document analysis,
entity linking, a knowledge graph, follow-up questions.

The next milestone is a small end-to-end research: enter any company name,
search GLEIF and SEC EDGAR, download documents, let an AI extract entities,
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

## Repository layout

```text
src/open_intelligence/
  core/       source versions, byte references, claim admission
  data/       source capture, safe XML processing, original storage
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
