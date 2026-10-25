# INV-001-F2 — Second SEC-reported corporate role

Author: Codex; 24 October 2026, Europe/Berlin. This is an implementation and
self-evaluation record, not independent human review or verification of business
truth. The task owner explicitly authorized this separate F2 implementation and
Draft PR, with no merge or ADR changes.

## Question, baseline and smallest gap

Can the unchanged Rumble Schedule 13D support two separately checkable, dated
corporate-role assertions through the existing production execution path?
The intended useful outcome is F1 plus F2, each with exact original Evidence and
visible limitations. Comparison basis was the complete frozen
[v0.3 reference](../investigations/INV-001-reference-v0.3.md) and its
[evidence manifest](../investigations/INV-001-evidence-manifest-v0.3.json), read
with the complete original before implementation. The reference predates these
application outputs; Codex authored it independently of extraction, without an
independent human reviewer.

Baseline is current `main` at `30a445d215720e000b003dd2caa3b5e40287e0c2`.
GitHub metadata verified PR #30 merged at 19:15:43 and PR #31 at 19:33:02,
24 October 2026 Europe/Berlin. Their merge commits are `1dc79a6…` and
`30a445d…`, respectively. PR #31 is proposed strategy, not an accepted ADR.
The local checkout initially predated them. An isolated feature worktree was
created at the verified main commit; all downloaded Git blob/tree/commit hashes
were checked. Initial sandbox transport and dependency acquisition failed;
explicit per-command network capability subsequently allowed ordinary Git fetch
and locked dependency installation. No network policy or original was changed.

Read root `AGENTS.md`, the IDD method/study, investigation, developer guide,
architecture/ADR applicability index, relevant accepted decisions, F1 production,
tests, initial execution and adversarial remediation. The accepted boundaries
remain: domain interpretation outside Core (ADR-001/002), mandatory Provenance
(016), bounded resources (015), immutable mandate (024), effective contracts
(030), current purpose/operation authority and restrictions (035/036/040), scoped
evaluation (049–051), and original/storage/recovery limits (057–061). No actual
ADR contradiction was identified; no ADR was changed or accepted.

The existing F1 interpreter requires a matching affirmative occupation clause.
F2 has no such occupation clause: it has a second corporate signature and joint
reporting-person context. Reapplying F1's occupation grammar would be incorrect.
The smallest change is an explicitly selected `first-two` mode in the same SEC
profile, leaving default `first` behavior available. No general SEC framework,
new runtime module, dependency, database, model, crawler or agent was added.

## Implemented contract and security boundaries

`analyze-sec --role-scope first-two` requires exactly three reporting persons and
three signatures in corresponding order: two corporate reporters and their
common signer's individual reporting/signature entry. Names and distinct valid
CIK fields must agree within the source. F1 retains its original occupation rule
and filer-identity check. The second corporate and individual signature envelopes
reject extra fields, attributes, comments, mixed qualifications and duplicate
structures. All three signatures must name the same signer and signature date;
F1's existing event/signature equality restriction remains explicit.

The new Item 2 rule accepts only the complete joint-filing sentence followed by
the bounded Schedule A information sentence shown in this original. All names
in those templates come from the actual parsed reporters. Arbitrary prose,
negation, withdrawal and qualifications in this context are unsupported. Schedule
A is not loaded or treated as corroboration. The second title grammar is exactly
`Name: <source-derived signer>, Title: Sole Administrator`. This is an explicit
supported designation, not a reference-provided answer or an equivalence rule.
The extracted title supplies the retained role value; alternative second-role
designations, even potentially valid ones, are refused. Different names/entities
and consistently changed dates are tested, including UTF-8 and relocated bytes.

This is deliberately narrow. It does not understand arbitrary signatures or
all contradictions elsewhere in a filing. It refuses unsupported material in the
selected context rather than asserting complete semantic verification.

The selected scope, profile and actual Python/lxml/libxml2/Expat configuration
are frozen in the Run definition. Both proposals are recomputed against captured
bytes and checked for exact count/order/identity, value, assertion, Evidence role,
quotation, source version, range, producer and limitations before admission. Each
proposal then receives an independent Core admission decision. Core performs
structural/reference/authority checks, not independent semantic interpretation.
The Runtime repeats the same bounded interpreter; that repetition is not a second
semantic implementation or independent corroboration.

The existing consumer contract permits only distinct source versions in a
multi-Claim input. It was preserved: each role is checked separately as one input
against the same original. Presentation adds no combined inference. `first-two`
has a separate purpose, `inspect first two dated reported roles in a local SEC
Schedule 13D`. F1-only grants/restrictions and stored F1 purpose cannot silently
expand into that scope. Fresh broad grants cannot remove retained restrictions.
Source content and stored metadata grant no authority. The CLI still uses an
explicit, caller-owned single-user local harness, not authenticated production
Host policy or a multi-user revocation service.

All original parsing, mapping, timer, capture, output/history budgets and storage
consistency guarantees are reused. Limits remain 16 KiB input/expanded text,
depth 16, 512 elements, 128 KiB mapping, five seconds, one extraction/adapter,
no retries, 16 KiB total proposal batch and the existing 1 MiB Run history ceiling.
No resource limit was increased. The native parser remains in process; Python
audit hooks and cooperative bounds do not prove hostile native-code isolation.

## Actual production execution and independent comparison

Application commit: `6e6e301556fd02cb6476e1756edde767ecc1473c`.
Later changes add validation/recording/documentation, not production behavior.
The [execution freeze](inv-001-02-execution/freeze.json) preceded all nine measured
processes. [Raw stdout, comparison and reproduction](inv-001-02-execution/README.md)
record the original, fresh process and seven other checks. Production receives
only original bytes, caller-bound integrity/source identity, selected scope and
explicit authority/storage options. The existing audit guard refuses network
and every repository document read except the selected original; recovery refuses
all repository document reads. Reference comparison occurs externally after all
workers finish; no reference finding or evaluator is application input.

Source: Rumble Inc. Schedule 13D, accession `0001104659-25-010616`,
[original SEC URL](https://www.sec.gov/Archives/edgar/data/1830081/000110465925010616/primary_doc.xml).
The committed `SEC.body` is exactly **14,450 bytes**, SHA-256
`8da12be8c382e595528d2ed2de6df49b5c2510b73a96718af1699a939dc8f24f`.
The unchanged acquisition manifest records Actions run `40092029686`, attempt 1,
HTTP 200 and acquisition at 13:58:59.853916–13:59:00.011999 Europe/Berlin.
Its digest is `3a78e00cef02cbd3f1e555276b9e4dd88b6329eb6eddb94b8726b59c9fe347e4`.
This is reuse of the captured original, not a fresh SEC request. Capture equality
proves neither publisher authenticity nor business truth. Task-scoped use does
not establish unrestricted third-party relicensing rights.

Actual original Run: `run-f2de76de-8b76-44e6-922a-04a536e1a994`, started
20:48:34.825090 Europe/Berlin, 24 October 2026. Its extraction Attempt is
`run-f2de76de-8b76-44e6-922a-04a536e1a994/extract/attempt-1`; independent Core
admission Attempt is the same Run's `admit/attempt-1`. Distinct proposal IDs end
in `/role/1` and `/role/2`. Both Core decisions have no refusal reasons and retain
`semantic_assessment=not-performed`, `human_review=not-performed`.

| Actual finding | Exact original primary Evidence | Exact role-text bytes |
| --- | --- | --- |
| In a signature dated February 7, 2025, Giancarlo Devasini was reported as President of Tether Holdings, S.A. de C.V. | `[13351,13697)` | `[13560,13602)` — `Name: Giancarlo Devasini, Title: President` |
| In a signature dated February 7, 2025, Giancarlo Devasini was reported as Sole Administrator of Tether Investments, S.A. de C.V. | `[13704,14062)` | `[13916,13967)` — `Name: Giancarlo Devasini, Title: Sole Administrator` |

Ranges are zero-based, half-open original byte offsets. Complete exact signature
quotations and their hashes are in raw stdout and the comparison. F1 records
occupation node `[6045,6689)`; F2 records joint-reporting node `[5331,5720)`.
They contain v0.3's text-only contexts `[6059,6674)` and `[5349,5701)` respectively.
Those contextual nodes constrain interpretation; each primary supporting Evidence
is the corresponding corporate signature, including entity/signer/title/date.
The date is explicitly a **signature date**, not an SEC publication timestamp.

The original produced **2 Claims, 2/2 matched in-scope reference findings, 0 missed
in-scope findings and 0 unsupported additional Claims**. F3 is explicitly outside
this increment, not a missed F1/F2 target. These counts concern two selected
source assertions, not all assertions in the document or a population accuracy
measure. Independently corroborated business facts: **0**.

Original wall time was **0.476155 s**, child peak RSS **25,444 KiB**, Runtime work
**0.182650 s**, retained Run representation **114,851 bytes**. Recovery was
**0.486515 s**, **25,212 KiB**, Runtime **0.179039 s**, retained **115,036 bytes**.
Each processed 14,450 bytes in one extraction/adapter invocation, with zero
network/API/model/paid calls. Concurrent validation/process startup affects wall
measurements; this pair is not a performance benchmark.

Fresh process Run `run-28b6a60a-6495-435b-bf24-4ec3a816a2f1` references the
original Run and reproduces both role values and primary quotations under fresh
current grants. No repository document was opened. Only original bytes and
descriptive capture metadata persist; historical Runs/Claims are not restored.
Restricted fresh-process recovery is additionally tested: READ/PERSIST-only
originals refuse preflight before Core admission, despite fresh broad grants.

## Validation, failures and rework

The focused suite adds **81 F2 cases**; all original **73 F1 cases** remain.
Against baseline production, all 81 new cases fail because the baseline lacks the
`role_scope` API/CLI selection. This demonstrates missing F2 capability; the negative
bodies do not execute there, so these are not 81 demonstrated baseline security
vulnerabilities. [Baseline failure output](inv-001-02-execution/baseline-new-tests.txt)
and final focused/full/build/install logs are retained.

The first F2 test pass had four incorrect test expectations: three guessed
existing refusal messages and one used a nonexistent JSON artifact field. An
expanded direct-Core check likewise expected a version-availability error, while
current authorization correctly refused the forged version earlier. Expectations
were corrected to assert the actual reason and zero Claims, rather than counting
an arbitrary exception as success. No production defense was weakened.

Self-review found that the initial draft reused F1's singular purpose. It was
corrected to a separate two-role purpose and tests now reject F1-only grants,
restrictions and stored-original scope expansion. A preliminary full run was
intentionally interrupted after 533 passing cases (138.05 s) to make this change;
it is not counted as a completed suite. The final full suite and installed
checks are recorded below. Active corrective effort was not measured.

Focused cases cover exact unchanged F1/F2, source-derived UTF-8/changed dates,
incorrect signer/entity/role, negation/qualification/withdrawal/void envelopes,
duplicate/ambiguous signatures, CIK/type/context mismatches, altered dates,
forged Evidence roles/quotations/locations/versions, extra/missing/duplicate/reordered
proposals, direct independent Core refusals, missing/changed/corrupt originals,
unauthorized/revoked use and disclosure, retained restrictions, fresh-process
recovery, immutable scope, cancellation/budgets and malformed/active XML.
Rebound mutations use their actual new digest/length so extraction refusals do
not merely rest on old-pin mismatch. Negative checks assert attributable reasons
and zero admitted Claims, or zero admission calls on preflight refusal.
Permitted setup Claims remain historical when later restrictions block reuse.

Final validation: **154 focused tests passed in 8.83 s; 818 complete-suite tests
passed in 174.41 s**. Offline wheel/sdist builds and installed-package checks
passed, including two-role SEC execution in both distributions. Exact logs and
commands are linked in the execution record.
No dependency or lockfile, accepted ADR, historical source/reference, F1 execution
artifact or architecture boundary changed. The exact changed-file inventory is
[changed-files.txt](inv-001-02-execution/changed-files.txt).

## IDD observations and limitations

Stage B implementation/testing occurred on 24 October 2026, Europe/Berlin.
Publication resumed on 25 October after an interrupted connector upload and
environment restart; that waiting interval is not measured development effort. Full human effort,
active agent runtime, complete task wall duration, review/rework effort and
recording overhead: **not measured**. Test durations and individual child
wall/CPU/RSS are actual measurements, not substitutes for development effort.
Serving model/build identity is unknown; no delegated agents or application AI.

Production remains 32 Python modules and grows from 4,938 to 5,052 physical
lines (**+114**); tests grow from 11/4,482 to 12/4,901 (**+419**), counting tracked
`.py` files with `splitlines()`, including blanks/comments. Only three production
files change. The installed-package script adds a real two-role execution/count
check for both wheel and sdist. Existing capture, secure XML mapping, Runtime,
Core, grants/restrictions, Evidence/Provenance, presentation and original store
are actually reused; no speculative adapter or cross-domain reuse is claimed.
Size is a scope proxy, not proof of maintainability or quality.

The observed gain is a second reader-checkable source assertion without generic
Core/storage expansion (H2/H4). Purpose rework, incorrect test assumptions and
an interrupted preliminary suite are contrary reliability/efficiency observations
(H1/H3), retained rather than hidden. H5 reader comprehension and independent
human usefulness remain unmeasured; H6 cross-investigation reuse and future
maintenance cost are unknown. H7 is constrained by one selected filing, strict
rejection of valid alternative forms, earlier architecture/reuse, the same
assistant developing/evaluating, and missing independent reviewers. No causal
IDD advantage or superiority over other methodologies is established.

There is no full SEC XSD validation, general semantic/conflict assessment,
Schedule A review, role-power/tenure/current-position verification, independent
business corroboration, SEC/GLEIF resolution, F3, ownership/control inference,
full analytical-history recovery, hostile native-parser isolation, distributed
durability or generalized multi-user authority. Sole Administrator is preserved
without equivalence to President, Director, owner or beneficial owner.

The next smallest increment is independent human/source review of both findings,
the new context/purpose rule and reader comprehension. Any later F3 transaction
increment requires separate bounded source/role/date/share-count requirements;
it is not implemented here. Keep this PR Draft and unmerged.
