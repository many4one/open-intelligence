# MVP1-07 simplicity and maintainability audit

## Scope and outcome

Audited draft [PR #19](https://github.com/many4one/open-intelligence/pull/19),
branch `feat/mvp1-07-lei-cdf-ingestion`, at
**`1fc8e79486c711753c87c351fce34885bef10fe9`**. The merged MVP1-06 comparison
baseline is `06c43378635eb062e93b239e34be4ba3c149e518`.

Independent read-only reviews covered Runtime integration, XML/analysis/Core
boundaries, and tests/structural metrics before production edits. The primary
review checked the proposals against the implementation and accepted MVP1-A–F,
the MVP1-07 owner decisions, and provenance, output-contract, current-use and
re-evaluation responsibilities. No accepted ADR or MVP1 decision was changed.

The principal maintainability issue was a Step dispatcher that also implemented
record admission and inspection. Two cohesive private methods now contain those
responsibilities. Small repeated calculations and failure-record construction
were simplified. No framework, class, production file or dependency was added.
The shared Core and runner remain unchanged. The separate malformed-definition
robustness defect D1 was deliberately excluded from that behavior-preserving
refactor and is corrected in the explicitly authorized follow-up documented below.

All **before** line references below refer to the audited commit, accessible
under its [source tree](https://github.com/many4one/open-intelligence/tree/1fc8e79486c711753c87c351fce34885bef10fe9).
**After** references refer to audit commit
`8f422d4ea90cb596d4ce09ddef246952e1d4edc5`, before the D1 follow-up.

## Findings and implemented changes

| ID / classification / confidence | Exact evidence before → after | Simpler alternative and maintenance benefit | Security and compatibility risk / disposition |
| --- | --- | --- | --- |
| F1 — Confirmed issue; high | `runtime/lei_profile.py:284–398` → `:286–352`, `:354–412` | `LEIExecution.perform()` combined seven-way dispatch with record admission and consumer/output-contract enforcement. Extract `_admit_records()` and `_inspect_records()` in the same class. Dispatch and the common guards are readable without tracing both record loops. | Implemented. Existing callbacks are passed directly; no handler registry or context object. Common authority/executable checks and XML-exception-to-Stop translation remain in `perform()`. Each call stays inside that existing exception boundary. |
| F2 — Confirmed duplication; high | `runtime/lei_profile.py:329–347` → `:286–309` | Three branches constructed and retained a `RecordGap`. Determine one safe failure code and use one gap-construction/retention path. | Implemented. The catch still surrounds **only** `Core.evaluate_admission()`. Serialization and retention remain outside it; cancellation or budget stops are not converted into record-scoped failures. Completed outputs are still retained immediately and in order. |
| F3 — Confirmed repeated calculation; high | `runtime/lei_profile.py:238–243`, `:373–382` → `:238–245`, `:338–348` | Intersect the frozen policy restrictions once per valid `permitted()` call, then retain every operation-specific check. Reuse the post-invocation Claims tuple for expected records and fulfillment instead of scanning artifacts again through `fulfilled()`. | Implemented. Invalid authority/actor/purpose/retention short-circuits before restrictions are read. Claims are still re-read **after** the inspection invocation. Nothing is cached across policy boundaries, invocations or Runs. |
| F4 — Confirmed repeated calculation; high | `data/lei_cdf.py:196`, `:360–361` → `:196–198`, `:361–362` | Compute uppercase input once for the two forbidden-declaration tests. In one reference lookup, compare capture/validation configurations to each other and the validation configuration to the expected configuration, constructing the expected tuple once. | Implemented. Both declaration tests and parser defenses remain. For the immutable configuration tuples, `C == E and V == E` is equivalent to `C == V and V == E`. Source hashes, limits and historical/current authority checks remain per lookup. No speed or heap-limit claim is inferred. |
| F5 — Confirmed test hygiene issue; high | `tests/test_lei_cdf.py:5`, `:20–21`, `:26–27` | Remove unused `Path`, `ExecutionContext` and `PURPOSE` imports. | Implemented; no tests or assertions removed. |

Paths in the table are relative to `src/open_intelligence/` except `tests/`.
Reference adapters are now constructed only in the extract/admit/inspect handlers
that use them; preflight, capture, validation and presentation need no unused
adapter object. Public function signatures, CLI arguments, result records, safe
reason codes, source selection and resource ceilings are unchanged. Executable
module hashes correctly change to attribute the new code; old Runs are not
rewritten or relabeled as newly executed.

## Proposals deliberately not implemented

| ID / classification / confidence | Exact evidence before | Alternative considered and expected benefit | Why rejected or deferred; security/compatibility risk |
| --- | --- | --- | --- |
| F6 — Confirmed unused helper; high | `data/lei_cdf.py:164–167` | Remove the uncalled `xpath()` helper; production/test call-site search found none. Removes four lines. | Retained because it is an existing non-underscore module function and this task preserves public interfaces. Do not invent a caller merely to make it appear used. |
| F7 — Possible improvement; medium | `analysis/lei_reference.py:154`, `:177`; `runtime/records.py:10–34` | Replace repeated canonical `json.dumps` options with the already imported `encode()`, or add a serialization wrapper. One policy would be easier to update. | Not implemented. `encode()` adds a recursive `value()` conversion/copy for these already JSON-compatible payloads; a new wrapper for two calls has modest value. Retain exact existing payload bytes and independent expected-value construction. |
| F8 — Possible improvement; medium | `analysis/lei_reference.py:11–17`, `:165–195`; `runtime/component_output.py:1–73` | Move LEI output-contract checking into the existing Runtime output-check module for stronger layering. | Deferred: preserving `analysis.proposal_errors()` would add an alias/wrapper and import-cycle considerations. This relocation alone removes no check or algorithm. No additional module introduced. |
| F9 — Possible improvement; medium | `runtime/runner.py:329–360`, `:445–447`, `:499–502`, `:608–610`, `:704–728`; `runtime/lei_profile.py:285` | Introduce a generic profile-handler protocol to replace explicit LEI dispatch and the reverse local imports of runner result types. Could ease adding further profiles. | Rejected for this increment: hypothetical profiles do not justify a framework. The existing shared scheduler is preserved, and the two new private methods use the same local import pattern. The coupling remains a review concern if concrete requirements grow. |
| F10 — Possible improvement; low/medium | `runtime/runner.py:383–399`, `:413`, `:421`, `:643–661` | Cache or incrementally account for serialized journal size. Potentially reduces repeated full-journal work for larger LEI artifacts. | Deferred: this predates LEI, and exact self-accounting, signal-safe completion and stop reservations require separate equivalence evidence. No journal, hash or authority cache was introduced. |
| F11 — Possible test improvement; medium | `tests/test_lei_cdf.py:513–526`, `:561–577`; `tests/test_runtime.py:549–572` | A smaller fixture could avoid a complete Run in the pure comparison-helper test. A LEI-specific revocation-between-Retries case could supplement its static-policy Retry test. | Deferred: no measured test bottleneck justifies new fixture machinery; the shared Runtime already tests Retry revocation. Existing LEI Retry evidence establishes Attempts and budget behavior, not an independently exercised revocation scenario. Add that case if this wiring changes. |

## Complexity retained for concrete guarantees

These are justified complexities, with high confidence. Removing them would
require more than a mechanical simplification.

| Evidence before | Distinct responsibility and rejected shortcut | Maintenance and security assessment |
| --- | --- | --- |
| `data/lei_cdf.py:184–266`, `:287–326`; `analysis/lei_reference.py:93–109` | Expat maps exact original byte ranges and enforces early ceilings; lxml validates the complete XSD. QName/path reconstruction associates selected nodes with that byte map. | Keep both parsers and explicit path matching. A single parser or positional `zip` would need new proof of validation, offset and namespace correctness. |
| `analysis/lei_reference.py:165–190`; `core/admission.py:134–160`, `:196–261` | Runtime-facing reconstruction checks producer output; Core independently admits; consumer eligibility checks current use under a specific contract. | Keep independent reconstruction and admission. Reusing producer-reported success or cached permission results would collapse trust boundaries. |
| `runtime/lei_profile.py:288–292`, `:314–318`, `:332–333`, `:359–368`, `:388–389` | Common authority, producer/Pack reference, Core admission, exploratory/strict consumption, explicit combination and presentation protect different operations. | Keep each gate. Earlier admission cannot authorize later consumption or disclosure. The strict consumer must continue to reject unassessed support. |
| `runtime/lei_profile.py:146–155`, `:347`; `runtime/runner.py:643–653` | `RecordAdmission` references the proposal while retaining actual Core objects. Immediate per-record retention preserves completed work on a mid-batch stop. | Keep the record and callback. A batch-only accumulator could lose admitted outputs or invent later Attempts. |
| `runtime/lei_profile.py:132–143`, `:162–175`; `runtime/compositions.py:32–39`; `runtime/local_components.py:16–28` | Small `Work`/`Binding` adapters let XML Steps reuse the existing scheduler. Broader composition/component records contain synthetic Pack/interface/output fields. | Reuse `Dependency`, the runner and Core contracts as already implemented; forcing unrelated fields into the small adapters adds complexity. No second scheduler. |
| `data/lei_cdf.py:95–121`, `:329–365`; `data/local_sources.py:123–175`; `core/admission.py:20–31` | XML capture/reference adapters implement existing Core protocols with different input bounds, complete-XSD semantics and safe failures from the synthetic text path. | Keep separate bounded processing. A generic ingestion/capture framework or a misleading synthetic `ProcessingResult` would broaden scope. Immutable provenance records retain distinct meanings. |
| `analysis/lei_reference.py:205–224`, `:247–250`; `tests/test_lei_cdf.py:561–577` | Same-LEI comparison remains accepted decision 5B and has synthetic helper coverage even though the genuine corpus has no pair. | Do not remove accepted behavior as apparently unreachable in this corpus. Genuine same-LEI cross-snapshot comparison remains **not empirically demonstrated**. |
| `tests/test_lei_cdf.py:76–138`, `:213–241`, `:251–307`, `:441–546`, `:580–588` | Genuine lineage versus subprocess CLI; direct resolver versus supplied schema location; input/mapping/output/shared budgets; producer versus consumer corruption; scanner/post-admission/mid-admission cancellation. | No substantially duplicate tests were safe to remove. Similar outcomes do not mean the tests exercise the same boundary. All 78 previous LEI cases and 486 prior cases remain. |

The protocol fields duplicated in XML `Resolved` and Core `ReferenceResult`, and
the shared Pack/model/prompt attribution fields, are intentional record shapes.
The three identical capture counter/checkpoint statements in profile and runner
are too small to justify a shared accounting abstraction: their surrounding read
limits and failure/partial-processing semantics differ.

## Separate implementation defect D1 and subsequent correction

**D1 — Confirmed robustness issue; high confidence.**
`runtime/lei_profile.py:183` dereferences `d.sources[0]` before the arity check at
`:190`. The same defect remained at audit commit
`8f422d4ea90cb596d4ce09ddef246952e1d4edc5`. At that commit, this reproducer raised
`IndexError: tuple index out of range` instead of returning structured preflight
reasons:

```python
from dataclasses import replace
from open_intelligence.runtime.lei_profile import (
    LEIExecution, define_lei_run, local_lei_policy,
)
d = define_lei_run(actor="audit", authorization_basis="explicit trusted audit harness")
LEIExecution(replace(d, sources=())).preflight(local_lei_policy(d))
```

This concerns malformed trusted programmatic definitions. It remains fail-closed:
no Run or Claim is created, and this does not establish a CLI or authorization
bypass. Changing the refusal behavior was not silently included in the audit's
equivalence-only improvements. The owner subsequently authorized the focused D1
correction: preflight now validates a tuple with exactly one `SourceRequest`
before any other source access. The existing arity check moves to this early
guard. Malformed collections return the existing
`invalid_lei_source_or_resource_bindings` reason; the shared runner raises its
existing `PreflightRefusal`, with analytical execution not started. The reproducer
above now returns that reason tuple. No new exception, abstraction or interface
is introduced. **PR #19 remains Draft for review; do not merge.**

## Historical before/after structural assessment of the audit refactor

The measurements in this section end at audit commit
`8f422d4ea90cb596d4ce09ddef246952e1d4edc5`; they are not relabeled as measurements
of the subsequent D1 correction.

The fixed measurement set is the eight production Python files changed between
merged MVP1-06 and the audited head: CLI, Core admission/foundation, XML Data,
LEI Analysis, LEI profile, presentation and runner. Asset/schema/documentation
lines are excluded. Physical lines include comments/blanks; token-covered lines
include docstrings. Named function spans include nested bodies; decision counts
exclude nested function/class/lambda bodies and count conditionals, loops,
handlers, Boolean short-circuits and comprehension branches. They are structural
proxies, **not** quality scores or a formal complexity proof.

| Measure, fixed eight-file set | Merged MVP1-06 | Audited head | After simplification |
| --- | ---: | ---: | ---: |
| Production physical lines | 1,385 | 2,535 | 2,550 |
| Token-covered lines, including docstrings | 1,217 | 2,236 | 2,248 |
| Classes | 24 | 42 | 42 |
| Named functions, including nested | 52 | 110 | 112 |
| Aggregate own decision-point proxy | 447 | 836 | 838 |
| Maximal exact AST clone groups | 0 | 3 | 3 |

The audit production diff is **80 inserted / 65 deleted lines**, across two
existing files: **15 net additional physical lines**. Much of it is moving code.
The same three-module LEI file set grows from 1,071 to 1,086 lines. This is
a responsibility/duplication improvement, not an overall size or branch-count
reduction; the table explicitly records the added helper/guard overhead.

| Function/module | Before | After | Interpretation |
| --- | ---: | ---: | --- |
| `LEIExecution.perform` physical span | 115 | 59 | Dispatcher no longer contains the two record-processing implementations. |
| `perform` own decision proxy, plus one | 54 | 22 | Decisions moved into cohesive handlers; not eliminated wholesale. |
| `_admit_records` / `_inspect_records` spans | — | 27 / 39 | Private methods in the same existing class/file; no new data model. |
| Admission failure-gap construction/retention sites | 3 | 1 | Actual duplicated failure plumbing removed. |
| `runtime/lei_profile.py` physical lines | 448 | 462 | Explicit handler boundaries cost 14 lines. |
| `data/lei_cdf.py` physical lines | 365 | 366 | One named uppercase intermediate replaces repeated conversion. |
| `analysis/lei_reference.py` physical lines / `extract_records` span | 258 / 52 | 258 / 52 | Unchanged; independent checks retained. |
| Shared `runner.run` physical span | 418 | 418 | No scheduler refactor. Merged MVP1-06 span was 391. |
| Unique internal source→imported-module edges | 42 | 42 | Same module dependencies, counting local imports once per source/module pair. |

Exact clone screening requires at least three adjacent AST statements and 15 AST
nodes, retains names/constants, and suppresses nested overlapping matches. Its
three groups are the justified protocol fields, tiny counter/checkpoint sequence,
and attribution fields described above. It does not detect all semantic
duplication; the removed admission repetition has different error constants.

Dependencies remain explicit: `lei_profile` uses existing Analysis/Data/Core and
Runtime definitions/records/runner; `runner` dispatches the fixed profile locally;
Analysis uses Core, XML Data and Runtime serialization; XML Data uses Core source
contracts, the existing `SourceRequest`, Expat and pinned lxml. Core still imports
neither Data nor Analysis. No dependency relationship was added. The remaining
Analysis→Runtime serialization/output-check coupling and profile↔runner coupling
are concerns to reconsider for concrete future requirements, not reasons to add
a framework now.

## Historical audit verification and retained limits

Three focused Core-fault cases were added at
`tests/test_lei_cdf.py:440–476`. They exercise previously uncovered exception,
wrong-type and oversized-output branches. **All three passed against the
unchanged admission implementation before refactoring** (2.92s). They verify the
safe gap, five continuing Claims, partial/unfulfilled outcome, actual Attempt
attribution and output-reference order, and exclusion of protected fault text.
No existing test was removed. The resulting suite is **567 cases**:
486 earlier MVP cases + 78 existing LEI cases + 3 focused equivalence cases.

Focused post-change checks passed: **45 Runtime cases in 25.62s** and **29 XML,
lineage, authority and producer-contract cases in 6.07s**. These overlap the full
suite and are not counted as extra coverage.

Linux, CPython **3.12.14**, uv **0.12.19**, pinned `lxml==6.1.1`;
`UV_CACHE_DIR=$PWD/work/uv-cache`, `UV_PYTHON_DOWNLOADS=never`.

| Check | Result |
| --- | --- |
| `uv sync --locked --offline` | Passed with the existing lock/cache; no dependency change. |
| `uv run --locked --offline pytest -q` | **567 passed in 155.39s**. Wall time is observational, not a performance benchmark. |
| Genuine `analyze-lei --actor maintainability-audit`, text and JSON | SUCCESS / fulfilled; 11 inspected, six selected/admitted; explicit unavailable-comparison and unassessed-support limits retained. |
| `uv build --offline` | Wheel and sdist passed, including wheel built from sdist. |
| `bash scripts/check_installed_package.sh` | Passed for both distributions outside checkout; startup/module/version, genuine LEI text/JSON, both six-case dataset matrices and A/B/C. |
| Asset/distribution inspection | All four manifest hashes/lengths and all six packaged asset files verified; scratch/cache/environments excluded. |
| Documentation/scope/whitespace checks | Relative links, evidence references, fixed metric set and allowed changed files checked; `git diff --check` passed. |

The unchanged `.github/workflows/ci.yml` runs the complete suite, genuine LEI
demonstrations, legacy matrices, A/B/C, builds and both offline installed-package
checks for the new head. Its exact final-head run/job, test count and outcome are
recorded in [draft PR #19](https://github.com/many4one/open-intelligence/pull/19)
after observation; historical CI is not substituted for this executable revision.

The accepted single Runtime, exact original versions/locations, actual Core
admission, fail-closed XML processing, independent current-use gates, shared
budgets, Retry, cancellation, partial failures and text/JSON disclosure controls
remain intact. No accepted behavior or security guarantee was weakened. The
source assets, provenance manifest, field mappings, public interfaces, CLI,
dependency lock and CI workflow are unchanged; executable attribution reflects
the new module bytes. No semantic assessment, publisher authenticity, current
entity verification or genuine historical comparison is newly claimed. PR #19
must remain Draft and unmerged. No MVP1-08 work is included.

## D1 correction verification

The correction starts from reviewed commit
`8f422d4ea90cb596d4ce09ddef246952e1d4edc5`. Only
`runtime/lei_profile.py`, `tests/test_lei_cdf.py` and this report change. The
production diff is four inserted lines and one removed line: an early tuple,
exact-arity and `SourceRequest` entry guard, with the old late arity condition
removed. No new function, class, dependency or framework is added. All other
production functions and all existing test functions remain AST-identical;
existing public signatures are unchanged.

The eight cases in
`test_malformed_source_collections_are_refused_before_run_start` cover an empty
tuple, two sources, a list, an integer-keyed mapping, `None`, a string, an integer
and a one-element tuple containing an invalid request. Each checks the exact
existing preflight reason, the shared runner's `PreflightRefusal` and
`analytical_execution_started=False`. Asset loading and Run execution callbacks
are forbidden in these cases. Policy is supplied independently from the original
valid definition; policy construction itself is not a source-collection validator.

All eight cases failed on the reviewed implementation (**8 failed in 0.30s**).
After the fix, the eight cases plus the genuine full-lineage test passed
(**9 passed in 1.15s**). The full suite is now **575 cases**: all 567 previous
cases plus eight focused regressions. Under the same pinned environment and
locked offline commands documented above:

| Correction check | Result |
| --- | --- |
| Locked offline dependency sync | Passed; lock and dependencies unchanged. |
| Full locked offline suite | **575 passed in 170.20s**. |
| Genuine GLEIF text/JSON demonstrations | SUCCESS / fulfilled; 11 inspected, six selected/admitted, original lineage and explicit comparison/support limits retained. |
| Offline wheel/sdist builds | Passed, including wheel built from sdist. |
| Fresh offline installed-package checks | Passed for both distributions outside checkout, including startup/module/version, genuine LEI text/JSON, both six-case legacy matrices and A/B/C. |
| Asset and distribution inspection | All manifest hashes/lengths and all six packaged assets byte-exact; scratch/cache/environments excluded. |
| Scope, signature, documentation and whitespace checks | Passed; exactly the three listed files changed. |

The valid one-source path retains its original provenance, authorization,
accounting, cancellation/Retry, partial-result and disclosure checks. The fix
changes only malformed-source refusal behavior; no accepted security guarantee
is weakened. It does not add general validation of arbitrary forged definition
fields or production authentication. The existing authenticity and historical
comparison limitations remain: a captured XSD hash is not independent publisher
authentication, and genuine same-LEI cross-snapshot comparison is not empirically
demonstrated.

The exact correction-head CI run/job and result are recorded on
[Draft PR #19](https://github.com/many4one/open-intelligence/pull/19) after
observation; the earlier audit-head CI is historical evidence. PR #19 remains
Draft and unmerged, with no MVP1-08 work started.
