# MVP1-06 — Controlled composition of reusable analysis components

## Baseline and architectural disposition

Development branch: `feat/mvp1-06-controlled-composition`. Base: latest fetched
`main`, `3d5faa189c15ff71c856de43c6a39403eb00e495`.

Before code changes, GitHub PR #17 metadata and the commit comparison confirmed
that PR #17 was actually merged at that SHA and that current `main` was identical.
The initial shell fetch could not reach the proxy; after enabling the executor's
network permission, `git fetch origin main` succeeded and `HEAD`, `origin/main`
and `FETCH_HEAD` all resolved to that SHA. Local ancestry checks verified merged
MVP1-03 (`a1f7c69`), MVP1-04 (`f80d47a`), and MVP1-05 implementation (`351d6e1`).
The actual Runtime, both local Packs, three accepted datasets and their tests
were examined, rather than inferring implementation from a merged label.

Review covered `docs/mvp1/decision-records.md`, the accepted first-analysis mandate,
minimum contracts, readiness review and architecture clarifications; MVP1-03/04/05
implementation reports; Runtime, Core, Data and Analysis implementations/tests;
and accepted ADRs 009, 010, 012–016, 023–027, 029–032, 035–036, 040, 049–050 and
055. No blocking architectural contradiction was found. Historical ADRs and
accepted MVP1 documents are unchanged.

The first mandate's single-Pack/fixed-plan exclusion is historical scope, not
permission to relabel later composed work as that original mandate. This task
explicitly authorizes separately identified bounded MVP1-06 task profiles. Shared
acquisition, proposal/admission, consumer and presentation obligations remain
binding. The original profiles and default execution remain available unchanged.

| Architecture | Applicability in this increment |
| --- | --- |
| ADR-009/024/025 | One immutable mandate and definition per Run. No analytical revisions, replanning or dynamic additions. Composition/input changes create new linked Runs; a genuine Retry remains unchanged work. |
| ADR-010/013/014 | Explicit small DAG, deterministic serial ordering, required predecessors, separate Run/Step/Attempt history, partial success, bounded Retry and overriding cancellation/budget stops. Parallel execution and dynamic graph features remain unimplemented. |
| ADR-012/016/027/029 | Original producer/source attribution and retained outputs are preserved. Consumers reference original artifacts; a summary is a new output, not an overwrite or new Evidence. No cross-Run reuse/currentness infrastructure is claimed. |
| ADR-023/026 | Two trusted CLI choices with compact human results; exact dependencies, configuration, validation and Attempts remain inspectable through permitted JSON. |
| ADR-015/030/031 | Runtime validates the entire graph and exact trusted specification before analytical work; actual inputs and outputs must satisfy existing admission/current-use gates. Required missing or unsuitable inputs block analytical consumers. No analytical partial-input allowance or automatic substitute exists. |
| ADR-032 | Execution, required-work fulfillment, source coverage, semantic support and human acceptance remain separate fields in the existing result model. |
| ADR-035/036/040 | Host/harness supplies authority independently of definition data. Accepted/current restrictions intersect; current downstream consumption and presentation checks include underlying sources. Derived outputs cannot bypass revocation or purpose/Pack restrictions. |
| ADR-049/050/055 | These fixture tests establish only the documented deterministic contract behavior. Composition grants no Evaluation pass, quality improvement, truth, source independence or inherited model verification. Installed operation is offline and requires no service or account. |

One resource compatibility choice is deliberately conservative: the existing
`comparison_requests <= 1` applies to the sole Pack consumer request. Composing
both existing Packs' pair consumers would require two such requests, so these
profiles do not do that. The fan-in uses independent source assertion branches;
the sequential profile adds only a small deterministic summary adapter within
the existing total adapter-invocation ceiling. No ceiling is multiplied.

## Bounded owner decisions

These are implementation decisions authorized by the MVP1-06 task, subordinate
to accepted architecture. They create no platform ADR or public extension API.

| Decision | Accepted bounded implementation |
| --- | --- |
| 1B — small declarative definitions | Two frozen definitions, frozen nested steps/dependencies, tuple configuration and read-only trusted mapping. Definitions identify identity/version, task profile, compatible accepted dataset identities/versions, actual component/Pack versions and digests, input/output contracts and shared resource constraints. |
| 2B — dependency-aware scheduling, initially serial | A small stable topological traversal, limited to 12 steps, with declaration order as the deterministic tie-break. One existing runner executes the ordered work. No graph dependency or worker infrastructure. |
| 3B — independent work may continue after failure | Failed source A does not prevent permitted source B work. Failed required dependencies block their consumers without executing them or fabricating outputs. Independent partial presentation is expressly permitted; cancellation and budget exhaustion stop further scheduling. |
| 4B — simple predefined workflow selection | Add `--composition sequential-review` and `--composition branched-review` to `analyze-fixture`. All three accepted datasets work. Both profiles require `founding-year`; an incompatible explicit Pack gives an actionable error. No supplied graph, imports, paths, URLs or executable expressions can be selected. |

## Definitions and actual dependency consumption

`runtime/compositions.py` supplies the trusted definitions. Validation rejects
missing dependencies, duplicate/invalid step IDs, duplicate edges, cycles and
mismatched edge contracts, then requires exact equality with the accepted local
mapping. A structurally valid but unapproved graph/profile/version/configuration
also fails before analytical execution. `RunDefinition` binds the complete record
and its executable mapping digest; permitted JSON reconstructs the actual plan.
Definitions contain no executable locations, Python expressions or authority.

The accepted graph contracts have these meanings:

| Output contract | Producer and required usability |
| --- | --- |
| `validated-run/v1` | Runtime's successful immutable-definition/authority/resource preflight. |
| `complete-original/v1` | Existing Data acquisition with complete processing of the accepted captured source version. Failed IO/version/processing cannot satisfy it. |
| `validated-proposal/v1` | Existing deterministic producer output independently checked by Runtime; actual source, Pack, producer and configuration attribution. |
| `admitted-claim/v1` | Independent Core admission succeeded. Later consumption still requires its own current-use and exact source-version checks. |
| `founding-interpretation/v1` | Existing `local-analysis/v1` comparison, requiring both admissible Claims, complete processing and permitted combination; unassessed support expressly allowed for qualified exploratory use. No established-support inference. |
| `attributed-summary/v1` | New deterministic adapter consumes the retained comparison Interpretation, validates producer/output context and both underlying Claims, and emits a new `Interpretation`. It repeats attributed text and preserves all upstream limitations. No new Evidence, assessment or factual Claim. |
| `permitted-partial-presentation/v1` | Separate current disclosure gate may report permitted partial work and gaps. It cannot fulfill blocked analytical work. |

`sequential-review` orders acquisition/proposal/admission with stable source-order
tie-breaking, comparison, dependent summary and local presentation. The actual
comparison artifact reference appears in the summary Attempt's inputs, alongside
the underlying admitted Claims and captured originals. The summary receives the
original frozen Interpretation, not a replacement reconstructed assertion.

`branched-review` declares independent acquisition/proposal/admission branches in
breadth-first order, then a fan-in comparison requiring both admitted Claims.
The two branch outputs have distinct Claim IDs, source-version/location references
and producing/admission Attempts even when source bytes match. Their common
producer code implies neither independent real-world sourcing nor corroboration.

Both graphs fan out from preflight. All analytical edges are required. Source
references needed for validation remain explicit in Attempt inputs. Definition
edges and `Step.required_steps` preserve intended dependencies even when a Step
is blocked without an Attempt. The default noncomposition path keeps its existing
work order and presentation; JSON adds only optional composition/dependency fields.

## Authority, resources and failure handling

Core/Data code is unchanged. Runtime still independently validates producer
output and invokes Core admission separately. Before summary consumption, it
checks the retained Interpretation's actual producer, Pack, revision, configuration,
Claim IDs and limitations, then revalidates the underlying Claims through the
existing Core consumer gate with the actual summary context and current policy.
The summary must retain all consumed limitations and pass the existing 16 KiB
output check. It receives frozen inputs and cannot destructively edit originals.

`local_policy` is the explicit trusted CLI demo grant, extended only for the
selected summary component when needed. Definition data itself supplies no grant.
Programmatic callers separately supply current policy snapshots at execution and
Retry boundaries. Source, purpose, Pack reference, consume/combine/reference and
retention denials remain effective. Text and JSON share current disclosure checks;
restricted combined output is withheld without protected content or identifiers.

There is one deadline, one identity-use guard, one set of resource counters,
one retained journal and the original outcome model. Limits remain 60 seconds,
two 16 KiB sources, two extraction requests, one Pack consumer request, one Retry
per adapter request, six total adapter invocations, 16 KiB per component output,
1 MiB retained history and zero external calls. The summary uses the same invocation
budget, including Retry; it cannot reset or enlarge it. Conservative journal
reservations can stop earlier than exact capacity. These are bounded cooperative
harness controls, not a Python heap-memory limit or hostile-code sandbox.

Ordinary failures retain their original validation/processing reason and Attempt
history. Unsafe exception payloads remain suppressed by the existing boundary;
for example, controlled IO failure retains `source IO unavailable`, not arbitrary
exception text that could contain restricted material. Successful independent
work remains attributable; blocked work gets no fabricated output or Attempt.
Cancellation and budget exhaustion retain their overriding outcomes and mark
remaining work never executed. Missing inputs never imply no contradiction.

`reselect_composition` accepts a new linked Run and reason, copying no artifacts
or Evaluation pass. `reselect_dataset` retains the selected composition in its
fresh linked Run. Ordinary Pack reselection from a composed definition is refused
with instructions to accept a new composition. No persistent history is added.

## Changed-file responsibilities

| Files | Responsibility |
| --- | --- |
| `runtime/compositions.py` | Trusted frozen data, contract labels, bounded validation and stable ordering. |
| `runtime/definition.py` | Bind composition into existing mandate/fingerprint/component context, explicit harness policy and fresh linked selection. |
| `runtime/runner.py` | Extend existing preflight/runner/records path with dependency gating, actual summary consumption, current-use validation and shared resource accounting. |
| `runtime/records.py` | Add intended predecessor references to existing Step records; no new execution/provenance model. |
| `analysis/composition_summary.py` | Small deterministic local adapter using existing Interpretation/consumer-decision types, no new Pack or Evidence. |
| `cli.py`, `runtime/presentation.py` | Additive predefined selection, actionable combination errors, compact result/failure summaries and existing disclosure gates. |
| `tests/test_compositions.py` | 80 focused contract, graph, integration, authority, failure, control, lineage and installed-CLI cases; all prior tests retained unchanged. |
| `scripts/demonstrate_compositions.py` | Installed-package A/B/C harness with explicitly bound controlled IO in C. |
| `scripts/check_installed_package.sh` | Reproducible offline wheel and sdist installation checks outside source tree, all existing/new combinations and demonstrations. |
| `.github/workflows/ci.yml` | Existing checks/pinned actions retained; new branch trigger, composition matrix, A/B/C and installed-distribution checks. |
| `README.md`, `DEVELOPMENT.md`, this report | Current behavior, updated actual merge status, commands, architecture and evidence. |

No new dataset, runtime dependency, metadata/lock change, Core change, original
fixture change, accepted decision rewrite or historical ADR edit is included.

## Acceptance criteria and functional evidence

Names below refer to `tests/test_compositions.py` (omit the `test_` prefix).
Prior suites remain unchanged; functional claims use executed tests/demonstrations.

| AC | Result and concrete evidence |
| --- | --- |
| AC-01 | Pass: remote PR metadata + commit comparison, successful fetch and local ancestry/implementation inspection at exact base above. |
| AC-02 | Pass: bounded 1B/2B/3B/4B decisions above and their executable selection/scheduling/failure implementations. |
| AC-03 | Pass: `definitions_frozen_reconstructible_and_have_no_executable_locations`, trusted-profile mutation tests; full plan retained in JSON and validated before work. |
| AC-04 | Pass: `invalid_graph_refused_before_any_work` covers IDs, references, cycles, duplicate edges and incompatible contracts; `untrusted_definition_cannot_replace_accepted_profile` refuses altered trusted data. |
| AC-05 | Pass: dataset/composition matrix and `order_is_stable_and_uses_dependencies_not_input_sequence`; A/B validate serial dependencies, two source branches and fan-in. |
| AC-06 | Pass: `sequential_and_fanin_real_consumption_and_provenance` captures the original comparison object passed to the summary and validates producer references; B checks actual admitted Claim pair and source references. |
| AC-07 | Pass: `branch_failure_continues_independent_work_blocks_fanin`, Core-refusal and malformed-output tests, demonstration C. No dependent Attempt/output is fabricated. |
| AC-08 | Pass: matrix checks definition, effective consumer decisions, Step predecessors, actual Attempt contexts and inputs/outputs, policy-history links, module identities/configurations and bounded retained history. |
| AC-09 | Pass: downstream component authorization matrix; purpose/Pack/source restriction and retention tests; composition-is-not-authority, Core-admission refusal and current disclosure tests. All earlier independent Core tests remain. |
| AC-10 | Pass: shared-budget tests (requests, total invocations, history), ceiling-widening refusals, Retry consumption/history, downstream real deadline, cancellation and oversized component output; earlier complete deadline/resource suites remain. |
| AC-11 | Pass: matrix and failure tests check separate outcome/fulfillment/coverage/unassessed support/unperformed human acceptance, strict consumer refusal and no conclusion from missing inputs. |
| AC-12 | Pass: all 406 prior tests unchanged; existing six dataset/Pack demonstrations and installed wheel/sdist checks. New CLI adds no replacement/default behavior. |
| AC-13 | Pass: text/JSON denial tests withhold actual values, actor, Run/source IDs; partial text/JSON report failed/blocked work and useful retained assertions. |
| AC-14 | Pass: full locked offline suite, 486 tests (406 previous + 80 new). Focused cases cover functional behaviors and actual boundaries above. |
| AC-15 | Pass locally: locked sync, complete offline suite, builds, existing CLI matrix, composition matrix, A/B/C and fresh wheel/sdist installation checks. Updated GitHub Actions runs these checks; the delivery PR records observed CI status for its exact commit. Local success is not substituted for CI success. |
| AC-16 | Pass: this report maps each criterion to functional/operational evidence, responsibilities, architectural assessment and explicit limits. |

## Commands and observed results

Environment: Linux, CPython 3.12.14, uv 0.12.19. The sandbox's home is read-only;
commands used `UV_CACHE_DIR="$PWD/work/uv-cache"`. Initial provisioning needed
network permission; installed execution below was explicitly offline.

```sh
git fetch origin main
git merge-base --is-ancestor 3d5faa189c15ff71c856de43c6a39403eb00e495 origin/main
uv sync --locked
uv run --locked --offline pytest -q
uv build
git diff --check
bash scripts/check_installed_package.sh
```

Observed: locked sync passed; complete suite **486 passed**; wheel and sdist
(including wheel built from sdist) built; whitespace check passed. Fresh wheel
and source-tarball environments passed startup, module/version/default analysis,
all six dataset/Pack selections, all six composition/dataset selections and A/B/C
outside the source tree with `PYTHONPATH` removed. Archive inspection excludes
`work`, virtual environments, caches and temporary files.

The existing startup/version/default/both-Pack demonstrations and both matrices
were also run through the editable installed package:

```sh
uv run --locked --offline open-intelligence
uv run --locked --offline python -m open_intelligence
uv run --locked --offline open-intelligence --version
uv run --locked --offline open-intelligence analyze-fixture --actor implementation-demo
for dataset in original-conflict matching-years different-conflict; do
  for pack in founding-year assertion-inventory; do
    uv run --locked --offline open-intelligence analyze-fixture --actor implementation-demo --dataset "$dataset" --pack "$pack"
  done
  for composition in sequential-review branched-review; do
    uv run --locked --offline open-intelligence analyze-fixture --actor implementation-demo --dataset "$dataset" --composition "$composition"
  done
done
for scenario in A B C; do
  uv run --locked --offline python scripts/demonstrate_compositions.py --actor implementation-demo --scenario "$scenario"
done
```

All commands passed. A: SUCCESS, fulfilled, comparison-to-summary reference and
producer preserved, four adapter invocations. B: SUCCESS, fulfilled, deterministic
independent branches and validated two-source fan-in, three invocations. C:
PARTIAL_SUCCESS, unfulfilled; source A IO failure retained, source B admitted after
the failure, comparison blocked with required-input reasons and source B output
retained. C's harness exits 0 only when that expected partial behavior is observed;
normal unfulfilled CLI execution still exits 1. No new dataset or public failure
injection interface is used.

GitHub Actions retains SHA-pinned actions, pinned Python/uv, read-only contents,
no persisted checkout credentials and existing required steps. It performs no
publication, deployment or merge. Exact remote check results belong to the
delivery PR to avoid a self-referential claim about a future commit in this file.

## Unsupported capabilities and residual risks

This is a synthetic local demonstration, not general NLP, research, factual
verification or a reusable workflow platform. Arbitrary graphs, Pack combinations,
imports/executables, conditional branches/loops, runtime registration, plugin
installation, dynamic expansion, AI planning, parallel/distributed work, jobs,
databases, caching/cross-Run reuse, automatic recovery and external actions remain
unsupported. Both existing Packs are individually selectable, but a composition
cannot select inventory instead of founding-year or combine two Pack consumers
under the preserved one-request ceiling.

The two profiles are intentionally close: one exposes source-branch fan-in; the
other adds comparison-output summarization. No future-oriented interface or second
execution system is introduced. New dataset/component/workflow capabilities
require reviewed source/contract changes and their own scoped tests.

Host/harness policy and fault injection remain trusted in-process code. Actor
strings do not authenticate users, supplied snapshots do not detect remote
revocation, and module hashes do not provide hostile-code isolation or signatures.
Mandatory history and identity enforcement are in memory; deletion/retention
services and persistent lineage are not implemented. The original main-thread
POSIX timer and conservative reservation limitations remain. Installed commands
need an explicit repository `--fixture-root` outside the checkout; fixtures are
not packaged runtime data.

Semantic assessment, human review, acceptance and general Evaluation remain
unperformed. Retained source attribution establishes neither source independence
nor correctness. Recommended follow-up is review of these bounded contracts and
failure evidence before separately authorizing broader capabilities. No merge
or MVP1-07 work is included.
