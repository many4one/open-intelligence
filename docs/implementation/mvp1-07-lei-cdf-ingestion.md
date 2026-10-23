# MVP1-07 — LEI-CDF ingestion prerequisite report

## 1. Disposition and verified baseline

**Blocked before functional implementation.** The official XSD and genuine XML
publication have not been captured. There is no LEI ingestion adapter, new CLI
command, real-data corpus, XML security implementation, or new test coverage in
this change. This report is not evidence of completed MVP1-07 acceptance.

Review/access date: **2026-10-23**. Development branch:
`feat/mvp1-07-lei-cdf-ingestion`; target: `main`; draft review only, no merge.

Before tracked-file changes, `git fetch origin main` succeeded with the executor's
network permission enabled. Both `origin/main` and `FETCH_HEAD` resolved to
`06c43378635eb062e93b239e34be4ba3c149e518`. GitHub PR #18 metadata reports
`merged=true`, `state=closed`, and that exact merge SHA. GitHub's comparison of
that SHA against `main` returned `identical`, zero ahead/behind. Local Git shows
these actual parents:

| Merge parent | Commit |
| --- | --- |
| Previous main, MVP1-05 | `3d5faa189c15ff71c856de43c6a39403eb00e495` |
| PR #18 implementation head | `f9f238e01e8be40f81a1514454e9f81a061e0df6` |

Local `git merge-base --is-ancestor` checks succeeded for all of the following:

| Increment | Verified ancestor |
| --- | --- |
| MVP1-01 / merged PR #12 | `bc769f363cd5d7cada62424e6893ad807ee1a735` |
| MVP1-02 / merged PR #14 | `16af442dc8b59d41e7405939baf96c7caf93e0ea` |
| MVP1-03 / merged PR #15 | `a1f7c69d205b67850688ca04f2d302981bf00642` |
| MVP1-04 / merged PR #16 | `f80d47aab9c70add7e4a47591727de3801293e8a` |
| MVP1-05 / merged PR #17 | `3d5faa189c15ff71c856de43c6a39403eb00e495` |
| MVP1-06 implementation | `f9f238e01e8be40f81a1514454e9f81a061e0df6` |

The development branch was created directly from the fetched `origin/main` at
the verified merge commit. No pre-existing working changes were present.

## 2. Actual implementation and architectural review

Review included the accepted MVP1-A–F decision records, first-analysis mandate,
minimum producer/consumer contracts, readiness criteria, architecture
clarifications, MVP1-01 through MVP1-06 implementation reports, and the actual
Core, Data, Analysis, Runtime, CLI, test, packaging and CI implementations.
Source inspection and execution below provide the behavioral evidence; README
and historical report statements alone were not used to infer implementation.

| Existing behavior inspected | Relevant implementation |
| --- | --- |
| Installed bootstrap, settings, safe static diagnostics | `cli.py`, `config.py`, `logging.py`, `tests/test_smoke.py` |
| Immutable originals, exact versions/byte locations, separately authorized resolution | `data/local_sources.py`, `core/foundation.py`, `tests/test_foundation.py` |
| Proposal validation, independent admission, present-use consumer eligibility | `core/admission.py`, `runtime/component_output.py` |
| Immutable mandate, Steps/Attempts, current policy, shared budgets, POSIX deadline and cancellation | `runtime/definition.py`, `runner.py`, `records.py`, Runtime/deadline tests |
| Two explicit Packs, three exact synthetic datasets | `runtime/local_components.py`, `local_datasets.py`, corresponding Analysis implementations/tests |
| Frozen bounded compositions, serial dependency ordering, independent continuation and blocked dependents | `runtime/compositions.py`, `runner.py`, `analysis/composition_summary.py`, `tests/test_compositions.py` |
| Present disclosure and whole-result withholding | `runtime/presentation.py` and denial tests |

The relevant platform review covered source-ingestion, provenance and security
architecture and these accepted ADR constraints:

| ADRs | Consequence for MVP1-07 |
| --- | --- |
| 001/002/008 | Claims remain attributable assertions; originals remain immutable. LEI-scoped inspection cannot imply universal entity resolution or automatic identity merging. |
| 009/010/012–016 | Reuse Run → Step → Attempt history, dependency semantics, non-destructive artifacts, cancellation and explicit budgets. A failed independent record cannot disappear from coverage. |
| 023–027/029 | Simple explicit entry point; precise configuration and lineage. Material source/adapter changes require new linked Runs. Historical outputs remain historical. |
| 030/031 | Effective contracts and applicable whole-input validation precede use. Partial continuation must be expressly permitted; a globally invalid document cannot produce records labeled XSD-valid. |
| 032/033 | Separate execution, required-work fulfillment, coverage, semantic support and human acceptance. Missing optional data and unsupported semantics cannot become negative facts. |
| 035/036/040/046 | Host authority remains independent of supplied bytes. Revalidate current use, combination, retention and disclosure, including source metadata and derived content. |
| 049/050/055/056 | Actual configuration-specific test evidence, offline operation and protected diagnostics; no inherited semantic verification or mandatory external service. |

No blocking architectural contradiction was found in the reviewed scope.
The original two-text-source mandate is a historical bounded profile; this
task's accepted decisions authorize a separate real-data increment. They do not
authorize reinterpreting XML as the existing synthetic profile or weakening its
limits. No accepted ADR or MVP1 decision document has been modified.

## 3. Accepted owner decisions

These decisions are accepted for MVP1-07 only, with implementation still pending:

| Decision | Accepted scope |
| --- | --- |
| 1A | Official LEI-CDF 3.1 XML and matching XSD validation. |
| 2B | Deterministic attributable subset of 5–20 genuine published records. |
| 3B | Selected identity, names, registration identifiers, address, separate statuses and selected distinct dates. |
| 4B | Bounded adapter through existing Core and Runtime boundaries. |
| 5B | Deterministic comparison of compatible identity/reference fields. |
| 6A | No AI invocation. |
| 7A | Cloud development; reproducible offline execution and tests. |
| 8B | Explicit validation failures, fail-closed boundaries and controlled independent continuation. |

They establish no universal import API, domain ontology or authorization model.

## 4. Official references and schema acquisition status

References inspected through the browsing service:

- [LEI-CDF 3.1 specification page](https://www.gleif.org/en/lei-data/access-and-use-lei-data/level-1-data-lei-cdf-3-1-format).
- [Official XML schema page](https://www.gleif.org/en/lei-data/gleif-data-quality-management/xml-schema).
- [Supporting documents](https://www.gleif.org/en/lei-data/access-and-use-lei-data/supporting-documents).

The official schema page links to
[`2021-03-04_lei-cdf-v3-1.xsd`](https://www.gleif.org/lei-data/gleif-data-quality-management/xml-schema/2021-03-04_lei-cdf-v3-1.xsd).
This identifies a download candidate, not an acquired or pinned schema.
The browser could not return that resource as downloadable original XML bytes.
No local XSD was obtained. Its actual namespace, internal version, imports,
includes, dependencies, checksum and corpus compatibility are **unverified**.
The date in the linked filename is not asserted as a verified publication date.

The executor's `/etc/codex/network-policy.json` lists restricted HTTP egress and
does not include `www.gleif.org`. A normal HTTPS request through the configured
proxy, with executor network permission enabled, failed. A diagnostic request
on 2026-10-23 at 10:50:05 UTC reported:

```text
curl: (56) CONNECT tunnel failed, response 403
HTTP/1.1 403 Forbidden
server: envoy
```

This was a network-policy denial before an origin download, not evidence that
GLEIF's official file is absent or that its schema is invalid. GitHub/package
access worked through the permitted proxy. The proxy was not bypassed and the
policy file was not edited. The user was asked whether to enable official GLEIF
hosts through environment configuration; no configuration change was available
at the time this report was prepared.

Structural XSD validation and GLEIF business-rule checks remain different
responsibilities. Neither has been implemented or tested for real data here.
No complete GLEIF business-rule-compliance claim is made.

## 5. Real publication and corpus status

**Genuine records captured: 0.** No original publication, ZIP member, snapshot
content date, file checksum, per-record original location or lawful offline
test corpus is available. No real companies, identifiers, dates or hashes have
been invented. No reconstructed XML or synthetic fixture has been substituted
for a published original.

The supporting-documents page lists example XML downloads. Their existence
alone does not verify that their contents are genuine records rather than
examples, or establish their compatibility and reuse terms. None is counted
toward AC-04. No third-party mirror or API reconstruction was accepted as an
unchanged official LEI-CDF publication.

Resumption requires an accessible official publication or a supplied verifiable
original with its publisher/source context. Capture exact bytes and applicable
reuse terms; compute actual hashes; validate the complete applicable input;
then select 5–20 genuine records by a documented deterministic rule. Preserve
exact member/record byte ranges and distinguish any reconstructed subset
wrapper from its original. Commit only the small lawful offline corpus and
required pinned schema assets. Tests must not download a full LEI universe.

## 6. Changed-file responsibilities

| File | Change |
| --- | --- |
| `README.md` | Correct verified MVP1-06 merge status and quick-start branch; explicitly mark LEI ingestion blocked and absent. |
| `DEVELOPMENT.md` | Record the acquisition prerequisite and offline constraint; link this report. |
| This report | Verified ancestry, compatibility findings, blockers and acceptance/validation evidence. |

No runtime dependency, lock, source, test, fixture, CI workflow, accepted contract,
historical report or ADR change is included. There is no new ingestion entry
point to demonstrate and no new test count to attribute to MVP1-07.

## 7. Reusable boundaries and concrete implementation prerequisites

These are inspected constraints for resumed implementation, not implemented
interfaces or an approved general ingestion design:

1. Reuse `SourceVersion` and half-open `SourceLocation` for immutable original
   integrity and quotations, augmented by bounded publication/member/record/field
   lineage. A path or LEI alone cannot reconstruct a record's origin.
2. `local_sources` deliberately accepts at most 16 KiB of UTF-8 fixture bytes;
   its successful processing is not XML or XSD validation. Do not widen that
   constant or relabel its result schema-valid. A separately measured bounded
   XML acquisition/validation profile is required.
3. `TestProduction.valid()` permits only `deterministic-fixture-test`;
   `core/admission.py` checks that type. Genuine non-AI extraction must get the
   smallest additive, independently validated production attribution. It cannot
   impersonate a fixture, real model or invented Pack.
4. `validate_proposal` and `evaluate_admission` already separate parsing/proposal
   from Core admission and verify original quotations through `SourceReferences`.
   Preserve independent current admission/refusal checks.
5. `check_consumer_inputs` rejects duplicate required source versions. Multiple
   field/record Claims from one publication cannot be passed as independent
   sources to satisfy the existing two-source gate. An explicit bounded consumer
   contract is needed; do not remove that existing regression guard.
6. Runtime preflight, context creation and presentation bind two exact fixture
   sources and their trusted Pack/dataset contracts. Integrate the real-data
   profile through this Runtime with explicit validation and current-use gates;
   do not force XML into the existing synthetic selection or build another
   scheduler, authorization service or knowledge store.
7. Reuse existing Run/Step/Attempt/artifact/policy records and deadline/cancellation
   controls with measurable profile-specific limits. Ordinary analysis and tests
   must make no network calls. Development acquisition remains distinguishable.

The blocked assets are needed to verify actual XSD structure, parser behavior,
field alternatives/qualifiers and source reconstruction before choosing and
testing these minimal additions. No accepted ADR needs to be silently changed.

## 8. Security, authority and disclosure status

Existing synthetic admission, current-use, source/Pack restrictions, combination,
retention and presentation denial tests remain passing. That does not establish
XML security or authorization of a real-data profile. No new security claims
are inferred from the baseline tests.

Resumed implementation must reject DTDs/entities and XInclude, disable network
and arbitrary filesystem resolution, validate only pinned schema dependencies,
apply safe parser limits, and finish required whole-document validation before
admission. Unsafe parser diagnostics must remain outside permitted output/logs.
Source-provided content must never supply its own processing or disclosure grant.

## 9. Versioning and original-location requirements

No source-to-derived mapping has been produced. The pending corpus must retain
publisher, exact URL, acquisition date, verified publication/content date, format
version, captured-file identity/hash, archive/member relationships where relevant,
LEI and exact original record location, reproducible field mapping, transformations,
actual adapter/version/configuration/Attempt and validation limitations. A subset
file must identify itself as derived; original bytes remain unchanged.

Material processing or source changes require an attributable new version and
new linked Run. Existing `reselect_dataset`/`reselect_composition` illustrate
the required history semantics; they do not implement arbitrary LEI reselection.

## 10. Resources, failure behavior and analytical limits

The existing synthetic ceilings remain unchanged: two sources of at most
16 KiB, two extraction requests, one consumer request, six adapter invocations,
one Retry per request, 60 seconds, 16 KiB component output, 1 MiB retained journal,
zero external calls. No additional XML budget is available or implemented.

A resumed separate profile must measure and test input bytes, record count,
nesting, expanded content and processing time. Incomplete/cancelled/resource-limited
work cannot appear fully validated. Global XML/XSD failure must prohibit
schema-valid record admission. Record-scoped continuation requires prior complete
applicable input validation and an explicit policy, with independent failures
and coverage gaps retained. Duplicate/conflicting LEIs must remain distinguishable.

No analysis result is available. Pending comparison must use compatible fields,
preserve entity versus registration status and each date's meaning, and qualify
same-LEI changes by content date. Different LEIs/names cannot imply merging or
contradiction. If the eventual corpus lacks meaningful same-entity comparisons,
report that limitation. One publication cannot establish independent corroboration.

## 11. Acceptance criteria

“Pass” below applies only to the stated observed evidence. Baseline success is
not substituted for new LEI functionality or genuine-record acceptance.

| Criterion | Status | Evidence or missing prerequisite |
| --- | --- | --- |
| AC-01 | Pass | Successful fetch, actual PR #18 merged metadata, exact parents, ancestor checks and branch basis in section 1. |
| AC-02 | Partial | Source/contract/ADR review and concrete prerequisites documented; no adapter implementation exists to assess. |
| AC-03 | Blocked | Official XSD download candidate identified; exact bytes, namespace, dependencies, version and hash not verified/pinned. |
| AC-04 | Blocked | Zero genuine records captured; official original and attributable offline corpus unavailable. |
| AC-05 | Blocked | No bounded XML parser or full applicable XSD validation implemented/tested. |
| AC-06 | Blocked | No genuine-field extraction or original-location mappings. |
| AC-07 | Blocked | No real adapter/configuration/Attempt or original-record lineage. |
| AC-08 | Blocked | Existing independent Core admission passes baseline tests; real proposal/admission integration unimplemented. |
| AC-09 | Blocked | Existing restrictions pass baseline tests; no real-profile current-use or disclosure evidence. |
| AC-10 | Blocked | No genuine corpus or compatible-field analysis; no discrepancy fabricated. |
| AC-11 | Blocked | XML/schema/version/record failures not implemented/tested. |
| AC-12 | Blocked | XML-specific independent continuation not implemented/tested. |
| AC-13 | Blocked | Baseline budgets/cancellation/offline controls pass; separate XML resource profile absent. |
| AC-14 | Pass | All 486 existing locked offline tests pass; installed default/Pack/dataset/composition behavior passes. No executable changes. |
| AC-15 | Blocked | No new genuine-record/security tests or real-data CI demonstrations. Existing CI outcome is reported separately. |
| AC-16 | Pass | Wheel/sdist builds and fresh offline installations/execution of both distributions pass. |
| AC-17 | Blocked | Existing text/JSON disclosure tests pass; real-data output/presentation absent. |
| AC-18 | Partial | This report supplies actual baseline/validation evidence and missing provenance explicitly; a completed implementation/provenance report is unavailable. |

## 12. Actual local and GitHub validation

Local environment: Linux, CPython **3.12.14**, uv **0.12.19**;
`UV_CACHE_DIR=/workspace/open-intelligence/work/uv-cache`.
These checks exercised the unchanged MVP1-06 implementation at the verified base:

| Check | Observed result |
| --- | --- |
| `uv sync --locked` | Pass; exact locked dependencies installed. Provisioning uses permitted package access. |
| `uv run --locked --offline pytest -q` | **486 passed in 57.51s**; zero new MVP1-07 tests. |
| `uv build` | Pass: wheel and sdist, including wheel built from sdist. |
| `bash scripts/check_installed_package.sh` | Pass: fresh offline wheel and source-tarball installs, outside source tree with `PYTHONPATH` removed. |
| Installed checks in that script | Console/module/version/default analysis; six dataset/Pack choices, six dataset/composition choices, A/B/C scenarios for both distributions. |
| Editable installed startup/module/version | Pass with locked offline commands. |
| Archive inspection | Both distribution archives exclude `work/`, virtual environments and bytecode caches. |

The unchanged SHA-pinned workflow ran for
[draft PR #19](https://github.com/many4one/open-intelligence/pull/19).
[CI run 39942717812](https://github.com/many4one/open-intelligence/actions/runs/39942717812)
completed **successfully** for documentation commit
`2c1cabd95135dd5d5ee9925346c267705e9c0e78`. Remote logs confirm **486 passed in
151.13s**. Locked setup, startup/module/version, original demonstrations, both
dataset matrices, A/B/C, wheel/sdist builds, fresh offline installed-package
checks and post-job steps all passed. This observation is recorded in a
documentation-only follow-up; the executable/test tree remains identical.
The draft PR records the CI status of its exact final head separately.
A passing existing CI run cannot satisfy genuine-data AC-15.
Local commands/logs live under ignored `work/`; they contain no official GLEIF
originals or invented acquisition evidence.

## 13. Unsupported work and resumption boundary

All requested LEI functionality remains unimplemented pending the genuine-data
prerequisite. No XML compliance, complete business-rule coverage, real-company
comparison, semantic assessment, corroboration, production authentication,
persistent provenance, hostile-code isolation or new authorization mechanism
is claimed. The existing in-process harness and POSIX deadline limitations
remain those of MVP1-06.

Resume MVP1-07 only after official assets can be acquired and verified through
permitted access. Then implement the bounded adapter and additive boundaries,
add focused genuine and synthetic-negative tests, run the complete locked suite,
build/install distributions and observe the actual GitHub CI results. Do not
mark acceptance passed from this prerequisite report. No merge, deployment or
MVP1-08 work is authorized or performed.
