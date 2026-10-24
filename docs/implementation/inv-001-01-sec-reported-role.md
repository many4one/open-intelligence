# INV-001-01 — First real SEC reported-role Claim

Status: implementation in a separate Draft PR; no automatic merge.
Author: Codex; 24 October 2026 (Europe/Berlin).

## Authority, question and baseline

The task owner explicitly authorized the smallest production capability for F1,
after the baseline in merged [PR #29](https://github.com/many4one/open-intelligence/pull/29).
Starting main: `3eb552c129cda8bf395ea9e016138d2da1f4aadf`. Before edits, the
application had 30 production Python files / 4,299 physical lines, 10 test files /
4,006 lines and 664 regression cases. Existing exact capture/storage worked, but
there was no SEC producer, production-attribution binding or Runtime source path.
The intended useful result is one source-derived, Core-admitted, dated reported
role, with original Evidence and readable qualifications; no identity resolution,
ownership, present-role or transaction interpretation is authorized here.

## Small production change and scope

Two new modules are necessary:

- [`analysis/sec_role.py`](../../src/open_intelligence/analysis/sec_role.py) safely
  maps the original XML and proposes one role. It reuses the existing bounded
  Expat original-byte mapper and secure lxml parser, **not** the LEI schema or
  example corpus. XML fields supply entity, signer, role and signature date.
- [`runtime/sec_profile.py`](../../src/open_intelligence/runtime/sec_profile.py)
  binds five fixed Steps into the existing Runtime: preflight, capture, extract,
  independent Core admission and current-authority presentation. It reuses
  `acquire_local`, `LocalSourceReferences`, the existing Work/dependency records,
  consumer eligibility, limits, Attempt/budget machinery and `LocalOriginalStore`.
  Its storage helpers retain originals only and reprocess them in a new linked
  Run; they do not restore historical Claims/Run results.

Small edits add a bounded `ReportedRoleProduction` attribution to the existing
Core structural gate, explicit fixed-profile Runtime/presentation dispatch and
CLI source-version arguments. Existing fixture/LEI attribution and independent
Core checks remain in force. No new scheduler, registry, framework, dependency,
database, general ingestion API or accepted architectural decision is introduced.

The profile interprets **only the first corporate reporting person's first
signature**. The first reporter must match the first signature entity and filer
CIK; entity names must be unambiguous. The `/s/` signer must match the source's
`Name: …, Title: …` text. Strict signature/event dates must agree. The unique
Item 2 occupation clause must end with the same signer/role/entity and contain no
earlier signer assertion. Different/missing/duplicated fields or local conflicts
fail explicitly. No entity names, roles, dates, offsets or expected document hash
are production rules. Alternative-name/date/role/Unicode tests produce their own
source-derived result. This deliberately conservative format rejects some valid
SEC filings; it is not general Schedule 13D support or contradiction detection.

Security bounds: 16 KiB original/expanded text, depth 16, 512 elements, 128 KiB
conservative mapping bound, 16 KiB proposal, five-second Run/parser ceiling.
DTD/entity declarations, external schemas, XInclude, processing instructions,
unsupported encoding/version and malformed XML are refused. No external resource
is loaded. No SEC XSD validation, independent business-fact corroboration or
complete-document semantic assessment is claimed. Other signatures and
transactions remain outside processing; F2/F3 are not emitted for INV-001.

`SourceVersion` identity/digest/length is caller-bound before execution. Subject
identity is scoped to this original version/signature, not a globally confirmed
person or a GLEIF match. The raw signature block is the primary Evidence; its
namespace-aware byte range is computed from the original, never a reserialized
tree or reference offset. The occupation range and actual component/mapping
digests are retained in the proposal/Run context. All actual Claims pass
`Core.evaluate_admission`; the producer cannot admit itself. Local harness grants
remain caller-owned inputs, not a new authentication/Host authority service.

## Execution and reference checkpoint

Production smoke execution on the real 14,450-byte original succeeded and produced
one dated reported-role Claim through Core. Formal code/version freezing, actual
CLI output, fresh-process recovery, measured results and comparison against frozen
v0.3 are recorded after the implementation commit. Production execution never
reads the reference, expected finding text or evaluation manifests. Comparison
occurs externally after execution.

## Tests and research observations

Focused tests: **39 passed in 4.06 seconds**. Coverage includes real-source
extraction, alternative source-derived values, raw UTF-8/escaped byte mappings,
changed/missing/oversized input, contradiction/ambiguity, malformed XML, DTD/XXE,
XInclude/PI/schema declarations, encoding/nesting/element limits, current grants
and restrictions, forged producer output, independent Core quotation/attribution
refusal, disclosure revocation, budget/cancellation, explicit retention authority,
fresh-process recovery without the source file and corrupted-store refusal.
The complete existing/new offline suite: **703 passed in 191.10 seconds**. No
dependency, package lock, Accepted ADR or historical source/reference changed.

Stage B IDD question: does adding only the observed SEC gap enable a real,
independently checkable role output? Comparison basis is the frozen v0.3 F1 and
PR #29 baseline; F2/F3 are outside this mandate, not scored as missed outputs.
Start/end date: 24 October 2026 (Europe/Berlin). Human effort, active agent runtime,
source/review/rework effort and recording overhead are not measured. Tests caught
a CLI variable shadowing the package-version function; the binding was renamed
before the regression run. No historical source/reference or Accepted ADR changed.
Independent human/non-developer review and future maintenance cost remain unknown.
No claim of IDD superiority follows from one successful source/profile.
