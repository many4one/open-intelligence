# INV-001 / cycle 02 — Reference validation v0.2

Stage B under the [IDD study](idd-methodology-study.md); author Codex.
Start/end calendar date: **24 October 2026 (Europe/Berlin)**. This is a
research/reference-validation cycle, not INV-001-01 implementation.

## Question, intended outcome and comparison basis

Can the selected Rumble Schedule 13D original and G1/G2 official data establish
an independently reproducible reference before implementation? The user asked
to finish native acquisition, safe XML inspection, exact F1–F3 byte evidence and
official GLEIF identity/relationship/exception checks. The intended useful
outcome was a validated v0.2; blocked checks must remain blocked rather than be
redefined as success. Comparison basis:
[v0.1](../investigations/INV-001-reference-v0.1.md), its
[manifest](../investigations/INV-001-evidence-manifest-v0.1.json) and unchanged
[cycle 01](INV-001-cycle-01.md). No system output was inspected or produced.

**Outcome: incomplete validation, documented and frozen as provisional v0.2.**
Three direct acquisitions were denied at the proxy. Separately readable SEC
index/rendered passages were rechecked, but no native evidence or official
GLEIF record could be validated. The original intended source-readiness outcome
was not achieved. The task explicitly permits blocked/unresolved dispositions;
that reporting allowance does not make the reference execution-ready.

## Context and observed checks

Starting latest `main`: `a12298354547127756abb997d195ad78dd76389f`, tree
`9dcb0e4e57f052ee5295a8d993c4379329369e93`, confirmed merged
[PR #24](https://github.com/many4one/open-intelligence/pull/24).
Branch: `docs/inv-001-reference-v0.2`. The resulting Draft PR identifies the
final commit and changed-file list; this research record remains attributable
through that Git history. No open PRs were returned before edits.

The checkout initially predates #24. GitHub connector reads established the
current remote baseline. Sandboxed Git fetch first failed to connect to the
configured proxy; the supported network-enabled command then fetched main
through that proxy. No branch/unmerged work was overwritten. Existing policies,
proxy/TLS settings and destination restrictions were preserved.

| Observation | Actual result and boundary |
| --- | --- |
| SEC original acquisition | 1 failed attempt, CONNECT 403/curl 56; 0 source captures. No encoding, safe XML structure validation or native range resolution possible. |
| GLEIF acquisition | 2 failed official entity-endpoint attempts, one each for G1/G2. No response count/pagination, parent or exception records; no negative search result. |
| Independently feasible attribution | SEC official-host index and rendered view read through web tool, with cache limitations; F1–F3 checked in named sections/signature blocks. |
| Native evidence | 0/3 F1–F3 byte locations verified. All mandatory original capture metadata remains null; the 14,450-byte size is still an index value. |
| GLEIF identity | 0 confirmed, 0 rejected, 2 unresolved candidates; local checksums pass, without official assignment or identity confirmation. |
| Application output | No Run/Attempt, source admission or extraction. Supported/missed/unsupported output counts, precision and recall are **not measured**, not zero-result success. |
| Human review | Independent expert/non-developer review unperformed; understanding, errors, assistance, usefulness ratings and review effort **not measured**. Codex's self-review does not replace it. |

Details, exact dates, source qualifications and failures are in
[reference v0.2](../investigations/INV-001-reference-v0.2.md), the
[acquisition record](../investigations/INV-001-acquisition-v0.2.md),
[GLEIF validation record](../investigations/INV-001-gleif-validation-v0.2.md)
and [manifest](../investigations/INV-001-evidence-manifest-v0.2.json).

## Effort, changes, reuse and rework

Human active time, agent active runtime, full task wall duration, source-checking
effort, review/rework effort and research/documentation overhead: **not measured**.
No active-effort instrumentation began with the task. Exact request start/end
timestamps and curl durations are available for the three failed acquisitions;
they measure bounded network attempts only, not the whole task or active agent
work. Missing measurements are not zero and are not reconstructed from commits.

Agent context: Codex, exact serving model/build unknown. Tools: GitHub connector,
cloud-environment runtime skill/status, web open, curl, shell/Git and standard
library Python for research metadata, checksums and documentation checks.
Scratch scripts are ignored under `work/`; no script is an application component.
No delegated agents, application LLM processing or dependency installation occurred.

Production/test Python additions/deletions: **0/0**; dependencies/lock changes:
**0**. Accepted ADRs, v0.1 reference/manifest, cycle 01, implementation reports
and existing tests remain unchanged. The current capability assessment and
study/investigation navigation link to this cycle. The 30 production Python
files/4,299 physical lines and nine test Python files/3,794 lines remain the
baseline, counted from the starting Git blobs including comments/blanks.

Static inspection reconfirmed the 16 KiB UTF-8 capture component and fixed LEI
example profile. No runtime component was adapted or exercised for SEC/GLEIF
data; realized reuse, new consumer usefulness and future maintenance cost remain
unmeasured. No new parser, downloader, source profile or storage mechanism was
introduced. No inherited SEC verification is claimed from historical tests.

Failures/rework: stale checkout/proxy connection required baseline retrieval;
direct source acquisition was denied three times; missing records prevented
identity and parent/exception validation. Documentation/checking effort is
unmeasured. No retries after destination denials, workaround implementation or
source substitution occurred. The frozen record creates documentation to
maintain; future observations need version/date discipline rather than updates
to the historical reference. No later maintenance outcomes are yet available.

## Methodology observations and next step

This cycle again distinguishes source attribution, original bytes, business
truth and cross-source identity before implementation. It exposes a concrete
failure to complete the intended source readiness, consistent with H7's source
and infrastructure dependence. This is methodological observation, not proof
that IDD improved quality or efficiency.

H1 effort comparisons are unavailable; H2 has no application code growth but
does not establish improved complexity; H3 reliability/maintenance effects are
unmeasured; H4 has no application output comparison; H5 lacks reader review;
H6 has no realized new consumer/reuse outcome. H7 includes failed acquisition
and additional documentation with unmeasured overhead. No hypothesis is
confirmed and no claim of superior method efficiency or quality is made.

Confounders include source restrictions, cached web views, historical/current
date differences, the small hand-selected three-item set, the same agent's
reference authorship/self-review, unavailable reviewers and reuse of pre-IDD
architecture. A second reference cycle is not independent replication or a
controlled comparison with another development method.

Useful progress is a precise stopping decision and preserved limitations:
**do not start INV-001-01** against guessed original structure or unverifiable
byte ranges. Obtain exact native XML and official GLEIF data in an authorized
environment, establish rights/record dates and the identifier bridge, complete
native checks, and issue a new attributable frozen reference. Implementation
still needs explicit authorization. Record active effort prospectively if it
is to be measured; do not backfill this cycle.

## Documentation verification

- Markdown: **109 documents, 1,269 relative links and 85 anchors**, with no
  missing targets/anchors. Repository navigation only; no live availability or
  native-evidence guarantee.
- Both documentation JSON manifests parse. v0.2 consistency checks passed for
  explicit-null capture fields, blocked attempts, F1–F3 identities/dates and
  qualifiers, unresolved G1/G2 fields, record paths and no application Run.
  Retained timestamps/durations/outcomes agree with the actual curl observations.
- v0.1 reference/manifest and cycle 01 match the starting Git blobs byte for
  byte; their SHA-256/lengths are retained in the v0.2 manifest as historical
  documentation integrity values, never source-original hashes.
- `git diff --check` passed. Exactly **eight documentation/reference files**
  changed; production, tests, dependencies/lockfile and Accepted ADRs unchanged.
  The Draft PR lists each path and pins its final commit.
- Behavioral tests were not added or rerun for this documentation-only change.
  Native XML safety, original byte evidence, official GLEIF record validation
  and non-developer comprehension remain unverified; documentation checks
  cannot make them pass.
