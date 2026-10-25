# INV-001-F3 — A reported securities purchase

Author: Codex, 25 October 2026 (Europe/Berlin). Implementation and self-review;
**no independent human review or independent business-fact corroboration**.
Started from main `05433ed88178538c4bfa2089f0ceecc88033c5c6` with merged PR #32.
The [assessment](inv-001-03-f3-assessment.md), committed as `cd3d4ba`, precedes
production changes and output inspection. Frozen references/originals/ADRs remain
unchanged. The new feature branch and PR must stay Draft and unmerged.

## What the findings mean

| Finding | Plain-language result and why the filing supports it | What cannot be concluded |
| --- | --- | --- |
| F1 | A February 7, 2025 signature reports Giancarlo Devasini as President of Tether Holdings, S.A. de C.V. Item 2 also describes that occupation in the same filing. | Present position, tenure, share ownership or control; the second passage is not independent corroboration. |
| F2 | A separate signature on the same date reports him as Sole Administrator of Tether Investments, S.A. de C.V. The two companies and individual are joint reporting persons with matching signatures. | Legal powers, equivalence to a director in another jurisdiction, personal equity or beneficial ownership. Missing Schedule A has not been reviewed. |
| F3 | Item 3 reports that Tether Investments, S.A. de C.V., as successor in interest to Tether Investments Limited, purchased **103,333,333 Rumble Class A Common Stock shares on February 7, 2025**, pursuant to a **December 20, 2024** Transaction Agreement. | Verified completion/payment/succession, present holdings, Devasini's personal acquisition, legal/beneficial ownership, voting/investment power or economic control. |

F3's agreement party is **Tether Investments Limited**; its stated buyer is the
successor entity, CIK `0002049832`. Rumble Inc.'s issuer CIK is `0001830081`.
Item 1 reports **USD 0.0001 par value per share**. That is a security's par value,
not a price or payment amount. The exact share unit/count is retained as integer
and original display text; no floating-point conversion or percentage is added.
The filing reports cash from working capital as consideration, without a cash
amount in this paragraph. F2 plus F3 may motivate further research, but no
personal ownership/control Claim or additional relationship chain is emitted.

The SEC original is useful primary evidence of **what the reporting persons
filed**. Its official acquisition record, date and signatures make the assertion
attributable. The reporting persons are interested parties; filing status and
signatures do not independently verify their account. Capture digest equality
checks consistency, not publisher authenticity or business truth. No SEC XSD,
independent historical transaction verification or second-source review occurred.

Item 5 separately discusses beneficial holdings, voting/dispositive power and
32.6%; F3 imports none of those meanings. Item 6 says the reporting persons lack
board-designation and shareholder veto rights and describes standstill/transfer
restrictions. Its descriptions are qualified by unacquired agreements. These
qualifications are retained in the complete original and contextual references.

## Smallest production increment and its boundaries

`analyze-sec --role-scope first-two-and-purchase` selects three source assertions
through the existing five-step SEC Runtime. Default `first` and `first-two`
retain their interpretation/value/Evidence behavior. F3's profile, configuration
and purpose are separate: `inspect two dated reported roles and one reported
securities purchase in a local SEC Schedule 13D`. F1/F2-only grants, restrictions
and retained captures cannot silently authorize expansion. Historical `role_scope`
is retained as the API/CLI field name for compatibility; this new value explicitly
includes a purchase.

One new production module, `analysis/sec_purchase.py`, supplies a bounded
affirmative Item 3 grammar, exact dates, positive share quantity, supported Class A
Common Stock, issuer/name/CIK/class agreement, predecessor qualification and
context references. All output names/dates/counts/par value come from source
fields; no reference assertions or expected source hash enter production rules.
Consistently changed names, Unicode signer, dates, quantities and par values are
tested with their actual new source version and original offsets.

F3 requires the already checked F1/F2 joint-reporting structure. It accepts only a
closed XML envelope and recognized surrounding prose templates for the occupation
context and Items 4–7. These templates preserve the Item 3 transaction exception,
governance limitations and qualification by agreements; additional/changed prose,
attributes, comments, duplicates, mixed text and contradictory contexts are
refused. Relevant reported share counts must agree within this bounded profile.
This deliberately rejects valid alternative filings/forms; it is **not a general
SEC parser or complete semantic/contradiction verifier**. Other contextual numbers
are recognized as field syntax, not independently assessed financial calculations.

`sec_role.py` supplies the same bounded mapper/parser and produces the ordered
batch. `sec_profile.py` rechecks exact count/order/identity/assertion/value,
original source/range/quotation/Evidence role, processing operation, production
attribution and limitations, then separately invokes Core for each Claim. Runtime
repeats the same interpreter; that is not a second independent semantic method.
Each Claim is separately checked for consumer eligibility; no combined inference
or new consumer contract is introduced.

The existing Claim/Evidence structures are reused. `ReportedPurchaseProduction`
adds accurate deterministic attribution to the existing structural Core gate;
it contains no SEC interpretation, ownership logic or truth determination.
This avoids falsely labeling a purchase as signature-role or LEI production.
The new helper's actual module digest is included in the Run's executable bindings.
The CLI selects the scope; the installed-package script executes it from both
distributions. These are six affected production files, one new module, no new
dependency, lockfile change, framework, infrastructure, database, crawler or model.

Existing resource ceilings remain: 16 KiB original/expanded text and proposal
batch, depth 16, 512 elements, 128 KiB mapping, five seconds, one extraction/adapter,
zero retries, existing 1 MiB retained Run budget. The official-URL original batch
is **14,470 encoded bytes**, under 16,384. Longer otherwise valid inputs may be
refused by these unchanged limits. The parser remains in process; cooperative
bounds/audit hooks do not establish hostile native-code isolation.

## Actual production execution and exact Evidence

Application commit: **`c4d4a86261d4ff29f52f108b9a3e6d0825467845`**.
The [execution freeze, raw records and external comparison](inv-001-03-execution/README.md)
identify the exact code/configuration and all 14 process commands. Application
workers are denied network and all repository document reads except the selected
original; recovery cannot read any repository document. The frozen reference is
read only by the external evaluator after the workers finish.

The unchanged original is 14,450 bytes, SHA-256
`8da12be8c382e595528d2ed2de6df49b5c2510b73a96718af1699a939dc8f24f`.
Official URL, acquisition Actions run `40092029686`, HTTP capture and original
manifest digest are retained in `freeze.json`. This cycle reused that capture;
there was no new SEC acquisition or reference modification.

| Finding | Primary Evidence, zero-based half-open original bytes | Frozen reference agreement |
| --- | --- | --- |
| F1 | `[13351,13697)` corporate signature | Exact signer/entity/role/date and quotation; focal text `[13560,13602)` |
| F2 | `[13704,14062)` second corporate signature | Exact signer/entity/role/date and quotation; focal text `[13916,13967)` |
| F3 | `[6938,7391)` complete `fundsSource` element | Contains exact v0.3 text `[6951,7377)`, including the successor and working-capital sentences |

F3 context references: issuer `[772,1173)`; Item 1 text node `[4860,5293)`
(contains frozen `[4873,5279)`); joint reporters `[5331,5720)`; Item 4
`[7413,9084)`; Item 5 `[9091,10550)`; Item 6 `[10557,12638)`; Item 7
`[12645,13307)`. These are mapped original ranges in the value, **not additional
admitted Evidence objects**. The primary quote, all context and original source
version remain inspectable in raw output and comparison.

Original Run: `run-127231a1-9401-4f2f-a6e3-f8f6f54d53c8`; extraction
`.../extract/attempt-1`; independent Core admission `.../admit/attempt-1`.
The F3 proposal ends `/purchase`. Three Core decisions have no refusal reasons
and retain `semantic_assessment=not-performed`, `human_review=not-performed`.
Core independently validates structure, original references and authority; it
does **not independently verify semantic support or business truth**.

Result: **3/3 selected frozen assertions matched; 0 missed; 0 additional Claims**.
This denominator is only F1–F3 in this filing. Independently corroborated business
facts: **0**. Fresh-process original recovery produces the same values/quotes in
a linked new Run under fresh grants. Historical Claims/Runs are not restored.
Denied reads and F2-purpose expansion produce no new Claims or disclosure.

Original wall time **0.673218 s**, child peak RSS **25,396 KiB**, Runtime work
**0.249842 s**, retained Run bytes **156,533**. Recovery: **0.529823 s**, **25,216
KiB**, Runtime **0.208995 s**, retained **156,718 bytes**. Each reads one 14,450-byte
original with one extraction/adapter and zero network/API/model/paid calls.
CPU, timestamps and exact commands are in measurements. Concurrent validation
and process/observer overhead preclude performance benchmark conclusions.

## Verification, failures and corrective work

The focused suite has **234 passing cases**: retained 73 F1 + 81 F2 + 80 F3.
The **complete suite passes 898 cases in 190.97 s**; offline builds and installed
checks pass. Exact logs are recorded in the execution directory. Both wheel and
sdist execute the actual three-Claim profile from an
installed package outside the source working directory. GitHub CI must be read
at the exact Draft PR head; local success alone is not a CI success claim.

All **14/14** external execution checks pass. Negative records check actual
reasons and zero Claims, including rebound negated/changed-quantity/ambiguous
purchase, contradictory governance context, malformed XML, DTD, old-pin mismatch,
missing source, denied storage and expansion of a retained F2 purpose. Focused
tests add independently rebound unit/date/party/security/qualification attacks,
forged/extra/missing/reordered proposals, direct Core refusals, grant removal,
mid-execution revocation, retained restrictions despite fresh grants, corrupt
storage, immutable scope, cancellation/budgets and presentation withholding.

Three test-harness assumptions initially failed: policy callbacks receive strings;
the original store is SQLite; a cancelled Run identity cannot be executed again.
The subsequent presentation check was corrected to expect the existing withheld
JSON result. Those expectations were aligned with production contracts; no
defense was weakened. Initial/expanded failure logs are preserved. Before measured
execution, inspection caught an observer text replacement that altered the fixed
source digest; it was corrected before the freeze. No business result was forced.

## Independent human-review checklist and missing corroboration

No independent human has completed this checklist. Codex's self-review and the
external comparison script are not independent human review.

- Explain each dated finding, locate its raw supporting passage and check the
  complete original for qualifications. Separate source assertion from truth.
- For F2, review the exact joint-reporting sentence and Schedule A reference,
  two corporate signatures/common signer/individual signature, CIK bindings,
  narrow Sole Administrator designation and lack of a second occupation clause.
- Review F2's expanded purpose from F1 and F3's further expanded purpose; inspect
  denied retained-F2 recovery, fresh-grant restrictions and presentation checks.
- For F3, check buyer versus agreement party, successor qualification, issuer,
  two dates, exact 103,333,333-share unit/class, working capital and par value.
  Verify that ownership percentages and control/personal acquisition are absent.
- Read Items 4–7: future dealings, separate beneficial-ownership/power assertions,
  governance restrictions, missing exhibits and descriptions qualified in full.
- Record reviewer identity/experience, assistance, time, misunderstandings and
  disagreements separately; no automatic acceptance or universal truth follows.

The next smallest useful increment is this independent source/reader review,
particularly the F2 context/purpose boundary and F3 grammar/qualifications.
To investigate completion/succession/title later, propose a separate bounded
acquisition of the cited Transaction Agreement and closing/succession evidence.
Schedule A, joint-filing agreement and registration-rights form would inform their
respective contexts. Current ownership, power/control or SEC/GLEIF identity needs
its own question and dated supporting documents. None is silently included here.

## IDD observations and limits

Stage B question/value and baseline were pinned in the assessment. Start/end date:
25 October 2026, Europe/Berlin; assessment commit timestamp is an observation
boundary, not active work duration. Human effort, active agent runtime, review/
rework and recording overhead: **not measured**. Source/reviewer access and an
existing architecture confound efficiency claims. Serving model/build: unknown;
no delegated agents or application AI calls. Test/process durations are measured
execution costs, not development-effort estimates.

Observed production size: **32/5,052 → 33/5,405** Python files/physical lines
(+353 lines, counting blanks/comments). Tests: **12/4,901 → 13/5,265** (+364).
No dependency changes. Actual reuse includes Runtime graph/Attempts/deadlines,
capture, original-byte mapping, Core admission/consumption, current local grants,
source restrictions, presentation and original persistence/recovery. No later
cross-investigation reuse is demonstrated. The closed prose/shape profile adds
maintenance cost and rejects unsupported valid forms; future change effort is
unknown. Two external observer scripts are experiment records, not infrastructure.

H1 efficiency remains inconclusive without effort measurements. H2 records reuse
and no new infrastructure alongside 353 added production lines, not proven lower
complexity. H3 records passing regressions and failed test assumptions/rework,
not proven long-term reliability. H4 records exact F1–F3 agreement and visible
qualifications for one preselected source. H5 reader understanding is unmeasured.
H6 shows same-investigation reuse only. H7 exposes source-specific template and
review costs. The same assistant developed and evaluated the change and authored
the earlier source reference; none of these observations establishes IDD
superiority or causation. No numerical effort estimates are manufactured.

Remaining limits: no independent human/business corroboration, full SEC schema or
general semantic validation, agreement/closing/succession review, present-role/
holdings/ownership/control conclusion, cross-source entity resolution, full
Run/Claim restoration, distributed durability or multi-user authenticated Host
authority. The existing CLI remains a caller-owned local harness. Recommend
keeping the PR Draft until human review; **do not merge automatically**.
