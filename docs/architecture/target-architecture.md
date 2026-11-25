# Target Architecture: Workspaces, Public Data, Shared Knowledge and Packs

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

Status: Accepted target architecture (documentation only). Project-owner approval of **N1=A, N2=A, N3=A, N4=A, F1=A, F2=A, F3=A** on 26 October 2026 (Europe/Berlin), after two architecture review rounds.

This overview consolidates how Open Intelligence relates research workspaces, public data, a shared public knowledge base and Intelligence Packs. It builds on Architecture v0.10 and the accepted [ADR-001 through ADR-061](decisions/README.md); the new decisions are [ADR-062 through ADR-065](decisions/README.md#accepted-target-architecture-extension). It authorizes no implementation, infrastructure or network service. Current implementation priorities remain in the [remediation plan](../archive/2026-11-dokumentanalyse/sanierungsplan.md).

## Summary

- **One engine, many investigations:** each investigation is a separate workspace; domains come from combinable Packs, not from separate data silos.
- **Public data reaches the engine in four configurable ways:** an optional shared online service, imported packages, direct source access, or none at all.
- **A shared public knowledge base** holds originals, assertions and interpretations with separate checks and revocable releases. It is not a truth authority and never receives private results automatically.
- **Packs bring domain algorithms;** the engine keeps permissions, Provenance, integrity and quotation verification.

## Decision Evidence

| Decision | Content | Already binding before | Newly formalized | Location |
| --- | --- | --- | --- | --- |
| N1=A | Protected research workspaces; public scope usable by authorized workspaces; workspace-bound artifacts only through explicit, purpose-bound, revocable release; tenant policies allowed, no automatic release of all content | ADR-060 (trusted scope, explicit cross-workspace authorization), ADR-035, ADR-036, ADR-040, ADR-024 | Workspace as investigation context; public-scope use under standing authorization; release as controlled view with lineage; tenant release policies; purpose change as explicit event | [ADR-062](decisions/0062-research-workspaces-and-purpose-bound-release.md) |
| N2=A | Hybrid, configurable public data access: online service (A), packages (B), direct sources (C), fully private (D) within one retrieval boundary | ADR-037, ADR-038, ADR-055, ADR-058 (export/import manifest, deployment contexts), ADR-059 | The four modes and their boundaries; package cutting by source, period or collection; no silent fallback; interest disclosure of online queries | [ADR-063](decisions/0063-configurable-public-data-access.md) |
| N3=A | Three artifact kinds; separate checks; release record as versioned, revocable process; public KB only with permitted content; private never automatically public; governed write authority | ADR-001, ADR-002, ADR-003, ADR-005, ADR-008, ADR-033, ADR-045, ADR-046, ADR-054 | Mapping of Original/Assertion/Interpretation onto existing concepts; release record semantics; public-scope write authority; logical model now, operation later | [ADR-064](decisions/0064-shared-public-knowledge-base-and-release.md) |
| N4=A | Pack model stays the basis; mandatory declarations; executable domain algorithms; engine/Pack responsibility split; Host-chosen execution; composition evaluation; new linked Run for added Packs; web apps as presets | Pack Model v0.2 (executable extensions, custom algorithms), ADR-004, ADR-006, ADR-007, ADR-012, ADR-024, ADR-027, ADR-030, ADR-035, ADR-050, ADR-053 | Explicit engine and Pack responsibility list; “SDK is not a sandbox”; web-app preset model without research profiles | [ADR-065](decisions/0065-engine-and-intelligence-pack-boundary.md) |
| F1=A | Operator sets the maximum; workspace may only narrow; Packs and workspaces cannot lift restrictions; self-declared IDs are no authorization | ADR-035, ADR-039, ADR-060 | Concrete narrowing examples per workspace (no online queries, local packages only, no external AI, no outbound network, restricted sources/purposes) | [ADR-063](decisions/0063-configurable-public-data-access.md#common-requirements), [ADR-062](decisions/0062-research-workspaces-and-purpose-bound-release.md#decision) |
| F2=A | Evidence-relevant online results need captured originals or verifiable, durable, versioned source states; otherwise not presented as fully reproducible evidence | ADR-016, ADR-058, ADR-059 | Explicit rule for transient online hits and the minimum capture record | [ADR-063](decisions/0063-configurable-public-data-access.md#evidential-originals) |
| F3=A | Online service optional, not a prerequisite; priority order; no multi-tenant cloud, public API or sync infrastructure now | ADR-052, ADR-055, remediation plan | Priority order for later operating modes | [ADR-063](decisions/0063-configurable-public-data-access.md#priority), [Roadmap](architecture-roadmap.md#accepted-target-architecture-extension) |

## Binding, Newly Formalized and Later

| Category | Content |
| --- | --- |
| **Already binding** (unchanged) | Truth-neutral Core and Claim/Evidence foundation (ADR-001/002); mandatory Provenance (ADR-016); Host authority and narrowing restrictions (ADR-035); purpose-bound combination (ADR-036); retrieval coverage (ADR-038); external AI control (ADR-039); revocation (ADR-040); storage, original integrity, workspace isolation and lifecycle (ADR-058 to ADR-061); separation of quotation verification, semantic support and corroboration ([AGENTS.md](../../AGENTS.md)) |
| **Newly formalized** (ADR-062 to ADR-065) | Workspace as investigation context and purpose-bound release; four public-data access modes with operator maximum and workspace narrowing; evidence capture for online results; three artifact kinds, release records and public-scope write authority; engine/Pack responsibility split and web-app presets |
| **Deferred until the capability is enabled** | Multi-tenant isolation, releases and publication, editorial processes, community contributions, shared online service and package distribution. Per [AGENTS.md](../../AGENTS.md) these need no implementation now, must not be contradicted, and apply once enabled |
| **Explicitly open** | See [Open Questions](#open-questions) |

## Boundaries

```mermaid
flowchart TB
  subgraph Operator["Host / operator: maximum permissions, sources, network, external AI"]
    subgraph Engine["Engine"]
      E1["Access and permissions"]
      E2["Provenance, original integrity, quotation verification"]
      E3["Retrieval boundary (modes A-D)"]
      E4["Storage, Analysis Runtime, budget, releases, restriction enforcement"]
    end
    subgraph Packs["Intelligence Packs"]
      P1["Declarations, domain rules, algorithms"]
    end
    subgraph Private["Private research areas"]
      W1["Workspace 1: question, purpose, sources, Runs, private documents, results"]
      W2["Workspace 2"]
    end
    PKB["Shared public knowledge base: originals, assertions, interpretations, release records"]
  end
  Pub["Public sources"] -->|"A online service, B packages, C direct"| E3
  Packs -->|"engine interfaces only"| Engine
  Engine --> W1
  Engine --> W2
  PKB -->|"public scope, authorized use"| W1
  PKB -->|"public scope, authorized use"| W2
  W1 -.->|"explicit purpose-bound release only"| W2
  W1 -.->|"explicit release and review only"| PKB
```

| Area | Holds | May | May not |
| --- | --- | --- | --- |
| **Engine** | Permissions, Provenance, integrity, quotation verification, retrieval, storage, Runtime, budget, releases | Enforce operator and workspace restrictions for every Pack and mode | Grant itself broader rights than the operator allows |
| **Packs** | Declarations, domain rules, executable algorithms | Read and write through engine interfaces; produce new attributable artifacts | Lift restrictions, embed credentials, mark checks as passed, bypass the engine |
| **Public data and public KB** | Public originals, assertions, interpretations, release records with permitted content | Be used by every authorized workspace; be written by authorized central or editorial processes | Receive private inputs, results or research metadata without explicit release and review |
| **Private research areas** | One workspace per investigation with its research context | Use public scope; narrow operator permissions; release artifacts explicitly for a purpose | Be opened automatically, by membership alone or by self-declared identifiers |

## Operating Modes

| Mode | Public data access (ADR-063) | Typical configuration | Status |
| --- | --- | --- | --- |
| **Local** | C direct access and/or B packages | Single user or self-hosted; public sources fetched on the user's machine; originals stored locally | Current direction; local profile partly implemented (MVP1-08) |
| **Hybrid** | A online service plus B and/or C | Optional shared catalogue or search; interest-sensitive queries can be forbidden per workspace; actual source and version stay visible | Later; online service optional |
| **Fully private** | D: all public access disabled | Local or private documents only; no unauthorized network connections; external AI only where configured | Supported by design (ADR-055); verification per profile |
| **Later hosted** | Any permitted combination | Externally hosted, multi-user operation with ADR-058 deployment trust, ADR-060 isolation and ADR-061 lifecycle | Not built now (F3); needs separate profile decisions and evidence |

In every mode the operator sets the maximum and the workspace may narrow it. Changing a mode never silently replaces a data basis, and offline capability is no permanent access grant (ADR-055).

## Contract Coverage

| Contract | Covered by |
| --- | --- |
| Isolation | ADR-060, ADR-062 |
| Provenance | ADR-016, ADR-027, ADR-065 (engine-recorded Pack Provenance) |
| Permissions and purpose binding | ADR-035, ADR-036, ADR-062, ADR-063 |
| Protection of research interests | ADR-038 (protected metadata), ADR-062 (derivations stay private), ADR-063 (online queries, package cutting) |
| External data and AI limits | ADR-039, ADR-063 |
| Lifecycle and revocation | ADR-040, ADR-061, ADR-063 (package revocation) |
| Versioned releases | ADR-045, ADR-062 (workspace release), ADR-064 (release record) |
| Review and publication | ADR-041 to ADR-046, ADR-054, ADR-064 |
| Pack evaluation | ADR-006, ADR-049, ADR-050, ADR-065 |
| Revision, rerun and reuse | ADR-024, ADR-027, ADR-029, ADR-034, ADR-065 |
| Storage and scaling | ADR-058, ADR-059, ADR-061; physical scaling remains open |
| Epistemics and identity | ADR-001 to ADR-003, ADR-005, ADR-008, ADR-033, ADR-064 |
| Trust, offline and distribution | ADR-052, ADR-053, ADR-055, ADR-056, ADR-057, ADR-063 |

## Conflicts and Handling

| Conflict | Handling |
| --- | --- |
| Earlier documents state that ADR-062 is “not allocated or reserved” (storage review, ADR-058, index, roadmap, architecture README) | The statement referred to provisional “Deployment and Storage Independence”, which stays consolidated into ADR-058. Number 062 is now allocated to a different topic. Accepted ADR-058 and the historical storage review are **not edited**; the index, roadmap and architecture README carry an explicit note |
| Open question “Which Packs or components may create Claims?” | Resolved **only for the public scope** by ADR-064 (authorized central or editorial processes). Within workspaces it remains open; the open-question markers stay and gain a pointer |
| ADR-060 requires explicit authorization for cross-workspace use; N1 allows use of public scope by all authorized workspaces | No contradiction: ADR-062 treats public-scope use as covered by a standing Host authorization. Derivations from public inputs stay workspace-bound, as ADR-060 requires |
| Round-2 review recommended packages only; owner chose a hybrid (N2=A) | The owner decision governs. ADR-063 records all four modes; the online service is optional and not built now (F3) |
| N3 terminology “Aussage” vs. existing “Claim” | ADR-064 maps the three kinds onto existing concepts (captured original, Claim with Evidence, Interpretation); no new Core types |
| Pack Model v0.2 lists isolation and sandboxing as open | Unchanged. ADR-065 requires isolation for untrusted code but selects no technology |
| Documentation growth versus the remediation plan's focus on usable capabilities | Four one-page ADRs plus this overview; no protocols or logs. F3 confirms that originals and evidence-based research come first |
| Known implementation gaps (below) | Recorded as information, not changed here. They are not contradictions of the decisions because the affected capabilities (multi-workspace, releases, public KB) are not enabled yet |

## Known Implementation Gaps

Observed on `main` for orientation only; no obligation beyond the ADRs follows from this list, and nothing here is changed:

- Original store and graph `sources` table are global content-addressed stores without workspace scope (`already_stored`, `INSERT OR IGNORE INTO sources`).
- The graph store updates the support verdict in place (`UPDATE assertions SET support`), whereas ADR-064 requires appended assessments once the public KB or review is enabled.
- One fixed research purpose (`RESEARCH_PURPOSE = "open-source-research"`) and a local operator name that is explicitly “not authentication”.

These become relevant when the corresponding capability is enabled.

## Open Questions

Explicitly open, not decided by this extension:

- **OPEN QUESTION:** Hosting and cloud providers, containers and orchestration, databases.
- **OPEN QUESTION:** Multi-tenant platform, identity provider, identity and membership model.
- **OPEN QUESTION:** HTTP API, package formats, signatures, deltas and synchronization.
- **OPEN QUESTION:** Sandbox technology, Pack format, SDK interface.
- **OPEN QUESTION:** Search, ranking and vector technology; GPU and model sizes.
- **OPEN QUESTION:** Release-record and policy representation, editorial governance, Claim-creation responsibilities within workspaces.
- **OPEN QUESTION:** Product licence model.

Source licences, terms of use and personal data are **binding requirements**, not open options. Their legal review for redistribution or publication has **not** been done and must not be presented as done.
