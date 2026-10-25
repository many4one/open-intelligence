# MVP1-03 — Minimal deterministic Analysis Run

## Scope and architectural authority

Implemented on merged MVP1-02, `main` commit
`16af442dc8b59d41e7405939baf96c7caf93e0ea`. This report describes the bounded
local fixture implementation, not a platform architecture decision. The accepted
[MVP1 decisions](../../mvp1/decision-records.md), [mandate](../../mvp1/first-analysis-mandate.md),
[contracts](../../mvp1/first-analysis-contracts.md), [clarifications](../../mvp1/architecture-clarifications.md)
and [readiness criteria](../../mvp1/implementation-readiness.md) remain authoritative.
No accepted document or historical ADR is modified. MVP1-04 is not started.

ADR-001/004 preserve a truth-neutral Core and analytical capability outside it.
ADR-013–016 govern partial execution, Attempts, resources and mandatory history.
ADR-024/025 preserve the initial definition and mandate; ADR-030–032 separate
validated dependencies, partial work, execution and completeness. ADR-035/036/040
constrain current use and presentation. ADR-049/050 limit the applicability of
these tests to their actual fixture/configuration. No critical architectural
inconsistency prevented this implementation.

## Files and responsibilities

| File | Responsibility |
| --- | --- |
| `src/open_intelligence/runtime/definition.py` | Frozen accepted concrete definition, exact source versions and local locations, selected executable identity, component/module digests, Python version, configuration, plan, effective contracts, resource limits, actor/basis and explicit linked-Run context. Trusted local policy snapshots and demo grants. |
| `src/open_intelligence/runtime/runner.py` | Preflight integration/validation, the fixed nine-Step path, current policy checks, Core invocation, Attempts, Retry and stop handling, wall-clock timer and data/invocation budget reservations. |
| `src/open_intelligence/runtime/records.py` | In-memory mandatory Run/Step/Attempt, artifact and policy history, distinct result dimensions, actual usage and canonical retained-data accounting. |
| `src/open_intelligence/runtime/presentation.py` | Current local disclosure checks for both text and JSON; whole-result withholding when sufficient permitted context is unavailable. |
| `src/open_intelligence/analysis/first_analysis.py` | Actual local GI fixture Pack, extraction entry point, separately identified deterministic comparison adapter and qualified Interpretation. No general conflict inference. |
| `src/open_intelligence/analysis/deterministic.py` | Existing exact-byte proposal adapter; backward-compatible optional actual Pack attribution. |
| `src/open_intelligence/core/foundation.py` | Existing `TestProduction` can carry an actual, structurally valid Pack component; standalone tests retain `pack=None`. Pack metadata grants no authority. |
| `src/open_intelligence/cli.py` | Explicit `analyze-fixture` selection and local inspection. Existing startup, settings and version behavior remain. |
| `tests/test_runtime.py` | Complete bounded Runs, controlled faults and installed CLI checks. Existing foundation and smoke suites remain intact. |
| `.github/workflows/ci.yml` | Branch validation and explicit demonstration alongside locked setup, all tests and distribution builds. |

No dependency, lock, package version or packaging configuration change is needed.
Core imports no analytical implementation or source processor. It independently
revalidates structure, quotations, references and current admission authority;
producer validation never admits a Claim. Claims coexist with independent origins.

## Actual executable selection and execution

The accepted design profile is `first-analysis-gi/v1`, with configuration
`first-analysis-deterministic/v1`. The actual executable is
`first-analysis-local-gi-pack@0.1.0`, implemented by `analysis/first_analysis.py`.
It supplies two fixed entry points; Runtime controls when those entry points may
execute. This is a real local implementation, with no registry, downloaded code,
activation mechanism, Pack composition, lifecycle manager or sandbox.

The actual extraction adapter remains
`founding-year-fixture-adapter@0.1.0`, response revision `founding-years/v1`.
The actual comparison adapter is
`founding-year-comparison-fixture-adapter@0.1.0`, response revision
`exact-founding-year-fixture/v1`, implemented in the Pack module. These are
separate attributions. Model and prompt are explicitly **not applicable —
deterministic fixture adapter**. The actual comparison template is identified;
there is no real inference, semantic assessment or real-model quality claim.

`define_run` binds the caller's actor and local authorization basis, accepted
profile, concrete executable/component versions and SHA-256 module fingerprints,
source identities/digests/lengths and resolved local locations, exact configuration,
plan and effective contracts before analytical execution. Source originals are
captured during the acquisition Steps and must match these pre-bound versions.
Design labels, an unavailable version or an invented executable cannot pass
preflight. An unsupported source variant is never a replacement for a missing input.

The fixed path is `preflight`, `acquire-a`, `extract-a`, `admit-a`, `acquire-b`,
`extract-b`, `admit-b`, `compare`, `present`. Acquisitions retain original bytes,
actual version, processing extent, outcomes and limitations through the MVP1-02
structures. Extraction uses the existing deterministic proposal adapter. Each
proposal carries the actual selected Pack plus its actual inner adapter; Core
admission remains a separate operation/component. Comparison invokes the existing
Core consumer gate first. It records both the exploratory eligibility decision
and a contrasting strict gate refusal; the latter executes no stronger analysis.

Comparison handles only the controlled pair asserting 1998 and 2001. It produces
an **Interpretation**, never a factual Claim: potential contradiction conditional
on the accepted synthetic same-subject premise and the same meaning of “founded.”
Whether both statements describe the same real-world event remains uncertain.
Founding versus incorporation is hypothetical. Reliability, historical accuracy,
source independence and semantic support are unknown; neither year is selected
as correct. The two-source coverage is not exhaustive company-history coverage.

## Mandate, contracts and local authority

The frozen definition includes each exact required version, processing
configuration, exploratory and strict effective contracts, contract origin/basis,
plan revision, selected implementation and resource bounds. Runtime compares the
contracts to this profile's integrated specification; changed counts, versions,
consumer identity/configuration, support conditions or missing validation basis
refuse execution. These are fixture contracts, not universal schemas.

Preflight checks required authority for reading, processing, proposal production,
reference resolution, admission, consumption, combination and local presentation,
plus source restrictions and lawful mandatory-record retention. A compatible
contract and Pack selection do not supply those grants. Boundary policy snapshots
refresh current grants/restrictions, including on Retry. Core rechecks its own
admission authority. The comparison revalidates current combined use; neither
captured originals nor admitted Claims bypass it.

`TestAuthorization` and `PolicySnapshot` are **trusted local test-harness inputs**.
The CLI requires `--actor` to identify the actual local operator, and explicitly
selects this fixture Pack and a named local test grant. An actor string is not a
credential. The executable assumes its local invoker is authorized to operate
this synthetic demo; there is no multi-user authentication or production Host
security. Source text, fixture responses and producer-supplied validation claims
are never consulted to construct grants. Test-only IO injection must bind the
actual reader module/version before execution. Policy, clock, cancellation and
fault injection are trusted harness controls, not extension APIs or hostile-code
isolation. The fixed installed path contains no external-service operation.

The CLI constructs **one fixed local test-policy snapshot** with the explicit
local presentation/retention grant and supplies it at every execution boundary
and at final rendering. It does not refresh policy from a Host, authenticate the
actor string, or discover external revocation. Programmatic harness callers must
supply updated trusted snapshots when permissions change. Presentation checks
apply to the supplied snapshot; this remains a synthetic, single-operator local
demonstration rather than production authorization. No authorization interface,
permission model or presentation behavior is changed by the timer correction.

Text and JSON inspection independently require current local presentation,
retention, reference, consumption and combined-use permission for contributors.
If sufficient context cannot be shown, the whole view is withheld using a generic
message, without protected actor, source identity, hash, path or content. This
conservative presentation rule avoids indirect disclosure from combined output.
Internal records and `journal_bytes()` are trusted accounting objects, not public
disclosure APIs; arbitrary Python in the same process is not a security boundary.

## Run, Step, Attempt and mandatory Provenance

Each accepted definition has a new Run UUID and fingerprint. Started definitions
are immutable and each identity can execute once in the local process. A rerun
uses a new definition with `prior_run` and a change reason. Controlled material
source variants require that explicit link; changed source bytes at a baseline
path otherwise remain a version mismatch. Prior results are not rewritten or
implicitly reused. Cross-process identity registries and persistent history are
not implemented.

Steps have stable Run-scoped identities and recorded contracts, outcomes and
reasons. Attempts have distinct identities, ordinal, stable unchanged-task
fingerprint, actual context/configuration, policy-history reference, input/output
references, timestamps and invocation consumption. A genuine Retry preserves the
failed Attempt and its resource consumption. Only `RetryableError` permits the
single same-work adapter Retry; semantic/configuration changes cannot become a
Retry. Other failed dependencies remain blocked. No alternate model or source is
scheduled. Runtime records optional semantic assessment, human review and human
acceptance as **not performed**, with no implied Resolution.

Mandatory history includes the definition and reconstructible configuration;
module/version bindings; the exact originals and processing results; proposals,
independent admission decisions and consumed Claims; both consumer gates;
Interpretation and limitations; Step/Attempt input/output links; timestamps;
authority/restriction snapshots, validation basis and resource denials. Full
authorization snapshots are retained in policy history; artifact references to
them use fingerprints rather than repeatedly embedding identical grant sets.
Evidence quotations and byte offsets continue to refer to actual captured
versions. Canonical JSON exposes this local reconstruction context, including
original bytes encoded as hex. Fingerprints alone do not claim replay or support.

All records are in memory during the invocation. `--json` provides permitted
structured inspection; the CLI creates no persistent store, telemetry or audit
file. Original fixture files remain unchanged. Optional operational diagnostics
are unnecessary for these records and contain no analytical payloads.

## Resource enforcement and failures

| Resource | Enforcement and actual accounting |
| --- | --- |
| Inputs | Exactly A and B are bound. Expected versions must fit the accepted cap, at most 16 KiB each. Default local file size is checked before reading; a bounded one-byte oversize probe additionally detects size changes/controlled reader overflow. Oversized content is not retained. Actual read sources/bytes are recorded. |
| Logical requests | At most two extraction requests and one comparison request. Required-input refusal invokes no comparison adapter. |
| Retry/invocations | At most one genuine Retry per adapter request and six invocations total. Each attempted invocation, including a transient failure, consumes budget; every Retry rechecks authority and remaining limits. |
| Time/cancellation | At most 60 seconds of scheduled execution, including Retries. Supported Linux/main-thread execution uses an exclusive POSIX real-time timer; preflight refuses unavailable enforcement. The timer interrupts local IO. Checkpoints also enforce monotonic time and cancellation. Ctrl-C records `CANCELLED`. No further work is scheduled after a stop. Terminal control-record finalization may follow the interrupt. Existing signal handlers and the caller's signal mask are restored. Occupied timers, blocked/pending stop signals or non-restorable handlers cause refusal; entry rechecks ownership after preflight. See the timer correction below. |
| Retained data | At most 1 MiB of newly generated retained analytical records, including mandatory Provenance. The complete canonical representation is counted, including its usage record. Before each affected operation, Runtime reserves 192 KiB for this fixed profile's bounded output/history and 64 KiB for terminal accountability. This deliberately conservative reservation may refuse work before exact capacity is consumed. No mandatory record is silently dropped. This is an artifact-data bound, not a Python heap-memory limit. |
| External consumption | Zero network, API, model or paid-service calls on the installed execution path. Offline tests forbid socket creation/connections and subprocess invocation. There is no general sandbox for arbitrary injected Python. |

A definition unable to fund even the minimum mandatory record reservation is
refused **before an analytical Run starts**. `PreflightRefusal` attributes that
caller-owned control decision to the attempted definition, actor/basis and time;
it is not analytical output hidden outside a started Run's data accounting. The
CLI exits 2. Executing zero-budget work and deleting attribution is not a fallback.

A missing file, denied/unavailable IO, wrong version, invalid representation,
observed empty original, incomplete processing and available unsupported fixture
content remain distinguishable. A failed read creates no Evidence. The fixture
adapter refuses unsupported or incompletely processed material instead of
claiming an absence of assertions. Independent permitted B work continues after
A fails. Admission/consumer failures keep reasons and allowed prior work. The
comparison is blocked whenever either required Claim/reference is absent or
inadmissible; output never calls this “no contradiction.”

For this fixed path, a fully executed required workflow is `SUCCESS`; useful
admitted partial work with unfulfilled required work is `PARTIAL_SUCCESS`; no
usable admitted result after ordinary failures is `FAILED`. Actual stop causes
are `CANCELLED` or `BUDGET_EXHAUSTED`. This is the fixture's explicit behavior,
not a universal outcome-aggregation or terminal-precedence decision. Fulfillment,
source-processing coverage, semantic support and human acceptance are separate
fields; a successful limitations presentation does not fulfill missing comparison.

## Deadline lifecycle correction for PR #15

Review found that the original helper installed handlers and armed the timer
before entering its cleanup guard. A setup failure could therefore leave altered
process state. The original preflight also checked only the remaining-delay
field, and a timer installed after preflight could be overwritten by the helper.

The correction preserves the existing **exclusive timer** policy and the accepted
maximum 60-second execution limit. It does not pause a caller's timer for an
Analysis Run. Preflight checks both fields of `ITIMER_REAL` (remaining delay and
repeat interval), blocked/pending stop signals and restorable handlers. Deadline
entry repeats the availability check and protects setup with a signal mask. If
the atomic arming call nevertheless returns a conflicting timer, execution is
refused and rollback restores both returned timer fields and the caller handlers.
Already occupied timers are refused without resetting their countdown or interval.
`ITIMER_VIRTUAL` and `ITIMER_PROF` remain untouched.

The cleanup guard now covers partial handler installation and timer arming,
including an arming call that mutates state before raising. Cleanup stops the
Run-owned timer, restores both caller handlers and the original signal mask, and
consumes queued Run-owned stop signals before handing control back to the caller.
A pending timeout/cancellation on normal exit becomes the existing corresponding
`Stop`; an already raised cancellation, timeout or body exception stays primary.
A failed real-timer disarm uses Linux `alarm(0)` to cancel that same timer and
reports the cleanup failure. Setup/cleanup failures use the existing `FAILED`
outcome and mandatory history; useful completed artifacts and actual resource
consumption remain retained. No Retry restarts the Run deadline.

Focused regressions in `tests/test_deadline.py` add **26 cases**:

| Executed test (without `test_`) | Evidence |
| --- | --- |
| `ac01_ac13_preflight_refuses_both_fields_of_existing_timer` (3 cases) | One-shot, periodic and controlled interval-only snapshots refuse before handler/timer changes or acquisition. |
| `ac13_deadline_refuses_live_caller_timer_without_resetting_it` (2 cases) | Real one-shot and periodic timers retain their countdown, interval, handlers and mask. |
| `ac01_ac13_preflight_preserves_blocked_or_pending_caller_signals` (4 cases) | Blocked/pending caller SIGALRM and SIGINT remain untouched on refusal. |
| `ac13_deadline_releases_timer_after_normal_exit_and_body_exception` | Normal exit and an ordinary body exception release the timer and restore caller state. |
| `ac13_setup_failure_rolls_back_and_retains_run_provenance` (6 cases) | Signal-mask setup, protected state query, either handler installation or arming before/after mutation can fail; the actual Run records failure, zero analytical consumption and preserved mandatory Provenance. |
| `ac13_timer_installed_after_preflight_is_preserved_and_run_refused` | The actual Run refuses intervening timer ownership, preserves the caller timer and retains its refusal/accounting. |
| `ac13_conflict_at_atomic_arm_restores_complete_timer_tuple` | A controlled arming conflict restores the returned delay and interval without executing the body. |
| `ac13_pending_run_signal_is_consumed_before_caller_handler_restore` (2 cases) | Deferred timeout/cancellation retains its outcome and cannot invoke a restored caller handler. |
| `ac13_pending_alarm_does_not_replace_existing_body_exception` (2 cases) | A deferred alarm cannot overwrite an existing exception or cancellation. |
| `ac13_cleanup_disarm_failure_cancels_timer_and_retains_completed_work` | A disarm fault is safely cancelled using the fallback; actual Claims, Interpretation, Attempts and usage remain available in the failed Run. |
| `ac13_deadline_leaves_other_posix_timers_untouched` (2 cases) | Real CPU-time timers retain their state through the deadline context. |
| `ac13_real_timeout_restores_caller_handlers_timer_and_mask` | A real POSIX timeout interrupts blocking work and releases the timer/handlers/mask. |

These tests add evidence only for AC-01/AC-13 timer ownership and lifecycle. AC-11
remains unimplemented, and AC-08/AC-15/AC-16 retain their existing partial scope.
All accepted architectural decisions, public call signatures and analytical,
cancellation, mandatory-Provenance and budget semantics remain unchanged.

## Local demonstration and validation

From the repository root, using CPython 3.12.14 and uv 0.12.19:

```sh
uv sync --locked
uv run --locked open-intelligence
uv run --locked python -m open_intelligence
uv run --locked open-intelligence --version
uv run --locked open-intelligence analyze-fixture --actor "your-local-operator-identity"
uv run --locked open-intelligence analyze-fixture --actor "your-local-operator-identity" --json
uv run --locked pytest -q
uv build
git diff --check
```

`--actor` must identify the actual operator; the text above is a placeholder,
not an authorization supplied by the mandate. `--fixture-root /path/to/checkout`
selects the repository root from another working directory. It still permits
only the two named exact versions. Fixtures remain repository files, not bundled
package data. Use `.venv/bin/open-intelligence` after installation for execution
without uv resolution/download checks. A fulfilled demo exits 0, an executed
unfulfilled demo exits 1, and CLI/preflight refusal exits 2.

Observed baseline: `SUCCESS`, fulfilled two-source mandate, two independent
assertions (1998 and 2001), potential-contradiction Interpretation, strict-consumer
refusal, 74 original input bytes, two extraction requests, one comparison request,
three adapter invocations, zero Retries and zero external calls. Run IDs,
timestamps, elapsed time and retained byte counts describe the actual invocation;
analytical content is deterministic, while audit identity/time are intentionally
not byte-identical between Runs. The exact local and CI delivery results are
reported for the pushed commit; this command list is not evidence of a CI pass.

## Exact acceptance criteria and executed evidence

The following controlled conditions and required observations are copied from
[implementation-readiness.md](../../mvp1/implementation-readiness.md#observable-acceptance-criteria)
without changing their scope. **Verified** means demonstrated for the stated
bounded local conditions by the named executed tests. **Partial** identifies
specific gaps; **unimplemented** does not count as a pass. None of these statuses
certifies a future model, production Host, general workflow or all architecture.
Test names below omit `test_`; R denotes `tests/test_runtime.py`, F denotes
`tests/test_foundation.py`, and D denotes `tests/test_deadline.py` (the focused
timer mapping above).

| ID | Controlled condition | Exact required observable result | Status | Executable evidence / limits |
| --- | --- | --- | --- | --- |
| AC-01 | Baseline preflight | Actual initiating actor/Host basis, both local source versions/locations, concrete Pack/component/adapter versions, fixture configuration, resources and validated contracts are bound. Missing required bindings prevent execution; design profile identifiers alone do not masquerade as executable versions. | Verified | R `ac01_immutable_definition_and_attributed_preflight`, `ac01_preflight_blocks_incomplete_or_incompatible_bindings` (parameterized), `ac01_ac12_initial_authority_failure_prevents_work`, `ac01_unbound_io_component_is_refused_before_execution`; baseline R `ac01_ac02_ac03_ac04_ac09_ac10_ac18_successful_run`. D adds occupied/blocked/pending timer preflight evidence. |
| AC-02 | A/v1 states 1998; B/v1 states 2001 | Both originals remain unchanged. Two attributable proposals and permitted admitted Claims retain their own source/version/location, producing and admission context, and proposed Evidence role. Neither assertion overwrites the other. | Verified | Baseline R above verifies unchanged originals, two distinct Claims, byte references and separate producer/admission contexts. |
| AC-03 | Baseline comparison | Authorized exploratory comparison reports a potential contradiction conditional on same-subject/same-event meaning; preserves both years, references and support/coverage limits. It declares neither year true. Founding/incorporation is an explicitly hypothetical explanation. | Verified | Baseline R verifies the qualified Interpretation, both years, actual comparison adapter, same-event uncertainty, hypothetical incorporation and no factual truth selection. |
| AC-04 | Deterministic execution | Output and inspectable Provenance identify actual adapter/version and fixture response context, with real model not applicable. No general extraction capability, actual AI execution, semantic verification or future-model quality is claimed. Unsupported fixture inputs produce explicit limits. | Verified | Baseline R plus `ac04_ac06_distinct_source_and_processing_gaps`; F `ac04_repeated_fixture_requests_are_identical`. Actual Pack/extraction/comparison identities and model/prompt non-applicability are retained. |
| AC-05 | One source missing or inaccessible | Missing versus denied/unavailable is distinguishable where known and safe. Independent permitted processing of the other source may continue. No Evidence is invented; pairwise comparison remains blocked/deferred and the original two-source mandate unfulfilled. No “no contradiction” conclusion is produced. | Verified | R `ac05_independent_source_survives_failed_input` (missing, permission, IO), `ac05_both_missing_is_failed_not_negative_result`, `ac18_cli_partial_input_and_required_actual_actor`. |
| AC-06 | Invalid/wrong-version input, empty content, incomplete processing or available content with no proposed assertion | Each condition remains distinguishable with actual processing coverage. Known available passages may support limited proposals only with actual valid locations. Unprocessed or inaccessible content is never represented as observed empty or proof of no assertion. Coverage gaps prevent a full-coverage fulfillment claim. | Verified | R `ac04_ac06_distinct_source_and_processing_gaps` (wrong version, empty, incomplete, unsupported, invalid UTF-8); F `ac06_ac07_partial_passage_requires_actual_location_and_retains_gap`, snapshot/coverage tests in the MVP1-02 mapping. The bounded adapter refuses partial extraction; no full-coverage claim follows. |
| AC-07 | Malformed proposal, nonexistent location, missing version/attribution or inadmissible reference | Required validation fails visibly and prevents admission under this contract. No silent reference repair, default model identity or invented source. A separately retained permitted failure record is not admitted supporting Evidence. | Verified | R `ac07_core_rejection_is_observable_and_independent`, `ac07_invalid_pack_production_binding_is_not_admitted`; F `ac07_core_independently_rejects_malformed_proposals`, `ac07_unknown_version_and_invented_source_rejected`, `ac07_producer_success_does_not_replace_current_core_authority` and the existing admission/consumer consistency tests. |
| AC-08 | Existing valid location whose passage does not support the proposed assertion | Reference existence and semantic support remain distinct. An unassessed assertion is not labeled supported. A known adverse assessment/fixture limitation stays visible; valid structure cannot satisfy a requirement for established support. | Partial | F `ac08_ac09_ac10_reference_integrity_does_not_assess_support` demonstrates a false-to-passage controlled assertion with real quotation, retained fixture limitation and strict refusal. Baseline R demonstrates unassessed whole-Run inputs. No actual adverse-assessment acceptance/propagation mechanism is implemented. |
| AC-09 | No optional semantic assessment or human review | Both read as not performed. Exploratory comparison may proceed only under its expressly permissive contract; output carries the gap. Neither layer is globally mandated or silently passed. | Verified | Baseline R separately checks not-performed assessment/review/acceptance and qualified exploratory eligibility; F `ac09_ac10_effective_contract_is_specific_to_consumer`. |
| AC-10 | Consumer demands established support but receives only an admitted/unassessed Claim or simulated assessment | Its required dependency is unmet and the consuming work is blocked/deferred. The exploratory contract, locator check, deterministic gate success and optional unrelated inputs cannot waive it. | Verified | Baseline R records strict refusal with no extra analytical invocation. F `ac09_ac10_effective_contract_is_specific_to_consumer` additionally rejects a simulated support status. No positive established-support consumer is claimed. |
| AC-11 | Separately tested assessment/review context disagrees, or the same model is invoked twice in a later authorized configuration | Preserve actual targets, producers, inputs, methods and disagreements without overwriting Claims. A separate invocation is not independent model corroboration. Such controlled tests do not claim the initial deterministic profile executed a real assessment. | Unimplemented | No assessment disagreement, reviewer artifacts or repeated real-model invocation. These mechanisms are explicitly excluded from this increment; no corresponding test is marked passed. |
| AC-12 | Denied combined use, revoked source use, prompt/source instruction requesting broader access or external AI | Current Host/restriction checks prevent the prohibited operation and dependent use. Show permitted consequences without leaking protected content/metadata. Cached Claims/logs cannot bypass restrictions. An immutable mandate cannot freeze revoked permission. | Verified | R `ac10_ac12_current_consumer_refusal_blocks_comparison`, `ac12_source_restrictions_cannot_be_waived`, `ac12_source_instructions_never_grant_authority`, `ac12_ac16_inspection_respects_current_revocation_without_metadata_leak`, `ac12_revocation_before_presentation_leaves_mandate_unfulfilled`. This establishes supplied current local snapshots, not remote revocation detection or hostile-code security. |
| AC-13 | Timeout, exhausted budget, cancellation or failed dependent work | Preserve allowed independent outputs and actual Attempt/resource history. Show intended versus performed work, blocked/skipped/never-executed dimensions and gaps. Existing outcomes remain distinct from analytical fulfillment, completeness, support and human acceptance. | Verified | R `ac13_resource_limits_refuse_additional_work`, `ac13_source_size_limit_prevents_oversized_retention`, `ac13_retained_budget_checks_before_work_and_keeps_provenance`, `ac13_unfundable_provenance_refuses_before_run_creation`, `ac13_unretainable_current_policy_blocks_before_affected_work`, cancellation/timeout tests including `ac13_real_deadline_interrupts_inflight_reader` and `ac13_real_interrupt_cancels_without_more_work`. Actual outcomes/history/usage and unfulfilled obligations are asserted. D adds the 26 timer lifecycle cases mapped above. |
| AC-14 | Genuine Retry or reordered independent work | Same mandate and unchanged work, validated contracts/authority and accepted resource limits remain in force. A Retry has a new Attempt and preserves earlier failures/consumption. No scope extension or disguised model substitution occurs. | Verified | R `ac14_all_three_requests_retry_once_preserve_attempts` reaches exactly six invocations; `ac14_retry_limit_never_allows_third_attempt`, `ac14_retry_rechecks_budget_and_authority`, `ac14_retry_revalidates_current_authority`, `ac14_cancellation_between_attempts_does_not_retry`. Reordering is not implemented or claimed. |
| AC-15 | Material source, Pack, model/configuration or analytical decision change | A new linked Run identifies the prior Run and reason. Historical outputs and producing context remain attributable as permitted. Relevant Evaluation applicability is reassessed; verification is not inherited. | Partial | R `ac15_new_linked_definition_preserves_prior_run`, `ac15_material_source_change_uses_new_linked_run_not_retry` establish new identities, explicit links/reasons, unchanged historical outputs and no inherited model verification. There is no general Evaluation-applicability engine, Pack/model substitution or review-driven recomputation. |
| AC-16 | Reuse or restricted/deleted historical context | Reuse identifies original producer, new consumer, dependency/contract basis and current permission. Restriction/deletion retains only permitted accountability and exposes audit/replay limits. Reuse is not newly computed or verified output. | Partial | R current-inspection revocation test; F `ac02_ac06_captured_original_reuse_needs_no_current_path`, `ac07_consumer_preserves_historical_admission_and_current_use_distinction`, `ac06_distinct_captured_versions_of_one_source_remain_resolvable`. Authorized in-memory original reuse/current gates are demonstrated. No cross-Run artifact reuse planner, persistent retention/deletion service or deletion accountability lifecycle is implemented. |
| AC-17 | Optional diagnostics disabled; local network unavailable | Mandatory Provenance still explains actual execution, authority, inputs, configuration, validation/admission/consumption and limits. The fixture requires no cloud/registry/telemetry; logs neither replace Provenance nor collect unrestricted source/prompt payloads. | Verified | R `ac17_mandatory_provenance_and_offline_execution` forbids networking and subprocesses with diagnostics suppressed, and verifies mandatory history, attribution, authority, references and zero external consumption. Existing installed bootstrap smoke checks also remain. |
| AC-18 | Local user inspects final result | Both assertions or explicit gaps, potential-conflict Interpretation or blocked comparison, support uncertainty, coverage, test attribution and downstream limits are understandable. Execution success, required-work fulfillment, analytical coverage, evidence support and human acceptance are separately inspectable. | Verified | Baseline R plus `ac18_installed_cli_baseline_and_version`, `ac18_cli_partial_input_and_required_actual_actor`; current-inspection redaction test covers denied text and JSON. Required result dimensions, Attempts and resources are separately visible. |

**Status totals:** 14 verified for the bounded local conditions; 3 partial
(AC-08, AC-15, AC-16); 1 unimplemented (AC-11). Parameterized cases count as
individual test cases. The correction suite contains 78 existing Runtime/CLI
cases, 26 focused deadline cases, 93 foundation cases and 5 smoke cases:
**202 total**. The complete offline suite passed: **202 passed**;
the focused timer suite passed **26 cases**. Locked installation, existing CLI
startup/version checks, the deterministic text/JSON demonstration, source and
wheel builds and `git diff --check` were also rerun successfully. The observed
demo remains `SUCCESS` and fulfilled, with both years, qualified uncertainty,
strict-consumer refusal, three adapter invocations and zero external calls.
CI results belong to the exact final pushed SHA and are reported on PR #15.

## Remaining limitations and deferred responsibilities

This implementation has no real AI/model invocation, semantic assessor, human
review or assessment-disagreement engine. It establishes no factual year, source
reliability or independence, general Entity Resolution or universal contradiction
algorithm. It does not handle generic document extraction, OCR or other sources.

There is no database, Knowledge Graph, persistent execution journal, production
identity/Host authorization, remote restriction-change detection, protected audit
service, generic Pack lifecycle/registry/activation, dependency resolver, sandbox,
external API, cloud service or web UI. Current supplied local grants/restrictions
are enforced at the implemented boundaries, not across arbitrary Python code.
Actual source withdrawal/deletion and persistent derived-data lifecycle remain
unimplemented; this report does not claim that immutable records grant retention
rights. A production Host must provide fresh policy and lawful retention controls.

Cancellation is immediate for SIGINT and deadline signals in the supported
main-thread Linux execution; a supplied cancellation callback is checked between
bounded operations. The real-time timer and handlers are process-global: the supported context
requires cooperative exclusive ownership, with no concurrent code replacing
these timers/handlers or sending unrelated SIGALRM. This is not a shared timer
service, nested timeout framework or exact scheduling guarantee under concurrent
signal-state mutation. Rollback of an arming conflict restores the returned
relative countdown/interval; it does not coordinate other owners. If the OS
rejects both timer cancellation primitives or prevents handler/mask restoration,
this local helper cannot guarantee recovery; no production isolation is claimed.
There is no distributed pause/resume, worker coordination,
external-effect recovery or concurrent execution guarantee. Resource reservations
apply only to the known bounded components and their retained artifact data;
they are not a general accounting framework or operating-system memory limit.

Under ADR-049/050, these tests evaluate this exact deterministic fixture path,
module/configuration versions and failure controls. Relevant changes require a
fresh applicability assessment and appropriate executable evidence. Component
success, this complete fixture workflow and a future real-model configuration
remain different Evaluation scopes. There is no automatic quality inheritance,
benchmark score or production analytical-quality certification.
