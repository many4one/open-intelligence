# INV-001 — Four GLEIF reporting-exception responses

Author: Codex; 24 October 2026 (Europe/Berlin). Enabling evidence work only;
INV-001-01 remains unimplemented and unauthorized.

## Question and pinned starting point

Can the four exception URLs already returned by the official G1/G2 records
resolve accounting-parent reporting or either SEC-to-GLEIF identity candidate?
The intended useful result is exact captured responses and qualified validation,
including failures. Acquisition success alone cannot complete the investigation.

Baseline `main`: `4a0aac91bd101f32dadd01156638aae7b6aebe28`, the merge of
[PR #27](https://github.com/many4one/open-intelligence/pull/27). That PR is already
merged; this work uses a separate Draft PR. The frozen
[reference v0.3](../investigations/INV-001-reference-v0.3.md) and all its original
bytes remain unchanged. Its results are 3 native SEC source assertions, two
plausible unresolved identity candidates and four unacquired exception payloads.
Both original GLEIF records and the SEC original were rechecked against their
actual acquisition manifest; all three lengths/digests and format checks pass.
The four fixed URLs agree exactly with v0.3's recorded returned links.

## Bounded execution and source handoff

The existing [probe](../../../scripts/inv001_acquisition.py) adds only
`--parent-exceptions`, selecting those four fixed HTTPS URLs. It reuses capture,
timeouts, 65,536-byte body limit, two-second intervals, strict JSON, allowlisted
HTTP metadata, original-byte hashing and independent partial-result checkpoints.
No SEC request/secret, entity refresh, retries, redirects, arbitrary URL or linked
resource fetch is added. Format success leaves exception semantics and identity
unassessed until offline review. Null/error responses cannot establish absence.

The existing Actions workflow `inv001-acquisition.yml` (removed on 2026-11-17; in the Git history)
supports manual selection and one specifically named same-repository research
branch's PR opening. The PR profile has no injected SEC secret; token permissions
remain `contents: read`. Automatic acquisition is limited to PR opening, with
probe/workflow path filters; later commits do not repeat the requests. Pinned
actions, five-minute job bound and one-day artifact retention remain in place.

The connector has no dispatch tool; the workspace policy still excludes the
Actions API and platform artifact-download host. The authorized GitHub runner
performs acquisition. In addition to the ordinary artifact, only the four fixed
public response bodies and sanitized manifest have a bounded base64 handoff in
this repository's Actions logs, with lengths/digests and numbered chunks. This
allows byte-preserving retrieval through the existing GitHub log connector;
no general-purpose proxy, arbitrary file export, raw stderr, request credentials
or environment dump is introduced. Log retention follows repository settings;
the one-day artifact setting does not erase logged or committed copies.

## Actual evidence and validation checkpoint

**Actual run: 4/4 captures succeeded**, [run 40097088260](https://github.com/many4one/open-intelligence/actions/runs/40097088260),
job `120881496855`, artifact `12560884364`. The original SEC step was skipped;
the GLEIF-only step and upload succeeded. Capture lasted 8.577581703 seconds,
including intervals; billable usage and active effort are not measured.

The [new reference v0.4](../investigations/INV-001-reference-v0.4.md) and
[evidence manifest](../investigations/INV-001-evidence-manifest-v0.4.json) record
4/4 integrity/structure/category/LEI/backlink checks. G1's direct and ultimate
reasons are `NATURAL_PERSONS`; G2's are `NON_CONSOLIDATING`. All validity endpoints
and references are null. Official GLEIF format guidance was read separately via
the web tool; no formal API schema or guidance-original capture is claimed.
There are 4 verified source reports, 0 named parent/ownership edges, 0 confirmed
or rejected identity candidates and 2 plausible unresolved candidates. No new
CIK/local-registration bridge or named controller is returned. The smallest next
step is one dated official identifier/continuity bridge for H, if accessible.

The five handoff files match their emitted lengths/digests; each response also
matches the unchanged capture manifest. GitHub reports artifact size 9,770 bytes
and ZIP digest `5b9129b119ddcf0b9a9282b1b51b20f17ed516cdd00f02490c1906530997c457`;
upload/listing are confirmed, but the ZIP was not downloaded/rehashed locally.
The exact-byte handoff is a research transport, not proof of source truth.

Focused synthetic checks: **36 passed in 0.11 seconds**; these test original
failure behavior, exact-byte handoff, forbidden paths, JSON errors, HTTP failures
and the four-request/no-SEC boundary, not live GLEIF availability. Locked existing
dependencies were installed into the isolated worktree; no dependency changed.
CI on acquisition head `63c9222…` passed: **664 tests in 229.95 seconds**, plus
the existing smoke/demonstration, package-build and installed-distribution checks
([run 40097088251](https://github.com/many4one/open-intelligence/actions/runs/40097088251)).
The final follow-up changes only the PR trigger and evidence/documentation; YAML
opening-only gating, JSON/field consistency, source hashes, relative links,
changed-file scope and whitespace were checked separately.

## IDD observations

The cycle uses v0.3's missing exception evidence as its predeclared comparison
basis. Human effort, agent active runtime, review/rework effort and recording
overhead are not measured. Start/end date: 24 October 2026 (Europe/Berlin).
Recorded capture wall times are observations, not effort. The new reference and
this Draft PR's commits identify the final observations and actual code version.
Author/source inspection is independent of application output, not independent
human review. No application Run, precision/recall or non-developer review exists.

Reuse is the existing bounded probe, strict JSON hooks, digest and workflow;
changes are research tooling/tests only, with no `src/`, architecture, dependency
or historical-reference modifications. Observed setup failures: direct Python
had no pytest; uv's default cache was read-only. The existing lock was installed
with a workspace cache and focused tests then passed. A fetch of PR #27's deleted
branch failed; current main supplied the verified merged baseline. The initial
workflow allowed synchronization events; it was narrowed to PR opening for the
final update to prevent repeated captures. No source substitution or change to
network policy was used. Existing v0.3 reproduction checks still pass: 3 originals,
9 SEC evidence slices and 2 entity projections. Historical references and all
earlier original/acquisition bytes remain unchanged. Independent reviewer
feedback, reader usefulness and future maintenance cost remain unmeasured.

H1–H7 remain inconclusive: this cycle can improve source traceability and record
actual reuse, but no method efficiency, business truth, application usefulness,
reader comprehension or later maintenance effect is established. Missing
official identifiers leave both candidates unresolved after this acquisition.
Useful progress is four attributable exception observations and a justified
identity-evidence stopping point. No precision/recall or broader network coverage
score exists; the 4/4 rate describes the predeclared endpoint set only.
