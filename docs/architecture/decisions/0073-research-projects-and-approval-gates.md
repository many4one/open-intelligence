# ADR-073: Research Projects with an Agreed Publication Goal and Deterministic Approval Gates

Status: Accepted

Decision context: Owner request of 26 November 2026 (Europe/Berlin) for a dialogue-oriented AI research planner for Open Intelligence and Denkgut, and the owner's review of PR #170 on the same day (architecture endorsed; changes required before acceptance; decisions F1–F12). Concept, tests and remaining questions: [docs/rechercheplaner.md](../../rechercheplaner.md). Accepted by the owner on 26 November 2026 (Europe/Berlin), explicitly, after the third review of PR #170. Accepted means binding for the steps that build it (Geltung „geplant“); nothing of it is implemented yet.

Historical relationship: Takes over, in a narrow form for research projects only, the principles of the deferred [ADR-011](0011-hybrid-planning-authority.md) (AI proposes, deterministic validation, human approval), [ADR-018](0018-human-editable-ai-plans.md) and [ADR-026](0026-meaningful-plan-control-with-optional-technical-inspection.md) (editable, understandable plans), [ADR-024](0024-one-analytical-mandate-per-run.md) (one fixed mandate per execution) and [ADR-032](0032-completeness-and-execution-outcome-separation.md) (execution outcome is not completion). The general Run, Pack, dependency-graph and contract architecture stays deferred; ADR-020 is not taken over. Applies [ADR-001](0001-core-is-not-a-truth-authority.md), [ADR-016](0016-mandatory-provenance-core.md), [ADR-040](0040-revocation-and-derived-information-lifecycle.md), [ADR-061](0061-persistence-backup-and-deletion-lifecycle.md), [ADR-062](0062-research-workspaces-and-purpose-bound-release.md), [ADR-068](0068-knowledge-layer-and-editorial-workplace.md) and [ADR-070](0070-durable-identifiers-for-knowledge-objects.md).

## Context

More connected sources make unfocused research likely. The owner wants the research question to steer the research and the publication goal to bound its scope, with explicit human approval before any automated research, and then research that works through all agreed questions with as few interruptions as possible. ADR-062 describes a workspace as one investigation, but there is no object for the question, the agreed goal or the approved plan.

## Decision

- **Place.** A research project lives in one workspace, in its knowledge database, as a store class next to `Articles`; command line and Redaktion are thin adapters. Its documents are originals of the workspace and members of **exactly one case per project** (no second collection model; a general member role only if a step needs it). Its findings are claims with evidence. **Structured fields are authoritative**; Markdown is display and export only.
- **Agreement and concept.** The agreement (publication goal, 13 fields including confidentiality of the project) and the research concept (questions, tasks, outbound release, sources, quality criteria, budgets, outline with word budgets) are versioned. A confirmed agreement (gate **P1**) and an approved concept (gate **P2**) are fixed and identified by a content checksum. Only an approved concept whose checksum matches can start automated research. A material change is a new concept version with approval (**P3**). Agreement, concept, notes and candidate metadata are internal context and may be confidential.
- **Gates.** P1 confirm agreement, P2 approve concept, P3 approve change, P4 decide after a halt, P5 close a question or the project with a result (answered, partly answered, not conclusively answerable). Approvals record person, time, version and checksum; their store functions accept only a person and are called only from form and command handlers, never from the execution loop. Until Schritt E the operator approves; later a role.
- **Three states per question, kept apart:** research (technical: open, running, technically complete, blocked), review (pending editorial decisions), and content (only a person decides). Technical completion confirms nothing.
- **Review queue instead of interruption.** Decisions a person must take (model claims that are paraphrase, summary, interpretation, cross-source analysis or conclusion; possible contradictions; suspected source dependencies; source assessments only where a source is load-bearing, a quality problem is decisive, assessments are disputed or a required criterion is unknown; tasks not run, above all counter-evidence searches; non-blocking change proposals; actions with unclear billing; inaccessible candidates; questions awaiting a content decision) are collected without halting. Verbatim claims in system wording with verified quotes need no individual review (ADR-068), unless active contrary evidence exists. Review happens in the existing review view with the original passage directly beside the claim.
- **The whole project halts only** for a necessary change of mandate, an obstacle it cannot resolve, an exhausted total budget (project, workspace or installation), a deadline, or an explicit halt. Met criteria of a single question, a question budget, a source error or a full review queue do not halt it.
- **No gate and no automatic closing replaces a claim assessment.** Claim assessment, passage review, article release, preflight export and publication stay as they are.
- **Deletion takes precedence.** Fixed versions and append-only records are protected against editing, not against legally required deletion (ADR-040/061): protected content is removed from every field; checksums over deleted content are removed; approvals resting on it become invalid and a running project halts; references to deleted objects are removed or marked; records keep only their structure and amounts.

## Rationale

The bounds that keep research focused must hold whatever the model does, so they are states, versions and checks in code. Collecting decisions instead of halting keeps the person's attention on the content a machine cannot check. Keeping the project in the workspace's knowledge database reuses isolation, identifiers, blocking, deletion and migration instead of adding a parallel model.

## Consequences

### Positive

- Research is traceable to a confirmed question and an approved concept version; a model change loses no state.
- The same gates and states work without any model, so the workflow is usable before AI proposals exist.

### Trade-offs

- More explicit steps before research starts; a change of scope needs a new concept version.
- New tables in the knowledge database that deletion and migration must cover.

## Non-Decisions

Exact field schemas; the name of a general case role if one is needed; whether several projects may share a case; roles that may approve after Schritt E; the UI layout beyond the Redaktion's existing technology.

## Related Architecture

[ADR-074](0074-bounded-adaptive-research-execution.md), [ADR-075](0075-connector-catalogue-and-outbound-search-queries.md), [docs/rechercheplaner.md](../../rechercheplaner.md), [docs/plan.md](../../plan.md).
