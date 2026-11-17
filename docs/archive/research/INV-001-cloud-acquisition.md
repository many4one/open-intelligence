# INV-001 — GitHub-hosted acquisition feasibility experiment

**Live acquisition decision: BLOCKED, not PASS.** Recorded 24 October 2026
(Europe/Berlin), author: Codex. This is an enabling experiment for
[INV-001](../investigations/INV-001-tether-devasini.md), not INV-001-01.
No GitHub-hosted acquisition job has executed, and no Actions acquisition artifact
or new official source capture is claimed. Local synthetic tests establish
failure handling, not SEC/GLEIF reachability from GitHub.

## Question, baseline and independent reference

Can a GitHub-hosted Linux runner retrieve the three selected original responses,
preserve their bytes and hand off attributable partial results without a user's
computer, dedicated server or GPU? Success requires an actual manually dispatched
runner execution, accurate per-endpoint outcomes and a downloadable artifact.
Configuration and passing offline tests alone do not answer that question.

Implementation baseline pinned **before code changes**:
`a12298354547127756abb997d195ad78dd76389f` (`main`, PR #24 merge).
30 tracked Python files / 4,299 physical lines under `src/`; nine files / 3,794
lines under `tests/`. Counts use Git-tracked blobs and `splitlines()`, including
blank/comment lines. Dependencies: runtime `lxml==6.1.1`, development
`pytest==8.3.5`, build backend `uv_build==0.12.19`.

Reviewed IDD, its study, investigation, developer guide, Accepted ADR index/current
scope, local capture, Core hash/version/reference contracts, LEI XML processing,
Runtime and the MVP1-08 persistence report. Applicable ADRs include 013/015/016,
032/035/038, 047/049, 055/056 and 058–061: preserve partial work, bound resources,
attribute actual versions, respect current authority, keep original bytes and
separate integrity, source attribution, semantic support and deployment placement.
No Accepted ADR or application authority/storage boundary changes.

[Draft PR #25](https://github.com/many4one/open-intelligence/pull/25) was reviewed
at head `16131fab0296704b561cf83a7d59085efe512c26` and left untouched. Its v0.2
reference remains provisional, with no verified native byte locations.
`research/inv-001-source-data` was inspected at
`ac09d1f5d484f111c57d73c19e337e62b78b26c5`: its acquisition record explicitly
labels the SEC transcription and selected GLEIF chat extracts as unverified.
They are neither imported nor relabeled as HTTP originals by this experiment.
The [merged v0.1 reference](../investigations/INV-001-reference-v0.1.md) remains
unchanged; its index-reported SEC size of 14,450 is not a measured capture size.

## Implementation and supported checks

The manual workflow `inv001-acquisition.yml` (removed on 2026-11-17; in the Git history) selects
`ubuntu-24.04`, uses `contents: read`, disables persisted checkout credentials,
pins actions by commit, serializes experiment jobs and has a five-minute limit.
It installs the existing lockfile and runs the
[fixed-endpoint probe](../../../scripts/inv001_acquisition.py). Upload runs with
`always()` and one-day retention; an acquisition failure remains a failed job.
Downloaded documents stay under ignored `work/`, outside Git.

The probe uses curl >=8.4 with inherited proxy/CA trust and TLS verification.
It permits only HTTPS and the three task-specified URLs. No redirects, retries,
third-party proxies or linked-resource requests are made. Connection, curl-total
and subprocess limits are 10/20/25 seconds; bodies are limited to **65,536 bytes**
per source, including when no Content-Length is sent. Two seconds separate
endpoint attempts. This ceiling is an experiment limit, not a change to the
application's capture or persistence profiles. Oversized results fail visibly.

`SEC_USER_AGENT` is an operator-configured **Actions secret** containing a truthful
application/organization identity and monitored contact email. Missing or
syntactically invalid configuration blocks SEC before any request, while G1/G2
remain independent. Syntax does not establish truthfulness. No identity is
invented, printed or included in the artifact. The operator must review current
[SEC automated-access guidance](https://www.sec.gov/about/developer-resources)
and [GLEIF API documentation](https://www.gleif.org/en/lei-data/gleif-lei-look-up-api/access-the-api)
before execution; this cycle did not freshly retrieve those policy pages.
The task authorizes this bounded research handoff, not unrestricted publication
of SEC third-party filings. No software licence is applied to acquired originals.

For every endpoint the manifest records real start/end UTC timestamps and measured
wall duration, URL, observed origin status/final URL, allowlisted response headers,
content type/declared charset/content encoding, actual retained length and SHA-256,
completeness, body path, outcome, failure category, curl exit/CONNECT status and tool.
Missing observations remain null, including original metadata after a failed
CONNECT. A zero-length file, when actually produced, is measured as such; it is
not proof of an empty original. Raw stderr, request identity, credentials,
cookies and arbitrary response headers are excluded.

Transport, representation checks and semantics remain separate:

- `success/`: complete HTTP 200 bodies with the expected uncompressed media type
  and the bounded checks below. This means acquisition/format checks passed,
  not that the source's assertions are true.
- `failed/`: observed HTTP, connection, TLS, timeout or size-limit failures;
  any retained bytes are error/partial material, not verified originals.
- `unverified/`: complete responses with unexpected media/encoding, malformed or
  unsupported representation, or mismatched LEI. Their hashes identify retained
  bytes only. `BLOCKED` entries can have no body at all.

SEC checks use the already installed lxml parser with entity resolution, DTD
loading, network access and huge-tree support disabled. DTD/entity declarations
and unsupported encodings are refused; stylesheets, XInclude and schemas are not
executed or loaded. Well-formedness is distinct from schema validity. No existing
public SEC interpretation/byte-location component exists: **F1–F3 location checks
and SEC schema validation are recorded unavailable**, not implemented by guessing
the native fields. Original bytes remain separate from parser results.

GLEIF checks use stdlib JSON with duplicate-key/non-JSON-number rejection, compare
both returned record ID and attribute LEI to the requested ID, and list available
name, jurisdiction, registration, date/status fields and parent/exception links.
These are unassessed field observations. Links are never followed; absence of a
link is not absence of a parent. No SEC identity bridge, historical continuity,
parent verification or new GLEIF interpretation engine is implemented.

## Actual observations and verification

The managed coding environment reports restricted destinations, no configured
secrets/runtime identities and network-policy readiness `unknown`; that is not a
GitHub runner observation. Git fetch succeeded with the supported network-enabled
execution option. Direct `gh variable list` and `gh secret list` each received
`Forbidden` from the environment's GitHub API path. No restriction was bypassed.
This does **not** establish whether repository secrets exist or whether the linked
GitHub connector has equivalent permissions. The connector could read PR #25.

The owner supplied the intended OpenIntelligence application identity and contact
privately in the task, chose the `SEC_USER_AGENT` secret and will configure it in
repository settings. The contact is not hardcoded here. Secret configuration
has not been confirmed, and the owner instructed that SEC must not execute until
it is configured. Missing identity produces an explicit SEC BLOCKED log line and
nonzero exit status. The new workflow is absent from current `main`.
GitHub requires a `workflow_dispatch` workflow on the default branch before it
can be dispatched. The available connector has no dispatch operation, and the
CLI API path is denied. No dispatch is claimed or fabricated. The existing CI
workflow can validate this PR; it does not execute acquisition.

Verification at the draft checkpoint:

- Focused offline tests: **29 passed in 0.09 seconds** (synthetic transport and
  source-format cases only).
- Complete offline suite: **657 passed in 186.57 seconds**, including all 628
  prior cases and the 29 experiment cases. CPython 3.12.14 / uv 0.12.19 /
  curl 8.14.1 / locked lxml 6.1.1; no live requests occur in these tests.
- Python compilation, workflow YAML structure, changed-document relative links,
  sample JSON/null checks and `git diff --check`: passed. No production application, dependency, lockfile,
  Accepted ADR, historical reference or source-data branch file changes.
- Actual acquisition success rate, per-source bytes/digests, acquisition runtime,
  Actions acquisition duration/billable usage and artifact ID: **unavailable**.
  No requested endpoint was contacted from the coding environment in this cycle.

The [sample manifest](../investigations/INV-001-cloud-acquisition.sample.json)
is explicitly **illustrative, not executed**. Its nulls are not real observations.
The actual manifest is generated only by the probe and stored with that execution's
artifact. `artifact_upload_confirmed` remains null inside it: the probe cannot
claim that the later upload succeeded. Verify the upload step and artifact listing
separately. Job duration/billable usage likewise require post-run GitHub evidence.

## IDD cycle observations and next smallest step

Implementation measurement began 24 October 2026 at 13:25:27.992958 Europe/Berlin
(11:25:27.992958 UTC), after baseline review and before code changes. End date:
24 October 2026; active human effort, agent runtime, initial review effort and
research-recording overhead **not measured**. Wall timestamps are not effort.
Related PR/commit: this separate draft and its Git history; no Analysis Run,
Attempt, Pack or model result was produced. Exact model identifier: unknown.

Exact changed files:

1. `.github/workflows/inv001-acquisition.yml` — 48 workflow lines.
2. `scripts/inv001_acquisition.py` — **263 new executable Python lines**.
3. `tests/test_inv001_acquisition.py` — 160 test lines / 29 cases.
4. `docs/research/INV-001-cloud-acquisition.md` — this report/cycle note.
5. `docs/investigations/INV-001-cloud-acquisition.sample.json` — unexecuted example.
6. `docs/investigations/INV-001-tether-devasini.md` — link to this cycle.

Physical counts include comments/blanks; added/deleted existing `src/` production
lines: **0/0**. Added executable experiment lines: **263**, deleted: **0**.
Reuse: existing `core.foundation.digest` for byte identity; installed lxml,
CPython stdlib, locked environment and pinned CI setup actions. Existing local
capture, LEI-CDF validator, Runtime, authorization harness and local store were
reviewed but **not invoked outside their supported profiles**. No dependency or
package application API was added. The pinned upload-artifact action is new
workflow tooling, not an application runtime dependency.

Observed failures: initial attachment access waited for environment startup;
Git needed supported network enablement; GitHub API configuration inspection
was denied. No network workaround or reference substitution was used. Later
maintenance cost, reviewer findings and independent non-programmer review are
not measured. Retention is a one-day GitHub setting, not proof of immediate
physical erasure; authorized downloaded copies require their own cleanup.

Supported investigative outputs: none; this experiment prepares source capture.
F1–F3 matches/misses and unsupported relationship counts are **not assessed**,
because no native reference validation or investigative extraction occurred.
The unavailable reference set is not an empty verified set. Useful progress is
an inspectable bounded acquisition path with explicit failures; live usefulness
and portability across providers remain unproven.

After owner review makes the workflow available on the default branch, configure
the truthful `SEC_USER_AGENT` secret and manually dispatch this exact reviewed ref.
Inspect the independent endpoint ledger and one-day artifact, then record the
actual run ID, commit, timings and bytes without overwriting prior references.
The next useful evidence step is manual native F1–F3 review and a new attributable
reference version if acquisition succeeds. **INV-001-01 remains unauthorized.**
Do not merge this draft automatically.

H1–H7 remain inconclusive. This cycle illustrates how source/configuration access
can constrain an enabling task and how existing primitives can limit additions;
one unexecuted acquisition experiment establishes no IDD efficiency, quality or
maintainability improvement. Frozen local/LEI baselines and this network task
are unlike scopes; no causal or quantitative method comparison is claimed.
