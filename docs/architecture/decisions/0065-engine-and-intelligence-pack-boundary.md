# ADR-065: Engine and Intelligence Pack Boundary

Status: Accepted

Decision context: Target architecture extension, owner decision **N4=A**.

Acceptance reference: Project-owner approval of N4=A on 26 October 2026 (Europe/Berlin) for documentation, after two architecture review rounds. See the [target architecture overview](../target-architecture.md). Acceptance records responsibilities; it selects no Pack format, SDK or sandbox technology.

Historical relationship: The [Intelligence Pack Model](../intelligence-pack-model.md) remains the binding basis, including optional executable extensions and first-class proprietary algorithms. This decision makes the boundary with the engine explicit, applying [ADR-004](0004-general-intelligence-is-a-pack-not-core-functionality.md), [ADR-006](0006-pack-composition-does-not-imply-quality-improvement.md), [ADR-007](0007-ai-generated-packs-receive-no-privileged-trust.md), [ADR-012](0012-non-destructive-pack-composition.md), [ADR-035](0035-host-controlled-access-and-pack-restrictions.md), [ADR-053](0053-publication-adoption-and-execution-trust-boundaries.md) and [ADR-059](0059-multimodal-assets-and-original-integrity.md). No earlier decision is superseded.

## Context

Domain work such as Cum-Ex transaction timelines, funding constellations or specialized Entity Resolution needs real algorithms, not only declarations. The engine must still guarantee permissions, Provenance and integrity, whoever wrote the Pack code.

## Decision

- Every Pack declares its identity and version, domain capabilities, input and output requirements (ADR-030), dependencies, required engine capabilities and Evaluation requirements.
- A Pack may contain executable domain algorithms. Examples are Company, Cum-Ex, EU Funds and Lobby Intelligence, specialized Entity Resolution rules, and domain timeline and graph analyses.
- Domain specialization comes from selected and combined Packs, not from separate public data stores.
- The **engine** is responsible for data access and permissions, Provenance, original integrity, mandatory quotation verification, retrieval, storage, the Analysis Runtime, budget control, releases and enforcement of restrictions.
- **Packs** contain domain rules, algorithms and analysis methods. They access data, models and other resources only through controlled engine interfaces. Their outputs are new attributable artifacts written through the engine (ADR-012), with Provenance recorded by the engine, including the Pack version and code state (ADR-016). A Pack cannot mark checks as passed, embed credentials or lift restrictions (ADR-035, ADR-039).
- The **Host decides how Pack code is executed.** An engine SDK alone is not a security sandbox. Untrusted code needs suitable isolation (ADR-053, ADR-059); running code without isolation is a deliberate Host trust decision. Human-written and AI-generated code receive the same treatment (ADR-007).
- Combinations of Packs are evaluated on their own (ADR-006). Changed Pack code is a changed configuration whose earlier Evaluation must be reassessed (ADR-050).
- Adding a Pack to an investigation creates a new linked Analysis Run (ADR-024). Valid earlier results may be reused with Provenance, current permissions and staleness rules (ADR-027, ADR-029, ADR-034).
- Domain web applications use the same engine and public knowledge base. They differ by their interface and a preset, versioned and evaluated Pack combination (the Pack model's execution configuration). Users may add further permitted Packs. No separate “research profile” mechanism is introduced. Publishing analysis results follows the existing review, release and disclosure rules (ADR-041 to ADR-046).

## Rationale

Declarations make Packs comparable and evaluable; executable logic makes them useful. A hard engine boundary and Host-chosen execution keep both from weakening guarantees, without requiring a plugin or microservice architecture.

## Consequences

### Positive

Domain experts and developers can add real analysis methods. Permissions, Provenance and checks stay with the engine for every Pack.

### Trade-offs

Isolating untrusted code costs effort and performance. Every relevant combination needs its own Evaluation basis.

## Non-Decisions

- **OPEN QUESTION:** Pack format, SDK interface, loading and registry, sandbox technology, signatures and packaging, composition and conflict-resolution algorithms.
- No plugin framework, microservice architecture or runtime technology is selected.

## Related Architecture

- [Intelligence Pack Model](../intelligence-pack-model.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [ADR-053: Publication, Adoption and Execution Trust Boundaries](0053-publication-adoption-and-execution-trust-boundaries.md)
- [ADR-062: Research Workspaces and Purpose-Bound Release](0062-research-workspaces-and-purpose-bound-release.md)
- [Target architecture overview](../target-architecture.md)
