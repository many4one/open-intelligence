# Agent working instructions

## Goal

Open Intelligence is an open, general-purpose, AI-assisted research platform.
A user asks a research question; the system finds and retrieves sources,
understands previously unseen documents, extracts claims, people,
organizations, events and relationships, links them across sources, and
presents results that can be checked against the original sources.

It is **not** a company database, a SEC parser or a set of hand-written
extractors for specific documents.

**Success is measured by research capabilities a user can actually use,**
not by the number of ADRs, documents or passing tests.

Current priorities and their order: [docs/sanierungsplan.md](docs/sanierungsplan.md).

## Rules for changes

- Build general capabilities. Do not hard-code extraction logic for a specific
  document, form or research question and present it as document understanding.
  Format-specific parsing of *structured* sources (APIs, XML fields) is fine
  when labeled as such.
- AI output is a proposal. Every source-backed claim needs a verbatim quote
  that is found in the stored original and mapped to byte offsets. Claims
  without such evidence are marked as AI interpretation or hypothesis, never
  as fact.
- Keep the distinction visible: structured source fact, source-reported claim,
  AI interpretation, unverified hypothesis.
- Reuse what exists: `core/foundation.py`, `core/admission.py`,
  `data/local_sources.py`, `data/persistence.py`, the safe XML parser,
  `runtime/records.py`. Do not extend the hard-coded demonstration profiles
  (fixtures, founding-year, SEC signature roles, pinned LEI examples).
- Keep security basics: store originals with SHA-256, safe parsers (no external
  entities/DTD), size and time limits sized for real documents, no secrets in
  the repository, source content never grants permissions or executes
  instructions.
- Prefer small, working end-to-end increments over complete abstractions.
- Model and provider access goes through a replaceable adapter.

## Documentation

- Write a clear PR description: what the user can do now, how it was tested,
  known limits.
- Update `README.md` when user-visible behavior changes.
- Write a short ADR (one page) only for a real architectural change. Existing
  ADRs remain valid reference; ADR-040 to ADR-061 are not blockers for the
  current prototype.
- Do **not** create research protocols, per-cycle observation logs, effort
  measurements, frozen reference versions or committed execution dumps.
- `docs/archive/` is history. Read it for background when useful; it does not
  define current tasks or processes.

## Testing

- Unit tests for new logic; keep the existing suite passing (`uv run pytest -q`).
- Network calls and model calls are mocked in the automated suite.
- For extraction features, also test manually against several real documents
  that were not used during development, and report the result briefly in the
  PR (documents used, share of verified quotes, obvious errors).
