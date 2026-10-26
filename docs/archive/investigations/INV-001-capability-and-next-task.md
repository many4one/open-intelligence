# INV-001 — Capability assessment and next implementation task

Current follow-up: [reference validation v0.2](INV-001-reference-v0.2.md), based
on the PR #24 merge at `a12298354547127756abb997d195ad78dd76389f`, still has
blocked original-byte/GLEIF checks. The proposal below is unchanged in scope;
INV-001-01 remains unauthorized and cannot begin on this provisional reference.
See [cycle 02](../research/INV-001-cycle-02.md). The preparation baseline below
describes cycle 01, rather than the current main snapshot.

**Preparation only. No implementation authorized by this record.** Baseline:
`main` at `cbcab4de144fcf0a9ac7915c47d18954f0265ced`, 24 October 2026
(Europe/Berlin). [PR #23](https://github.com/many4one/open-intelligence/pull/23)
merged at that commit; this work builds on it rather than duplicating its IDD
methodology. The repository query returned no open PRs before this change.
MVP1-01–08 are merged; historical implementation reports retain their original
draft/proposal wording. ADR-058–061 are Accepted in the current tree.

## What works now, and its actual boundary

The [reference v0.1](INV-001-reference-v0.1.md) selects native SEC XML indexed at
14,450 bytes. That size changes the gap assessment: a new ingestion framework
or a larger storage limit is not justified by this document.

| Investigation step | Available implementation | Boundary and evidence |
| --- | --- | --- |
| Find/download an official document | User-mediated local acquisition can supply a file. | No SEC downloader or web investigation command. The task's web research is external preparation, not an application capability. Current environment blocks original SEC/GLEIF downloads. |
| Capture unchanged bytes and bind a version | [`acquire_local`](https://github.com/many4one/open-intelligence/blob/f92db652230359595f2dbe646fa81e31d6c86f0e/src/open_intelligence/data/local_sources.py) accepts a caller-bound `SourceRequest` with expected digest/length, current grants/restrictions and UTF-8 bytes up to **16 KiB**; explicit missing/invalid/partial outcomes. | A appears small enough by index, but actual bytes/encoding remain unchecked. Fixture Run selection does not accept an arbitrary SEC file. Reuse the component API under valid bindings; do not claim the existing CLI already imports SEC. |
| Reference exact originals | `LocalSourceReferences`, [`SourceVersion`/`SourceLocation`](../../../src/open_intelligence/core/foundation.py) retain version-bound byte ranges. | References check coverage, consistency and current supplied authority. They do not create SEC field mappings or establish semantic support. |
| Extract entities/persons/relationships | Fixture founding-year/inventory adapters; [`lei_reference`](https://github.com/many4one/open-intelligence/blob/f92db652230359595f2dbe646fa81e31d6c86f0e/src/open_intelligence/analysis/lei_reference.py) extracts selected Level 1 fields. | No SEC person-role/transaction extraction. No general entity resolution, ownership graph, personal identity verification or Level 2 RR/exception interpretation. |
| Inspect real GLEIF data | [`lei_cdf`](https://github.com/many4one/open-intelligence/blob/f92db652230359595f2dbe646fa81e31d6c86f0e/src/open_intelligence/data/lei_cdf.py) plus [`lei_profile`](https://github.com/many4one/open-intelligence/blob/f92db652230359595f2dbe646fa81e31d6c86f0e/src/open_intelligence/runtime/lei_profile.py): complete pinned LEI-CDF 3.1 sample validation and six selected records. | Fixed **2021 testing examples**, not this investigation's entities or live API JSON. The XML profile allows up to 64 KiB/20 records, but requires the fixed asset/profile/schema bindings. Do not repurpose it as an arbitrary XML importer. |
| Execute attributable analysis | [`runner`](https://github.com/many4one/open-intelligence/blob/f92db652230359595f2dbe646fa81e31d6c86f0e/src/open_intelligence/runtime/runner.py), immutable definitions, component/Pack bindings, semantic contracts, budgets, deadlines, Attempts and explicit outcomes. | Existing profiles are fixture/LEI-specific. A narrow trusted SEC work binding is missing. Reuse the runner; no new runner, agent architecture or plugin registry is needed. |
| Admit proposals independently | [`core/admission.py`](https://github.com/many4one/open-intelligence/blob/f92db652230359595f2dbe646fa81e31d6c86f0e/src/open_intelligence/core/admission.py) validates structure, producing context, exact quotation/reference and current grants. | A producer cannot admit its own output. Passing admission does not verify identity, semantics or truth; keep source assertions and reference comparison separate. |
| Present readable results | [`presentation.py`](https://github.com/many4one/open-intelligence/blob/f92db652230359595f2dbe646fa81e31d6c86f0e/src/open_intelligence/runtime/presentation.py) gates text/JSON inspection under current policy and dispatches existing profiles. | No SEC-specific investigator report or F1–F3 comparison. Existing text output alone does not demonstrate non-developer comprehension. |
| Retain originals across restart | [`LocalOriginalStore`](https://github.com/many4one/open-intelligence/blob/f92db652230359595f2dbe646fa81e31d6c86f0e/src/open_intelligence/data/persistence.py): original BLOB/metadata API, **64 KiB**, seven-day read expiry, explicit cleanup; [`persistent_lei.py`](https://github.com/many4one/open-intelligence/blob/f92db652230359595f2dbe646fa81e31d6c86f0e/src/open_intelligence/runtime/persistent_lei.py) supplies fixed LEI CLI integration. | API concepts are reusable with separate valid authority; no SEC CLI integration. Only originals/descriptive capture context survive, not historical Claims, complete Runs or reports. Reprocessing a retained original starts a linked new Run; it does not recover the old result. |

This is a static code/document assessment. Existing tests and past LEI runs
are not fresh SEC verification. No application run or new behavioral test was
performed for this documentation-only cycle.

## Smallest missing capability

The external prerequisite is an authorized original capture and completed
reference validation. This is currently blocked infrastructure/access, not an
instruction to implement a downloader. The observed application gap is a
**bounded local Schedule 13D interpretation and readable evidence report** for
the selected primary XML. Generic byte capture already exists at component level.

Recommended next implementation task: **INV-001-01 — Inspect the selected local
Schedule 13D and report its three reference relationships.** First finish the
reference's native-byte checks in the authorized task; freeze the resulting
reference version before inspecting system output. If acquisition, rights,
encoding or mapping remain unavailable, report the block rather than implement
against guessed XML structure. Refresh the baseline if main has changed.

Use the existing local capture/reference API, Core admission and shared Runtime
with one explicit trusted SEC profile. Add only the deterministic interpretation
of the observed native fields/passages needed for F1–F3, its work bindings and
readable presentation. Keep document-scoped entity identities; retain qualifiers
and admit only supported proposals. No automatic name-to-LEI merge is required.
The report must label GLEIF enrichment unavailable or unresolved while the
official records/identity bridges remain missing.

A narrow fixed source profile is acceptable for this first increment, but must
parse/validate the captured evidence and cannot emit the reference answers merely
because a filename or digest matches. Measure resulting usefulness and maintenance
cost honestly; passing a single-document case does not show general extraction.

Exclude new dependencies, general-purpose ingestion, autonomous browsing/LLMs,
new agent architecture, graph infrastructure, live GLEIF integration, automatic
identity resolution, arbitrary-document support, changed limits, and full-result
persistence. These require later demonstrated needs. Do not change storage or
accepted ADRs to satisfy this case.

## Measurable acceptance criteria

These are case-specific proposed criteria, not universal platform thresholds.
No criterion below claims the missing implementation has passed.

| ID | Criterion and measurement | Present preparation result |
| --- | --- | --- |
| P1 | Original question retained; exactly three candidates assessed for attribution, access/rights, stability, expected findings, GLEIF relevance and complexity; one recommendation. | Met in reference v0.1. Recommendation remains conditional on capture. |
| P2 | Three distinct source assertions with subject/object, meaning/direction, date, section, excerpt, author/method and uncertainty. | **3/3 checked in rendered view**; native mapping validation blocked. No second-source verification of the business facts. |
| P3 | One exact native original with measured length/digest, encoding, acquisition/version context and all evidence ranges resolving to it. | **Blocked**; zero captured originals and zero verified native ranges. Indexed size is 14,450 bytes. |
| P4 | Official GLEIF responses or attributable unsuccessful queries; candidate identities, fields/dates, parent/exception scope and negative-search limits explicit. | **Blocked** for official record/query validation. Two mirror-discovered leads documented; neither is an accepted match. |
| T1 | One local source; captured length/digest agree with frozen reference; complete processing within existing 16 KiB source bound; no silent truncation. Record actual bytes/time/output size. | Future implementation. Unexpected source/version/encoding/size fails visibly. |
| T2 | **100% of reported relationships** carry valid original-byte evidence and producing context; changed byte/version/range or quotation cannot be admitted as valid. | Future implementation; verify original/derived mapping as well as Core refusal. |
| T3 | Current missing/denied grants, source restrictions and disclosure denials block affected operations; XML cannot load external entities, DTD resources, schemas, stylesheets or executable instructions. Exercise applicable resource/malformed-input limits. | Future implementation; no transfer of LEI-profile safety claims. |
| T4 | Actual source/component/Pack/configuration, limits and Run/Attempt context recorded; changed analytical input/meaning uses a linked new Run. | Future implementation. Record unsupported/partial/failed states separately from successful execution. |
| I1 | Match **F1–F3, 3/3**, with correct document-scoped identities, type/direction, dates and qualifications; **zero unsupported relationship outputs**. Report extras, omissions and errors individually. | Not measured; no INV-001 output exists. Honest partial results remain valid observations, although the target is unfulfilled. |
| I2 | Zero name-only identity confirmations; no corporate role recast as ownership; no inferred path recast as a source fact; no historical fact recast as current. | Future review of every reported relationship and GLEIF disposition. |
| H1 | At least one non-developer reader attempts three tasks: explain a finding, locate its original support, and identify its principal uncertainty. Record success/failure for each, elapsed minutes, assistance and disagreements. | Not performed; no reader recruited. All three successful tasks is the proposed comprehension target, not a claim about this report. |
| S1 | If persistence is exercised, verify precisely what survives restart under current authority; otherwise explicitly report it untested/out of scope. Never describe a new linked Run as restored history. | No SEC persistence exercised; exclude it from INV-001-01 unless justified separately. |

For I1, the recall denominator is the three selected reference assertions, not
all mentions or the complete economic network. Supported-output precision uses
assessable deduplicated reported relationships as its denominator. Count extra
correct findings separately; ambiguous/disputed/unassessable outputs remain visible
and cannot disappear into the denominator. No actual Run means rates and missed
output counts are **not measured**, not zero recall or perfect precision.

## Architectural fit and stopping boundary

The ADR index's current applicability/supersession guidance and applicable
Accepted decisions were reviewed with architecture, IDD, developer documentation
and MVP reports. Key obligations applied here are ADR-001–003/008 (source claims,
identity and inference), 016/023 (provenance and human clarity), 015/024/027–034
(bounds, immutable mandate, reuse, contracts, completeness and uncertainty),
035–040/045–048 (authority, purpose, coverage, external processing, lifecycle and
disclosure), 049–051 (separate evaluation dimensions and versioned reference
bases), and 055/058–061 (local operation, exact originals and honest storage scope).
See the [Accepted ADR index](../../architecture/decisions/README.md).

No architectural contradiction or new ADR is proposed. A research manifest,
public URL, prior grant, successful parsing or matching name confers no authority.
The preparation ends at documentation/reference review. The task owner must
explicitly authorize the next implementation task; this proposal does not do so.
