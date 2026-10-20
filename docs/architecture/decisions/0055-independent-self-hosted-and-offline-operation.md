# ADR-055: Independent Self-Hosted and Offline Operation

Status: Accepted

Decision context: Architecture v0.10. Confirmed owner decision: **7C — Independent Self-Hosted and Offline Operation**.

Historical relationship: Extends the existing self-hosted Host/admin control and provider-independent Pack model, ADR-020's policy-controlled autonomy, ADR-024/025's immutable mandate and bounded adaptation, and ADR-035 through ADR-040's authority, information-use and lifecycle boundaries. Complements ADR-052's local-first Registry model. No earlier accepted ADR is superseded; their obligations apply equally to connected and disconnected installations, and all earlier ADR files remain unchanged.

## Context

Independent local operation must not depend on a central service merely to use permitted locally available resources. Conversely, offline availability cannot make an external service available, authorize inaccessible information, erase known restrictions or guarantee that locally held information reflects remote changes.

## Decision

- Open Intelligence must conceptually support independently operated installations. Fundamental operation of a local or on-premises installation must not require a central cloud service. The same logical architecture supports individual users and larger organizations without prescribing architectural product editions.
- Offline operation remains possible for workflows whose required resources, data, models and capabilities are locally available and authorized. Local models and processing remain subject to Host permissions, validated dependency/output contracts, binding restrictions and accepted resources.
- External AI, public Registries, synchronization, updates, remote data sources and other connected services remain optional capabilities. Their unavailability must produce honest limitations for dependent work rather than a claim of successful complete execution. Inherently external services are not promised to work without connectivity.
- Locally available permitted Pack and Evaluation references may be used without community synchronization under ADR-052. Users should understand local availability, previously obtained external information and functions requiring connectivity.
- Self-hosted/offline operation does not waive mandatory Provenance, access enforcement, historical integrity, privacy or resource constraints. Local administrator control does not allow untrusted Packs, prompts, retrieved content or source data to grant their own permissions.
- Installation implies no mandatory telemetry, cloud synchronization or private-data upload, and requires no mandatory online community account or central Registry for fundamental operation.
- Offline operation does not make previous authorization permanent or imply knowledge of remote restriction changes that cannot be observed. Binding restrictions and the shared authority model still apply; missing required authorization or relevant context may constrain affected work. No mandatory continuous central authorization check is established; disconnected knowledge/freshness and enforcement mechanisms remain open.

## Rationale

Independent operation and optional connected capabilities preserve useful local workflows while honest dependency limits and unchanged authority boundaries prevent connectivity from becoming either a hidden prerequisite or an exemption from restrictions.

## Consequences

### Positive

Individuals and organizations can operate with permitted local Packs, models, data and Evaluation context. Optional connected services do not become a mandatory control or publication monopoly, and unavailable capabilities remain understandable.

### Trade-offs

Disconnected workflows may lack remote data, confirmation, updates or current external information. Required capability, authorization or context gaps can limit work, while independently operated installations retain operational and privacy responsibilities.

## Non-Decisions

- **OPEN QUESTION:** Operating systems, containers/orchestration, hardware profiles, local AI runtimes, databases/storage, network topology, infrastructure and deployment mechanisms.
- **OPEN QUESTION:** Disconnected authorization knowledge/freshness, identity and policy enforcement, synchronization/update mechanisms and detailed availability reporting.
- No mandatory remote diagnostics, central authorization service, online account, synchronization, telemetry, private upload, product edition, business model, licensing arrangement or pricing is selected.
- No guarantee of remote-service availability offline, universal information freshness, permission permanence or complete analysis is implied. No schema, API or implementation product is selected.

## Related Architecture

- [Operations and Diagnostics](../operations-and-diagnostics.md#independent-self-hosted-and-offline-operation)
- [Community Registry and Exchange](../community-registry.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [Analysis Runtime and Orchestration](../analysis-runtime-and-orchestration.md)
- [Intelligence Pack Model](../intelligence-pack-model.md)
- [ADR-020: Policy-controlled autonomy](0020-policy-controlled-autonomy.md)
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-025: Mandate-bounded adaptive execution](0025-mandate-bounded-adaptive-execution.md)
- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-039: Controlled External AI Processing](0039-controlled-external-ai-processing.md)
- [ADR-040: Revocation and Derived Information Lifecycle](0040-revocation-and-derived-information-lifecycle.md)
- [ADR-052: Local-First Community Registry Architecture](0052-local-first-community-registry-architecture.md)
- [v0.10 decision mapping](README.md#architecture-v010-evaluation-community-exchange-and-operations)
