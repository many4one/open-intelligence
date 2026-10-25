# INV-001 / cycle 01 — Source selection and reference preparation

Stage B, prospective observation under the
[IDD study](idd-methodology-study.md). Date: **24 October 2026 (Europe/Berlin)**.
Author: Codex. Scope: question reconciliation, candidate selection, reference
inspection and capability/gap assessment; no production implementation.

Draft PR: [#24](https://github.com/many4one/open-intelligence/pull/24), targeting
`main`; preparation commit `1c5ddd9faac21990f468538cc1281f6da0859561`.
The PR retains the final head and any subsequent review/correction commits.
PR #23 was already merged; no unmerged methodology dependency remains.

## Intended outcome and observed result

The initial intended outcome was a versioned original/reference basis for the
first investigation, plus the smallest implementation task. Source checking was
performed before any Open Intelligence output. See
[reference v0.1](../investigations/INV-001-reference-v0.1.md) and
[acceptance/gap assessment](../investigations/INV-001-capability-and-next-task.md).

**Outcome: partial.** Three authentic official-host document views/indexes were
inspected and one source recommended. Three source assertions have readable
locations and qualifications. Native bytes and direct GLEIF data could not be
captured; the reference remains provisional. The owner explicitly instructed us
to document blocked captures and finish the draft. That scope adjustment is
recorded prospectively during the cycle; it does not turn blocked checks into
passing checks or redefine the original intended outcome as achieved.

## Pinned starting baseline

Observed directly from Git at `cbcab4de144fcf0a9ac7915c47d18954f0265ced`
(merged PR #23), tree `1724e3e1339d7dd38897d05b57c29e7ee846bf63`.
Production/tests/dependencies are unchanged from the historical pre-IDD
`f9475cf2a52d2340972007b50082c40468c2d893` baseline; this was checked by Git diff.
Re-pin before the next implementation if its starting main differs.

| Measure | Value and classification |
| --- | --- |
| Production Python | **Observed:** 30 tracked `.py` files under `src/`, 4,299 physical lines, including comments/blanks. |
| Test Python | **Observed:** nine tracked `.py` files under `tests/`, 3,794 physical lines, same counting method. |
| Runtime/development/build pins | **Observed:** `lxml==6.1.1`, `pytest==8.3.5`, `uv_build==0.12.19`. No new dependencies. |
| Metadata/lock integrity | **Observed SHA-256:** `pyproject.toml`: `9d1ca4dc95bdf0c1b9375fd5da18a1688d541c5e77e75f0cad18b9fb4b43b6d5`; `uv.lock`: `15ec49702c9fec66878e91236fc06a01a8c15f1eadcdc7734635ed25cf0e7223`. |
| Historical behavioral result | **Attributed report:** [MVP1-08 acceptance evidence](../implementation/mvp1-08-local-persistence.md#acceptance-evidence) records 628 passing cases in 136.92 seconds at its recorded implementation context. Not rerun here; not SEC support. |
| INV-001 source readiness at start | No selected/versioned SEC capture or independent reference set in the definition. |
| Readiness after preparation | Three candidates; one selected version; three rendered-passage reference assertions; **0 native source captures**, **0 verified native evidence ranges**, **0 directly validated GLEIF entity records**, two unaccepted LEI leads. |
| Actual application output | No INV-001 Run/Attempt. Supported/missed/unsupported output counts and precision/recall: **not measured**. No outputs must not be represented as a completed zero-result investigation. |
| Reviewer availability | No independent reviewer or non-developer reader recruited; understanding, source-checking effort and usefulness ratings: **not measured**. |
| Changes | Production/test Python additions/deletions: **0/0**; dependency/lock changes: **0**. Documentation and a descriptive JSON manifest only. Final scope/counts are in the Draft PR diff. |

Counting recipe (read-only, replace the pinned SHA if measuring a different base):

```python
import subprocess
ref = "cbcab4de144fcf0a9ac7915c47d18954f0265ced"
for root in ("src", "tests"):
    paths = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", ref, root], text=True
    ).splitlines()
    paths = [p for p in paths if p.endswith(".py")]
    lines = sum(len(subprocess.check_output(
        ["git", "show", f"{ref}:{p}"]
    ).decode().splitlines()) for p in paths)
    print(root, len(paths), lines)
```

## Effort, failures and reuse

Start/end calendar dates: 24 October 2026, Europe/Berlin. Human active effort,
agent active runtime, total wall duration and source/research-recording overhead:
**not measured**. The task did not start with effort instrumentation. No hours
are reconstructed from commit timestamps, tool timestamps or generated text.
Agent context: Codex; exact serving model/build identifier unknown. Tools used:
GitHub connector, web search/open, local shell/Git/Python and cloud environment
status. No Open Intelligence AI/model invocation took place.

The first sandboxed Git fetch failed to reach the proxy; network-enabled command
permissions allowed the fetch. Connector file reads temporarily supplied merged
documentation; those temporary working-tree copies were replaced by the verified
fetch before task edits. Direct SEC and GLEIF HTTPS requests then failed with
proxy CONNECT 403. Several candidate index URL forms were inaccessible; canonical
index links were found and inspected. Web views were available, but native XML
and GLEIF API media handling failed. These are acquisition/tool failures, not
evidence of absent business relationships. They caused additional source checking;
rework effort was not measured.

Static inspection identified reuse opportunities in local capture/references,
Core admission, shared Runtime, presentation and original storage. **No new
application consumer exercised that reuse**, so realized reuse benefit and future
adaptation cost remain unmeasured. Comparing the index's native size with the
16 KiB component bound avoided proposing an unsupported limit increase. The
fixed GLEIF examples and API JSON are different profiles; neither can validate
the other by assertion.

## Prospective measurement plan

Before INV-001-01 starts, freeze a validated reference version (or record why it
remains blocked), refresh commit/baseline, define useful outcome F1–F3 and start
separate human/agent effort logs. A small Markdown record is sufficient. Include
acquisition, source checking, coding, review, failed attempts, rework and study
recording; record waiting/overlap separately. Missing portions stay explicit.

| Dimension | Collection and comparison |
| --- | --- |
| Efficiency / H1 | Active human minutes, available measured agent runtime, wall interval, waiting and recording overhead separately; time to the predeclared usable report. Historical effort is unknown, so no numerical efficiency improvement can currently be calculated. |
| Size/complexity / H2 | Same Git-blob line/file counts and diff additions/deletions; dependency changes; concrete duplicated paths/coupling and unnecessary abstractions found in review. Record required security complexity separately; small code alone is not quality. |
| Reliability/maintenance / H3 | Change-relevant tests with exact commit/configuration, failures, retries, corrective changes and later maintenance effort. Preserve original results when the source/profile changes; no inherited SEC verification from LEI tests. |
| Investigation quality / H4 | Per-item F1–F3 comparison: identity, type/direction, time, qualifier and exact original support. Supported/assessable output precision; matched/three reference recall; unsupported/extra/ambiguous items separately. No-run or zero-output precision is unavailable. Reference coverage is not whole-network recall. |
| Comprehension / H5 | One non-developer reader's three acceptance tasks; task outcomes, minutes, assistance, mistaken interpretations and disagreements. Developer self-review is labeled and cannot substitute for this observation. |
| Reuse / H6 | Actual reused components and required adaptations now; later source/form consumers and their correction costs. Potential reuse is not demonstrated reuse. |
| Trade-offs / H7 | Acquisition/rights blocks, reference cost, local-profile patching, unavailable reviewers and abandoned work recorded alongside successes. Include the cost of the study itself when measured. |

## Assumptions, biases and methodological observations

The selection deliberately favors a small, English, digitally structured public
filing that names the starting person. This creates accessibility, language,
format and tractability bias; SEC disclosure obligations do not describe the
whole economic network. Selecting after inspecting content risks favorable-case
selection. The three-item set is bounded and hand-selected, not exhaustive.

The same agent selected the source, authored references and assesses its own
method; confirmation and reference-author bias remain. No application output was
available to copy, but that independence does not provide independent human
review. Web caching and blocked originals limit source assurance. LEI coverage,
name/jurisdiction ambiguity, accounting-parent semantics, changing legal entities
and the 2025/2026 temporal mismatch can bias enrichment or produce false absence.

The pre-IDD architecture provides the reusable foundations; their existence
cannot be credited to this cycle. Task difficulty, developer familiarity, AI/tool
changes, source rights/availability, environment policy and documentation overhead
confound later comparisons. No controlled comparator or causal claim exists.

The cycle exposed a concrete distinction between rendered passage support,
original-byte evidence, source truth and GLEIF identity verification before coding.
It also produced a smaller proposed change than a general importer. These are
process observations consistent with H2/H4, **not evidence of efficiency gains,
maintainability improvement or IDD superiority**. The inability to complete
captures is contrary to the full intended preparation outcome and illustrates
H7's source/tool dependence. Useful application results, reviewer comprehension,
maintenance effects and relative method effectiveness remain unmeasured.

Retain this unsuccessful validation portion in later comparisons. Corrections,
changed criteria and reference disputes need dated, attributable new versions.
The next practical action is to complete blocked original/GLEIF validation;
the next proposed implementation is INV-001-01, only on explicit authorization.

## Preparation verification

- Markdown link check: **105 documents, 1,236 relative links, 82 anchors;
  zero missing targets/anchors**. This checks repository navigation, not live
  availability or original-byte evidence.
- JSON syntax and manifest consistency passed: missing capture values are null,
  F1–F3 are rendered-only, GLEIF matches remain unresolved, no Run is asserted.
- `git diff --check` passed. Changed-file scope is six documentation/reference
  files: README, the existing investigation, the new reference, evidence
  manifest, capability/next-task assessment and this observation record.
- Production code, tests, dependencies/lockfile, accepted ADRs, methodology
  protocol and historical implementation reports are unchanged. Behavioral tests
  were not added or rerun for this documentation-only cycle.
- External verification is limited to the explicit source/index/terms checks
  and failed acquisition attempts in the reference's access log. Original bytes,
  GLEIF records, actual extraction and non-developer review remain unverified.
