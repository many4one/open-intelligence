# INV-001-01 — Adversarial remediation of PR #30

Author: Codex; 24 October 2026, Europe/Berlin. Draft PR #30 remains unmerged.
Reviewed baseline: `f2c68db2ac68a1d06a6c8251e439759d8a22ff49`; main/base:
`3eb552c129cda8bf395ea9e016138d2da1f4aadf`. Remote branch, head, base and Draft
status were checked before editing. No intervening head changes were found.
The owner explicitly authorized this corrective cycle on the existing branch.

## Question, failed baseline and corrective scope

Can the real first SEC role still be produced while refusing the demonstrated
restriction widening, contradictory/qualified context and invalid Evidence?
The previous 703 tests and successful original did not establish these checks.
New review regressions were first run against the reviewed implementation: the
final test set produced **23 failed / 11 passed / 39 deselected in 3.73 s** using
an isolated archive of the old production source and the new tests. The eleven
passing cases include existing storage/quotation defenses and a positive grammar
control; they are not claimed as newly fixed failures.

Only two production modules change. Core, general storage semantics, dependencies,
Accepted ADRs, source originals, frozen references and earlier execution artifacts
are unchanged. No architecture contradiction was found: the fixes enforce
ADR-016/030/035/040/059/061 within the existing local harness boundary.

| Finding/root cause | Small correction | Regression basis |
| --- | --- | --- |
| Retention copied the initial restriction; recovery rebuilt unrestricted requests | Intersect definition, captured request, recorded Run restriction snapshots and current retention restriction. Reconstruct stored restrictions strictly and bind the new Run to them. Fresh grants do not lift them. Recheck at stored IO. | READ/PERSIST-only retention and recovery; each denied analytical operation; narrower final Run restriction; missing/incompatible/duplicate metadata; successful authorized recovery |
| Occupation suffix matching ignored negation; signature selection discarded qualifications | Require a complete affirmative clause with only a bounded supported business-context prefix; require exact first-signature envelope/fields with no extra attributes, mixed text, comments or containers. Require LIVE status. | Real original modified and correctly rebound: negation, obsolete example, void notice, withdrawn text, comment, duplicate details, TEST flag, title attribute |
| Runtime checked location but omitted Evidence role | Compare the entire expected `ProposedEvidence`: source-version-bound location, exact captured quotation and `supports`. Independent Core structural/reference/authority admission remains separate. | Producer injection of `contradicts`, `context`, `qualifies`, false quote/version/location; rejection before admission |
| Extraction provenance omitted the actual environment | Freeze Python/lxml/libxml2/Expat values using existing XML configuration conventions; retain them in the definition and extraction Attempt/proposal. Refuse a changed parser environment under the same definition. | Actual runtime values checked; changed libxml version binding refused |

## Supported interpretation and date semantics

The signature supplies entity, `/s/` signer, `Name: …, Title: …` role and strict
MM/DD/YYYY signature date. No source names, roles, dates, digests or offsets are
production constants. Output now says:

> In a signature dated February 7, 2025, Giancarlo Devasini was reported as President of Tether Holdings, S.A. de C.V.

The payload retains ISO `as_of` plus `date_basis = signature date; not SEC
filing/publication date`. The equality filter for signature/event dates remains;
its failure is named `unsupported_event_signature_date_difference`. These are
distinct dates that may legitimately differ in other filings. Neither equality,
the signature date nor HTTP Last-Modified establishes SEC filing/publication time.
v0.3 is compared by source, signer, entity, role, date and exact Evidence after
execution; its old presentation wording is not silently rewritten.

The occupation clause must exactly state the source-derived signer/role/entity.
Optional prefix context permits at most eight reporting-company sentences of
three forms: principal business, also involved in, or holding company for, with
non-sentence descriptions. Source-derived company names are escaped and are not
treated as qualifier keywords. Arbitrary introductory prose, explicit negation/
qualification markers or prefix discussion of the occupation/signature/role are
unsupported. The first signature's structure rejects extra context rather than
silently interpreting it. Other signatures/transactions are not interpreted.
This intentionally rejects valid alternative forms. It is a bounded grammar,
not general natural-language understanding, SEC XSD validation, complete conflict
detection or independent semantic/factual verification.

Restriction carry-forward is conservative in this fixed profile: intersect all
applicable recorded snapshots at retention, and keep stored restrictions in
reprocessing. There is no new mechanism for lifting restrictions. Stored metadata
supplies constraints and descriptive history, never authority; caller-owned current
grants are still required. Missing/unusable restrictions fail closed. This is the
existing explicit single-user local harness, not Host authentication or a live
multi-user revocation service.

## Validation checkpoint

Focused suite: **73 passed in 4.97 s**. Complete regression: **737 passed in
202.92 s**. Wheel/sdist builds and both installed-package checks passed offline.
The production freeze is commit `7d6cbdeb3b104bfaca0465ff77a0838dfd9be81b`.
[Freeze/configuration](inv-001-01-remediation/freeze.json),
[exact commands and measurements](inv-001-01-remediation/measurements.json),
[external comparison](inv-001-01-remediation/comparison.json) and the
[case-by-case results](inv-001-01-remediation/cases.md) record **20/20 successful
checks**. The application never received reference assertions or the evaluation
manifest. Reference v0.3 was read externally only for comparison after execution.
Historical [initial outputs](inv-001-01-execution/README.md) remain unchanged.

The unchanged original's SHA-256 is
`8da12be8c382e595528d2ed2de6df49b5c2510b73a96718af1699a939dc8f24f`, length
14,450. Its admitted Evidence is exactly `[13351,13697)`, end-exclusive, with
`supports`, matching v0.3's raw primary F1 quote. The new wording/date-basis field
qualifies the signature date; semantic field/byte comparison matches without
altering the historical reference or substituting it for application output.

Actual extraction environment: CPython `3.12.14`, lxml `(6, 1, 1, 0)`, libxml2
`(2, 14, 6)`, Expat `expat_2.8.3`. Values were obtained dynamically, frozen before
execution and matched to the actual Run definition and extraction context.

| Demonstrated capability | Classification / result |
| --- | --- |
| Real original capture, role extraction, exact Evidence, independent Core structural/reference/authority admission | WORKS within this profile; one F1; source/hash/byte agreement with v0.3 |
| Original-only retention/recovery | WORKS; new process and linked Run; all 14,450 bytes recovered; repository document/source reads denied |
| Narrow restriction carry-forward | WORKS in both review counterexamples; source remains READ/PERSIST-only under fresh broad analytical grants; recovery preflight refuses with zero new Claims |
| Negated occupation and void-signature examples | WORKS: rebound correct new digests/lengths; failed extraction, zero admitted Claims |
| Forged Evidence roles | WORKS: contradicts/context/qualifies each refused before Core admission; generic Core semantics unchanged |
| Existing XML/security/integrity/authority controls | WORKS in exercised cases; malformed/DTD/source mismatch/missing/read denial/revoked ADMIT all produce zero admitted Claims |
| Broader SEC formats, complete semantic verification, business truth, Host authentication, native parser isolation, full analytical-history recovery | NOT TESTED / not implemented; no broader guarantee |

Original capture: **0.294208 s wall**, 24,864 KiB child peak RSS; fresh-process
recovery: **0.253161 s**, 24,736 KiB. Runtime work was 0.082041 / 0.081887 s.
Each read 14,450 bytes and charged one extraction/adapter; no model/API/network/
paid call. These are individual measurements including observer/process overhead,
not comparative performance evidence. Parser bounds remain 16 KiB input/expanded
text, depth 16, 512 elements, 128 KiB mapping and five seconds. Python audit hooks
observe ordinary execution, not hostile-code or native-parser isolation.

The two restriction exercises each first create one authorized setup Claim, then
restrict the source; that permitted history is not rewritten. **After restriction,
zero new Claims** are admitted. Other adverse exercises likewise yield zero
Claims. Fault-injection observers return process exit 0 when recording an expected
application refusal; their raw Run outcome/Claim count, not observer exit alone,
is assessed. Ordinary CLI negatives exit 1; denied storage read exits 2 without a
payload. Actual commands, input mutations, expected/actual results, restrictions
and source/version bindings are in the linked table/records.

The [raw old-code regression failures](inv-001-01-remediation/old-regressions.txt),
[focused tests](inv-001-01-remediation/focused.txt),
[complete suite](inv-001-01-remediation/full.txt),
[builds](inv-001-01-remediation/build.txt) and
[installed-package checks](inv-001-01-remediation/installed.txt) are preserved.
The remediation-commit CI is [run 40108898349](https://github.com/many4one/open-intelligence/actions/runs/40108898349);
**completed successfully**: 737 tests in 241.24 s, all existing demonstrations,
wheel/sdist builds and installed-package checks. The [observed CI record](inv-001-01-remediation/ci.json)
pins application head `7d6cbdeb3b104bfaca0465ff77a0838dfd9be81b`.
Later changes in this evidence checkpoint are documentation only. The live PR
metadata reports the resulting current PR head and its own CI result; obtain the
exact checked-out head with `git rev-parse HEAD`. This records the evaluated
application commit separately from the later documentation-only PR head.

The exact [remediation changed-file list](inv-001-01-remediation/remediation-changed-files.txt)
is relative to reviewed head `f2c68db`; the [whole-PR list](inv-001-01-remediation/pr-changed-files.txt)
is relative to main `3eb552c`. The [artifact inventory](inv-001-01-remediation/artifacts.json)
records lengths/SHA-256 for these new records. Historical originals, references,
Accepted ADRs and `inv-001-01-execution/` are absent from the remediation diff.

Reproduce at repository root with the locked environment and a fresh output/store
directory; the driver refuses dirty production bytes and freezes the actual Git
head, modules, input versions, native runtime and commands before any worker:

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python docs/implementation/inv-001-01-remediation/run.py --output work/sec-role-remediation-repeat
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python docs/implementation/inv-001-01-remediation/compare.py work/sec-role-remediation-repeat > work/sec-role-remediation-repeat/comparison.json
```

The finite observer scripts are research recording, not production interfaces or
an ingestion/evaluation framework. CLI cases invoke the actual CLI; API fault
cases use the existing Runtime, Core and storage interfaces. Exact worker commands
are also frozen in the measurements. For auditing the committed outputs directly,
run the comparator without its output-directory argument. Code/reference hashes
must still match the freeze; later modified production needs a new execution.

Reproduction of the old-code regression measurement used a temporary archive of
the reviewed `src/`, not a reset of any active branch:

```bash
pr30_old_root=$(mktemp -d /tmp/pr30-old-code.XXXXXX)
git archive f2c68db2ac68a1d06a6c8251e439759d8a22ff49 src | tar -x -C "$pr30_old_root"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$pr30_old_root/src" .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_sec_role.py -k test_review
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_sec_role.py
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -p no:cacheprovider
UV_CACHE_DIR=/workspace/work/uv-cache UV_PYTHON_DOWNLOADS=never uv build --offline
UV_CACHE_DIR=/workspace/work/uv-cache UV_PYTHON_DOWNLOADS=never bash scripts/check_installed_package.sh
```

## IDD observation

This corrective cycle began and ended on 24 October 2026. Human effort, active
agent/review effort and recording overhead are not measured. The adversarial
review by the same assistant exposed false confidence from a successful original
and passing regressions; it was not independent human review. Those failures and
the rework are contrary reliability/usefulness observations for H3/H4, not erased
by remediation. New tests caught an overbroad qualifier check treating the company
name `Example & Partners Ltd.` as an example warning; source names were excluded
from that lexical check before the full regression. Generic business-context
tests retain parameterization beyond the Devasini names, but broader real-world
reuse, human readability/usefulness and future maintenance cost remain unknown.
No causal benefit, superiority or established IDD effectiveness follows. Source
integrity/admission do not establish authenticity or business truth. The next
smallest step remains review of the corrected F1 boundary and its counterexamples;
no F2/F3, cross-source identity, ownership or current-role implementation follows.

Production changed from 32 files / 4,833 physical Python lines to 32 / 4,938
(+105); tests changed from 11 files / 4,297 lines to 11 / 4,482 (+185). The suite
grew from 703 to 737 cases (+34). No new production module or dependency. The
same bounded interpreter is re-evaluated by Runtime: this is not an independently
implemented semantic validator. Independent Core admission remains structural,
reference- and authority-based, with semantic/human assessment not performed.
One of one targeted F1 assertions matches after execution; F2/F3 are outside
scope, not scored as missed findings. No unsupported extra assertion, ownership,
current-role conclusion or identity merge was observed in the successful original.
