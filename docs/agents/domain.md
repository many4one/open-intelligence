# Domain Docs

How the engineering skills should consume this repo's domain documentation when exploring the
codebase.

## Layout

Single-context: one glossary (`CONTEXT.md` at the repo root) and one set of ADRs
(`docs/architecture/decisions/`) for the whole repo. Use that ADR folder wherever a skill says
`docs/adr/`.

## Before exploring, read these

- **`CONTEXT.md`** at the repo root.
- **The ADR index**, `docs/architecture/decisions/README.md`, then the ADRs that touch the area
  you're about to work in. `AGENTS.md` says which ADRs are binding and which are deferred.

If `CONTEXT.md` doesn't exist, **proceed silently**. Don't flag its absence; don't suggest creating
it upfront. The `/domain-modeling` skill (reached via `/grill-with-docs` and
`/improve-codebase-architecture`) creates it lazily when terms actually get resolved.

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a
test name), use the term as defined in `CONTEXT.md`. Don't drift to synonyms the glossary
explicitly avoids.

If the concept you need isn't in the glossary yet, that's a signal: either you're inventing
language the project doesn't use (reconsider) or there's a real gap (note it for
`/domain-modeling`).

## Writing an ADR

New ADRs go in `docs/architecture/decisions/`, continuing its numbering. That folder's `README.md`
owns the index, the numbering, the title form and the template: follow it in place of the skills'
own ADR format, and add the new record to its index.

## Flag ADR conflicts

If your output contradicts an existing ADR, surface it explicitly rather than silently overriding:

> _Contradicts ADR-039 (controlled external AI processing), but worth reopening because…_
