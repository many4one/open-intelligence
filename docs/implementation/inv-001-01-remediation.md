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
The formal post-commit execution/CI records are recorded in the next documentation
checkpoint; no unexecuted result is asserted here. Historical
[initial outputs](inv-001-01-execution/README.md) remain unchanged.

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
