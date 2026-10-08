# ADR-028: Resource ranges and bounded exploration policies

Status: Accepted

Decision context: Architecture v0.6 simplification pass.

Historical relationship: Refines ADR-015's human resource-control model and complements ADR-020; hard-limit enforcement and configurable autonomy remain unchanged. ADR-024 governs new Runs for material scope/resource-policy changes; prior in-Run Plan-reduction language cannot change an active mandate.

## Context

Resource control need not require users to type a monetary ceiling or conflate technical consumption with customer pricing.

## Decision

- Budget/resource control remains an internal first-class capability informing planning and enforced hard limits. Users need not manually specify a monetary or technical budget.
- The system may estimate consumption as uncertain ranges, propose understandable execution options, and refine estimates during execution; ranges are not guarantees or permission to exceed limits.
- Support conceptual exploration policies: strict (limited exploration/tighter predictability), adaptive (dynamic work within an accepted range, suitable default behavior), and dynamic (broader exploration within explicit boundaries). These are not fixed product names, tiers, algorithms, or numeric thresholds.
- Exploration/resource policy and autonomy policy are independent concerns: adaptive behavior does not remove Supervised oversight or approval requirements.
- Resource dimensions may include external AI/API cost, local CPU/GPU usage, wall-clock time, tokens, service/model calls, and storage/other significant resources. Technical resource cost is not commercial customer price.
- Execution within an accepted range may adapt under ADR-025; broadening the accepted resource policy or materially changing analytical scope requires a new linked Run under ADR-024. AI cannot grant itself more resources; reductions and incomplete work remain traceable and understandable.

## Rationale

Understandable resource choices can preserve enforcement and autonomy boundaries without requiring manual low-level accounting.

## Consequences

### Positive

Operators can select useful exploration latitude while retaining meaningful estimates and hard resource boundaries.

### Trade-offs

Consumption estimates are uncertain, and broader exploration can increase cost or runtime without improving analytical quality.

## Non-Decisions

Detailed accounting/reservations, range-estimation algorithms, policy precedence, enforcement mechanisms, numeric ceilings, commercial pricing, margin, billing, subscriptions, credits, and business model remain undecided and outside this runtime decision.

No implementation technology, detailed schema/API, deployment arrangement, licence, pricing, or product choice is introduced.

## Related Architecture

- [ADR-015](0015-budget-as-a-first-class-runtime-constraint.md)
- [ADR-020](0020-policy-controlled-autonomy.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Overall Architecture](../overall-architecture.md)
- [Vision](../vision.md)
- [Provenance and Evidence](../provenance-evidence.md)
