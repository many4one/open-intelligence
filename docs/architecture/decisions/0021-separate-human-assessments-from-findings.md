# ADR-021: Separate human Assessments from Findings

Status: Accepted

Decision reference: AR-05-13 — Architecture v0.5.

## Context

A mutable review status on a Finding erases independent judgement, disagreement, and changes of opinion.

## Decision

- Findings are immutable analytical outputs. Human review is represented by separate append-only Assessment artifacts, not mutable Finding state.
- Multiple people may independently assess the same Finding; conflicting Assessments remain visible.
- Support Assessment decisions ACCEPT, REJECT, UNCERTAIN, and NEEDS_REVIEW, distinct from execution and Resolution states.
- An analyst changing their opinion creates a new Assessment that explicitly SUPERSEDES their earlier Assessment without rewriting it or automatically superseding others' judgements.
- Assessments retain actor, target, considered inputs/Evidence, rationale/context, time, scope, and decision history. Finding does not replace Claim or Interpretation.

## Rationale

Disagreement and reconsideration are analytical information with their own Provenance.

## Consequences

### Positive

Independent human judgement can be compared and audited without damaging machine-output history.

### Trade-offs

Consumers must distinguish multiple assessments and supersession rather than read one mutable acceptance flag.

## Non-Decisions

No Finding/Assessment schema, identity format, mandatory intermediate epistemic layer, voting algorithm, Claim-creation policy, or complete review procedure is selected.

This decision selects no implementation technology, detailed schema/API, licensing terms, pricing, or business model.

## Related Architecture

Related concepts and dependencies: Finding; Human Review; Claims/Interpretations; Provenance; supersession; Resolution; ADR-005.

- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Core Concepts](../core-concepts.md)
- [Provenance and Evidence](../provenance-evidence.md)
