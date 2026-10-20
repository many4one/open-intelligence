# ADR-038: Retrieval Coverage and Limitations

Status: Accepted

Decision context: Architecture v0.8. Accepted owner decision: **4B — Explicit Retrieval Coverage and Limitations**.

Historical relationship: Extends Source Ingestion's acquisition/processing limitations and ADR-030/031's admissibility and partial-input contracts into retrieval. Preserves ADR-032's separate execution/completeness dimensions, ADR-033 uncertainty, ADR-016 Provenance, and ADR-023's understandable human model. It does not replace existing outcomes or supersede an accepted decision.

## Context

A successful search can examine only part of the intended information. No returned match may reflect filters, unavailable content, inadequate processing, or lack of permission. Reporting internal search details can itself reveal protected source existence or metadata.

## Decision

- Retrieval must distinguish requested scope from actually examined information. Preserve relevant exclusions, inaccessible sources, unavailable information, processing gaps, search limitations, incomplete coverage, and unknown extent rather than equating a completed retrieval operation with fulfilled analytical coverage.
- Distinguish no matching results from absence of evidence, and both from insufficient or unauthorized search coverage. A no-match result describes selection within its actual examined context; it does not by itself establish that a relationship, event, or other fact does not exist.
- Distinguish unknown, unavailable, inaccessible, invalid, and not-requested information where analytically relevant. Those meanings must not collapse into a generic empty result or silently become a false condition in downstream analysis. These are semantic distinctions, not a final status taxonomy or schema.
- Where relevant, preserve temporal coverage, selected/captured versions, applicable filters, actual search scope, known selection/strategy limitations, and processing readiness. Retrieval success establishes neither completeness nor analytical truth, and no exhaustive-search guarantee is implied.
- Provide permitted downstream analysis enough context to evaluate usability against ADR-030 dependency/output contracts. Insufficient context or coverage may require qualified use, deferral, authorized alternatives, partial execution, or blocking under ADR-031; it cannot silently relax requirements or narrow the immutable mandate.
- Preserve separate execution outcomes, required-work fulfillment, coverage/completeness, support/uncertainty, and review/acceptance under ADR-032. Relevant gaps and uncertainty survive downstream use under ADR-033, including when the result is reused, summarized, or combined with other information.
- Coverage information disclosed to users or components must itself respect access restrictions. Result counts, titles, document identifiers, scores, existence checks, error messages, and coverage reports must not leak protected content, identities, membership, or source existence. Denial and gap explanations must be limited to what the recipient may learn.
- Permitted internal traceability may be more detailed than consumer disclosure, but internal accountability cannot become an alternate disclosure path. When details cannot be revealed, convey an authorized limitation sufficient to avoid a misleading claim of complete coverage; do not reveal protected source facts merely to explain why coverage is limited.
- Human-facing results must make consequential limits understandable without mandatory inspection of retrieval algorithms or technical metadata. Precise, permitted retrieval and consumption context remains attributable under ADR-016.

## Rationale

Explicit coverage protects analytical conclusions from technical success assumptions. Restricted disclosure protects sources while allowing consumers to understand that conclusions remain limited.

## Consequences

### Positive

No-match and incomplete-search results remain usable within their actual limits. Consumers can distinguish an unknown conclusion from a supported negative finding without receiving unauthorized source details.

### Trade-offs

Coverage may remain unknown or only broadly describable. Access restrictions can limit independent verification, and usable output may require qualifications even after technically successful retrieval.

## Non-Decisions

- No universal numeric coverage score, exhaustive retrieval guarantee, final coverage vocabulary, or uniform disclosure wording is required.
- **OPEN QUESTION:** Detailed coverage representations, task-specific sufficiency criteria, retrieval algorithms, and metadata-leakage prevention mechanisms.
- **OPEN QUESTION:** Policy-evaluation details, cross-boundary/multi-user isolation, schemas, APIs, and storage/retrieval technologies.

## Related Architecture

- [ADR-030: Dependency and Output Contracts](0030-dependency-and-output-contracts.md)
- [ADR-031: Adaptive Partial-Input Execution](0031-adaptive-partial-input-execution.md)
- [ADR-032: Completeness and Execution Outcome Separation](0032-completeness-and-execution-outcome-separation.md)
- [ADR-033: Structured Uncertainty and Domain Extensions](0033-structured-uncertainty-and-domain-extensions.md)
- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-037: Composable Retrieval Capabilities](0037-composable-retrieval-capabilities.md)
- [Retrieval and Information Access](../retrieval-and-information-access.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [Provenance and Evidence](../provenance-evidence.md)
