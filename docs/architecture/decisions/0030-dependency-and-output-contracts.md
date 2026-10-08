# ADR-030: Dependency and Output Contracts

Status: Accepted

Decision context: Architecture v0.7. Accepted owner decisions: **1C — Contractually Defined Dependencies** and **5C — Combined Contract Authority**.

Historical relationship: Extends ADR-010's dependency-aware execution and ADR-011's validation responsibility. Refines the contract questions left open in ADR-024/025/027/029 without changing their Run, adaptation, reuse, or historical-output boundaries. Earlier ADR files remain historical records.

## Context

Technical connectivity does not establish that an input is suitable for an analytical purpose. Composed Packs and components may require different context, coverage, evidence, identity, or temporal characteristics. AI-generated requirements need an authority boundary rather than becoming permissions or exemptions from binding requirements.

## Decision

- Each executable Analysis Step must have an explicit, validated **dependency contract**: semantic requirements governing input admissibility, output characteristics, and downstream usability, integrated into the validated Run plan. The contract is a conceptual responsibility, not a mandatory persisted object or schema.
- Distinguish required inputs, optional inputs, conditionally required inputs and their triggering conditions, explicitly accepted partial inputs and their limitations, and incompatible or invalid inputs. Optional does not mean invalid content may be silently accepted. A partial-input allowance must state what work and output uses it permits; it does not silently waive a required dependency.
- Required output characteristics and conditions for downstream consumption must be explicit. Relevant requirements may concern meaning, coverage, evidence/context, identity, time, quality, uncertainty, and applicable restrictions. A technically successful Attempt is insufficient to establish that its output is usable by a particular consumer.
- Compatible component and Intelligence Pack specifications supply dependency and output requirements. AI may propose additional task-specific requirements. Runtime integrates and validates the resulting **effective contract** against the accepted mandate, applicable platform/organizational policies, permissions and data restrictions, Pack/component compatibility, accepted resources, and required output/quality constraints. Effective contract means the applicable validated requirements for the Step, not a new authority or serialization format.
- AI proposals cannot override binding requirements. Packs cannot grant capabilities, weaken binding contracts, or override higher-level restrictions. Incompatible requirements must remain visible and cannot be silently bypassed; affected execution must not proceed until a permissible effective contract is validated. Contract validation determines admissibility, not analytical truth.
- Runtime enforces the effective contract at execution and downstream consumption, including the actual input/output context and current authorization. Adaptive work requires validated contracts too. An adaptation that materially changes the mandate requires a new linked Run under ADR-024; no in-Run analytical Plan Revision is introduced.
- Contracts are modality-neutral. They may concern captured documents, structured datasets or records, images, other media, knowledge objects, derived artifacts, or future domain components. No document/text conversion or universal data schema is required. Originals, derived content, Claims, Evidence, Findings, and Interpretations retain their distinct meanings.
- Contract origins, applicable specification versions, proposed additions, validation/authority, actual inputs and outputs, permitted partial use, failed requirements, and downstream consumption basis must remain Provenance-traceable under ADR-016. Meaningful consequences are understandable without requiring users to inspect dependency graphs.

## Rationale

Combined specification and task requirements provide meaningful analytical dependencies while separate Runtime validation preserves authority, compatibility, and traceability.

## Consequences

### Positive

Missing requirements and unusable outputs cannot disappear behind successful scheduling. Compatible composed analysis can distinguish acceptable partial work from unmet obligations across content types.

### Trade-offs

Semantic compatibility requires more context than technical connections. Incomplete or conflicting specifications can block work, and an AI suggestion cannot make such conflicts safe by itself.

## Non-Decisions

- **OPEN QUESTION:** Contract representations, domain-specific quality criteria, compatibility assessment methods, conditional-dependency evaluation details, and validation mechanisms. The conceptual responsibilities and required distinctions are decided.
- **OPEN QUESTION:** Final policy precedence and conflict-resolution algorithm; this ADR establishes no new permission hierarchy.
- Claim creation authority, final Claim/Evidence/locator schemas, and the derived Claim versus Interpretation boundary remain open.
- No scheduler, graph traversal, schema, serialization, API, storage, implementation technology, specialized subsystem, product tier, pricing, licensing, or business-model choice is selected.

## Related Architecture

- [ADR-010: Dependency-graph execution](0010-dependency-graph-execution.md)
- [ADR-011: Hybrid planning authority](0011-hybrid-planning-authority.md)
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-025: Mandate-bounded adaptive execution](0025-mandate-bounded-adaptive-execution.md)
- [ADR-031: Adaptive Partial-Input Execution](0031-adaptive-partial-input-execution.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md#dependency-and-output-contracts)
- [Intelligence Pack Model](../intelligence-pack-model.md)
- [Source Ingestion and Document Processing](../source-ingestion-and-document-processing.md)
