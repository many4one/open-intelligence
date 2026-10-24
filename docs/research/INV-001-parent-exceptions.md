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

The existing [probe](../../scripts/inv001_acquisition.py) adds only
`--parent-exceptions`, selecting those four fixed HTTPS URLs. It reuses capture,
timeouts, 65,536-byte body limit, two-second intervals, strict JSON, allowlisted
HTTP metadata, original-byte hashing and independent partial-result checkpoints.
No SEC request/secret, entity refresh, retries, redirects, arbitrary URL or linked
resource fetch is added. Format success leaves exception semantics and identity
unassessed until offline review. Null/error responses cannot establish absence.

The existing [Actions workflow](../../.github/workflows/inv001-acquisition.yml)
supports manual selection and one specifically named same-repository research
branch's PR events. The PR profile has no injected SEC secret; token permissions
remain `contents: read`. Paths restrict automatic acquisition to probe/workflow
changes, so later evidence/document commits do not repeat the requests. Pinned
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

**Pending runner execution.** No exception response, reason, parent relationship,
new identity bridge or v0.4 reference is claimed at this preparation checkpoint.
The acquisition ledger and this report will record actual outcomes after the run.
Matching hashes establish byte consistency, not publisher authenticity or factual
truth. Accounting-consolidation reporting is distinct from ownership, beneficial
ownership and operational control; missing responses cannot establish no parent.

Focused synthetic checks: **36 passed in 0.11 seconds**; these test original
failure behavior, exact-byte handoff, forbidden paths, JSON errors, HTTP failures
and the four-request/no-SEC boundary, not live GLEIF availability. Locked existing
dependencies were installed into the isolated worktree; no dependency changed.

## IDD observations

The cycle uses v0.3's missing exception evidence as its predeclared comparison
basis. Human effort, agent active runtime, review/rework effort and recording
overhead are not measured. Start/end date: 24 October 2026 (Europe/Berlin).
Source-checking wall times will be actual capture observations, not effort.
Author/source inspection is independent of application output, not independent
human review. No application Run, precision/recall or non-developer review exists.

Reuse is the existing bounded probe, strict JSON hooks, digest and workflow;
changes are research tooling/tests only, with no `src/`, architecture, dependency
or historical-reference modifications. Observed setup failures: direct Python
had no pytest; uv's default cache was read-only. The existing lock was installed
with a workspace cache and focused tests then passed. A fetch of PR #27's deleted
branch failed; current main supplied the verified merged baseline. No source
substitution or change to network policy was used.

H1–H7 remain inconclusive: this cycle can improve source traceability and record
actual reuse, but no method efficiency, business truth, application usefulness,
reader comprehension or later maintenance effect is established. Missing
official identifiers may still leave both candidates unresolved after acquisition.
