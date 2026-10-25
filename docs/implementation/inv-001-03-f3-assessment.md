# INV-001-F3 — Assessment before implementation

Author: Codex, 25 October 2026 (Europe/Berlin). Source inspection by the
implementing assistant, independent of application output; **not independent
human review**. Recorded before production edits. Baseline: latest main
`05433ed88178538c4bfa2089f0ceecc88033c5c6`, including merged PR #32.
No relevant open PR was returned by GitHub at assessment time.

## Question and exact reference

Can actual production execution recover frozen v0.3 F3 from the unchanged SEC
original, retaining its qualifications and distinguishing a reported purchase
from verified transaction truth, ownership, voting/investment power and control?
The expected value is a reader-checkable financial relationship beyond F1/F2.

The [frozen reference](../investigations/INV-001-reference-v0.3.md) and
[manifest](../investigations/INV-001-evidence-manifest-v0.3.json) define F3 as
**I → reported purchase of securities issued by → R**:
Tether Investments, S.A. de C.V. (CIK 0002049832) → Rumble Inc.
(CIK 0001830081). Item 3 `fundsSource` text, original bytes **[6951,7377)**:

> On December 20, 2024, the Issuer and Tether Investments Limited entered into a Transaction Agreement (the "Transaction Agreement"), pursuant to which, on February 7, 2025, Tether Investments, S.A. de C.V. (as successor in interest to Tether Investments Limited) purchased 103,333,333 shares of Class A Common Stock. The Reporting Persons used cash from working capital as consideration for such shares of Class A Common Stock.

The purchase date is **2025-02-07**; agreement date **2024-12-20**; agreement
party **Tether Investments Limited**. The buyer is explicitly the successor
named above. Quantity is **103,333,333 shares**, Class A Common Stock. Item 1
text **[4873,5279)** identifies the issuer and **USD 0.0001 par value per share**;
issuer block **[772,1173)** binds name/CIK. Par value is neither purchase price
nor cash consideration. No percentage belongs in F3.

Source: complete 14,450-byte `SEC.body`, SHA-256
`8da12be8c382e595528d2ed2de6df49b5c2510b73a96718af1699a939dc8f24f`,
accession `0001104659-25-010616`. Every reference slice and digest was checked
against the original. The full XML was inspected, including all cover reporters,
Items 1–7 and three signatures. No new acquisition is needed to represent this
**filing assertion**. Hash equality establishes capture consistency, not truth.

## Qualifications and possible conflicts

Item 4 incorporates Items 3 and 6, and permits future acquisitions/disposals;
it does not make this purchase a current holding. Item 5 separately reports
beneficial holdings, 32.6%, shared voting/dispositive power and a denominator
calculation; none is converted to a purchase, personal interest or control Claim.
Item 5's transaction exception expressly preserves Item 3. Item 6 denies board
designation and veto rights and describes standstill/transfer restrictions.
Its narrative is qualified by the agreements in their entirety. No passage in
this original contradicts the narrow reported purchase. No footnote element
occurs; relevant qualifications are in prose and incorporated materials.

Missing documents: Schedule A; joint-filing agreement (99.1); December 20, 2024
Transaction Agreement, incorporated from Exhibit 10.1 to Rumble's December 23,
2024 Form 8-K (99.2); registration-rights form, Exhibit B thereto (99.3).
They were not acquired or independently reviewed. Establishing transaction
completion, payment, legal succession or legal title would additionally require
closing/payment/transfer-agent or register evidence and dated corporate records.
Current beneficial ownership/control would require its own dated documents,
agreements and legal analysis. This task does not silently acquire them.

## Existing contracts, baseline and smallest gap

Read root AGENTS, IDD method/study, investigation definition, README/developer
guide, ADR index/current applicability, accepted epistemic, resource, Provenance,
mandate, contract, authority, evaluation and storage decisions, F1 implementation/
remediation/execution and F2 implementation/execution reports; inspected current
extraction, Runtime, admission, CLI and original-store recovery.

Baseline: 32 production Python files / 5,052 physical lines; 12 test files /
4,901 lines. Existing locked lxml/pytest/build dependencies suffice. F1 and F2
are available through `first` and `first-two`; no purchase interpreter exists.
Shared Runtime already supplies bounded five-step execution, original-byte
mapping, current operation/purpose checks, separate Core admission and
original-only persistence/fresh-process reprocessing. Recovery restores no
historical Claims or Runs. CLI grants are an explicit local single-user harness,
not authenticated multi-user Host authority.

Existing ClaimProposal/ProposedEvidence/SourceLocation support a source-scoped
purchase assertion, structured JSON value and one primary exact Evidence range.
Contextual byte ranges can remain in its value with the captured complete
original; they are **context references, not additional admitted Evidence**.
The only missing Core type is accurate deterministic **purchase attribution**:
ReportedRoleProduction is specifically a signature role; StructuredProduction
is specifically LEI-CDF. Reusing either label would misdescribe execution.
An additive attribution record and structural admission allowance are justified;
no financial interpretation or truth verification belongs in Core.

Proposed minimum: an explicitly selected `first-two-and-purchase` scope in the
existing SEC profile; F1/F2 unchanged, one additional purchase Claim, its own
purpose/profile/configuration. Interpret the complete affirmative Item 3 grammar,
source-derived identities, exact dates/count/class/par value and predecessor
qualification. Accept only a bounded, recognized surrounding context and refuse
unrecognized/changed/contradictory qualifications, including independently rebound
inputs. Keep existing 16 KiB input/proposal and five-second limits. If the third
Claim does not fit those limits, reassess scope rather than increasing them.
No general SEC parser, graph, infrastructure or dependency is required.

## Prospective verification and IDD observations

Freeze this assessment before edits. Compare actual CLI output externally with
v0.3; production must never read references. Execute F1/F2 regressions, exact
Evidence/Provenance, independent structural Core decisions, fresh-process recovery,
rebound semantic/context attacks, forged proposals and authority/restriction
checks; run focused/full suites, builds and installed distributions. Record raw
output, comparisons, actual runtime/CPU/RSS/resource use and failures/rework.

Observed setup: shell networking initially unavailable; connected GitHub reads
provided exact latest-main blobs/tree/signed commit, all Git hashes verified.
Explicit per-command network capability then enabled ordinary fetch; uv's default
cache was read-only, so dependency installation used `/workspace/work/uv-cache`.
No policy, credential or original was changed. Assessment timestamp is an
observation boundary, not task-start effort. Human effort, active agent effort,
source review/recording overhead: not measured. No independent human reviewer
or reader study; no delegated agents or application AI. IDD hypotheses remain
unproven. Context-template growth/coupling and source-specific rejection are
maintenance costs to record, even if extraction succeeds.
