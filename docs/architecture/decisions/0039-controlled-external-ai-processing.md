# ADR-039: Controlled External AI Processing

Status: Accepted

Decision context: Architecture v0.8. Accepted owner decision: **5C — Controlled External AI Processing**.

Historical relationship: Extends the Pack model's Host-granted AI capabilities and usage/disclosure boundaries, ADR-016's actual AI execution Provenance, and ADR-024/025's mandate-compatible model choices. Preserves ADR-030/031's contracts and permitted partial execution. It neither selects a provider nor supersedes an accepted decision.

## Context

AI processing may run locally or involve an external destination. Permission to inspect confidential information does not establish permission to send that information, derived context, or metadata to another processor. A Pack's model requirement and an AI component's tool request cannot create disclosure authority.

## Decision

- Both local and external AI processing remain architecturally possible. Both require permitted operations; external AI processing additionally constitutes a separately authorized information-use and disclosure boundary.
- An external invocation is permitted only when the Host-authorized capability, actual task purpose, applicable mandate and restrictions, and disclosure policy allow it. Permission to read information does not imply permission to transmit it externally.
- Sending source content, derived content, prompts, embeddings, extracted Claims, context, metadata, or analytical results to an external provider or processing destination must respect all applicable restrictions. A retrieval or indexing operation that invokes external AI crosses this boundary too.
- Data minimization and approved privacy transformations may be used where appropriate. A transformed, summarized, redacted, pseudonymized, or otherwise reduced representation is not automatically authorized for transfer; residual disclosure and inference risks remain subject to the applicable authorization.
- Providers and processing destinations receive no permission merely because an AI component, Pack, prompt, retrieved document, or tool output requests it. Untrusted retrieved content and tool outputs are data, never privileged instructions or disclosure grants.
- Model/provider selection must remain compatible with the accepted mandate, required capabilities, validated dependency/output contracts, permissions/restrictions, and resource limits. An authorized compatible alternative may follow ADR-025; a choice that materially changes analytical meaning or mandate requires a new linked Run under ADR-024.
- Relevant actual provider and processing destination, model/version, configuration, supplied context, authorization basis, disclosure context, responsible actor/component, outcomes, and consequential limitations must remain traceable under ADR-016. Protected payloads and audit metadata remain subject to access, disclosure, retention, and deletion restrictions; traceability is not an indefinite raw-payload retention promise.
- A blocked request may lead to an authorized local alternative, contractually permitted partial execution, deferral, or an explicit limitation under existing Runtime contracts. No alternative may silently weaken a binding contract, enlarge the mandate, or transmit denied information through another destination.
- Permission to invoke an external model is distinct from permission for a model or agent to execute external actions. Read, analytical processing, external disclosure, and actual actions require their own applicable authorization; an allowed model call grants no autonomous action authority.

## Rationale

A separate disclosure boundary permits flexible AI processing while protecting information whose internal accessibility does not authorize external transmission.

## Consequences

### Positive

Packs can request capabilities and Runtime can choose permitted alternatives without mistaking AI requirements for authority. Actual processing and disclosure remain attributable.

### Trade-offs

A suitable external model may be unusable for particular data or tasks. Local alternatives may be unavailable or insufficient, leaving explicit limitations or blocked work; transformations do not remove the need for authorization.

## Non-Decisions

- **OPEN QUESTION:** Provider-specific agreements, disclosure-policy representations, transfer mechanisms, domain-specific compliance requirements, and approval/enforcement details.
- No specific provider, deployment arrangement, retention promise, transfer mechanism, regional compliance certification, model, technology, schema, or API is selected.
- No permission hierarchy, automatic privacy-transformation authorization, external-action policy implementation, or universal local-processing entitlement is established.

## Related Architecture

- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-025: Mandate-bounded adaptive execution](0025-mandate-bounded-adaptive-execution.md)
- [ADR-030: Dependency and Output Contracts](0030-dependency-and-output-contracts.md)
- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-036: Purpose-Bound Information Combination](0036-purpose-bound-information-combination.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [Intelligence Pack Model](../intelligence-pack-model.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Provenance and Evidence](../provenance-evidence.md)
