# ADR-033: Structured Uncertainty and Domain Extensions

Status: Accepted

Decision context: Architecture v0.7. Accepted owner decisions: **3C — Structured Evidence and Uncertainty** and **8C — Common Uncertainty Minimum with Domain Extensions**.

Historical relationship: Extends the Knowledge Architecture's multidimensional uncertainty and ADR-002/005/008's Evidence, competing Interpretation, and identity boundaries. Complements ADR-016 Provenance and ADR-032 outcome/completeness separation; it changes no Claim-writing or human-resolution authority.

## Context

A single confidence value can hide contradictory evidence, missing context, processing loss, or unjustified assumptions. Domain-specific uncertainty methods need shared meaning without imposing a universal probability or embedding domain assumptions into the Core.

## Decision

- Analytical results must preserve structured evidence and uncertainty context rather than rely on a single universal confidence score. A minimal cross-domain contract must make the result's support, gaps, assumptions, limitations, alternatives, and producing context identifiable to permitted consumers.
- At minimum, identify supporting and contradictory Evidence where available; known missing/incomplete evidence and coverage limitations; explicit assumptions; methodological limitations; Source/processing limitations; alternative hypotheses where relevant; and attribution/Provenance. Unavailable, unknown, or not-applicable context must be explicit where relevant rather than invented or silently treated as an empty set of concerns. This is a semantic minimum, not a set of final fields or a mandatory persisted uncertainty object.
- Preserve separate meanings for source reliability, source modality, extraction and Entity Resolution uncertainty, evidence strength, domain/Interpretation uncertainty, execution success, analytical completeness, and truth. Strong extraction or a successful Attempt cannot repair missing Evidence or prove identity. The Core does not assign a global truth rank.
- Quantitative uncertainty is permitted where methodologically justified. A numerical probability must not be invented or presented as calibrated certainty without a defensible method and attributable basis/limitations. No mandatory universal confidence percentage, combination formula, or Intelligence Score is introduced.
- Domain-specific components may extend the common minimum with appropriate methods and metrics without erasing it or making unlike measures interchangeable. Entity Resolution can express ambiguous identity candidates; scientific components can report statistically justified measures; imaging components can identify spatial/methodological limitations; predictive components can expose forecast uncertainty and validation limits. These are compatibility examples, not commitments to implement those subsystems.
- Competing hypotheses and Interpretations retain independent inputs, Evidence, assumptions, Pack/component/version and actual configuration, identity/temporal context, and review history. Human acceptance remains a separate Assessment or scoped Resolution, not a rewrite of uncertainty or an authoritative Core truth.
- Common context and extensions must remain traceable through permitted downstream use, comparison, and reuse. A consumer must not silently convert unknowns into certainty, discard relevant contradictions, or treat reused outputs as freshly supported. Important uncertainty remains understandable to users without mandatory inspection of technical representations.

## Rationale

A shared semantic minimum permits cross-domain accountability while retaining the methods and distinctions necessary for defensible specialized analysis.

## Consequences

### Positive

Missing support and alternative explanations can travel with outputs across Packs and Runs. Domain-specific uncertainty remains meaningful without a universal confidence number.

### Trade-offs

Uncertainty contexts may be incomplete or incomparable. Meaningful comparison requires method and scope, and restricted evidence access can limit independent assessment.

## Non-Decisions

- **OPEN QUESTION:** Representations, extension compatibility, method-validation/calibration protocols, domain-specific metrics, and detailed comparison methods. The semantic minimum is accepted; no universal serialization or schema is defined.
- No medical, scientific, industrial, imaging, predictive, or streaming subsystem is implemented by these examples.
- Claim creation/refinement responsibilities, Entity Resolution algorithms, source reliability scoring, review governance, technologies, APIs, licensing, pricing, and business model remain undecided.

## Related Architecture

- [ADR-002: Claims and Evidence form the epistemic foundation](0002-claims-and-evidence-form-the-epistemic-foundation.md)
- [ADR-005: Competing Interpretations may coexist](0005-competing-interpretations-may-coexist.md)
- [ADR-008: Entity Resolution decisions are reversible and traceable](0008-entity-resolution-decisions-are-reversible-and-traceable.md)
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-032: Completeness and Execution Outcome Separation](0032-completeness-and-execution-outcome-separation.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md#structured-evidence-and-uncertainty)
- [Knowledge Architecture](../knowledge-architecture.md#uncertainty)
- [Provenance and Evidence](../provenance-evidence.md)
