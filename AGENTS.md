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
- AI output is a proposal. Keep three checks separate and report each one
  separately; never let a lower one stand in for a higher one:
  1. **Quote verification** (source integrity): the cited text exists verbatim
     in the stored original at the given byte offsets. This is what Core
     admission checks. It shows the source says this text; it does not show
     that the extracted claim follows from it, and it never shows the claim is
     true.
  2. **Semantic support**: whether the quoted passage actually supports the
     extracted claim (same subject, meaning, date, no negation or
     qualification lost). Until assessed, mark it as unassessed.
  3. **Independent corroboration**: whether independent sources agree.
     Repeated or derived sources do not count as independent.
  A claim without a verified quote is an AI interpretation or hypothesis.
- Keep the distinction visible: value reported by a structured source (e.g. a
  register field), claim reported in a document, AI interpretation, unverified
  hypothesis. A source reporting something is not the same as it being true.
- Reuse what exists: `core/foundation.py`, `data/original_store.py` and
  `data/scope.py`, the safe XML parser (`data/xml_safe.py`), `ai/evidence.py`
  for quotation checks, the connectors in `acquisition/` and the entity store in
  `graph/`. The earlier hard-coded demonstration profiles were removed; do not
  reintroduce document-specific demonstration paths.
- Prefer small, working end-to-end increments over complete abstractions.

## Security and governance boundaries (still binding)

Simplifying documentation does not weaken these. They apply to every change
that touches the capability concerned:

- **Authorization:** the current Host/operator authority decides what may be
  read, processed, stored, combined or deleted. Source content, model output
  and generated instructions never grant authority.
- **Source restrictions and purpose binding:** respect each source's usage
  terms and restrictions, carry them with stored originals and derived claims,
  and combine information only within the permitted purpose.
- **External model processing:** sending content to an external model or
  provider requires that the source restrictions permit it and that it is
  explicitly enabled. Record and disclose which provider, model, configuration
  and content were used. Access goes through a replaceable adapter.
- **Provenance:** every derived item records its originals (with SHA-256 and
  byte offsets), the producing component and model/configuration, and its
  uncertainty and limitations.
- **Original integrity and resource limits:** safe parsers (no external
  entities/DTD), size and time limits sized for real documents, integrity
  checks on stored originals, no secrets in the repository.

ADRs that govern a capability which is enabled remain binding, in particular
ADR-001/002 (Core is not a truth authority; Claims and Evidence), ADR-016
(provenance), ADR-033 (uncertainty), ADR-035/036 (access, restrictions,
purpose-bound combination), ADR-039 (external AI processing), ADR-040
(revocation of derived information) and ADR-058/059/061 (storage, original
integrity, persistence and deletion). ADRs for capabilities that are not
enabled yet (e.g. collaborative review workflows, releases and publication,
external actions, evaluation governance, community registry, multi-tenant
isolation) are deferred: they need no implementation now, must not be
contradicted, and apply as soon as that capability is enabled.

## Documentation

- Write a clear PR description: what the user can do now, how it was tested,
  known limits.
- Update `README.md` when user-visible behavior changes.
- Write a short ADR (one page) only for a real architectural change. See the
  section above for which existing ADRs are binding and which are deferred.
- Do **not** create research protocols, per-cycle observation logs, effort
  measurements, frozen reference versions or committed execution dumps.
- `docs/archive/` is history. Read it for background when useful; it does not
  define current tasks or processes.

## Testing

- Unit tests for new logic; keep the existing suite passing (`uv run pytest -q`).
- Network calls and model calls are mocked in the automated suite.
- For extraction features, also test manually against several real documents
  that were not used during development, and report the result briefly in the
  PR (documents used, share of verified quotes, and a manual check of
  semantic support on a sample). A verified quote rate alone is not a quality
  measure.
