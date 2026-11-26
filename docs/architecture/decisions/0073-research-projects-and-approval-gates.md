# ADR-073: Research Projects with an Agreed Publication Goal and Deterministic Approval Gates

Status: Proposed

Decision context: Owner request of 26 November 2026 (Europe/Berlin) for a dialogue-oriented AI research planner for Open Intelligence and Denkgut ("Architekturauftrag: Dialogorientierter KI-Rechercheplaner"). Concept and open questions: [docs/rechercheplaner.md](../../rechercheplaner.md). Not accepted until the owner accepts it.

Historical relationship: Takes over, in a narrow form for research projects only, the principles of the deferred [ADR-011](0011-hybrid-planning-authority.md) (AI proposes, deterministic validation, human approval), [ADR-018](0018-human-editable-ai-plans.md) and [ADR-026](0026-meaningful-plan-control-with-optional-technical-inspection.md) (editable, understandable plans) and [ADR-024](0024-one-analytical-mandate-per-run.md) (one immutable mandate per execution). Analysis Runs, Packs, dependency graphs and contracts stay deferred. Applies [ADR-001](0001-core-is-not-a-truth-authority.md), [ADR-016](0016-mandatory-provenance-core.md), [ADR-062](0062-research-workspaces-and-purpose-bound-release.md), [ADR-068](0068-knowledge-layer-and-editorial-workplace.md) and [ADR-070](0070-durable-identifiers-for-knowledge-objects.md).

## Context

More connected sources make unfocused research likely. The owner wants the research question to steer the research and the publication goal to bound its scope, with explicit human approval before any automated research. ADR-062 already describes a workspace as one investigation with a question and purpose, but there is no object for the question, the agreed goal or the approved plan, and the deferred Run ADRs were written for a general analysis engine that is not planned.

## Decision

- A **research project** (Rechercheprojekt) lives in one workspace, in its knowledge database, as a store class next to `Articles`. Command line and Redaktion are thin adapters over it. Its documents are originals of the workspace and members of one case; its findings are claims with evidence. No second store for documents or claims.
- A project moves through fixed states (conversation, agreed, concept in work, approved, running, paused, waiting for decision, interrupted, closed, cancelled). Transitions are code, not model output.
- The **planning conversation** is stored append-only. Assistant messages are proposals and never authoritative.
- The **agreement** (Vereinbarung: title, research question, interest, relevance, audience, format, word limit, sub-questions, outline, perspectives and counter-positions, time and place, exclusions, expected findings) is versioned. A confirmed version is immutable and identified by the SHA-256 of its content. Confirmation is gate **P1**.
- The **research concept** (questions, tasks, sources, criteria, budgets, outline with word budgets) is versioned, deterministically validated and approved by a person: gate **P2**. Only an approved version whose stored SHA-256 matches its content can start automated research. A material change (scope, questions, format, length, budget, sources, permissions, external-AI rules) is a new version and needs approval again: gate **P3**. A stop at a limit or a proposal to close waits for a person: gate **P4**. Closing a question or project, including "not conclusively answerable", is gate **P5**.
- Approval records name the person, time, version and SHA-256. Store functions that write them accept only a person as actor and are called only from form and command handlers, never from the execution loop. No model can approve.
- **Execution outcome and result are separate:** a stop reason (tasks done, limit reached, cancelled, error) and a result decided by a person (answered, partly answered, not conclusively answerable). Reaching a limit is never a result.
- No planner gate replaces an existing one: claim assessments, passage review, article release, preflight export and publication stay as they are. An approved research concept confirms no claim.

## Rationale

The bounds that keep research focused must hold whatever the model does, so they are states, versions and checks in code. Keeping the project inside the workspace's knowledge database reuses isolation, identifiers, blocking, deletion and later migration instead of adding a parallel model.

## Consequences

### Positive

- Research is traceable to a confirmed question and an approved concept version; a model change loses no state.
- The same gates work without any model (hand-written concepts and queries), so the steps can be built before local AI proposals.

### Trade-offs

- More explicit steps before research starts; a small change of scope needs a new concept version.
- New tables in the knowledge database and their coverage by deletion and migration.

## Non-Decisions

Exact field schemas, the case role for general sources, whether several projects may share a case, roles that may approve once there are several users (Schritt E), and the UI layout beyond the Redaktion's existing technology.

## Related Architecture

[ADR-074](0074-bounded-adaptive-research-execution.md), [ADR-075](0075-connector-catalogue-and-outbound-search-queries.md), [docs/rechercheplaner.md](../../rechercheplaner.md), [docs/plan.md](../../plan.md).
