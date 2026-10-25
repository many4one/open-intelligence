# INV-001 — Original-source reference validation v0.3

**Ready for independent review of F1–F3 as dated SEC source assertions.**
The complete SEC/GLEIF identity and parent reference remains incomplete.
Author: Codex; 24 October 2026 (Europe/Berlin), independently of Open Intelligence
output. This is the author's source inspection, **not independent human review**
or corroboration of the reported business facts. No INV-001-01 implementation,
application Run, Core admission or implementation authorization occurred.

Baseline: Draft [PR #27](https://github.com/many4one/open-intelligence/pull/27),
`research/inv-001-verified-sources` at
`6796f8c3e7c35a69d258188beae573f7bb70939d`; current `main` is
`b88e29819d10bcb2a3779e2835677c2a08bc3b99`. The
[v0.2 reference](INV-001-reference-v0.2.md), its manifest and earlier research
records remain historical and unchanged. The new
[v0.3 evidence manifest](INV-001-evidence-manifest-v0.3.json) records exact
quotations, original-byte ranges, XPath context, GLEIF JSON pointers and gaps.
It is descriptive research material, not an application schema or authority grant.

## Acquisition and integrity results

Evidence is the three committed originals in
[verified-acquisition](../../../fixtures/inv-001/verified-acquisition/manifest.json), acquired
by [Actions run 40092029686, attempt 1](https://github.com/many4one/open-intelligence/actions/runs/40092029686),
artifact `12559019300`, workflow commit `b88e298…`. No source was freshly requested,
reconstructed from chat or substituted with rendered text in this cycle.

| Original | Measured bytes | Measured SHA-256 | Manifest comparison |
| --- | ---: | --- | --- |
| [SEC.body](../../../fixtures/inv-001/verified-acquisition/SEC.body) | 14,450 | `8da12be8c382e595528d2ed2de6df49b5c2510b73a96718af1699a939dc8f24f` | PASS |
| [G1.body](../../../fixtures/inv-001/verified-acquisition/G1.body) | 3,996 | `de26c3e68309fa962c9f7f3f7731d3a3a395685c148d77cbc83aa5be08b99a39` | PASS |
| [G2.body](../../../fixtures/inv-001/verified-acquisition/G2.body) | 4,003 | `8aea2802a489432c3b0d85b2ad0f8838eb35736286f01b7c03ba424be04eca8b` | PASS |

The acquisition manifest is 8,857 bytes, SHA-256
`3a78e00cef02cbd3f1e555276b9e4dd88b6329eb6eddb94b8726b59c9fe347e4`.
Original files and acquisition/transfer records are preserved byte-for-byte.
The manifest's artifact paths `success/SEC.body`, `success/G1.body` and
`success/G2.body` map to the same basenames beside the committed manifest;
the acquisition manifest itself was not edited to change those paths.
The ZIP container was not reverified in this cycle; the committed members were.

The manifest contains actual per-request start/end timestamps, the three fixed
official requested/final URLs, HTTP 200, curl exit 0, complete-body flags and
response headers. On 24 October, acquisition intervals were **13:58:59.853916–
13:59:00.011999** for SEC, **13:59:02.012307–13:59:03.375032** for G1 and
**13:59:05.375367–13:59:05.908641** for G2, Europe/Berlin (UTC+02:00).
They fall inside the execution interval; they are not this review's timestamps.
The recorded acquisition-script digest also matches the committed script.

SEC headers contain `text/xml`, `content-length: 14450`, Date, Last-Modified and
ETag; GLEIF headers contain `application/vnd.api+json` and Date. Missing GLEIF
Content-Length/ETag/Last-Modified are not invented. Header charset and content
encoding are null; SEC's UTF-8 declaration and successful UTF-8 decoding were
checked separately. The SEC ETag ends in `-gzip`, but the retained body is XML
and no Content-Encoding was recorded; the ETag is not treated as a digest or
evidence of decompression. Job duration, billable minutes and upload confirmation
remain null in the original manifest. The earlier run/job observations confirm
successful upload separately; no retrospective manifest fields are filled in.

The older [transfer note](../../../fixtures/inv-001/verified-acquisition/transfer-verification.json)
and PR's former description say bodies were not yet committed. That describes
an earlier checkpoint: all three are present at the pinned baseline and verified
here. Neither note is evidence of business truth. Matching lengths/digests show
consistency with the captured bytes; **they establish neither publisher
authenticity nor factual accuracy**. Task-scoped research use does not relicense
third-party originals or establish unrestricted redistribution rights.

## Secure offline SEC validation

Reused `scripts/inv001_acquisition.py::validate_body` and the existing installed
lxml 6.1.1, with Python 3.12.14. A second offline parse used
`resolve_entities=False`, `load_dtd=False`, `no_network=True`, `huge_tree=False`,
`attribute_defaults=False`, `collect_ids=False`, `recover=False`, and a resolver
that raises on any attempted external resolution. No network/file resource was
resolved. DTD/entity declarations were refused before parsing; none occur.
No processing instructions or XInclude elements occur. No stylesheet, schema,
exhibit or incorporated document was loaded or executed.

**PASS:** well-formed UTF-8 XML, 129 elements, expected
`{http://www.sec.gov/edgar/schedule13D}edgarSubmission` root and Schedule 13D
fields. Selected document: `primary_doc.xml`, accession
`0001104659-25-010616`; issuer Rumble Inc., CIK `0001830081`.
The filing date, 7 February 2025, is carried from the v0.2 index observation;
the event/signature dates were checked in these XML bytes. No new index request.

**SEC XSD validation NOT PERFORMED:** no pinned authoritative Schedule 13D schema
is in this evidence set. The existing LEI-CDF XSD applies to another format.
Well-formedness and inspected fields do not imply full SEC schema/business-rule
conformance. The 14,450-byte UTF-8 original fits the existing 16,384-byte local
capture ceiling; that observation is not a new SEC application profile or Run.

## Native F1–F3 reference findings

Document-scoped identities: **P** = Giancarlo Devasini, CIK `0002050373`;
**H** = Tether Holdings, S.A. de C.V., CIK `0002025889`;
**I** = Tether Investments, S.A. de C.V., CIK `0002049832`;
**R** = Rumble Inc., CIK `0001830081`. These identities are not merged with GLEIF.

All offsets below are **zero-based, half-open `[start,end)` byte ranges in the
unchanged SEC.body**, bound to its digest above. They are not line numbers,
Unicode character positions or offsets in reserialized XML. The evidence
manifest contains exact raw slices and namespace-qualified XPath locators;
every slice was checked against original bytes and the parsed field/block.

### F1 — P → reported President of → H

**Native evidence checked.** First `signaturePerson` block, **[13351,13697)**,
places H, `/s/ Giancarlo Devasini`, the role and `02/07/2025` together.
The exact title text at **[13560,13602)** is:

> Name: Giancarlo Devasini, Title: President

Item 2 `principalJob`, **[6059,6674)**, supplies surrounding occupation context,
including: “The principal occupation of Giancarlo Devasini is to serve as
President of Tether Holdings, S.A. de C.V.” This is a second passage in the same
filing, not independent corroboration. The reference asserts a **reported role
on 7 February 2025**, without a tenure interval, personal equity interest or
present-day role. No cross-source personal identity verification was performed.

### F2 — P → reported Sole Administrator of → I

**Native evidence checked.** Second `signaturePerson` block, **[13704,14062)**,
separately names I, the same signer and `02/07/2025`.
The exact title at **[13916,13967)** is:

> Name: Giancarlo Devasini, Title: Sole Administrator

Item 2 `filingPersonName`, **[5349,5701)**, names H, I and P as reporting persons
and mentions Schedule A. Schedule A was not acquired. Preserve **Sole
Administrator** as the role label; the original does not establish its full
legal powers, tenure, equivalence to another jurisdiction's director role,
ownership or beneficial ownership. The role is reported as of the signature date.

### F3 — I → reported purchase of R's securities → R

**Native evidence checked.** Item 3 `fundsSource`, **[6951,7377)**, is:

> On December 20, 2024, the Issuer and Tether Investments Limited entered into a Transaction Agreement (the "Transaction Agreement"), pursuant to which, on February 7, 2025, Tether Investments, S.A. de C.V. (as successor in interest to Tether Investments Limited) purchased 103,333,333 shares of Class A Common Stock. The Reporting Persons used cash from working capital as consideration for such shares of Class A Common Stock.

Item 1 `commentText`, **[4873,5279)**, identifies Rumble Inc. as Issuer and
Class A Common Stock with **$0.0001 par value per share**. The cover's issuer
block, **[772,1173)**, binds its name to CIK `0001830081` and its address.
The buyer named for the **7 February 2025** purchase is I; the **20 December
2024** agreement names **Tether Investments Limited**. Preserve the filing's
“successor in interest” qualification without independently verifying succession.

This is a reported purchase of **103,333,333 shares**, not P's personal purchase,
a present holding or proof of control. No percentage is imported into F3 from
Item 5's separate beneficial-ownership discussion. Item 6 expressly describes
board-designation/veto limitations and qualifies its description by agreements
that were not acquired. No additional relationship is scored from those passages.
The path P → I → R is a conditional role-to-investee interpretation requiring F2
and F3, not a fourth source assertion or a personal ownership/control finding.

**Reference result:** 3/3 selected native assertions and their contextual
locations checked; 0 independently corroborated business facts. The denominator
is the preselected F1–F3 set, not all relationships in the filing or network.
No system findings exist to score for precision, recall or unsupported outputs.

## GLEIF record validation and identity assessment

Both original single-record JSON responses parse with the existing duplicate-key
and non-JSON-number rejection. `data.type` is `lei-records`; requested LEI,
`/data/id` and `/data/attributes/lei` agree. Each 20-character identifier passes
the expanded ISO-style mod-97 check (remainder 1). This checks returned-record
consistency and check digits, not factual correctness or a match to an SEC entity.
No wider entity search, historical snapshot or parent/exception query occurred.

In the following table, `E` abbreviates `/data/attributes/entity`, and `R`
abbreviates `/data/attributes/registration` in each original JSON response.
Exact values and JSON pointers, including full event objects, are in the manifest.

| Field / JSON pointer | G1 — `2549009GCAXB65G4OZ82` | G2 — `984500967FB0F9003A22` |
| --- | --- | --- |
| `E/legalName/name` | TETHER HOLDINGS, SOCIEDAD ANONIMA DE CAPITAL VARIABLE | TETHER INVESTMENTS, SOCIEDAD ANONIMA DE CAPITAL VARIABLE |
| `E/otherNames` trading/operating name | TETHER HOLDINGS, S.A. DE C.V. (index 0) | TETHER INVESTMENTS, S.A. DE C.V. (index 1) |
| `E/otherNames` previous legal name | Tether Holdings Limited (index 1; language `es` as recorded) | Tether Investments Ltd. (index 0; language `en`) |
| `E/jurisdiction` | `SV` | `SV` |
| `E/legalForm` | `9999`; “Sociedad Anónima de Capital Variable (S.A. de C.V.)” | Same recorded form |
| `E/registeredAt/id` and `R/validatedAt/id` | `RA000180` in both | `RA000180` in both |
| `E/registeredAs` and `R/validatedAs` | `0623-200125-110-4` in both | `0623-200125-111-2` in both |
| `E/creationDate` (date portion) | 7 September 2016 | 12 April 2023 |
| `R/initialRegistrationDate` (UTC, verbatim) | `2017-10-23T02:34:56Z` | `2024-05-01T11:36:41Z` |
| `R/lastUpdateDate` (UTC, verbatim) | `2026-07-15T13:23:56Z` | `2026-04-22T06:55:06Z` |
| `R/nextRenewalDate` (UTC, verbatim) | `2027-06-20T19:56:08Z` | `2027-05-01T11:36:44Z` |
| `E/status` / `R/status` | `ACTIVE` / `ISSUED` | `ACTIVE` / `ISSUED` |
| `R/corroborationLevel` | `PARTIALLY_CORROBORATED` | `PARTIALLY_CORROBORATED` |
| `R/managingLou` | `529900T8BM49AURSDO55` | Same LOU; not a parent or ownership assertion |

All non-null date fields parse as timestamps with explicit zones. Initial LEI
registration precedes last update, and next renewal follows last update. Entity
creation dates and initial LEI registration dates are different concepts.
Both `/meta/goldenCopy/publishDate` values are `2026-10-24T00:00:00Z`, the
**reported snapshot publication**, not the source-request time. These statuses
and renewals are values in the captured snapshot, not present-day verification.

Each `E/eventGroups` reports four `COMPLETED` events: legal name, legal form,
legal address and headquarters address changes, all effective
`2025-01-22T00:00:00Z`. G1 records all four on `2026-07-15T11:53:22Z`;
G2 records them on `2025-06-11T07:53:16Z`. Effective dates precede recording dates,
which precede the snapshot. `validationDocuments: SUPPORTING_DOCUMENTS` is a
field value; the supporting documents were not obtained. Events do not include
a full before/after name history or an independently verified succession chain.
Null `successorEntity` identifiers and empty `successorEntities` do not prove
no succession, particularly across this filing's predecessor-name qualification.

**Cross-source result: 0 confirmed, 2 plausible unresolved, 0 rejected.**
G1's trading name agrees with H and G2's with I ignoring case only. SEC Item 2
places the reporting persons in El Salvador/San Salvador; both GLEIF records
report `SV` and San Salvador locality. GLEIF's much broader addresses do not
reproduce SEC's building/floor/office address. January 2025 effective change
dates are temporally compatible, but were recorded later. These are explicit
supporting observations, not a unique identifier bridge.

Neither the LEIs nor the two local registration numbers occurs in the SEC
original; neither GLEIF response supplies the SEC CIK linkage. The original
also lacks the previous legal names' registration identifiers or event supporting
documents. G2's **“Tether Investments Ltd.”** is preserved exactly and is not
silently substituted for SEC's **“Tether Investments Limited.”** A reliable dated
official identifier bridge is still required to confirm either cross-source
identity or legal continuity. No name-only entity merge is made. Current 2026
records with retrospective events do not independently establish February 2025
names, parent relationships, Devasini's roles or ownership.

## Missing parent and reporting-exception evidence

In **both** originals, `/data/relationships/direct-parent/links/reporting-exception`
and `/data/relationships/ultimate-parent/links/reporting-exception` point to
exception endpoints. The four exact URLs are recorded in the evidence manifest.
They end in `/direct-parent-reporting-exception` and
`/ultimate-parent-reporting-exception` under each returned LEI's entity URL.

**0 parent relationship records and 0 exception payloads validated.** The links
establish that the responses expose those endpoints, not the exception category,
reason, date, validity period or absence of a parent. No reason such as natural
persons, no consolidating parent or non-public data is guessed. No relationship
record was acquired; child links were not followed. Further records should be
obtained only within separately authorized acquisition scope.

GLEIF Level 2 concerns accounting-consolidating parents, distinct from equity
ownership, beneficial ownership, personal roles and control. The guidance and
terms citations in [GLEIF validation v0.2](INV-001-gleif-validation-v0.2.md) are
historical references, not newly retrieved policies. No G1 → G2 parent/ownership
edge, Devasini ownership edge or negative parent finding is supported here.

## Reproducing the bounded checks

From this branch's repository root, with the existing locked dependencies,
the following offline snippet checks integrity, format, exact evidence slices,
all recorded GLEIF field projections and date syntax. It does not evaluate
business truth, confirm cross-source identity or perform SEC XSD validation.

```sh
PYTHONPATH=src python - <<'PY'
import importlib.util
import json
from datetime import datetime
from pathlib import Path
from open_intelligence.core.foundation import digest, SourceIdentity, SourceVersion, SourceLocation

spec = importlib.util.spec_from_file_location("probe", "scripts/inv001_acquisition.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
base = Path("docs/investigations/INV-001-inputs/verified-acquisition")
ref = json.loads(Path("docs/investigations/INV-001-evidence-manifest-v0.3.json").read_bytes())
manifest_bytes = (base / "manifest.json").read_bytes()
assert digest(manifest_bytes) == ref["acquisition"]["manifest_sha256"]
manifest = json.loads(manifest_bytes)
for source in probe.SOURCES:
    sid = source[0]
    body = (base / (sid + ".body")).read_bytes()
    attempt, = [a for a in manifest["attempts"] if a["source_id"] == sid]
    assert len(body) <= probe.MAX_BYTES
    assert (len(body), digest(body)) == (attempt["byte_length"], attempt["sha256"])
    assert probe.validate_body(source, body) == attempt["validation"]
    if sid != "SEC":
        obj = json.loads(body, object_pairs_hook=probe.unique_keys, parse_constant=probe.reject_constant)
        record, = [r for r in ref["gleif"]["records"] if r["source_id"] == sid]
        for pointer, expected in record["fields_by_json_pointer"].items():
            value = obj
            for part in pointer.strip("/").split("/"):
                value = value[int(part)] if isinstance(value, list) else value[part]
            assert value == expected
        for value in record["date_fields_by_json_pointer"].values():
            assert datetime.fromisoformat(value).tzinfo is not None
raw = (base / "SEC.body").read_bytes()
version = SourceVersion(SourceIdentity("SEC"), digest(raw), len(raw))
for finding in ref["sec"]["findings"]:
    locations = [finding["primary"], *finding.get("context", [])]
    if "focal_role" in finding:
        locations.append(finding["focal_role"])
    for loc in locations:
        assert SourceLocation(version, loc["start"], loc["end"]).valid()
        quoted = raw[loc["start"]:loc["end"]]
        assert quoted == loc["quote"].encode("utf-8")
        assert digest(quoted) == loc["quote_sha256"]
print("PASS: 3 source integrity/format checks, 3 native finding locations and recorded contexts, 2 GLEIF field projections")
PY
```

## Verification of this update

The documented offline reproduction command passed: 3/3 source integrity/format
checks, all 9 recorded SEC primary/focal/context slices and 2/2 GLEIF field
projections. The separate restrictive XML parse and namespace/field checks also
passed. All changed Markdown relative link targets exist. All five existing
acquisition-directory files equal their pinned baseline Git blobs, including the
three originals, original manifest and historical transfer note. Changed-file
scope is limited to this new reference, its new evidence manifest and the current
investigation's navigation/status. No production regression suite was rerun for
this documentation/reference-only change.

## IDD observations and remaining review

Question/intended useful outcome: can the already acquired originals complete the
independent reference before application implementation? Comparison basis is
the unchanged v0.2's 0/3 native locations and unavailable official GLEIF data.
The useful outcome is now **3/3 reproducible SEC references and two inspected
GLEIF entity responses**, with identity/parent limitations preserved. The full
cross-source reference is still incomplete. Freeze this version with the PR
commit before future application-output comparison; corrections need a new version.

Cycle start: **24 October 2026, 14:25:44 Europe/Berlin**; end calendar date:
24 October 2026. Active human effort, active agent runtime, complete wall duration,
source-review/rework effort and research-recording overhead: **not measured**.
The timestamp was recorded after baseline retrieval, not at the task's beginning;
it cannot establish total task duration or active effort. Independent human and
non-developer review, assistance, reader errors and usefulness ratings are
**not measured**. Codex's own inspection is not a second reviewer. Exact serving
model/build: unknown; no application AI processing or delegated agents.

Reuse: existing digest/version/location contracts, bounded acquisition validators,
strict JSON hooks, Python stdlib and installed lxml. No new dependency, framework,
application parser/profile, Core contract or storage path was implemented. Scratch
calculations were outside tracked code. Production/test/dependency changes: **0**;
baseline is 30 production Python files / 4,299 physical lines and 10 test files /
3,954 lines. No application Run/Attempt, extraction output, precision/recall or
restart/persistence result exists. Missing-output counts are unmeasured, not zero.

Observed rework: local checkout initially pointed at `main` after a multi-ref
fetch; it was pinned to the PR's exact head in an isolated worktree before
inspection. The old transfer checkpoint and PR description were stale; source
files were present. Manifest artifact paths needed explicit Git-location mapping.
No source download, network-policy change, source substitution or retry was
needed. Exact parsing/range/field checks passed. No new acquisition failure or
application regression is claimed. Maintenance burden from versioned research
records remains unmeasured; unchanged historical records need contextual links.

H1 efficiency remains inconclusive without effort measurements; H2 records zero
production growth without establishing lower complexity; H3 has no application
reliability/maintenance comparison; H4 records improved reference traceability,
not measured application accuracy; H5 lacks reader review; H6 records actual
reuse of existing checks, not cross-investigation reuse; H7 illustrates that
successful acquisition removes one obstacle while identity/relationship evidence
remains incomplete. No hypothesis or IDD superiority is established. Confounders
include one hand-selected filing, retrospective records, the same agent author,
pre-existing architecture and missing independent reviewers.

The next useful step is independent review of the three quoted assertions,
their offsets and temporal/identity qualifications. Complete the broader
reference only with reliable dated registration-identifier bridges, historical
continuity evidence and the four exact linked exception records (plus any
subsequently justified parent records). Independently corroborate roles,
transaction/succession and review authoritative SEC schema requirements where
needed. Record disputes rather than silently revising earlier references.
**Review readiness does not authorize implementation. PR #27 remains Draft and
unmerged; INV-001-01 remains unimplemented and unauthorized.**
