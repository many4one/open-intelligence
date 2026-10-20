# ADR-052: Local-First Community Registry Architecture

Status: Accepted

Decision context: Architecture v0.10. Accepted owner decision: **4C — Local-First Community Registries**.

Historical relationship: Resolves the Community Registry's previously open conceptual local/central relationship while preserving the open Community model, independent Pack versions/forks and plural Evaluation Boards. Extends ADR-016 Provenance, ADR-035/036 information-use restrictions and ADR-040 lifecycle responsibilities. Complements ADR-055 independent self-hosted/offline operation without selecting Registry technology or superseding earlier accepted constraints.

## Context

An independent installation may need only local content, while optional Community Registries help discover Pack versions, benchmarks and scoped quality information. Requiring a central Hub would turn optional exchange into an operational dependency and could be mistaken for permission to synchronize private information.

## Decision

- Establish a local-first Community Registry model supporting independent installations and optional compatible Registries. Local operation must not require continuous access to a central Registry or Hub; local installations may maintain their own Pack and Evaluation references.
- Registries may make Packs, versions, forks, benchmarks, Evaluation Reports, Board statements and relevant community information discoverable. One public Hub may exist without becoming a mandatory central authority. Multiple compatible Registries and potential future federation remain possible without requiring federation or an online community account.
- Offline installations may use locally available permitted content without community synchronization. Functions genuinely requiring unavailable remote dependencies retain explicit limitations; offline access does not establish current remote status or exempt local use from authorization.
- References preserve meaningful artifact identity, version, origin and Provenance. Users should understand what is available locally, what is known through a Registry and what needs external connectivity. A discoverable reference is not proof of local content availability.
- Publication status, artifact integrity, compatibility, Evaluation and actual execution authority remain separate concerns under ADR-053. A Registry or Board statement cannot confer Host capabilities.
- Exchange respects publication rights, licensing context, confidentiality and applicable source/derived restrictions. Synchronization or publication must not automatically upload private Packs, data, discoveries, user activity or Evaluation inputs. Voluntary contributions follow explicit authorization and relevant review, sanitisation and rights checks.
- Withdrawal, supersession and updated Registry information remain representable and attributable without silently replacing the historical artifacts referenced by earlier Runs. Access, revocation, retention and applicable deletion requirements still govern content and references; no indefinite retention entitlement is created.

## Rationale

Local-first references permit independent operation while optional exchange supports community discovery without creating a compulsory service, centralized authority or private-data sharing assumption.

## Consequences

### Positive

Installations can use local permitted resources independently and consult compatible Registries when useful. Meaningful version/origin context and separate availability information support informed adoption and historical accountability.

### Trade-offs

Offline or disconnected installations may lack current Registry information or remote artifacts. Multiple references can require contextual comparison, and restricted or withdrawn material may limit access and reproducibility.

## Non-Decisions

- **OPEN QUESTION:** Federation protocols, Registry deployment topology, namespaces, synchronization and freshness mechanisms, transport formats, maintainer identity and central operator arrangements.
- **OPEN QUESTION:** Detailed reference, withdrawal/supersession and exchange representations; integrity/rights enforcement; retention, audit and deletion mechanisms.
- No compulsory online account, federation, central Hub, publication gatekeeper, database, product/provider, schema, API, implementation technology, licensing change or business model is selected.

## Related Architecture

- [Community Registry and Exchange](../community-registry.md)
- [Operations and Diagnostics](../operations-and-diagnostics.md)
- [Intelligence Pack Model](../intelligence-pack-model.md)
- [Evaluation System](../evaluation-system.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-040: Revocation and Derived Information Lifecycle](0040-revocation-and-derived-information-lifecycle.md)
- [ADR-053: Publication, Adoption and Execution Trust Boundaries](0053-publication-adoption-and-execution-trust-boundaries.md)
- [ADR-054: Community Feedback and Moderation Governance](0054-community-feedback-and-moderation-governance.md)
- [ADR-055: Independent Self-Hosted and Offline Operation](0055-independent-self-hosted-and-offline-operation.md)
