# MVP1-04 — Reusable local analysis components

## Scope and architectural consistency

Based on merged MVP1-03, `main` commit
`a1f7c69d205b67850688ca04f2d302981bf00642`. This increment implements two
explicitly selected, installed local Packs through one bounded Runtime. It
does not define a general plugin framework or begin MVP1-05.

Before implementation, review covered accepted [MVP1-A–F](../../mvp1/decision-records.md),
the [first mandate](../../mvp1/first-analysis-mandate.md),
[producer/consumer contracts](../../mvp1/first-analysis-contracts.md),
[readiness criteria](../../mvp1/implementation-readiness.md), architecture clarifications,
the MVP1-02/03 implementation reports, and relevant historical ADRs:
001/004/006/007, 013–016, 024/025/027, 030–032, 035/036/040 and 049/050/053/055.
No blocking conflict was found; accepted decisions and historical ADRs are unchanged.

One compatibility constraint matters: the original first-analysis mandate
requires the qualified contradiction comparison. An inventory cannot fulfill
that mandate. The second selection therefore has its own accepted profile,
design/configuration and effective consumer contract identities and basis.
Its SUCCESS fulfills the inventory task only. Sections 1–4 and 6–7 of the first
contracts provide the shared acquisition/proposal/admission/support/presentation
basis; the inventory contract below replaces the contradiction consumer in
section 5 for this separately selected task. No silent fallback substitutes one
Pack for another or narrows a started Run.

## Component boundary

`analysis/contracts.py` defines **local-analysis/v1**, independent of founding-year
values, predicates and comparison logic. The small interface has two operations:

| Operation | Input and output | Authority boundary |
| --- | --- | --- |
| `extract` | A captured/processed input, actual ExecutionContext, current harness authorization and source-reference protocol → ProposalResult with an optional ClaimProposal, producer validation record and limitations | A proposal is never admitted knowledge. Runtime independently checks actual input/producer attribution and structure/references, then invokes Core admission in a separate Step under current authority. |
| `compare` | Core-checked ConsumerInputDecision and actual ExecutionContext → Interpretation referencing exactly the supplied admitted Claims | Runtime checks eligibility before invocation and validates output type, actual Pack/adapter/context, revision, kind, Claim references and mandatory limitations. No Claim, Evidence, assessment or Evaluation pass can be returned here. |

Frozen `ComponentContract` records the interface version, concrete producer and
consumer Components (identity, version, executable module digest), their exact
configurations, response revisions and Interpretation kind. It contains no
permissions or successful Evaluation status. `ProposalResult` and `Interpretation`
move from the concrete implementations into this shared module; their old import
locations remain available for MVP1-02/03 callers. The first Pack's text, asserted
years, quotations, admitted Claims, conditional Interpretation and strict refusal
remain compatible. Executable digests change with this refactor as expected.

These types deliberately support only this increment's proposals and
Interpretations. They are not universal content schemas, a model interface,
an arbitrary scheduler or a service API. The source-processing type remains the
existing local-byte contract; unrelated modalities are not claimed as implemented.

## Trusted selection and both implementations

`runtime/local_components.py` contains a read-only fixed mapping with exactly two
keys. Executables are ordinary static Python imports, and entry-point names are
fixed in trusted source. A selection value cannot specify a module, file path,
callable, URL, registry entry or code download. Adding a third choice requires
a reviewed source change and its own bounded contracts and tests.

| Selection | Actual Pack and consumer | Behavior |
| --- | --- | --- |
| `founding-year` | `first-analysis-local-gi-pack@0.1.0`; `founding-year-comparison-fixture-adapter@0.1.0` | Original exact-fixture assertions 1998/2001; potential contradiction conditional on assumed same subject and same event meaning; neither year selected as fact. |
| `assertion-inventory` | `assertion-inventory-local-pack@0.1.0`; `assertion-inventory-fixture-adapter@0.1.0` | Lists the two supplied admitted assertion strings in input order. It makes no conflict, consistency, historical accuracy, semantic support or source-independence conclusion. |

Both honestly reuse `founding-year-fixture-adapter@0.1.0`, configuration
`founding-years/v1` / exact-original-bytes. The inventory adds no new Evidence,
semantic verification or independent corroboration. Each Run's proposals cite
the actual captured original bytes with their original locations and are admitted
independently by Core. Reusing producer code is not reusing prior admitted
artifacts or inheriting their verification.

The inventory's required dependencies are the same two complete, attributed,
currently admissible fixture assertions; unassessed support is explicitly
permitted for this limited inventory. Neither a single assertion nor partial
processing satisfies the pair operation. Optional assessments/review are not
implemented or assumed. Missing or invalid required context blocks the consumer;
independent source work and a limitations presentation may continue. The output
must identify both Claim IDs, actual consumer/Pack/configuration/revision and all
inventory limitations. A contrasting established-support consumer remains
refused for both selections because actual assessment is unavailable.

`analyze-fixture --pack founding-year` explicitly selects the first behavior;
omitting `--pack` retains the existing fixture command's behavior. `--pack
assertion-inventory` selects the second. Unknown selections fail closed with no
analytical execution. Startup without an analytical command remains bootstrap
only and does not import the analytical Runtime.

## Runtime, admission, authority and resources

The same `runtime/runner.py` path executes preflight, acquire/extract/admit A,
acquire/extract/admit B, compare and present for both selections. Founding-year
analytical conditions reside in the Pack and proposal adapter. Runtime contains
no year comparison or source-priority truth rule. The two exact input fixtures
and fixed plan remain intentional profile restrictions.

Runtime independently compares the frozen accepted selection, Pack identity,
concrete versions, installed executable digests, component contract, effective
exploratory/strict contracts and configurations against the trusted mapping. It
checks the local interface version and actual installed Pack/producer/consumer
module bytes, both at preflight and immediately before analytical invocation.
An absent/mismatched executable blocks execution. A merely valid-looking
Component identity or producer-reported successful validation is insufficient.

The accepted definition includes actual actor/basis, source versions/locations,
resources, Python version, components and configuration, current contract origin
and validation basis. Existing preflight requires current grants for all required
operations, source restrictions, lawful retention and local presentation. Each
analytical invocation independently checks selected Pack reference authority,
actual producer/consumer operation authority and contributing source restrictions
before calling Pack code, including Retry. Accepted source restrictions intersect
current restrictions; a permissive current snapshot cannot erase the former.
Core still independently revalidates admission and actual references under the
fresh admission policy. Previously admitted Claims cannot bypass the current
consumer gate. Presentation separately checks current combined-use/disclosure
permissions for either Pack and withholds protected context as a whole.

The existing source-size, processing, logical-request, invocation, Retry,
wall-clock and retained-journal limits remain Runtime-controlled. Each returned
proposal/Interpretation also has a fixed **16 KiB serialized output ceiling**;
a Pack cannot raise it. Malformed or oversized output fails the affected Step,
retains a bounded failure reason and Attempt history, and is not admitted or
presented as a usable Interpretation. Output-contract failure differs from
exhausting the accepted Run budget, which retains BUDGET_EXHAUSTED. The existing
pre-work/final reservations still bound mandatory journal retention.

Mandatory Provenance retains the selected key/profile, actual Pack, adapter,
component and interface versions, module digests, full reconstructible
configuration, contract basis, original sources and processing, Core decisions,
current policies, artifacts, Steps/Attempts, failures and consumed resources.
Diagnostics are not required for this history. Internal accounting objects are
trusted harness objects and are not disclosure APIs.

## Material changes and Evaluation boundaries

`reselect_run(prior_definition, selection=..., change_reason=...)` produces a new
UUID and fingerprint, links the prior Run and explicit reason, rebinds the
selected Pack/components/configurations/contracts and resets the limited
Evaluation-basis statement. It copies no artifacts, assessments or Evaluation
results. Current authorization for the new selection must be supplied separately;
the old Pack's grant does not authorize the new Pack even though its producer is
shared. Each accepted identity executes once per process; replacing a selection
under an already executed identity cannot start another execution or Retry.
Ordinary independent CLI invocations each create a new initial Run, with no
claim that a history store exists or that the CLI knows a preceding invocation.

The definition records only fixture-contract-test applicability and explicitly
no inherited model, Pack or component Evaluation. Preflight refuses a substituted
success claim in this field; the component interface has no Evaluation result
channel. Technical success, admission, quoted passages, repeated fixture
assertions and a compatible replacement establish no semantic support or quality
verification. ADR-049/050 require configuration-specific evidence; these tests
cover the actual two deterministic selections and their Runtime interactions.
They establish no future local-model, domain-quality or general Evaluation claim.

## Acceptance evidence

The unchanged MVP1-02/03 foundation, smoke, Runtime and deadline tests remain
part of the complete suite. `tests/test_local_components.py` exercises both
selections through the same Runtime, including:

- actual Pack/producer/consumer/configuration/revision attribution, byte-exact
  Evidence and independent Core admission;
- incompatible interface versions, identities/digests, configuration, consumer
  requirements, unknown/untrusted selection strings and forged Evaluation claims;
- preflight and current-use denials before component invocation, contributor
  restrictions that cannot be widened, and executable-byte mismatch at preflight
  and immediately before consumption;
- invalid proposal types, fabricated quotations and wrong input/context/producer
  attribution despite producer-reported success; invalid Interpretation types,
  Claim references, Pack/revision, missing limitations and oversized output;
- request/invocation/retained-data exhaustion, cancellation, Retry history with
  fresh authorization, and permitted current presentation for both selections;
- new linked Runs for material selection changes, unchanged prior history,
  refusal to reuse an executed identity or old Pack authority, and strict-support
  refusal with no inherited Evaluation pass;
- installed CLI selection and unknown-selection failure, plus original CLI
  compatibility covered by the existing suite.

CI covers the new branch and PRs targeting `main`: locked installation, startup,
module/version CLI checks, both demonstrations, the complete offline test suite
and wheel/sdist builds. Actions and tool versions remain pinned; no dependency,
lock, package version or build-backend change is needed. Exact final validation
results and CI links are recorded with the delivery PR.

Local validation on CPython 3.12.14 and uv 0.12.19 completed:

- `uv sync --locked --offline`: passed with the locked dependencies installed.
- `uv run --locked --offline pytest -q`: **290 passed**, including all 202
  pre-existing tests and 88 tests covering both selections.
- `uv build --offline --out-dir work/dist`: wheel and sdist passed; archive
  inspection confirmed intermediate/cache/virtual-environment files are excluded.
- Editable installation and a fresh installation of the built wheel: console and
  module startup, version and both selected Pack demonstrations passed from
  outside the source tree with `PYTHONPATH` removed.
- `git diff --check`: passed. Accepted architecture documents, Core admission,
  dependency metadata and the lock are unchanged.

## Remaining limitations

All MVP1-04 acceptance criteria apply within the existing trusted, single-operator
local demonstration. `TestAuthorization`/`PolicySnapshot` remain Host stand-ins
supplied by trusted harness code; actor text is not authentication. The CLI uses
one explicit fixed synthetic grant throughout its Run and cannot discover remote
revocation. Programmatic harnesses supply current snapshots. This increment
does not implement production Host authentication or hostile-code isolation;
arbitrary Python already running in the same process is outside the security
boundary. Module digests detect binding mismatch, not provenance signing or
protection against a malicious local administrator.

The fixed fixtures, two-source plan, in-memory history and Linux main-thread
POSIX deadline remain. There is no artifact reuse engine, cross-process identity
store, persistence, database, sandbox, plugin lifecycle, discovery or registry.
There is no real inference, Ollama/model management, external API or UI.
Assessment, human review, deletion and general Evaluation functionality remain
deferred; none is represented as completed by these tests. No MVP1-05 work or
merge is included.
