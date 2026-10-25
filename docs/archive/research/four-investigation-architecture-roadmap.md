# Cross-Investigation IDD Roadmap — Four Research Questions

Status: **Proposed strategy for review**, 24 October 2026. This is planning, not evidence that a capability or investigation is implemented. No ADR is changed or accepted by this document.

## Goal and governing rules

Let investigative needs shape Open Intelligence rather than force investigations into a fixed product. Use four contrasting research questions as incremental architecture probes. Select the smallest source-backed useful increment; reuse existing Core, Runtime, Evidence, Provenance, permissions and original store. A parallel desk-research/reference track may prepare data for another investigation without authorizing code or implying a valid finding.

Preserve the existing [IDD method](../development/investigation-driven-development.md), [architecture roadmap](../../architecture/architecture-roadmap.md) and Accepted ADRs. Security, source rights, versioned originals, independently checked reference findings, restricted usage, uncertainty and readable findings **apply from the first increment**. Do not defer them in the name of avoiding difficult architecture.

## The four research questions

| Track | Investigative question, deliberately open | Distinguish the hypotheses from evidence |
| --- | --- | --- |
| INV-001 — Tether / Devasini | Which verifiable corporate, financial, ownership and political relationships connect Giancarlo Devasini, Tether and relevant counterparts, including any evidenced US government/Trump connections and Treasury holdings? | A reported SEC role is not confirmed control, ownership, wrongdoing or present-day status. Do not infer risk transfer without a defined mechanism and data. |
| INV-002 — Fossil support | Which public subsidies, tax privileges, guarantees and other defined state support mechanisms have benefited fossil energy across selected countries, in what amounts and periods, and who ultimately benefited? | Explicitly separate budget payments, foregone revenue, public finance, externality estimates and counterfactual IMF-style subsidy definitions; never sum incompatible categories. |
| INV-003 — German far-right funding and international links | Which financing streams and demonstrable cross-border organisational/personal links support far-right networks in Germany, and what documented political interests or aims accompany them? | A contact, ideology, coincidence or shared event is not a payment, coordination, control or unlawful activity. Protect individuals against unsupported allegations. |
| INV-004 — Housing/wealth | To what extent have increasing wealth/property ownership concentration and financial investment in housing since 2008 affected rents and affordability in selected markets, and which owners/investors benefited? | Separate correlation from causation; assess supply, interest rates, migration, local policy, construction and incomes, and avoid assuming worldwide uniformity. |

Working IDs INV-002–004 are **proposed identifiers**; check collisions before creating formal investigation definitions. INV-001 already exists and remains authoritative. These formulations are investigation hypotheses, not conclusions.

## Order by architectural learning, not by political salience

| Build wave | First bounded demonstration | Reusable capability tested | Why now / what not to build |
| --- | --- | --- | --- |
| **A — First, finish the narrow working vertical slice** | INV-001: independently review and, once approved/merged, extend the bounded SEC source-signature role beyond F1 only where a second real source assertion requires it; deliver a reader-checkable report with exact Evidence and limitations. | Original capture, authority, versioning, extraction, Provenance, qualified Claims, readable reporting. | Existing PR #30 supplies a bounded F1 prototype, not general SEC parsing, a live investigation or ownership inference. Avoid premature AI, crawlers or graph DB. |
| **B — Early low-hanging fruit, in parallel with A** | INV-002: choose **one country, one official programme and two reporting periods**; record programme, source, recipient (if named), currency, definitions and amount with document/table/cell-level Evidence where possible. | First structured CSV/JSON/table input, typed quantity/units, temporal scopes, source-method metadata, basic aggregation with no double counting. | Public structured sources can yield useful results without complex entity resolution or AI. Do not launch a global subsidy calculator. |
| **C — Early-to-middle cross-domain reuse** | INV-004: one city/region, one defined ownership dataset and one rent dataset, explicit comparability boundaries; test owners, legal entities, units and year-by-year changes. | Dataset coverage, geographic/temporal joins, careful legal-owner identity, simple network edges and comparisons. | Owner and landlord coverage are often fragmented; cannot conclude causal rent effects from correlated trends. Avoid worldwide beneficial-owner graph and causal inference engine. |
| **D — Prepare early, implement sensitive cross-source in later waves** | INV-003: a small set of official, attributable financial disclosures or public filings, one narrowly specified funding claim, manually verified passages and clear uncertainty. | Claim typing (donation/grant/loan/role/contact), contradictions, contested-source handling, editorial safeguards and review. | High reputational stakes and gaps in data justify human validation early. Defer inferred hidden flows and automatic attribution of political motives. |
| **E — Late, evidence-triggered extensions only** | Cross-border ownership, indirect financing networks, stronger entity resolution, multihop graph queries, multilingual document interpretation, statistical/causal designs, AI assistance, larger scale multi-tenant deployment. | More expensive capabilities demanded by two or more demonstrated investigative needs. | Do not implement because a theoretical architecture diagram includes them. |

This is not a rigid waterfall. A small, independently checkable source/reference study in **all four tracks may run from day one**. Only production capabilities have a staged default priority. Re-prioritize whenever observed value and source access contradict the assumptions.

## Shared architecture contracts tested across tracks

| Cross-cutting concern | First small test | Later stress test |
| --- | --- | --- |
| Evidence / source fidelity | INV-001 exact SEC byte ranges | INV-002 data cells, revised statistical datasets, cross-format citations |
| Entity/relationship semantics | Named signatory and a dated reported role | Distinct natural/legal persons; donation vs contact vs ownership vs programme beneficiary |
| Time and numerical meaning | Signature date vs filing date | Monetary units, nominal/real values, definitions, fiscal years, share classes, rent indices |
| Coverage and negative findings | Explicitly report F2/F3 missing, GLEIF unresolved | Inaccessible registries, incomplete landlord records, missing donor information |
| Permissions and safety | Stored original restrictions survive reprocessing | Rights per dataset, sensitivity of people, publication approval and purpose restriction |
| User interpretation | One plain-language finding + linked original | Comparable cross-domain reports with assumptions, conflicts, limitations and reviewer decisions |
| Evaluation / IDD study | Freeze external reference, adversarial controls, actual runtime output | Reuse across multiple investigations, defect rates, reader comprehension, effort/cost evidence |

## Dependency-aware parallel plan

1. **Immediately:** treat the current PR #30 status as an observed snapshot, not a roadmap prerequisite; confirm merge and head before each new implementation. Independently review F1 semantic bounds and prepare the next single SEC reference finding. No new change on a stale branch.
2. **In parallel (documentation/data only):** prepare one source inventory and a tiny versioned, independently reviewed reference set per INV-002, INV-003 and INV-004. Include authority, acquisition, licenses/use rights, what would falsify the hypothesis, missing coverage, and actual data accessibility. No fabricated examples as real findings.
3. **First cross-domain implementation decision:** compare a real subsidy table against SEC capability. If a small dataset adapter genuinely adds value, implement only that input profile, retaining original/cell-level traceability and current authorization.
4. **Second comparison:** test one bounded housing ownership/rent question against reusable evidence and temporal/numeric capabilities. Extend only proven gaps, with manual identity checks.
5. **Sensitive investigation:** use reviewed official public funding records to test contradiction/confidence and a human disclosure/review path. No automatic guilt-by-association, speculative political-intent inference or mass publication.
6. **Architecture review gate:** record commonality and friction after at least two distinct real source types and two different investigation domains before choosing a general extraction interface, knowledge graph, or AI subsystem.

## Implementation gates (per increment)

- **G0 Source:** actual rights-permitted, versioned original available, captured with method/time/hash and access limitations.
- **G1 Reference:** independently inspected source meaning, precise locator, date/identity qualifiers, reference author and ambiguity documented before system comparison.
- **G2 Existing capability:** demonstrate with current implementation first; specify the single evidenced gap and expected investigative benefit.
- **G3 Small change:** only necessary production components, resource ceiling, authority, restriction persistence, tests and negative/contradiction cases; no broad architecture rewrites.
- **G4 Real run:** preserve raw output/Run/Attempt, compare to independent reference, assess technical correctness **separately** from investigative usefulness.
- **G5 Decision:** record coverage, errors, missing sources, uncertain claims, human feedback (if performed), measured time/cost, and whether to reuse, revise, stop or authorize the next increment.

## Explicitly deferred, not ignored

Global crawl/search orchestration, mass-download infrastructure, general SEC schema support, broad entity resolution, beneficial-ownership deduction, graph database selection, AI-agent autonomy, large/cloud GPU provisioning, causal global rent models, large-scale privacy-sensitive cross-source joins, 1,000-concurrent-user services, pay-per-use billing and public contribution moderation. Revisit only with real workload/quality data. If optional AI is needed later, compare CPU/local models/on-demand rented GPU using task-level accuracy, latency, cost and disclosure constraints, not a preset hardware plan.

**Never defer:** fail-closed security, source-use authorization, Evidence fidelity, scoped provenance, honest unsupported-result handling, preservation of contradictions, independent review for sensitive conclusions, and budget/resource constraints for any external calls.

## Proposed next three tightly scoped work items

- **Next implementation candidate (INV-001 F2):** select one independently verified SEC role/relationship not already F1; write failing task-specific cases; implement only if the current bounded profile cannot report it correctly; verify against the frozen original. Separate PR, explicit authorization.
- **Next parallel reference-only task (INV-002):** pick one public fossil support programme in one country with two years of official records; define subsidy accounting units and non-additivity; build a frozen human-checked reference, without writing a general ingestion framework.
- **Next architecture probe (INV-004 or INV-003):** select whichever has a more accessible, rights-permitted original and high leverage: housing datasets for numeric/geographic joins, or official public funding disclosures for contradictory and sensitive evidence. Create only a scoped reference file first.

## Architecture decision discipline and research-study measurements

This strategy introduces **no new Accepted ADR**. If a real test contradicts an Accepted decision, stop the affected feature and propose an explicit ADR with options. Maintain an append-only IDD observation ledger per work item: question, prediction, source profile, reference/result delta, reused lines/components, code/test change, new failure modes, reviewer assessment, effort/cost if measured, and reasons for pivot. Unknown is recorded as unknown. Evaluate whether IDD improves investigative quality and development efficiency rather than asserting it.

## Success criterion

A researcher can choose **any one of the four questions** and obtain a **small, qualified, source-reviewable answer** with explicit missing information—without Open Intelligence pretending to have already solved the entire investigation. Architecture must generalize only when new demonstrated use cases demand it.
