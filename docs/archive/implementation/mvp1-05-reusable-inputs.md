# MVP1-05 — Reusable Input Datasets

## Scope and architectural review

Base: latest `main`, `f80d47aab9c70add7e4a47591727de3801293e8a`, including
merged MVP1-04 PR #16. This increment accepts three reviewed synthetic local
datasets independently of the two existing Packs. It uses the same bounded
Runtime, acquisition/reference implementation and independent Core admission.
There is no ingestion framework, schema registry, arbitrary file loader or new
Pack lifecycle.

Review covered the accepted MVP1-A–F decisions, first-analysis mandate and
producer/consumer contracts, readiness review and architecture clarifications;
MVP1-01 through MVP1-04 implementation reports; and relevant ADRs 001/002/004,
014–016, 024/025, 030/032, 035/036/040/044, 049/050/055. No blocking architectural
contradiction was found. Accepted decisions and historical ADRs remain unchanged.

The original first-analysis mandate specifies the original 1998/2001 fixture.
This task explicitly authorizes additional bounded input profiles; it does not
retroactively change that historical mandate. A Run now binds both the selected
task profile and a distinct accepted dataset definition with its own contract
basis (`MVP1-05 accepted bounded synthetic input profiles/v1`). The comparison
still implements qualified year comparison; inventory still has its separate
mandate and effective consumer contracts from MVP1-04. Inventory SUCCESS cannot
satisfy the comparison mandate. The original source files, baseline assertions
and conditional comparison text are unchanged.

## Dataset definition and trusted selection

`runtime/local_datasets.py` is a small read-only mapping of frozen definitions.
Each definition records identity/version; exactly two source identities,
SHA-256 digests and byte lengths; exact relative local locations; original-byte
UTF-8 representation; allowed purpose and restrictions; explicit synthetic
assumptions/limitations; and the compatible producer Component/version/module
digest, `local-analysis/v1` interface and reconstructible producer configuration.
The definitions contain no executable Pack selection, grants or Evaluation pass.
Adding another accepted dataset requires a reviewed source change.

| Dataset key, version 1 | Required sources | Asserted values | Comparison result |
| --- | --- | --- | --- |
| `original-conflict` (default) | `fixtures/mvp1/first-analysis/source-{a,b}.txt`, original `source-a/v1` and `source-b/v1` identities | 1998 / 2001 | Qualified potential contradiction, conditional on same-subject/same-event meaning. |
| `matching-years` | `fixtures/mvp1/matching-years/source-{a,b}.txt`, dataset-specific source identities | 2010 / 2010 | `matching-assertions`; no potential founding-year contradiction solely from matching assertions. No independence, accuracy or established-support inference. |
| `different-conflict` | `fixtures/mvp1/different-conflict/source-{a,b}.txt`, dataset-specific source identities | 1984 / 1987 | Qualified potential contradiction derived from these values, with no 1998/2001 substitution. |

All six sources are 37 bytes with a final LF. The two matching records were
created separately as synthetic fixtures. Equal bytes do not establish
independent real-world sourcing; source identities and attributed Claims remain
distinct even when content digests match. Every dataset assumes the same
synthetic subject, unresolved event meaning and unassessed support/accuracy.

`define_run(..., dataset="matching-years", selection="assertion-inventory")`
binds the inputs and Pack independently. The CLI equivalent is:

```sh
open-intelligence analyze-fixture --actor YOUR_LOCAL_OPERATOR --dataset matching-years --pack assertion-inventory
```

Omitting `--dataset` retains the original fixture; omitting `--pack` retains
`founding-year`. Startup and `--version` remain compatible. `--fixture-root`
explicitly locates the reviewed paths; it does not scan or discover sources.
Unknown keys fail before analytical execution. Runtime preflight compares the
complete dataset record against the trusted mapping, checks producer/interface/
configuration compatibility and exact source identity/version/location bindings,
and rejects inconsistent versions or substituted assumptions/purposes. Run
requests may narrow source restrictions; they cannot widen the accepted ones.
The trusted mapping module is included in actual executable Provenance.

## Producer and analytical contracts

The producer accepts only these complete original bytes:

```text
Example Company was founded in YYYY.\n
```

Here `\n` means one actual LF and `YYYY` means four ASCII digits from 1000 to
2999 inclusive. No extra whitespace, CRLF, missing final LF, alternate subject,
additional lines, instructions or arbitrary prose is supported. A full byte
match captures the year from the validated original; no normalization, NLP,
Entity Resolution or model extraction occurs. This grammar is a deterministic
fixture convention, not a claim of natural-language understanding.

Acquisition still captures actual bytes and compares their digest/length to the
expected source version. The producer requires complete, consistent processing
and current permitted reference resolution. It derives the assertion from the
captured bytes and proposes Evidence at original byte interval `[0,36)`, excluding
the final LF. `RESPONSES` and `ORIGINALS` remain compatibility constants for
existing tests; neither supplies extracted facts. The original fixture-family
revision `founding-years/v1` remains compatible; the changed extraction method is
explicit in `bounded-founding-year-line/v2` configuration and actual module digest.

Producer-side validation remains separate from Runtime output validation and
Core admission. Runtime validates attribution to the actual processing snapshot,
producer, Pack, configuration and source references, regardless of a producer's
reported validation success. Core independently decides admission under current
authority. Core remains unchanged and makes no semantic/truth judgement.

The founding-year Pack compares actual admitted values and checks compatibility
with the bounded assertion representation. Its revised comparison configuration
and response revision are `bounded-founding-year-comparison/v2`. Different years
produce the original qualified potential-contradiction form with the actual
years interpolated. Matching years produce `matching-assertions` and expressly
deny any independent-support or truth implication. The small ComponentContract
adds an explicit tuple of additional allowed Interpretation kinds; the trusted
comparison binding permits only the additional matching kind. Inventory retains
its sole `assertion-inventory` kind and repeats the admitted assertions without
conflict, consistency, support or truth assessment.

Task profile/mandate, dataset input profile and effective consumer contracts are
separate records. Effective contracts identify the actual selected source
versions and comparison or inventory consumer. Both require two admitted,
currently usable inputs; neither gains a one-source fallback. The stricter
established-support consumer remains refused for every combination because
semantic assessment and human review have not occurred.

## Authorization, provenance and resource boundaries

Descriptions constrain the accepted inputs; they never grant authority. The
trusted local Host/harness supplies `PolicySnapshot` and exact source-version,
component and operation grants separately. `local_policy` remains the explicit
CLI demonstration harness grant, not an authorization inferred from source
content or dataset metadata and not production caller authentication.

The same Runtime runs preflight, acquire/extract/admit A and B, consume and
present. Existing current-use checks, accepted/current restriction intersection,
separate Pack authority, independent admission and consumer eligibility remain.
Presentation separately checks all contributing sources and current disclosure/
combined-use permissions for text and JSON, withholding protected context on
denial. Missing authority and supplied revocation snapshots block affected work.
Offline availability and earlier admission do not make permission permanent.

Mandatory history now includes the full dataset definition and root, actual
expected/captured source versions/locations, byte originals and passages,
processing and producer configurations, dataset and component module digests,
Core decisions, consumer contracts, policy snapshots, and Run/Step/Attempt
resource outcomes. `--json` exposes this only under current presentation policy.
No optional diagnostic log is required for reconstructing these decisions.

Limits remain 60 seconds maximum, 16 KiB per source, two extraction requests,
one comparison request, one Retry per request, six adapter invocations, 1 MiB
retained journal, 16 KiB per component output and zero external calls. Dataset
data cannot change these limits. Existing POSIX deadline ownership/cleanup,
cancellation and retained-history reservations remain unchanged. A Retry uses
the same definition and captured snapshot; changed filesystem bytes cannot
replace captured input inside an extraction Retry.

## Material changes and linked Runs

`reselect_dataset(prior, dataset=..., change_reason=...)` creates a fresh UUID and
fingerprint, records the prior Run and reason, binds the new dataset/version and
source versions, and rebuilds the task's effective consumer contracts. It copies
no Claims, assessments, Interpretations or Evaluation passes. Current authority
for the new inputs must be supplied separately; old source-version grants fail.
Each accepted identity executes once per process, including after completion or
cancellation. New input work cannot reuse an executed identity as a Retry.

The pre-existing trusted `requests=` source-condition test hook remains for
MVP1-02/03 regression evidence. An explicit expected-source-version change gets a
derived `controlled-<digest>` dataset version and must have a prior Run/reason.
Preflight verifies that derived version, the accepted source identities and exact
locations. Such variants are not accepted version `1`, CLI-selectable datasets
or user-supplied definitions. Unsupported grammar still produces no proposal.
This preserves existing controlled failure tests while preventing a changed
source from masquerading as an unchanged dataset version.

The original Run/history stays attributable and unchanged in memory. Independent
CLI invocations create independent initial Runs; the CLI cannot know earlier
invocations. No persistent history, cross-process identity enforcement, reuse
engine or general Evaluation-applicability engine is introduced. Evaluation basis
remains fixture-contract tests only with no inherited model/Pack verification;
a fabricated Evaluation-success basis is still refused at preflight.

## Acceptance mapping and evidence

Changed files and responsibilities:

| Files | Architectural impact |
| --- | --- |
| `runtime/local_datasets.py`, `runtime/definition.py`, `runtime/runner.py` | Trusted input definitions, independent accepted selection/preflight and fresh linked dataset Runs, within the existing Runtime. |
| `analysis/deterministic.py`, `analysis/first_analysis.py`, `analysis/assertion_inventory.py` | Byte-derived grammar producer, qualified actual-value comparison, accurate inventory limitations. |
| `analysis/contracts.py`, `runtime/local_components.py`, `runtime/component_output.py` | Explicit allowed matching Interpretation kind and revised concrete comparison binding; existing output ceiling/validation retained. |
| `cli.py`, `runtime/presentation.py` | Independent dataset option and permitted dataset identity/version display. |
| Four new `fixtures/mvp1/{matching-years,different-conflict}/source-{a,b}.txt` files | Additional synthetic inputs; original fixture untouched. |
| `tests/test_local_datasets.py` | Focused selection, content, authority, linked-Run and control regression evidence. |
| `.github/workflows/ci.yml`, `README.md`, `DEVELOPMENT.md`, this report | Six-combination CI demonstration and current usage/architecture/evidence documentation. |

The complete existing 290-case suite is retained without edits. New evidence is
in `tests/test_local_datasets.py` (116 cases); names below omit `test_`.

| Required criterion | Executable evidence |
| --- | --- |
| 1. Each dataset with both Packs | `every_dataset_with_both_packs_actual_bytes_and_provenance`, `installed_cli_selects_dataset_independently`; all six combinations. |
| 2. Original behavior unchanged | Existing foundation/Runtime/smoke/component suites; original bytes unchanged; baseline conditional comparison text and attributed 1998/2001 Claims retained. |
| 3. Different values differentiate outputs | Dataset/Pack matrix checks actual values and excludes 1998/2001 from Dataset C's comparison. |
| 4. Matching years give no false contradiction | Matrix checks `matching-assertions`, two distinct Claims and explicit lack of independence/truth/support implication. |
| 5. Attribution and byte references | Matrix checks source-specific identities, actual digest/length, resolved paths, exact byte slices and distinct producer/admission context. |
| 6. Unknown dataset fails closed | `unknown_dataset_fails_closed_before_execution`, installed CLI refusal, incompatible-binding tests. |
| 7. Mutated bytes fail validation | `mutated_bytes_fail_version_validation_without_changing_dataset`; no affected Claim or pair Interpretation. |
| 8. Unsupported grammar invents no facts | `unsupported_grammar_in_explicit_linked_harness_variant_invents_nothing` covers instructions, alternate subject, prose, invalid years, line endings and multiple lines. |
| 9. Restrictions cannot grant authority | `accepted_restrictions_intersect_current_policy`, `dataset_cannot_grant_missing_or_revoked_authority`, inconsistent purpose/restriction substitutions. |
| 10. Missing/revoked authority blocks use/presentation | Same authority tests cover preflight, extraction, admission, consumption and presentation; text/JSON withholding. Existing tests cover both Packs' current-use boundaries. |
| 11. Material change uses new linked Run | `material_dataset_change_is_fresh_linked_run_without_result_inheritance`; old grants and executed identity refused. Existing source-variant tests remain. |
| 12. No inherited results/Evaluation | Same linked test checks fresh Claim/Attempt context, unchanged historical journal, absent assessment and strict refusal; existing forged-Evaluation tests retained. |
| 13. Timeout/cancellation/Retry/budgets | `dataset_cannot_widen_runtime_controls`, `retry_keeps_captured_input_and_dataset_definition`; existing 26 POSIX deadline cases and complete resource/Retry suites retained. |
| 14. Malformed producer cannot bypass Core | `malformed_producer_cannot_bypass_admission_for_selected_dataset`; existing independent Core rejection/output-attribution/ceiling tests. |
| 15. Installation and CLI compatibility | Installed dataset/Pack CLI matrix, existing smoke/default CLI tests, editable installation and fresh wheel/sdist installations from outside source tree. |

Validation uses Linux, CPython 3.12.14 and uv 0.12.19. Commands and final results
are recorded below and with the delivery PR. CI retains pinned tools/actions,
read-only contents permission and existing checks, adds this branch and all six
demonstrations, and performs no deployment or publication.

Completed local validation:

- `uv sync --locked` and `uv sync --locked --offline`: passed, editable package
  and exact locked development dependencies installed.
- `uv run --locked --offline pytest -q`: **406 passed**, comprising all 290
  pre-existing cases and 116 new dataset cases.
- `uv build --offline --out-dir work/dist`: wheel and source distribution built
  successfully, including the wheel built from the source distribution.
- Fresh `uv venv` environments with `uv pip install --offline --no-deps` from the
  wheel and separately from the source tarball: passed. Editable, wheel and
  source-installed console/module startup, version, default analysis and all six
  dataset/Pack combinations passed outside the source tree with `PYTHONPATH`
  removed and explicit `--fixture-root`. Archive inspection excluded intermediate
  work, virtual environments and bytecode caches.
- `git diff --check`: passed. The original fixtures, accepted architecture/MVP1
  documents, Core, package metadata and lockfile are unchanged.

The delivery PR records the GitHub Actions outcome for its exact commit; local
success alone is not represented as a CI pass.

## Remaining limitations and deviations

This is synthetic bounded fixture processing, not factual research or general
document extraction. No NLP, LLM/Ollama, embeddings, OCR/PDF parsing, general
Entity Resolution, arbitrary Packs, registry/discovery, database, network service,
web UI, production authentication or general workflow/Evaluation system is added.
Assessment, review and established support remain unperformed. Source independence
and factual correctness are unknown, including for matching assertions.

The trusted single-process harness is not hostile-code isolation or remote
revocation detection. Current policy snapshots must come from trusted code;
the CLI uses a fixed explicit grant per invocation. Linux main-thread cooperative
POSIX timer ownership and the prior resource-accounting limitations still apply.
Fixtures are repository inputs, not bundled runtime package data; installed
commands outside the repository need `--fixture-root`. No persistent history or
automatic result reuse is claimed. Historical MVP1-03 partial/unimplemented
assessment, lifecycle and Evaluation coverage is not promoted to complete.

There are no scope deviations. The retained controlled source-test hook is
explicit compatibility with earlier increments, not a new ingestion feature.
No merge or MVP1-06 work is included.
