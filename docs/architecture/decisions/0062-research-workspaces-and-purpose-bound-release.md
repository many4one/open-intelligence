# ADR-062: Research Workspaces and Purpose-Bound Release

Status: Accepted

Decision context: Target architecture extension, owner decision **N1=A** (with the workspace part of **F1=A**).

Acceptance reference: Project-owner approval of N1=A and F1=A on 26 October 2026 (Europe/Berlin) for documentation, after two architecture review rounds. See the [target architecture overview](../target-architecture.md). Acceptance records responsibilities; it establishes no implementation.

Historical relationship: Refines [ADR-060](0060-workspace-and-tenant-isolation.md) and applies [ADR-035](0035-host-controlled-access-and-pack-restrictions.md) and [ADR-036](0036-purpose-bound-information-combination.md). ADR-060 remains the security basis and is not superseded: every object keeps a trusted scope, and cross-workspace use still needs explicit Host authorization.

## Context

ADR-060 defines a workspace as an investigation/data scope and requires explicit authorization for cross-workspace use. It leaves open how public information, which every investigation needs, relates to that rule, and how reuse can stay simple without opening private workspaces.

## Decision

- A **workspace** is one concrete investigation, not a domain-specific data silo. Its research context includes the research question and purpose, selected sources and documents, its linked Analysis Runs, the Intelligence Packs and versions recorded per Run (ADR-024), private documents, hypotheses and results, and their Provenance and history.
- Workspaces are **separated by default**.
- **Public scope:** public sources and public-scope assertions released under [ADR-064](0064-shared-public-knowledge-base-and-release.md) may be used by every authorized workspace under their applicable grants, terms and restrictions. A standing Host authorization covers this use; no per-use release is needed.
- **Workspace-bound artifacts** are everything created in or for a workspace, including derivations from public inputs alone. Selection and timing of a derivation are themselves private information. Public visibility of inputs does not make a derivation public (ADR-060).
- Workspace-bound artifacts may be used in another workspace only after an **explicit, purpose-bound release**. A release is preferably a controlled view on the existing artifact, not a copy. It identifies the artifact and version, the permitted purposes and target workspaces, the releasing authority and time, and it is revocable. Lineage is preserved; no untracked copy is created (ADR-060).
- Results combining public and private information keep the strictest applicable restrictions. Their release requires an assessment of indirect disclosure (ADR-036).
- A tenant may have explicitly governed **release policies**, which are a form of explicit Host authorization (ADR-035). An automatic release of all workspace content is not permitted; membership in several workspaces remains insufficient on its own (ADR-060).
- A workspace may **narrow** the permissions granted by the Host, never widen them. Data-access restrictions are specified in [ADR-063](0063-configurable-public-data-access.md). A self-declared workspace or tenant identifier is no proof of authorization (ADR-060).
- A change of a workspace's purpose is an explicit, attributable event. Earlier Runs keep their recorded purpose and mandate (ADR-024, ADR-036).
- Cross-domain research is done by combining Packs within one workspace ([ADR-065](0065-engine-and-intelligence-pack-boundary.md)). It does not require opening workspace boundaries.

## Rationale

Default separation keeps purpose binding and need-to-know intact. Free use of the public scope and one-time, purpose-bound releases keep everyday research simple without changing ADR-060.

## Consequences

### Positive

Investigations can share public knowledge and explicitly released results with full lineage. Private work does not leak through convenience features.

### Trade-offs

Reusing another workspace's results needs a release step. Two workspaces may repeat a derivation from public data unless a release or tenant policy permits sharing it.

## Non-Decisions

- **OPEN QUESTION:** identity and membership model, release representation and user interface, policy precedence and the authority that may define tenant release policies.
- No storage layout, permission vocabulary, product or technology is selected.

## Related Architecture

- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md)
- [ADR-036: Purpose-Bound Information Combination](0036-purpose-bound-information-combination.md)
- [ADR-060: Workspace and Tenant Isolation](0060-workspace-and-tenant-isolation.md)
- [Target architecture overview](../target-architecture.md)
