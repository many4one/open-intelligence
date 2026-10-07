# ADR-018: Human-editable AI plans

Status: Accepted

Decision reference: AR-05-10 — Architecture v0.5.

## Context

Executing AI-generated choices without inspection or editable alternatives hides scope, dependencies, cost, and organizational priorities.

## Decision

- AI-generated Analysis Plans are Draft Plans and must be inspectable/editable by authorized humans before execution.
- Humans may modify selected Packs/versions, Steps, models/components, data sources, external services, budgets, depth, priorities, optional branches, and permitted permissions/constraints.
- AI-selected Packs and significant Steps must provide explainability: selection reason, triggering goal/requirement, expected outputs, dependencies, estimated cost, and expected analytical benefit. Significant automatic model choices and expansions retain equivalent context.
- Edits require Runtime revalidation and required approvals; humans cannot grant rights beyond their own authority. Automatic execution within policy does not remove pre-execution inspectability/editability.

## Rationale

Human control requires a meaningful execution proposal rather than a question immediately becoming an opaque Run.

## Consequences

### Positive

Operators can align proposed scope and resources with their goals and constraints.

### Trade-offs

Explainability estimates can be uncertain, and edits can reveal new incompatibilities or missing permissions.

## Non-Decisions

No Plan Builder UI, editing API, cost/benefit estimator, Pack-selection algorithm, or universal manual approval procedure is selected.

This decision selects no implementation technology, detailed schema/API, licensing terms, pricing, or business model.

## Related Architecture

Related concepts and dependencies: Analysis Request; Draft/Validated Plan; hybrid planning; Control Policy; human authority; Runtime validation.

- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Core Concepts](../core-concepts.md)
- [Provenance and Evidence](../provenance-evidence.md)
