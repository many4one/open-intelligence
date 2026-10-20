# ADR-045: Versioned Outputs and Release Lifecycle

Status: Accepted

Decision context: Architecture v0.9. Confirmed owner decision: **5C — Versioned Outputs and Release Lifecycle**.

Historical relationship: Extends the existing distinction between analytical output and later deliverables, ADR-016 Provenance, ADR-021/022 separate review authority, and ADR-030/032/033 output usability, completeness and uncertainty. Preserves ADR-024's material-change Run boundary and ADR-027/029/034's contextual reuse/currentness responsibilities. ADR-035/036/040 continue to govern authority, derived restrictions and lifecycle. Earlier accepted ADR files remain unchanged; no global truth status or replacement of their semantics is introduced.

## Context

An analysis can produce useful Findings without producing a reviewed deliverable. Draft editing, release, and subsequent correction need identifiable history so that recipients and auditors can distinguish what was actually reviewed, authorized and made available. A released document can still contain uncertainty or rely on information that later becomes stale or restricted.

## Decision

- Distinguish analytical results, output drafts, versioned artifacts and explicitly released outputs. Examples include investigation reports, recommendations, structured result collections, Evidence summaries, funding applications, exportable datasets, human-readable documents and other domain-specific deliverables; no universal format is required.
- Outputs retain identity, relevant version context, producing actor/component, source analysis and Provenance. Drafts may evolve through attributable versions. Corrections to previously released content produce identifiable subsequent versions or corrective artifacts rather than silently replacing release history.
- A release identifies the specific artifact/version, applicable review, authority and disclosure context. Release authorization and the actual release/disclosure remain attributable and distinguishable; authorization alone does not prove delivery or an external effect.
- A Finding, an accepted Resolution, a released output and an external action remain separate. Technical completion does not automatically mean reviewed or authorized for release. Review/release eligibility follows the applicable target criteria and authority without applying Finding-specific Assessment/Resolution states universally.
- Releases preserve relevant Evidence, assumptions, uncertainties, coverage limits and methodological limitations. Source analysis and derived representations remain distinguishable; packaging or shortening content cannot silently erase required context.
- Outputs referencing stale, superseded, restricted or withdrawn inputs are assessed in their actual consumption/release context under applicable contracts, dependencies and current restrictions. Different intended recipients or purposes may require different authorized representations.
- Draft editing, correction or release alone does not automatically require an Analysis Run. If renewed analysis materially changes analytical assumptions, identity, relevant inputs, scope, parameters or downstream decisions, ADR-024/044 require an authorized new linked Run. Output versioning cannot overwrite the prior analytical mandate or historical outputs.
- Actual release history remains attributable subject to privacy, access, retention, revocation and deletion requirements under ADR-040. Versioning grants no right to retain prohibited content indefinitely or reveal protected history to unauthorized consumers.

## Rationale

Identifiable versions connect the content recipients receive to the analysis, review and authority actually used, while separate release and action boundaries prevent technical completion from becoming implicit permission.

## Consequences

### Positive

Draft correction and subsequent release can remain understandable and auditable without rewriting analysis or prior release history. Recipients can evaluate a specific version's limitations and authorized context.

### Trade-offs

A technically complete output may remain unreleasable, and different recipients can require different representations. Restricted or deleted support can limit later review and reconstruction; versioning does not guarantee perpetual availability.

## Non-Decisions

- **OPEN QUESTION:** Document formats, templates, rendering/editing systems, release-status vocabularies, signatures, storage arrangements, detailed release eligibility and approval workflows.
- **OPEN QUESTION:** Detailed dependency/currentness assessment, review-triggered scheduling, disclosure enforcement and lifecycle/audit representations. Their conceptual responsibilities remain binding.
- No universal output state machine, global truth status, required reviewer count, automatic publication right, implementation technology, detailed schema/API, UI or commercial decision is selected.

## Related Architecture

- [Outputs and External Actions](../outputs-and-external-actions.md)
- [Human Review and Collaboration](../human-review-and-collaboration.md)
- [Security, Privacy, and Access](../security-privacy-and-access.md)
- [Provenance and Evidence](../provenance-evidence.md)
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md)
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md)
- [ADR-030: Dependency and Output Contracts](0030-dependency-and-output-contracts.md)
- [ADR-032: Completeness and Execution Outcome Separation](0032-completeness-and-execution-outcome-separation.md)
- [ADR-033: Structured Uncertainty and Domain Extensions](0033-structured-uncertainty-and-domain-extensions.md)
- [ADR-040: Revocation and Derived Information Lifecycle](0040-revocation-and-derived-information-lifecycle.md)
- [ADR-044: Review Corrections and Run Boundaries](0044-review-corrections-and-run-boundaries.md)
- [ADR-046: Purpose-Bound Output Disclosure and Publication](0046-purpose-bound-output-disclosure-and-publication.md)
