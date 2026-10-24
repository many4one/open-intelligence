# INV-001-01 — Existing-application capability baseline

**Overall: PARTIAL.** Existing production APIs capture, reference and recover
all seven real originals. The existing application cannot execute an INV-001
analytical workflow or generate F1–F3. No missing capability was implemented.
Author: Codex; 24 October 2026 (Europe/Berlin). This baseline execution does not
authorize the previously proposed INV-001-01 implementation.

## Frozen basis and separation

Latest `main` after merged [PR #28](https://github.com/many4one/open-intelligence/pull/28):
**`a822308692305bedc8f9cb16d2a3c1c625a3dc28`**. Its tree is
`ceca6a4ca1b0d251f0f4f349d1888f52660ccf63`, identical to PR #28's tested final head.
The [freeze record](freeze.json) pins this application commit, all production
module/lock hashes, runtime/authority configuration, seven source versions, four
reference-file hashes and the command helper before the first execution.
References are [v0.3](../../investigations/INV-001-reference-v0.3.md) and
[v0.4](../../investigations/INV-001-reference-v0.4.md); both remain unchanged.

The application worker received only literal original-file identity/path/digest/
length/URL configuration and explicit task-scoped caller policy. It did not read
reference assertions, expected findings or the evaluation manifest. A Python audit
guard allowed only the seven originals under `docs/` during capture, and no
`docs/` files during restart/CLI execution. Recorded API document-open events
confirm exactly seven original reads in the writer and **zero** in the reader;
no reference file was read. Only after all seven subprocesses finished did the
external assessment read the frozen references. These guards are instrumentation,
not an isolation guarantee against hostile code/native libraries.

Reviewed AGENTS, IDD/study, current investigation, developer guide/README,
Accepted ADR index and applicable source/provenance, immutable Run, authority,
evaluation and storage decisions (including 016, 024/027/030–035, 038/040,
049–051 and 058–061). Inspected CLI, generic capture/references, fixed datasets,
Runtime/LEI binding, Core proposal/admission and presentation, local persistence,
and existing tests/reports. Historical reports' draft wording does not override
the current Accepted ADRs or merged code. No open PR existed at baseline review.

## Actual application execution

[Reproducible commands](commands.md) call existing production APIs and the normal
CLI module. The helper is a transient observer/caller, not a source parser,
producer, new Runtime profile or application implementation. It constructs no
Claim, ProposedEvidence or reference-answer object. Existing `TestAuthorization`
and `PolicySnapshot` are documented caller-owned local harness inputs; their use
here demonstrates those contracts, not production authentication/Host policy.
No permission was inferred from source content, a manifest or persisted grants.

| Command/probe | Exit | Wall seconds | Peak RSS KiB | Actual result |
| --- | ---: | ---: | ---: | --- |
| CLI help | 0 | 0.112354 | 15,232 | Only fixed fixture/LEI and LEI storage commands/options. |
| CLI `analyze-lei --source SEC.body` | 2 | 0.091984 | 15,228 | `unrecognized arguments: --source .../SEC.body`; no source ingestion. |
| CLI `persist-lei --source SEC.body` | 2 | 0.091800 | 15,360 | Same unsupported option; no SEC CLI store created. |
| API `define_run(..., dataset='INV-001')` | 2 | 0.132388 | 14,080 | `ValueError: unknown trusted local dataset selection`. No analytical Run execution. |
| Existing capture/reference/store APIs, seven originals | 0 | 0.152532 | 14,336 | 7 complete captures, 7 exact whole-source references, 7 storage acknowledgements. |
| Fresh-process existing store reads | 0 | 0.142786 | 14,208 | 7/7 correct originals and local capture metadata recovered without opening originals/references. |
| CLI `analyze-lei --json`, positive control | 0 | 1.627170 | 28,212 | Bundled 2021 corpus only: successful Runtime/Core path; 6 Claims, **not INV-001 output**. |

Measurements are Linux `wait4` child user/system CPU, peak RSS, filesystem block
counts and monotonic parent wall time, including interpreter/helper imports and
polling overhead. They are single observations, not performance benchmarks or
active agent effort. Full precision, timestamps, PIDs, stderr/stdout sizes/hashes,
per-source observed metadata and control-Run summary are in [results.json](results.json).
Each subprocess had a 60-second observer timeout; none timed out. No separate
process memory cap was imposed. No new data, external AI/GPU or external storage
was used; observed API network events and control-Run network/model/API/paid calls
are zero. Package setup used existing cached locked dependencies offline.

The real-input writer PID was **3226** and reader PID **3227**. All seven source
versions remain distinct. Stored/recovered total: **24,587 bytes**; SQLite file:
**77,824 bytes**. Each source's actual length/digest matches the frozen binding:

| Input | Bytes | SHA-256 |
| --- | ---: | --- |
| SEC | 14,450 | `8da12be8c382e595528d2ed2de6df49b5c2510b73a96718af1699a939dc8f24f` |
| G1 entity | 3,996 | `de26c3e68309fa962c9f7f3f7731d3a3a395685c148d77cbc83aa5be08b99a39` |
| G2 entity | 4,003 | `8aea2802a489432c3b0d85b2ad0f8838eb35736286f01b7c03ba424be04eca8b` |
| G1 direct exception | 532 | `995cfc12084a0c8927e298e019829eba28cf457e6cde04ed689d716ecbeafb2d` |
| G1 ultimate exception | 536 | `eeeec0f78e6564596ac9c09fcb0d83c52229a11e29b4a740e909ae66bf6456de` |
| G2 direct exception | 533 | `d7552e1f8dedeeb6bf361c34b290759604fb5af1f8aaa0ef35d321096e867e93` |
| G2 ultimate exception | 537 | `56da589e83aed2401d450e8917ae70622a0c3f7a279d65c11a8c7e13af6ed7d0` |

## Capability classification and exact blockers

| Capability for INV-001 | Classification | Evidence / minimum missing functionality |
| --- | --- | --- |
| Bounded original-byte intake | **WORKS** | `data.local_sources.acquire_local`: all seven AVAILABLE/complete under 16 KiB each, including SEC; no truncation. UTF-8 byte capture is not XML/JSON interpretation. |
| Whole-source version-bound references | **WORKS** | `LocalSourceReferences.resolve`: seven `[0,length)` slices match captured bytes and processing context. These are not F1–F3 field mappings or admitted Evidence. |
| Local original storage and normal process restart | **WORKS** | `LocalOriginalStore.put/get` preserved/recovered seven versions and metadata in independent interpreters with fresh current policy. |
| Missing-authority refusal | **WORKS** | Representative SEC capture: INACCESSIBLE/no capture; reference: no payload/`current test authorization denied`; fresh store read: `StorageFailure('denied')`. Not a complete adversarial authorization evaluation. |
| Admit/preserve SEC through an investigative application path | **PARTIAL** | Original capture/storage works; no SEC analytical source/profile or Core-admitted SEC Claim exists. Storing an original does not admit a Claim. |
| Select INV-001 through CLI/Runtime | **BLOCKED** | `cli.main` lacks `--source`; `runtime.definition.define_run` → `local_datasets.select_dataset` refuses unknown INV-001. A trusted bounded source/analysis binding is missing; adding just an option cannot provide semantics. |
| Secure SEC XML processing | **BLOCKED** | No supported SEC production parser/profile. `data.lei_cdf` is explicitly LEI-CDF only: capture requires `GoldenCopy_lei.xml`, validation requires LEIData/pinned XSD. We did not rename/rebind SEC to impersonate that corpus or call its private parser. |
| SEC XML external-entity/network refusal on real input | **NOT TESTED** | No supported SEC parsing path could execute. Prior research parsing is not production evidence. No malicious input was introduced in this baseline. |
| F1–F3 attributed proposals, Core admission and exact field Evidence | **BLOCKED** | No SEC producer/field-byte mapping. `Core.evaluate_admission` needs a genuine producer proposal and current reference/authority. Existing `StructuredProduction.valid` admits the LEI-specific transformation revision; fixture attribution cannot be relabeled as SEC. A supported bounded SEC production/attribution contract is also missing. |
| SEC/GLEIF source identities | **PARTIAL** | Seven independent SourceIdentity/SourceVersion bindings survive capture/storage. Source identity is not legal-entity resolution. |
| Entity candidates, improper merges or ownership conclusions | **NOT TESTED** | No investigative producer/resolution path executed; no entity-merge or ownership output exists to assess. Reference-only unresolved candidates are recorded separately below. |
| Investigative uncertainty and partial findings | **NOT TESTED** | No investigative output exists. API availability/denial statuses work, but cannot demonstrate qualified business findings. |
| Relevant capture/storage Provenance | **PARTIAL** | Component/version/digest, configuration, operation IDs, purpose, actor/basis, current authority reference, restriction, locator, copy/commit/expiry times and HTTP-ledger pointer survive. No INV analytical Run/Step/Attempt, Pack, Claims, semantic assessment or review exists. |
| Persisted analytical results / crash, expiry or power-loss recovery | **NOT TESTED** | Existing store supports originals/descriptive metadata only. Normal restart was demonstrated; this task did not test crash interruption, backups, expiry, cleanup, full Run/Claim restoration or hardware failure. |

Core admission and Runtime did work in the **separate fixed LEI positive control**:
Run `run-376ecec1-aee9-4014-bfa1-668f3afd4b4e`, definition fingerprint
`896f6fd874c5439940e3cef0874927c0ee6d7dd6eb46f7c83e173c2047206259`;
all seven required steps succeeded; 31,332 input bytes, 3 adapter invocations,
625,290 retained journal bytes, internal elapsed 1.252907331 seconds, no retries.
Semantic support remained unassessed; human review/acceptance unperformed.
Its six subjects are the bundled example LEIs, not the INV-001 entities. This
control shows application health within its supported profile and supplies no
SEC support, reference match or independent corroboration.

## Post-execution independent assessment

The assessor read v0.3/v0.4 **after** execution and verified their frozen hashes.
It is separate from the application under test, not a separate human reviewer.

| Requested evaluation | Actual disposition |
| --- | --- |
| Supported reference assertions | None demonstrated by INV application output. |
| Missed reference assertions | F1 President, F2 Sole Administrator and F3 securities purchase were **not produced because execution was blocked before extraction**. They are not scored as three false negatives. |
| Unsupported/invented assertions | None observed; no INV investigative Claims were generated. No precision/specificity claim follows from an empty unavailable result. |
| Correct/incorrect source bindings | 7/7 source-level references and restart versions correct; no incorrect binding observed in those calls. F1–F3 evidence binding is unassessable because no proposal exists. |
| Identity candidates | H ↔ G1 and I ↔ G2 remain the two plausible/unresolved **reference** candidates; no application candidate objects or new confirming identifier bridge. |
| Improper merges/ownership | No such INV output observed; capability **NOT TESTED**, not demonstrated safe entity resolution. |
| Provenance | Local copy/storage context survives. HTTP ledger is a pinned-repository pointer, not an embedded standalone HTTP provenance package. No invented Run/Attempt or business review attribution. |
| Persistence | Exact originals/metadata recovered from SQLite without source access; no analytical history recovered or reconstructed. |
| Precision / recall | **Not reported (null): no genuine evaluable INV investigative output.** |

Original capture time in stored metadata is this baseline's local recapture, not
the earlier HTTP acquisition. Its provenance points to the appropriate original
HTTP manifest and pinned repository commit. The database alone does not contain
that manifest or the complete source history. The existing seven-day read expiry
is not automatic deletion/physical erasure. The ignored local store remains
under `work/inv001-baseline/store`; no database/source copy is included in this PR.
Integrity equality is not publisher authenticity, semantic support or factual truth.

## Smallest recommended implementation — not authorized here

Create one explicit, bounded local Schedule 13D profile for the selected original,
reusing `acquire_local`, exact source versions/references, current caller authority,
existing Runtime scheduling/admission and local storage. Add only secure SEC
parsing, original-field byte mapping and a supported SEC production-attribution
binding sufficient to propose **F1 first** with an exact quoted Evidence range,
then independently admit and present that qualified dated role. F2/F3 and GLEIF
interpretation should follow only their observed needs and separate authorization.

The immediate gap is semantic/profile integration, not larger input bounds,
another database, a generic ingestion framework, automatic entity merging or an
LLM/GPU. Do not weaken Core admission, use fixture/LEI attribution for SEC, or
copy a reference assertion into producer output. Scope and authorization for any
future implementation remain separate from this baseline.

## CI, scope and IDD observation

Actual baseline-code CI: [run 40097829782](https://github.com/many4one/open-intelligence/actions/runs/40097829782)
**SUCCESS** at PR #28 head `bd8f2e9…`, whose complete tree equals the frozen main
merge. Its full offline suite, smoke/demonstration, packaging and installed-package
checks succeeded. Those are existing-profile regressions, not INV output tests.
The new report PR's CI is tracked in its checks/description; application source
and tests have not changed. Documentation links, JSON, embedded-command hashes,
changed-file scope and original/reference preservation are checked separately.

IDD question: can existing production interfaces turn the frozen real evidence
into independently assessable results without implementation? Intended outcome:
an honest capability/gap baseline. Start checkpoint: **24 October 2026, 15:37:40
Europe/Berlin**, after initial repository review; end calendar date: 24 October
2026. Frozen application subprocesses ran **15:43:23.725117–15:43:26.079327**.
Measured child-process resources above are not human effort or active agent runtime.
Human/agent effort, review/rework time and research-recording overhead: **not
measured**. No independent human/non-developer review or usefulness rating.

Realized reuse: seven real originals through generic capture/reference/storage
APIs, with a separate existing CLI control. Baseline remains 30 production Python
files / 4,299 lines and 10 test files / 4,006 lines. Production/test/dependency/
architecture changes: **0**. Only this report, executable command transcript,
frozen configuration and measured-result records are added. No acquisition
workflow or research validator supplies application findings. Environment setup
used the existing lock/cache offline; `/usr/bin/time` was unavailable, so standard
Linux `wait4` supplied resource observations. No repeated failed data collection,
source substitution, profile patch or source mutation occurred.
One nested shell delimiter failed while preparing the command documentation;
it was corrected before publication, with no application rerun or code change.

H1 efficiency is inconclusive without effort measurements; H2 records zero
production growth, not lower complexity; H3 has bounded restart/denial evidence
and unchanged-code CI, not general reliability; H4 exposes a concrete absence of
INV semantic output; H5 lacks reader review; H6 shows actual reuse for these
originals, not cross-investigation generality; H7 shows source readiness alone
does not supply application capability. Same-agent reference knowledge,
caller-owned harness authority, one source set and unmeasured maintenance/review
limit interpretation. No hypothesis or IDD superiority is established.
