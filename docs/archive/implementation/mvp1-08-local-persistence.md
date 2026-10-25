# MVP1-08 — Minimal Local Persistent Storage

Status: draft implementation for owner review; no merge, deployment or MVP1-09.

## Baseline, authority and architecture

Fetched and inspected `main` at **96bddd95c9975d43dbc47cc90bd9f68b96ef7401**.
PR #19 / MVP1-07 merged as **f2a33067bc2a67b5a3ee86542d739eb9c40e78ae**
(implementation head `dc65d79faf126508cbdf15ad53d0b59149bdc50a`).
Storage architecture PR #20 merged as **96bddd95c9975d43dbc47cc90bd9f68b96ef7401**
(proposal head `687e3dcb44d79cdb0a2db17c84bf07eb4083a3c1`). Both heads/merges
are in main's ancestry. The working branch starts at that verified main.

**Baseline discrepancy:** all four ADR-058–061 still state **Proposed — awaiting
owner approval**, despite PR #20 having merged. This was reported before code
changes. The task owner explicitly instructed: **“Proceed within the task scope;
record the discrepancy.”** This is authorization for the bounded implementation,
not recorded acceptance of those ADRs. No accepted or proposed ADR is modified.
AC-01 remains PARTIAL for the requested accepted-status prerequisite.

Initial network commands failed under the command sandbox. The GitHub connector
provided the current main snapshot; restored objects and all 18 changed file
blobs were checked against Git hashes, including main tree
`44594e55795b3095968fc3c7f33430c79f47ceb2`. A subsequent normal `git fetch origin
main` with network-enabled command permissions succeeded, and confirmed ancestry.

| Reviewed decisions | Status and implementation mapping |
| --- | --- |
| ADR-016 | Accepted: descriptive capture/producer/configuration, Run/Attempt link, actor/basis, restrictions, source publication and limitations retained; complete analytical history is explicitly outside this store |
| ADR-024, 027, 029, 034 | Accepted: unchanged analytical mandates, source versions and reuse rules; storage retry is not a Run Retry/Attempt; reading produces a new linked Run |
| ADR-035–040 | Accepted: existing Host/harness grants and narrowing restrictions at boundaries; coverage/provenance limitations, fresh authority and lifecycle remain distinct from bytes and identifiers |
| ADR-045–046 | Accepted: original retention/read grants do not create reviewed outputs, releases, external disclosure or publication rights |
| ADR-055–057 | Accepted: offline operation, protected diagnostics, bounded recovery and honest uncertainty; no hosted recovery or replay claim |
| ADR-058 | Proposed: one physical store for logical originals, capture metadata and references; source/version identities exclude backend locators |
| ADR-059 | Proposed: exact captured original, length/SHA-256 verification, separate container/member context, fixed supported profile |
| ADR-060 | Proposed: one trusted local OS/account scope; no multi-user/tenant isolation claim |
| ADR-061 | Proposed: durable intents, atomic reference publication, restart reconciliation, quotas and bounded lifecycle policy |

Reviewed `data/local_sources.py`, `runtime/records.py`, Core admission and
consumer contracts, `data/lei_cdf.py`, the LEI Runtime profile, CLI, tests,
workflow and installed-package checks. No further contradiction with reviewed
accepted analytical semantics was identified. Existing structures reused:
`CapturedSource`, `SourceIdentity`, `SourceVersion`, `ExecutionContext`,
`SourceRestrictions`, `TestAuthorization`, `Grant`, `PolicySnapshot`, `digest`,
Runtime canonical `encode`/`value`, the shared runner and existing LEI references.
Only `PERSIST` and `DELETE` are added to the existing operation vocabulary; neither
changes analytical admission. There is no second identity or grant model.

## Mechanism and retained scope

Use Python's standard-library SQLite with bounded BLOBs. One database avoids
coordinating independent object-file and metadata publication. No dependency,
backend interface, provider adapter or second storage implementation is added.

Explicit application-selected directory:

```text
STORE/
  originals.sqlite3
  originals.sqlite3-journal   # transient SQLite rollback journal / interrupted work
```

SQLite format `user_version=1`, 4096-byte pages, rollback journal `DELETE`,
`synchronous=FULL`, foreign keys on, 16 KiB cache, memory temporary storage and
zero lock-wait timeout. Reads can require write access for SQLite journal recovery;
read-only media is unsupported. The trusted parent directory must reside on a
local filesystem providing normal SQLite locking and sync semantics. Newly
created store directories request mode 0700; existing directory permissions and
parent-path selection remain the local operator's responsibility. Final-directory
and database symlinks are refused. This is not isolation from the local OS owner
or other code running with that owner's filesystem privileges.

Two tables:

- `originals`: integer internal locator, unique hash of the existing full
  source/version tuple, exact original BLOB. The internal locator is never the
  analytical identity. Separate source identities remain separate even for equal
  content; multiple authorized captures of the same full version share one BLOB.
- `operations`: immutable caller operation identity, version key, canonical
  metadata/checksum, conservative reservation, expiry, publication state,
  original reference and committed timestamp.

Metadata contains the full source/version, capture locator (descriptive only),
actual capture component/version/configuration and operation ID, capture time,
restrictions, readable publication/provenance, limitations, storage execution
context, actor/basis/purpose/decision and an authorization fingerprint. It contains
**no live grant set**. The immutable operation includes this capture/authority
snapshot; changing it under the same operation identity is a conflict. New
capture context uses a new storage operation, independently of analytical Runs.

The LEI pathway stores the exact 31,332-byte `GoldenCopy_lei.xml` member, digest
`1674348de1c5641cfa621c336fa6c3411aec946309f753245371ce2d4ccee528`, plus its existing
publication/capture description and container/schema lineage. It does not store
a reconstructed subset as an official original. The original ZIP and schemas
remain pinned package dependencies; the store does not claim to contain the ZIP.
Existing user-mediated acquisition, pasted-schema provenance, testing-example
and authenticity limitations remain. Integrity is not authenticity or truth.

Only originals and descriptive capture history are persistent. Claims,
Interpretations, complete RunResults, full policy history and executable historical
environments are not persisted. The API makes stored metadata available under
current authority without requiring historical executable code. The fixed CLI
consumer still needs the current supported LEI package and pinned schema/container.
Do not advertise complete persistent Run history or executable reproduction.

## Authorization and supported consumption

Every public operation checks the actual expected version, trusted storage
component/configuration, purpose, current `PolicySnapshot`/`TestAuthorization`,
operation grant and current restriction before opening or creating the database.
Reads also require permitted local presentation and provenance retention. Stored
restrictions can only narrow access further; neither a manifest, identifier,
path, checksum nor historical authority record grants current access. Retention
and deletion require their own `PERSIST`/`DELETE` grants. Authorized deletion
remains possible after read/presentation or provenance retention is revoked;
revoking retention must not prevent cleanup. No source provides these grants.

The CLI explicitly supplies trusted local harness authority for the actual local
operator, matching the existing application model. Actor strings are attribution,
not production authentication. This profile cannot observe remote revocations or
prevent hostile in-process code or OS-owner access. Applications must supply the
current trusted snapshot at every call; there is no durable permission cache.

`persist-lei` uses the existing supported LEI Run to capture, validate and admit
the source before retaining its original. `read-stored-lei` reads and verifies
the stored BLOB through a bound byte reader, then uses the unchanged LEI capture,
validation, exact reference resolution, independent Core admission and consumer
checks in a **new linked Run**. Each reader call rechecks storage access and
integrity. Missing/corrupt storage never falls back to packaged XML. Stored
capture metadata remains historical; newly computed results have fresh Attempt
and component attribution. A repeated already committed CLI operation verifies
the original and returns without starting another analytical Run.

## Commit, interruption and recovery

There are two transactions, serving different purposes:

1. Reserve a bounded immutable operation and its metadata. Commit the intent
   before writing the original. A prepared intent is explicitly incomplete and
   is never returned as an available original.
2. Under `BEGIN IMMEDIATE`, insert the bounded original with 16 KiB BLOB writes
   (or verify the already retained full version), verify its key/length/digest,
   and publish the operation reference plus committed timestamp. **The second
   SQLite COMMIT is the publication boundary and commit unit**: original plus
   ready reference, required metadata and accounting are consistent together.

Schema creation is transactional. An interruption during bootstrap can leave an
uninitialized database; the next authorized write initializes it. Reads refuse
an unsupported/uninitialized store. SQLite rollback recovery discards incomplete
publication changes; previously committed operations remain readable.

| Observed state | Behavior |
| --- | --- |
| No committed intent | `missing`; no supported claim that an operation began |
| Durable intent, no committed reference | `incomplete`; original unavailable, reservation retained |
| Valid committed reference and original | `committed`; readable with fresh authority |
| Same operation with changed immutable snapshot/content | `conflict`; no overwrite |
| Publication acknowledgement lost | `commit_uncertain`; explicitly reconcile with `status`/`get` under current authority |
| Missing or corrupt committed original | distinct `missing_original` / `corrupt_original`; fail closed, no reconstruction/substitution |
| Wrong requested source/version | `conflict`; never return a different version |
| Expired content | `expired`; unavailable until authorized cleanup |

`status` verifies committed bytes rather than trusting a readiness flag.
Identical programmatic `put` retries resume a matching incomplete intent or
verify/return its existing logical commit. Different operation identities can
reference the same original without a duplicate BLOB. The CLI refuses incomplete
operations rather than inventing their old capture/authority snapshot; explicitly
delete the incomplete operation before starting a new capture with a new identity.
None of these storage operations resumes, retries or rewrites analytical Attempts.
Idempotency/collision detection covers retained intents and committed operations.
Authorized deletion removes the protected operation identity too; callers must
not reuse deleted identities. There is no perpetual tombstone or audit-ID promise.

Tests terminate actual writing interpreters with `os._exit` at schema, intent,
byte-write, pre-reference, immediately pre-COMMIT and post-COMMIT boundaries.
This bypasses Python rollback/finalizers and exercises actual SQLite hot journals.
Other cases raise IO failures and cause actual SQLite `SQLITE_FULL` by limiting
available pages. A native COMMIT-lock-failure test temporarily disables early
cache spilling for its small transaction so a real SQLite reader lock prevents
COMMIT itself, instead of causing an earlier spill failure. Normal-profile
spill/interruption and writer-lock cases retain the configured cache behavior.
A failure during publication COMMIT is conservatively uncertain;
reconciliation determines what was committed. No acknowledgement means no
assumption of either complete success or safe blind analytical replay.

## Limits, retention and cleanup

| Resource | Explicit local ceiling |
| --- | --- |
| Original | 65,536 bytes per full version |
| Metadata | 16,384 canonical encoded bytes per operation |
| Operations, including incomplete/expired | 100 |
| Reserved original plus metadata | 4 MiB, conservatively charging original bytes per capture even when physically shared |
| Database | 4,096 × 4,096-byte pages = 16 MiB |
| Rollback journal | SQLite bounded by dirty database pages plus headers; budget 17 MiB in addition to the database, **33 MiB combined** for this single-writer profile |
| BLOB write chunk | 16 KiB; at most one original publication in flight |
| Readable retention | Seven days from recorded local capture time |

Reservations include incomplete work and are recalculated from durable rows on
every write; restart cannot reset quota. Expired operations still count. Refuse
before storing over-limit objects/metadata or admitting another reservation.
Disk-full cannot publish an incomplete original. A pre-write failure may leave
no intent; an intent committed before exhaustion remains attributable/incomplete.
SQLite's database page ceiling also bounds retained free pages. Filesystem block
allocation, filesystem journals, snapshots and OS caches are outside logical
quota measurements; the journal budget is not a filesystem-wide disk reservation.

Retention policy is operator-driven: delete operations by their seven-day expiry,
or earlier if current policy requires; remove incomplete intents when abandoning
their immutable capture. There is **no background cleanup**. Expiry enforces read
denial, not autonomous physical removal. An unattended installation may retain
expired bytes until the operator performs cleanup; it cannot claim compliance
with an automatic physical erasure deadline. Explicit deletion is allowed for
expired/incomplete operations and removes their protected active metadata too.
The last reference releases the logical original; another permitted capture is
not deleted by removing one reference. No permanent tombstone/audit copy is made.

SQLite rollback journals and free pages can contain old data. Normal completed
transactions remove their active journal; interrupted journals are reconciled on
the next database open. No WAL, second object directory, export, background copy
or application backup is created. Physical-media remanence, filesystem snapshots,
outside copies, secure deletion and production backup compliance are not covered.

## Offline demonstration

Provision the unchanged locked dependencies once (`uv sync --locked`). All
following commands work offline; for read-only homes set
`UV_CACHE_DIR="$PWD/work/uv-cache"`. Use a fresh store directory/operation.

```sh
uv run --locked --offline open-intelligence persist-lei --actor YOUR_LOCAL_OPERATOR --store work/originals --storage-operation gleif-2021-example-1
```

The writing process has exited. Start genuinely independent reading processes:

```sh
uv run --locked --offline open-intelligence read-stored-lei --actor YOUR_LOCAL_OPERATOR --store work/originals --storage-operation gleif-2021-example-1
uv run --locked --offline open-intelligence read-stored-lei --actor YOUR_LOCAL_OPERATOR --store work/originals --storage-operation gleif-2021-example-1 --json
uv run --locked --offline open-intelligence read-stored-lei --actor YOUR_LOCAL_OPERATOR --store work/originals --storage-operation gleif-2021-example-1 --deny-storage-read
```

The authorized Run fulfills all six selected records; semantic support remains
unassessed. The negative harness demonstration exits **2**, prints only
`Storage refused: denied` to stderr, and discloses no source or metadata.

```sh
uv run --locked --offline open-intelligence delete-stored-lei --actor YOUR_LOCAL_OPERATOR --store work/originals --storage-operation gleif-2021-example-1
uv run --locked --offline pytest -q
uv build --offline
bash scripts/check_installed_package.sh
```

## Acceptance evidence

Test names below refer to `tests/test_persistence.py`; existing MVP1-01–07 tests
remain present. Parameterized cases exercise real database operations.

| AC | Status | Evidence |
| --- | --- | --- |
| 01 baseline | PARTIAL | Exact merged commits verified; ADR-058–061 remain Proposed; owner explicitly authorized proceeding with this discrepancy |
| 02 persistence | PASS | `test_true_process_write_restart_read_and_denial`, genuine CLI subprocess test |
| 03 integrity | PASS | corrupt/missing original matrix, wrong requested version, damaged metadata/unsupported format; CLI no-fallback check |
| 04 publication | PASS | abrupt interruption matrix; incomplete intents never readable |
| 05 restart | PASS | fresh interpreter/journal recovery and committed original retrieval |
| 06 interruption | PASS | schema, intent, BLOB chunk, reference, pre-COMMIT, post-COMMIT; IO and actual SQLite-full cases |
| 07 idempotency | PASS | matching retries, lost acknowledgement, immutable operation conflict and single-BLOB/two-capture tests |
| 08 authorization | PASS | denied independent reader, current grant/purpose/component/restriction/retention checks, stored restrictions and no serialized grants |
| 09 semantics | PASS | existing regression suite; fixed CLI uses existing runner, Core, references and consumer contracts |
| 10 limits | PASS | original/metadata/operation/reservation limits, incomplete reservations and actual SQLite-full rollback; physical assumptions bounded above |
| 11 offline | PASS | no service/model calls; offline tests and installed-package demonstrations |
| 12 scope | PASS | only fixed local XML original storage; no excluded infrastructure or modalities |
| 13 maintainability | PASS | review below; one mechanism, shared existing models/hash/encoder |
| 14 packaging | PASS | existing CLI checks, wheel/sdist and fresh outside-checkout offline installed-package checks, extended with persistence commands |

PASS entries describe the tested profile, not power-loss guarantees.

Local validation uses CPython **3.12.14**, uv **0.12.19**, SQLite **3.53.1** and
the unchanged locked `lxml==6.1.1` dependency. **Final combined offline suite:
628 passed in 136.92 seconds**, all 575 prior cases plus 53 new persistence cases.
The final focused storage suite passed 53 cases in 13.62 seconds, including the
retention-revocation cleanup correction and refusal of an unsupported journal
without modifying it. Earlier full checkpoints passed 625 and 627 cases; they
are superseded by the final 628-case result.

Also passed locally:

- Locked offline sync; dependency/packaging configuration and lock unchanged.
- Console/module/version, both six-case dataset/Pack and composition matrices,
  A/B/C, genuine LEI text/JSON and all independent persistence CLI commands.
- Offline wheel/sdist builds; fresh installations of both distributions in
  outside-checkout working directories, with all previous checks plus independent
  persistence write/read, denied read and explicit cleanup.
- Distribution inventories exclude `work/`, caches and virtual environments;
  all six packaged LEI assets remain byte-exact in both distributions.
- `git diff --check`, shell syntax and Python compilation. AST comparison of all
  existing production/test files confirms only the CLI function and operation
  enum changed; existing test functions, Core admission, runner, XML processor,
  LEI semantics, schemas/assets and architecture files remain unchanged.

GitHub implementation CI **passed** for commit
`25c31e07e1854c001a742e6a247d1e5c596f33bc`:
[run 40015234739](https://github.com/many4one/open-intelligence/actions/runs/40015234739),
job `120625494536`. Every step passed: complete offline suite, existing/genuine
CLI checks, independent persistent-original processes, both matrices, A/B/C,
distribution builds and both fresh offline installed-package checks. Final
report-only follow-up head/check evidence is maintained in
[Draft PR #21](https://github.com/many4one/open-intelligence/pull/21).
Successful CI does not establish untested durability.

## Maintainability review and complexity

The prior baseline contains no persistent original store. The implementation adds
one cohesive storage module and one fixed LEI application integration module,
plus a dedicated test module. The only new data wrapper is `PersistedOriginal`,
which combines the existing `CapturedSource` with descriptive metadata. There
are no new protocols, interfaces, factories, scheduler, parser, general importer,
permission service or duplicate Runtime models. Authorization uses the existing
grant method and restriction model; hashing/canonical encoding use the existing
helpers. SQLite error translation is centralized into safe attributable codes.

Repeated full-byte checks at capture, publication and retrieval are intentional
independent integrity boundaries. Metadata checksums protect historical context;
they do not authenticate it against a malicious OS owner. Durable intent and
publication are separate transactions because observed incomplete operations and
crash-stable quota reservations are required. The existing SQLite journal handles
byte-write rollback; no competing custom staging/recovery engine is introduced.
Two table roles avoid duplicate original BLOBs while retaining independent
operation/capture context. Conservative per-capture reservation deliberately
overcounts shared content to keep accounting small and safe.

Reviewed for duplicate serialization/hashing, wrappers, generic abstractions,
exception layers, authority models, metadata repetition and module fragmentation.
The added complexity serves the demonstrated boundaries above; no extensibility
framework or arbitrary line target is used. Baseline: **3,883 production Python
lines in 28 files**, **3,347 test Python lines in eight files**, 575 test cases.
New modules: **293 storage lines**, **84 fixed application-path lines**, and
**447 test lines / 53 additional cases**. Existing CLI/enum changes add 39 net
Python lines: total production growth **416 lines (10.7%)**, tests **13.4%**.
These are physical-line comparisons, not quality scores. Nine changed files:
the two new production modules, CLI, foundation operation enum, dedicated tests,
README, this report, CI workflow and installed-package check script.

## Failure model, remaining risks and exclusions

Supported evidence: normal independent process exit, abrupt process death at
tested SQL/BLOB publication boundaries, ordinary write/space/locking failures,
lost acknowledgement and missing/modified original data on one local SQLite
filesystem. `synchronous=FULL` and SQLite transactions are used as actual durable
operations; tests are still **not** proof of power-loss behavior.

Untested assumptions include OS/kernel failure, torn device writes, faulty
flush/locking implementations, controller caches, network filesystems, directory
entry loss, whole-disk loss and restoration from external snapshots. No general
power-loss, disaster-recovery, production backup, arbitrary OS/filesystem,
concurrent-writer or privileged-attacker guarantee is claimed. SQLite corruption
is refused; there is no salvage engine. CLI analysis still requires the supported
current package and pinned dependencies. Historical capture context can remain
readable while complete analytical history is unavailable.

No cloud/object service, network database, hosted identity/tenancy, generic
backend adapter, PDF/OCR/media processing, graph/vector/search, automatic LEI
matching, background queues, external GLEIF acquisition, AI model, Runtime
scheduler, general export/import or backup platform was implemented.
**MVP1-09 was not started. Stop at the Draft PR for owner review.**
