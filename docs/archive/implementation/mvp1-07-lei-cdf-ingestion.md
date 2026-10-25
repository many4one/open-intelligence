# MVP1-07 — Bounded LEI-CDF 3.1 ingestion and analysis

## 1. Verified baseline and merge ancestry

Branch: `feat/mvp1-07-lei-cdf-ingestion`; target: `main`; draft PR
[#19](https://github.com/many4one/open-intelligence/pull/19). **Do not merge.**

Before functional changes, `git fetch origin main` succeeded. `origin/main` and
`FETCH_HEAD` resolved to **06c43378635eb062e93b239e34be4ba3c149e518**, the actual
MVP1-06 PR #18 merge. GitHub metadata reported `merged=true`, `state=closed`,
with that exact merge SHA; comparison with `main` was identical, zero ahead/behind.
Local Git verified its actual parents:

| Parent | SHA |
| --- | --- |
| Previous main / MVP1-05 | `3d5faa189c15ff71c856de43c6a39403eb00e495` |
| PR #18 implementation | `f9f238e01e8be40f81a1514454e9f81a061e0df6` |

Local `git merge-base --is-ancestor` checks succeeded for MVP1-01
`bc769f363cd5d7cada62424e6893ad807ee1a735`, MVP1-02
`16af442dc8b59d41e7405939baf96c7caf93e0ea`, MVP1-03
`a1f7c69d205b67850688ca04f2d302981bf00642`, MVP1-04
`f80d47aab9c70add7e4a47591727de3801293e8a`, MVP1-05 and MVP1-06 above.
The branch was created directly from the fetched merge commit; initial working
state was clean. Main was fetched again before resuming after user uploads and
still resolved to that same baseline.

Review inspected actual Core, Data, Analysis, Runtime, CLI, test, packaging and
CI behavior, not only README/implementation-report claims. The baseline suite
passed **486 tests**. Existing tests and synthetic fixtures remain unchanged;
78 new cases exercise the separate LEI profile.

## 2. Applicable architecture and scoped additions

Reviewed accepted MVP1-A–F, first-analysis mandate, producer/consumer contracts,
readiness criteria, architecture clarifications, MVP1-01 through MVP1-06 reports,
and source-ingestion, provenance and security architecture. No blocking
architectural contradiction was found. Accepted ADRs and MVP1 documents remain
unchanged. The original two-text-source mandate is a historical profile; these
explicit owner decisions authorize a distinct bounded real-data increment.

| ADRs | Application and reviewed boundary |
| --- | --- |
| 001/002/008 | Claims remain attributed assertions with immutable original references. No truth authority or entity merging. |
| 009/010/012–016 | Same runner, Run/Step/Attempt and artifact records, deadline, identity guard, resource reservations and stop semantics. No new Runtime, database or knowledge store. |
| 023–027/029 | One explicit CLI entry point, compact human output, permitted detailed JSON. Material changes use `renew_lei_run`, with fresh identity, predecessor/reason and no copied results. |
| 030/031 | Complete applicable XSD validation before extraction. Only explicit record-scoped continuation after that gate; missing required global validation blocks all proposals. |
| 032/033 | Execution, required selected work, coverage, unassessed support and human acceptance remain separate. Gaps and unsupported semantics survive downstream inspection. |
| 035/036/040/046 | Host/harness authority remains separate from input and metadata. Current purpose, source, Pack, consume/combine, retention and disclosure checks apply. |
| 049/050/055/056 | Configuration-specific offline evidence, no AI, protected diagnostics and no inherited semantic verification. |

Two existing implementation constraints needed bounded additions. First,
`TestProduction` permits only synthetic fixture attribution. The additive Core
`StructuredProduction` explicitly represents this deterministic non-AI LEI
transformation, actual adapter/Pack, schema and field-mapping hashes. Its valid
mode/revision is restricted to this increment. Existing `TestProduction`, Core
admission checks and legacy rejection behavior remain. This is not a universal
production schema or an authorization grant.

Second, the existing consumer gate rejects duplicate required source versions.
That guard remains unchanged. Each LEI Claim receives its own single-record
Core consumer decision against the same original version, and the bounded
profile separately enforces combined-use permission. Several records in one
publication are never relabeled independent sources to pass the old pair gate.

## 3. Accepted owner decisions

| Decision | Implemented scope |
| --- | --- |
| 1A | User-mediated schema text attributed to official LEI-CDF 3.1, pinned locally with its actual W3C import; full-document XSD validation against that capture. Independent publisher authenticity is not established. |
| 2B | Six real-world examples selected reproducibly from one official 11-record example publication. |
| 3B | LEI; legal/other/transliterated names; registration authority/identifier alternatives; legal address/country; distinct entity/registration statuses; selected distinct dates. |
| 4B | Fixed LEI handlers through the existing Runtime and independent Core admission. |
| 5B | Deterministic compatible-field comparison helper by LEI and content date, tested synthetically; genuine cross-snapshot comparison for the same LEI is not empirically demonstrated. |
| 6A | No AI/model/prompt invocation. |
| 7A | Cloud development; packaged assets and ordinary execution/tests fully offline. |
| 8B | Safe explicit failures; globally invalid inputs yield no admitted Claims; eligible independent records continue under the fixed policy. |

These decisions apply only to MVP1-07. No general ingestion, schema registry,
authorization model, plugin loader or user-authored workflow is introduced.

## 4. Official specification, schema and acquisition provenance

Primary references:

- [LEI-CDF 3.1 specification](https://www.gleif.org/en/lei-data/access-and-use-lei-data/level-1-data-lei-cdf-3-1-format).
- [Official XML schema page](https://www.gleif.org/en/lei-data/gleif-data-quality-management/xml-schema).
- [Supporting documents](https://www.gleif.org/en/lei-data/access-and-use-lei-data/supporting-documents).

The environment denied GLEIF downloads with proxy CONNECT HTTP 403. The user
then supplied the original sample ZIP/PDF and schema XML text, reporting download
on **2026-10-23 at 13:15 Europe/Berlin** (UTC+02:00). Acquisition is explicitly
user-mediated. The pasted schema bytes are pinned unchanged, including CRLF;
their hash is a captured-text hash, **not a claimed independently measured hash
of the original GLEIF download response**. This is recorded in packaged
`lei_assets/provenance.json`. Independently verified publisher-response byte
identity and authenticity are **not established**. Inspection of the captured
text's namespace, version documentation and imports, and successful validation
against it, do not independently authenticate its publisher origin. No publisher
signature or authenticity attestation is claimed. The original PDF remains in
the uploaded acquisition evidence; its hash and official URL are recorded
without packaging the full PDF.

| Captured asset | Bytes | SHA-256 |
| --- | --- | --- |
| Original XML sample ZIP | 7,110 | `d16cdb555b2476a76d3b36a165394b0e8de1f5bbc5b7a73f5534aca879a243b3` |
| Exact member `XML/GoldenCopy_lei.xml` | 31,332 | `1674348de1c5641cfa621c336fa6c3411aec946309f753245371ce2d4ccee528` |
| Supplied LEI-CDF schema text | 106,183 | `eb2c187fe8f6fc1a45acde4dc03a9ec3467cb08bdfb573af2c6c7796356eedd2` |
| W3C `xml.xsd` dependency | 8,836 | `61960fb3131e38022caad5360e2f33a3382578ab3c80cd58bd74320ede61b20c` |
| Supplied description PDF | 503,237 | `06132fcf46db967d32b2fa5d2356d6ce6980f477e14332bc972eae0c0e2dfe55` |

The schema's documentation declares **LEI-CDF Version 3.1**, documentation date
2021-03-04. Its root has no `version` attribute. Its actual target namespace is
**`http://www.gleif.org/data/schema/leidata/2016`**, shared with CDF 2.1; namespace
alone cannot prove format version. Trusted format/source/hash binding is therefore
mandatory. Unsupported declared schema locations, namespaces, versions and
representations are rejected; no supplied location selects schema bytes.

Exactly one schema import exists: namespace
`http://www.w3.org/XML/1998/namespace`, location
`http://www.w3.org/2001/xml.xsd`; no schema includes exist. The dependency was
obtained from [W3C's own repository at an immutable commit](https://github.com/w3c/qt3tests/blob/201a6e466940cdfc727f4babfedcde5332b9f578/xml.xsd),
blob `aea7d0db0a423b962247aa2b4d3d48fc73cda659`. Its target namespace and lack of
further schema imports/includes were inspected. Its stylesheet PI is inert;
no stylesheet is loaded or applied. The full 11-record XML validates against
this captured schema plus pinned dependency. These assets are included in both
distributions, with `-text` Git attributes preserving original bytes.

XSD validation is structural. Additional implemented business checks are header
record count, selected-record LEI checksum, duplicate/conflicting identities and
bounded supported representations. No complete GLEIF business-rule, current RA/ELF
code-list, historical state-transition, date-consistency or factual-compliance
claim is made. Code-list strings and qualifiers are preserved without inventing
unknown meanings.

## 5. Actual publication and deterministic corpus selection

Publisher: **Global Legal Entity Identifier Foundation (GLEIF)**. Publication:
[`2021-11-23_lei-cdf-3.1-and-rr-cdf-2.1-and-repex-cdf-2.1-xml-samples_v1.1-final.zip`](https://www.gleif.org/lei-data/access-and-use-lei-data/supporting-documents/2021-11-23_lei-cdf-3.1-and-rr-cdf-2.1-and-repex-cdf-2.1-xml-samples_v1.1-final.zip).
The accompanying description is v1.2 Final, dated 2021-11-23. The exact XML
header content date is **2021-11-17T21:33:51Z**, with 11 records. The filename's
date is not substituted for the content date or an independently established
publication timestamp.

The [description](https://www.gleif.org/lei-data/access-and-use-lei-data/supporting-documents/2021-11-23_lei-cdf-3.1-and-rr-cdf-2.1-and-repex-cdf-2.1-samples-description_v1.2-final.pdf)
distinguishes real-world examples from fictional test examples. Select original
record ordinals **1–6**, matching description examples **8, 7, 10, 2, 1, 9**:

| Original ordinal | LEI | Published example name |
| --- | --- | --- |
| 1 | `529900P5TAD0ABFTMV10` | Land Hessen |
| 2 | `5493007BPZS3LU7J0U61` | Canadian Air Transport Security Authority |
| 3 | `549300HYGYJKXU2J8X74` | United Nations |
| 4 | `6354009BJOFO62XYIX17` | AlbaCore Partners I Feeder ICAV |
| 5 | `635400OCWIKPSEDOHY65` | AlbaCore Partners I Master Fund |
| 6 | `7245008LXZZHBNNMOP06` | Gemeente Emmen |

The selection is also bound to these exact six LEIs. Ordinals 7–8 are outside
this selection. Ordinals 9–11 have `TEST...` identifiers and are explicitly
fictional in the description; they are excluded, not counted as genuine.
The real-world examples may include illustrative policy updates. Their selected
fields remain **assertions in GLEIF's published testing examples**, not independently
verified current/historical facts. This limitation accompanies admitted Claims.

The full original ZIP and exact unchanged Level 1 member are retained; there is
**no reconstructed subset XML document**. Preflight checks the pinned ZIP hash,
member name and exact member hash/length. Runtime never extracts ZIP paths to a
filesystem. RR-CDF and Reporting Exceptions remain unprocessed container parts.
The small Level 1 corpus and original container total under 39 KiB. The
[GLEIF LEI Data Terms](https://www.gleif.org/en/meta/lei-data-terms-of-use) provide
LEI reference data under CC0 1.0; publisher, context, terms and attribution remain
recorded. No ordinary test downloads data.

## 6. Changed-file responsibilities

| Files | Responsibility |
| --- | --- |
| `data/lei_cdf.py` | Safe bounded capture, pinned schema/import loader, resource scan, exact namespace-aware byte mappings, full XSD validation and current-use reference resolver. |
| `analysis/lei_reference.py` | Selected-field extraction with lexical values, alternatives/qualifiers and locations; Claim proposals; compatible-field comparison/qualified inspection. No admission. |
| `core/foundation.py`, `core/admission.py` | Small additive non-AI production attribution; existing independent structural/reference/authorization admission, support and duplicate-source gates retained. |
| `runtime/lei_profile.py` | Immutable fixed profile, actual executable/configuration and publication bindings, explicit local harness policy, fixed work handlers, per-record eligibility, partial-record policy and text presentation. |
| `runtime/runner.py`, `presentation.py`, `cli.py` | Dispatch fixed LEI work through the same scheduling, Attempts, shared counters, stop/deadline, history and disclosure machinery; additive `analyze-lei`. |
| `lei_assets/*`, `.gitattributes` | Small immutable corpus/container, schema/dependency and reproducible capture provenance. |
| `tests/test_lei_cdf.py` | 78 genuine-input, security, integration, resource, lineage, partial-work, output-contract, authorization and installed-CLI cases. All 486 previous tests retained unchanged. |
| `pyproject.toml`, `uv.lock` | Pin runtime `lxml==6.1.1`, artifact hashes; existing toolchain pins retained. |
| Installed-check script, CI | Retain old checks; install exact locked runtime dependencies offline, exercise genuine text/JSON in both installed distributions and CI. |
| README, DEVELOPMENT, this report | Explicit entry point, architecture, provenance, evidence and actual limitations. |

## 7. Input, adapter, Core and Runtime boundaries

One existing Runtime executes the fixed seven-Step path: preflight → acquire →
validate → extract → admit → compare → present. Source acquisition, XML validation,
selected-field extraction/proposal production, independent Core admission,
current-use eligibility, analytical output and disclosure remain distinguishable.

`LEIExecution` supplies fixed trusted handlers, not another scheduling loop or
plugin API. `runner.run` retains its existing identity guard, policy history,
Steps/Attempts, Retry logic, shared accounting/reservations, POSIX deadline,
cancellation and outcome records. Synthetic selection/contracts remain intact.

Every selected record proposes a distinct Claim with its LEI subject, exact
original record quotation/location, selected-field payload and actual producing
Attempt. Runtime independently checks the producer's actual field mappings,
configuration, references, schema/revision and output limits. Only a separate
Core Step may admit it. Parser success and producer validation cannot admit
knowledge. Each completed Core record output is retained immediately as an
existing Runtime artifact under the actual batch Attempt. The admitted Claim
and validation are Core's actual objects; a proposal reference avoids duplicate
payload copies. Cancellation within admission preserves completed records and
actual output references, even when the batch index never completes. Core admission leaves semantic assessment and human review explicitly
not performed; a stronger support-requiring consumer remains refused.

The actual `StructuredProduction` identifies the deterministic adapter, Pack,
transformation revision and field-mapping/schema hashes. Models/prompts are not
applicable. The consumer validates each actual admitted Claim under a specific
single-record contract, then checks combined-use authority separately. This
preserves the old duplicate-source guard and avoids inventing source independence.

## 8. Security, authorization and disclosure controls

Only the fixed packaged XML/schema assets are exposed by the CLI. Pinned
schema/import/container/metadata reads have explicit fixed byte bounds. No file, URL,
module or schema argument exists. Capture is confined to a fixed basename under
the accepted root; traversal and source symlinks are rejected. Supplied XML
cannot choose another input, an executable, a schema resource or any grants.

Only UTF-8 XML 1.0 is supported. DTD/entity declarations are rejected before
processing. Expat parameter entities are disabled; external entity handlers
refuse resolution. XInclude elements are rejected and no XInclude operation is
called. `lxml` disables entity resolution, DTD loading, network access, huge-tree
mode, attribute defaults and ID collection. The only schema import is resolved
from known in-memory pinned bytes; all other URLs/files fail closed. Source
`schemaLocation` values never perform retrieval. Parser/library exceptions cross
only as safe static reason codes, without source-derived diagnostic payloads.

Separate Host/harness snapshots supply actor, purpose, source operations,
Pack/component permissions, restrictions, provenance retention and local
presentation rights. Source metadata and XML are inert. These are the existing
trusted in-process test/demonstration authority types, not production identity
or authentication. Preflight and actual acquisition, validation, proposal,
admission, consume/combine and disclosure boundaries recheck current use.
Accepted/current restrictions intersect. Both text and JSON withhold protected
content and metadata under current denial, including actor/Run/source identifiers.
No source text is placed into unrestricted diagnostic logs.

## 9. Versions, field semantics and exact original locations

Every retained original has identity, hash and byte length. The bound publication
context identifies publisher, URL, capture method/time, content date, original
ZIP/member relationship, actual schema format/version and copy limitations.
Schema/dependency and provenance-manifest hashes are pinned. Executable module
digests, actual Python/Expat/lxml/libxml versions, configuration and Attempts are retained.

Expat builds namespace-aware node paths and half-open offsets into original XML
bytes. Record quotations are exact original slices; each selected field and
nested name/address/registration component retains its own original byte range,
lexical text, ordered children and actual attributes. The original version is
shared explicitly by the record payload. `xml:lang`, name-type qualifiers,
registration-identifier alternatives and code-list values remain distinguishable.
Optional absence is recorded as absent selected XML data, never an assertion of
real-world nonexistence. Missing registration identifiers are not invented.

Entity status and LEI registration status remain distinct; the United Nations
example is ACTIVE / LAPSED. Initial LEI registration, last update, renewal,
entity creation and entity expiration retain separate keys and original timezone
strings. No event/date substitution occurs. Selected-field mappings are derived
under `lei-cdf-selected-level1/v1`, not claimed unchanged original records.

`renew_lei_run` gives material source/profile changes a new linked Run and reason,
without copying results. Controlled changed-source tests receive a distinct hash,
explicit synthetic-negative origin label and actual predecessor definition.
They cannot masquerade as unchanged official input. Previous Run objects and
artifacts remain immutable; history is in memory, not a new persistent store.

## 10. Resource ceilings, partial work and analytical limitations

Existing synthetic limits are unchanged: two 16 KiB sources, two extraction
requests, one consumer request, one Retry per request, six adapter invocations,
60 seconds, 16 KiB individual output and 1 MiB retained journal. XML processing
has a separate explicit narrower profile:

| Dimension | LEI ceiling |
| --- | --- |
| Captured XML | 64 KiB, plus one detection byte read on oversize; no oversized original retained |
| XML records / depth / elements | 20 / 32 / 10,000 |
| Decoded character data plus attributes | 64 KiB; no DTD expansion permitted |
| Original-location mappings | 256 KiB conservative canonical-JSON cost, charged before path allocation; includes namespace-name expansion |
| Entire LEI Run | min(shared Run seconds, 10 seconds); one existing deadline, no per-record reset |
| Individual proposal / analytical output | 16 KiB |
| Aggregate XML proposal batch | 64 KiB; no duplicate field payload retained in the batch index |
| Shared history / invocations | Existing 1 MiB / six total, including validation and Retries |
| Logical requests | Normally one batch extraction and one inspection; existing maxima not multiplied |
| External/network/model calls | Zero |

The genuine run reads one 31,332-byte XML input, validates all 11 records, proposes
and admits six selected records, and normally uses three adapter invocations
(validation, extraction, inspection). Actual canonical retained history is
measured and checked; resource tests exercise bounded input, depth, record,
element/content, repeated long-namespace location mappings, request/invocation/history
and real wall-time limits. Mapping cost is charged during the initial scan, before
full path allocation; the genuine document uses 227,668 conservative mapping bytes
(169,938 canonical serialized bytes). Actual output size is also checked before
retention; oversized validation output cannot overflow the journal or produce
unrecorded admitted Claims.

A global XML/XSD/version/coverage failure blocks all proposals; no selected
record is then presented as XSD-valid. After complete input validation, duplicate
or conflicting selected LEIs, unsupported optional extensions, unavailable
selected records and Core record refusals retain explicit failures while
independent eligible records continue. No dependent successful output/Attempt is
fabricated. Required selected work stays unfulfilled under PARTIAL_SUCCESS.
Cancellation and budget exhaustion override continuation while preserving actual
prior outputs. Excluded records remain distinguishable from rejected records.

Inspection uses the LEI as this profile's primary identifier, never universal
Entity Resolution. Different LEIs/names/addresses imply no merge or contradiction.
The comparison helper compares the same selected field meaning, namespace/name
qualifiers and content dates, preserves unavailable data, and treats different
snapshot values as possible legitimate changes without a truth verdict. It
normalizes only XML token whitespace, not arbitrary Unicode whitespace.
The genuine corpus contains one record per LEI in one snapshot, so **meaningful
same-entity cross-snapshot comparison is unavailable**. Genuine cross-snapshot
comparison for the same LEI is **not empirically demonstrated**. In
`test_same_lei_comparison_preserves_field_meanings_dates_and_qualifiers`, the
later record is a copy of one extracted payload with a synthetic content date
and field edits, not a second genuine publication. That helper test establishes
only the exercised comparison behavior. The genuine end-to-end test explicitly
expects an empty comparison list; it does not demonstrate historical comparison.
No genuine discrepancy or independent corroboration is fabricated. General
semantic Evaluation remains unperformed.

## 11. Acceptance mapping

Test names below are in `tests/test_lei_cdf.py`; all legacy tests remain intact.
Statuses refer only to the stated evidence and scope. Structural validation,
source attribution and selected-field preservation do not establish publisher
authenticity, independent semantic assessment or historical factual correctness.

| AC | Status and concrete evidence |
| --- | --- |
| AC-01 | Pass: fetched actual merge/parents, GitHub metadata/comparison, local ancestry and exact development baseline in section 1. |
| AC-02 | Pass within bounded scope: architecture review and explicit additive production/profile boundaries in sections 2/7. No ADR edits or second Runtime. |
| AC-03 | Pass for captured-text inspection and structural compatibility only: namespace/version documentation/imports, pinned hashes, W3C dependency and full-document validation against the capture checked. Independently verified publisher-response byte identity and authenticity are not established. |
| AC-04 | Pass within the attributed user-mediated publication context: six real-world example LEIs identified in the supplied description, retained original archive/member and deterministic selection in section 5; genuine-document lineage test. This does not independently verify publisher authenticity or current/historical entity facts. |
| AC-05 | Pass: complete supplied example document validated against the pinned captured schema; DTD/entity/XInclude, schema-resource, namespace/structure, encoding, nesting and size tests demonstrate the exercised fail-closed behavior. No full business-rule or factual certification. |
| AC-06 | Pass for preservation of selected XML field distinctions: qualifier/missing-data and registration-alternative tests, exact byte mappings and separate dates/statuses. Independent semantic assessment remains not performed. |
| AC-07 | Pass for retained-byte reconstruction: checks ZIP/member/hash, every record/field byte range, actual processing/production/admission Attempts and configuration; linked-Run history test. Byte lineage does not authenticate publisher origin. |
| AC-08 | Pass: independent Core-refusal and malformed-producer tests; only actual Core decisions admit records. This is structural/reference/authorization admission, not semantic verification. |
| AC-09 | Pass: actual-boundary authority matrix and text/JSON current-disclosure matrix; stronger support consumer refusal retained. |
| AC-10 | Partial evidence: qualified inspection demonstrated on the genuine corpus; different-LEI exclusion and compatible-field/date/qualifier comparison exercised by synthetic helper tests. Genuine cross-snapshot comparison for the same LEI is **not empirically demonstrated**: only one snapshot and one record per LEI are supplied. No genuine historical discrepancy or independent corroboration is established. |
| AC-11 | Pass: malformed XML, invalid required fields/XSD, wrong declared versions/source hashes, duplicate/conflicting records and optional-extension tests. |
| AC-12 | Pass: duplicate/conflict, optional-extension and Core-refusal cases continue independent records only after full XSD validation; global failures admit none. |
| AC-13 | Pass within cooperative local Runtime limits: explicit XML ceilings, shared-budget/no-network tests, real deadline and cancellation during validation, midway through Core admission and after admission. |
| AC-14 | Pass: all 486 previous tests unchanged and passing within the complete 564-case suite; existing CLI/default matrices and installed checks retained. |
| AC-15 | Pass locally and in GitHub CI run 39953751117: all 564 tests, genuine offline text/JSON demonstrations and existing regression matrices. |
| AC-16 | Pass locally and in the same CI run: wheel/sdist builds and fresh offline distribution installations/execution, including packaged XML/schema assets and pinned runtime dependency. |
| AC-17 | Pass: genuine text/JSON, explicit source/snapshot/failures/limits and whole-output current-denial tests; actual permitted lineage retained. |
| AC-18 | Pass: this report records actual source acquisition, configuration, local and GitHub CI evidence, acceptance limits, unsupported work and residual risks. |

## 12. Actual validation evidence

Linux, CPython **3.12.14**, uv **0.12.19**, `lxml==6.1.1`;
`UV_CACHE_DIR=/workspace/open-intelligence/work/uv-cache`.
Initial dependency provisioning was network-enabled; ordinary execution and
tests used locked offline commands and packaged local assets.

```sh
uv sync --locked
uv run --locked --offline pytest -q
uv run --locked --offline open-intelligence analyze-lei --actor implementation-demo
uv run --locked --offline open-intelligence analyze-lei --actor implementation-demo --json
uv build --offline
bash scripts/check_installed_package.sh
git diff --check
```

Observed local results: locked sync passed; complete suite **564 passed in
81.20s** (486 prior tests plus 78 new cases). Wheel and sdist builds passed,
including wheel built from sdist; fresh offline installations and all installed
checks passed for both distributions. The genuine run was SUCCESS / fulfilled:
11 records inspected, six selected/admitted, one 31,332-byte XML source, one
extraction request, one consumer request and three adapter invocations. Measured
retained history was **625,092 bytes** for the recorded demonstration, below
1 MiB. Largest retained individual Core record output was **15,503 bytes**,
below 16 KiB. Time/size can vary with actual actor/configuration/context and are
measured on each Run. External API, model and paid/network call counts are zero.
Distribution inspection verified all six packaged asset files and excluded
scratch/cache/environment files. Whitespace checks pass; pinned official schemas
retain original whitespace with binary diffs, rather than modifying their bytes.

The installed check installs runtime dependencies from the lock/cache with
`--no-install-project`, then installs each built wheel/sdist. It runs outside the
checkout with `PYTHONPATH` removed and checks actual dependency metadata/version,
bootstrap/module/version/default behavior, LEI text/JSON, all six dataset/Pack
choices, all six composition/dataset choices and A/B/C. No distribution or CI
check is removed. The existing SHA-pinned actions, Python/uv pins, read-only
contents permission and no persisted checkout credentials remain.

Executable/test/corpus revision
**`cf2846e47da29cdbe0bce6945a0a1148bed92f3e`** passed
[GitHub CI run 39953751117](https://github.com/many4one/open-intelligence/actions/runs/39953751117),
job `120414350885` (Python validation). The complete suite passed **564 tests in
123.53s**; all genuine offline demonstrations, existing dataset/Pack/composition
matrices, A/B/C, distribution builds and fresh offline installed checks completed
successfully. The workflow conclusion was **success**, observed through GitHub's
run/job APIs and job logs. The final report-only follow-up changes no executable,
tests, corpus, configuration or workflow. Final branch-head CI is also reported
on draft PR #19. Historical 486-test prerequisite-only checks are not substituted
for this implementation evidence.

### Final acceptance clarification review

Reviewed draft PR #19 at **`6e65f35f2a1a1c7cdea8c89c6bf8785ef272cfef`**.
Its final-head [CI run 39954265472](https://github.com/many4one/open-intelligence/actions/runs/39954265472),
job `120416052111`, succeeded with **564 tests in 188.61s** and all existing
demonstration, build and installed-package checks.

The clarification changes only this report, README and DEVELOPMENT. AC-03–AC-08
now distinguish captured-text inspection, retained-byte lineage, selected-field
preservation and Core admission from independent authenticity or semantic
verification. AC-10 records partial evidence: genuine same-LEI cross-snapshot
comparison is not empirically demonstrated despite synthetic helper tests.
Accepted architecture and implementation, source assets/provenance manifest,
tests, dependencies and CI are unchanged. No implementation defect was identified
in this review; no ingestion scope or infrastructure was added.

Validation after the clarification: locked sync passed; the complete locked
offline suite passed **564 tests in 135.38s**. Genuine offline text/JSON remained
SUCCESS / fulfilled with 11 inspected and six selected/admitted records and the
explicit comparison limitation. Offline wheel/sdist builds and fresh offline
installation checks for both distributions passed, including all existing
dataset/Pack/composition matrices and A/B/C. All six packaged assets remained
byte-exact; scratch/cache/environments were excluded. Documentation checks passed
for the three edited Markdown files, 53 relative links, all 18 acceptance rows,
the cited existing test and explicit evidence limits; `git diff --check` passed.
CI for the clarification commit is reported separately on draft PR #19 so the
historical runs above are not presented as checks of a later head.

## 13. Unsupported capabilities and residual risks

No arbitrary XML/JSON/ZIP import, general ingestion framework, API synchronization,
full LEI universe, relationship/Reporting Exceptions processing, graph database,
OCR, AI, production authentication, persistent execution/history, generic plugins,
dynamic/parallel/distributed work, deployment or MVP1-08 is implemented.

The supplied official examples are dated testing data, partly illustrative, not
current verified business facts. User-mediated capture is attributed; no independent
origin-response checksum or authenticity signature is invented. The pasted schema
capture remains distinguishable from an unchanged raw official download. The
captured hash and schema compatibility do not establish independently verified
publisher-response byte identity or authenticity. Genuine cross-snapshot
comparison for the same LEI remains **not empirically demonstrated**, despite
synthetic helper tests; no second genuine snapshot is ingested by this profile.
The original description is external/uploaded evidence with a retained hash, not a
packaged PDF processing capability. Known unsupported field semantics and selected
scope remain explicit; no full business-rule/codelist/state-transition certification.

Authority and injected readers/policies remain trusted in-process harness inputs.
Actor strings are not authentication; supplied snapshots cannot detect unobserved
remote revocation. Module hashes provide attribution, not hostile-code isolation.
The shared POSIX main-thread deadline and conservative journal reservations are
local cooperative controls, not an OS heap limit or a hostile filesystem sandbox.
Runtime history and executed-identity guards remain in memory; retention/deletion
services and persistent reconstruction across processes are deferred. A new schema,
corpus, component or material configuration needs reviewed source changes, fresh
attribution and a new linked Run; verification is not inherited.

Stop at MVP1-07 for architectural and acceptance review. Nothing is merged.
