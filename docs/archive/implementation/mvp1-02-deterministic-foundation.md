# MVP1-02: Deterministic Analysis Foundation

This increment implements component boundaries over `main` including merged
PR #13. It stops before the complete first-analysis workflow. The CLI remains
the MVP1-01 startup application. No actual Analysis Run, Pack, model invocation,
semantic assessment, human review or contradiction Interpretation is executed.

The authority remains the accepted [MVP1 decisions](../../mvp1/decision-records.md),
[first mandate](../../mvp1/first-analysis-mandate.md),
[contracts](../../mvp1/first-analysis-contracts.md),
[readiness criteria](../../mvp1/implementation-readiness.md) and
[clarifications](../../mvp1/architecture-clarifications.md). Those documents and
all historical ADRs are unchanged.

## Implemented responsibilities and files

| File | Responsibility |
| --- | --- |
| `src/open_intelligence/core/foundation.py` | Frozen typed source identities, SHA-256/length version bindings, original-byte locations, proposed Evidence, Claim proposals, explicit deterministic-test attribution, validation results and admitted Claims. Actual operation/component/version/module digest and configuration are retained separately from semantic status. |
| `src/open_intelligence/data/local_sources.py` | Authorized bounded local capture, unchanged original bytes and resolved acquisition path; expected/actual identity checks; missing, inaccessible, invalid, empty, partial and available outcomes; inspectable processed extent and exact byte reference resolution. |
| `src/open_intelligence/analysis/deterministic.py` | Two exact original-byte response mappings with adapter/version, implementation digest, response revision and configuration. Returns proposals or attributable refusals, with producer-side validation. No general extraction or AI. |
| `src/open_intelligence/core/admission.py` | Independent structure/reference/quotation and current-operation checks; Core admission decisions; consumer eligibility under an explicitly supplied effective contract. Consumer decisions preserve the contract, actual inputs, current test authority, reasons and limitations. |
| `src/open_intelligence/{core,data,analysis}/__init__.py` | Boundary descriptions reflecting this limited implementation. |
| `fixtures/mvp1/first-analysis/source-{a,b}.txt` | Exact documented assertions: 1998 and 2001, each with its final newline. |
| `tests/test_foundation.py` | Controlled source/IO variants, deterministic producer tests, independent admission rejection and consumer gates. |
| `.github/workflows/ci.yml` | Include the target branch in push validation; retain locked setup, both bootstrap entry points, pytest and distribution builds. Check name is `CI / Python validation`. |
| `DEVELOPMENT.md`, `README.md`, this report | Execution instructions, scope, criterion mapping and deferred responsibilities. |

A version combines a concrete source identity with the digest and byte length of
its captured original. A path and A/v1 label alone never identify a version.
Captured bytes remain in memory, so the identity and byte locations need no
database. A later change at the same path fails the expected-version check;
already captured bytes still resolve under their own identity and current test
authority. This is no retention entitlement or persistent historical store.

Locations are half-open offsets into original bytes. The fixture passage covers
its sole line excluding the newline. Reference resolution verifies snapshot
consistency: original/expected version, byte digest and length, UTF-8 representation,
processor/configuration and original read/process authority, state, configured
processing extent and required gap limitations. Inconsistent snapshots cannot
advertise complete coverage or supply Evidence. Duplicate snapshots or conflicting
expected/captured bindings for a requested version are rejected without choosing
one; distinct versions of one source remain independently resolvable. No path is
reread when inspecting an unchanged captured original.

Partial processing exposes only locations
within its recorded processed extent; no decoded/reformatted text replaces the
original. Capture is capped at 16 KiB: oversized input is rejected without
retaining a misleading partial original. Invalid UTF-8 and version mismatch
remain invalid, with authorized in-limit bytes retained for inspection. Empty
content is established by a successful read, never inferred from access failure.
The fixed-response producer refuses partials and unknown content; independently
controlled proposals may cite an actually processed partial passage with the
coverage gap retained.

Producer-side checks cannot admit knowledge. Core repeats required checks and
records the admission context separately; two proposals and admitted Claims
remain distinct. Altered positive test responses use their own actual test-double
component, module digest, configuration and fixture revision. A Claim fingerprint binds its admission to its proposed content
and production context. Consumer checks also validate the original Core admission
configuration, operation/purpose attribution, declared original authority and its
reference/admit/propose grants, recorded mandatory checks and retained limitations.
A successful flag, matching fingerprint and Core identity alone are insufficient.
Original admission authority and current consumption authority remain distinct;
forbidding new admission does not itself forbid an explicitly authorized use of an
existing Claim. These are consistency checks on trusted test records, not proof
that an operation executed or cryptographic attestation. The fingerprint detects
subsequent substitution, not malicious
in-process forgery or semantic error. A matching quotation validates bytes,
not the asserted subject, event or year. Semantic assessment and human review
are explicitly `not-performed`.

Consumer contracts bind exact required source versions, consumer/configuration,
purpose, validation basis and support/partial-processing conditions. Eligibility
rechecks references, current use and combination permissions. A missing source
or repeated source cannot substitute for the required pair. A permissive gate
can allow preliminary assertions with disclosed gaps. Any established-support
requirement fails closed: no assessment acceptance mechanism exists here,
and a simulated status cannot satisfy it. Eligibility produces no comparison
or downstream analytical output.

## Executable checks and precise acceptance coverage

From the repository root with CPython 3.12.14 and uv 0.12.19:

```sh
uv sync --locked
uv run --locked open-intelligence
uv run --locked python -m open_intelligence
uv run --locked open-intelligence --version
uv run --locked pytest -q tests/test_foundation.py
uv run --locked pytest -q
uv build
git diff --check
```

In a read-only-home environment, prefix uv commands with
`UV_CACHE_DIR="$PWD/work/uv-cache"`. After installation these tests need no
network or external service. The implementation uses only the standard library;
package metadata and `uv.lock` are unchanged. The exact delivery execution and
GitHub Actions outcome are reported with the PR and commit; this command list
alone is not evidence that a check ran.

`tests/test_foundation.py` contains the following coverage (names below omit the
common `test_` prefix):

| AC | Executable tests | What is established, and what is excluded |
| --- | --- | --- |
| AC-01, partial | `ac01_ac02_ac04_concrete_bindings_and_distinct_assertions`; `ac01_missing_or_incompatible_producer_bindings_block`; `ac01_source_version_binding_required_before_read`; `ac01_ac05_explicit_authority_required_before_read` | Concrete component/source/configuration/actor/basis bindings at these boundaries. Missing bindings block work. No Run preflight, executable Pack, Runtime-validated mandate or whole-Run resource enforcement. |
| AC-02, component portion | `ac01_ac02_ac04_concrete_bindings_and_distinct_assertions` | Both exact originals, distinct proposals and admitted Claims, actual locations, claimed Evidence roles, producing context and separate admission context. No persistent Knowledge Graph or whole workflow. |
| AC-04, producer portion | Baseline test above; `ac04_repeated_fixture_requests_are_identical`; `ac04_ac06_source_and_proposal_limit_distinctions` | Repeatable explicit test adapter/revision/configuration; Pack/model/prompt inapplicable; unsupported original bytes produce no assertion. No actual AI or test Interpretation. |
| AC-05, component portion | `ac05_ac06_acquisition_failures_are_not_empty_or_assertions`; `ac05_actual_missing_local_file`; `ac01_ac05_explicit_authority_required_before_read`; `ac05_ac07_required_inputs_and_contract_bindings_not_waived` | Real missing-file case, controlled permission/IO failures, independent second-source production and refusal of incomplete required input sets. No comparison result, Run outcome or mandate-fulfillment computation. |
| AC-06, component portion | `ac06_mutable_path_does_not_reidentify_captured_version`; `ac04_ac06_source_and_proposal_limit_distinctions`; `ac06_ac07_partial_passage_requires_actual_location_and_retains_gap` | Wrong version, unchanged captured history, invalid representation, empty, unknown-but-available content, oversized input, zero/partial coverage, actual partial passage and consumer coverage requirements. No inference about unread content or general ingestion. |
| AC-07, implemented boundaries | All tests prefixed `ac07_`, plus `ac05_ac07_required_inputs_and_contract_bindings_not_waived` and `ac06_ac07_partial_passage_requires_actual_location_and_retains_gap` | Structural/attribution/reference/quotation/coverage failures, invented sources/versions, separate current proposal/admission/reference grants, Core authority, malformed consumer inputs, content substitution, required versions and current consumer/combination restrictions. Failure records never become admitted Evidence. No production authorization guarantee. |
| AC-08/09, component portions | `ac08_ac09_ac10_reference_integrity_does_not_assess_support`; `ac09_ac10_effective_contract_is_specific_to_consumer` | A controlled false-to-passage assertion with real quotation can pass structural admission while remaining unassessed; known test limitations remain visible. Both optional layers are not performed; permissive eligibility discloses that fact. No semantic assessor or exploratory comparison. |
| AC-10, refusal gate | Same two tests | Strict effective contract rejects admitted/unassessed input and simulated assessment status. Optional/unrelated context and permissive contracts cannot supply established support. No supported-input positive path is implemented or claimed. |

Final-review additions to the executed mapping:

| AC | Additional executable tests | Bounded evidence |
| --- | --- | --- |
| AC-01/02/04/09/10, component portions | `ac01_ac02_ac04_ac09_ac10_component_pipeline_integration` | One component integration test explicitly captures both exact fixtures, verifies versions, proposes and admits both, permits exploratory inputs, refuses strict inputs and preserves both origins and assessment gaps. No Analysis Run, comparison Interpretation or AC-03 completion. |
| AC-07 | `ac07_consumer_rejects_fabricated_admission_context`; `ac07_consumer_preserves_historical_admission_and_current_use_distinction` | Fabricated/inconsistent original configuration, operation/purpose, authority/grants, check record and hidden limits fail despite successful flags and matching fingerprints. Historical admission and current consumption grants may differ. |
| AC-06/07, component portions | `ac06_ac07_inconsistent_processing_snapshot_cannot_be_reused`; `ac06_ac07_incomplete_processing_cannot_hide_gap_or_expand_coverage`; `ac06_ac07_duplicate_or_conflicting_snapshots_are_not_selected`; `ac06_ac07_invalid_snapshot_is_not_reused_as_evidence`; `ac06_ac07_invalid_representation_cannot_be_relabeled_available` | Processing metadata, original bindings/bytes, configuration, recorded authority, complete/partial states and limitations are consistent before reuse. Invalid, incomplete or conflicting records cannot manufacture valid Evidence or complete coverage. Legitimate located partial Evidence retains the existing explicitly permitted behavior. |
| AC-02/06, component portions | `ac02_ac06_captured_original_reuse_needs_no_current_path`; `ac06_distinct_captured_versions_of_one_source_remain_resolvable` | Repeated authorized reuse of unchanged captured originals survives removal of the mutable path. Different captured versions of the same source remain individually resolvable. No persistent storage or lifecycle service. |

The existing five smoke-test cases continue to cover installed startup,
configuration, JSON diagnostics and version output. They are operational evidence.
The foundation suite has 93 cases (including parameterized cases and one explicit
component integration test); together the suites have 98.
Counts describe this revision, not platform-wide acceptance.

AC-03 and AC-11 through AC-18 are **not implemented acceptance criteria**.
Some current-authorization and offline/local behavior overlaps their subjects,
but these tests do not establish their workflow, lifecycle, disclosure, resource,
review, Run-change, Evaluation or presentation obligations. AC-01/02/04/05/06/08/09
remain explicitly partial relative to their full first-analysis criteria.

## Architectural consistency and remaining responsibilities

Core is truth-neutral and has no fixture-year mapping, source parser or general
intelligence. `analysis` proposes; `data` captures/resolves; Core depends only on
a narrow reference protocol and controls admission. Claimed Evidence support,
reference validity, admission and consumer suitability remain separate
(ADR-001/002/004, MVP1-A/C/E/F). Operation, input, original-location, configuration,
test identity, authority and rejection/limitation records are explicit at these
component boundaries (ADR-016). They do not impersonate Run/Step/Attempt history.

`TestAuthorization`, restrictions and effective-contract validation basis are
**explicit trusted test-harness inputs**, never credentials or permission
inferred from source text, adapter output, an existing reference or admission.
Each operation requires matching purpose, component implementation and source
version grants; source restrictions can narrow use further. Current grant
removal, missing originals and narrowed restrictions block dependent use.
The caller must refresh both grants and reference restriction snapshots.
No caller authentication, policy precedence, remote revocation detection,
restriction propagation, deletion enforcement, secure audit disclosure or
production sandbox is implemented (ADR-035/036/040). Python dataclasses are not
a security boundary against arbitrary code in the same process.

A later actual Analysis Run still needs the immutable accepted mandate and
concrete executable selection, Runtime contract integration/validation, global
resource enforcement, Steps/Attempts, timestamps and execution history, retry/
cancel semantics and distinct technical/fulfillment/coverage/support/review
results (ADR-024/025/030/031/032). Only the source-size and local processing-byte
limits are enforced here. The profile's total time, invocations and retained-data
budget are not claimed to be enforced. There is no full Pack lifecycle or Run
orchestration, and no silent reduction of the two-source analytical mandate.

Semantic assessment, human review, assessment disagreement, actual support
acceptance, potential-contradiction interpretation, authorized presentation,
general cross-Run reuse and retention management remain later increments. No platform-wide schema,
trust scale or policy decision is established; accepted ADRs are not revised.
No database, cloud/paid API, production AI runtime, model framework, OCR or vector
store is introduced.

Under ADR-049/050 this evidence applies only to the tested components,
module bytes, fixture revision and configurations. A module digest identifies
that module, not a verified transitive executable bundle. Relevant dependency,
fixture, processing, producer, contract, model or configuration changes need
fresh applicability assessment and appropriate new checks; no future model,
Pack or whole workflow inherits analytical verification. Component tests are
not Analysis Runs and introduce no alternative Run-change semantics.

MVP1-02 stops here. MVP1-03 is not started.
