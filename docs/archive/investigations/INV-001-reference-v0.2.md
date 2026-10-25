# INV-001 — Reference validation v0.2

**PROVISIONAL — original acquisition BLOCKED; not execution-ready.**
Author: Codex; reviewed 24 October 2026 (Europe/Berlin), independently of any
Open Intelligence output. No INV-001 Run or independent human review occurred.
This version freezes the outcome of validation, including failures; freezing
does not mean that mandatory evidence checks passed.

Starting `main`: `a12298354547127756abb997d195ad78dd76389f`, the confirmed
[PR #24](https://github.com/many4one/open-intelligence/pull/24) merge;
tree `9dcb0e4e57f052ee5295a8d993c4379329369e93`. No open PRs were returned by
the pre-edit GitHub query. The [reference v0.1](INV-001-reference-v0.1.md),
[v0.1 manifest](INV-001-evidence-manifest-v0.1.json) and
[cycle 01](../research/INV-001-cycle-01.md) remain unchanged historical records.

## Source and reproducibility

Selected source: Rumble Inc., initial Schedule 13D, filed **7 February 2025**,
accession `0001104659-25-010616`, native `primary_doc.xml`. Issuer CIK
`0001830081`; filing person Tether Holdings, S.A. de C.V., CIK `0002025889`.
Only this primary document is selected; exhibits and incorporated agreements
remain outside the reference set. SEC hosting attributes reporting-person
assertions; it does not independently establish their factual truth.

| Resource | Independently observed in this cycle | Evidence limit |
| --- | --- | --- |
| [Original XML](https://www.sec.gov/Archives/edgar/data/1830081/000110465925010616/primary_doc.xml) | One direct HTTPS attempt: proxy CONNECT 403, curl exit 56. | No origin response or original bytes; length, SHA-256, encoding, XML validation and all native ranges remain unverified. |
| [Filing index](https://www.sec.gov/Archives/edgar/data/1830081/0001104659-25-010616-index.htm) | Web tool rechecked accession, filing date, issuer/filer CIKs and the XML's indexed **14,450 bytes**. | Indexed size is not captured size. Tool reported “Crawled: today”; no raw origin response retained. |
| [Official rendered view](https://www.sec.gov/Archives/edgar/data/1830081/000110465925010616/xslSCHEDULE_13D_X01/primary_doc.xml) | Web tool rechecked named sections and signature blocks for F1–F3. | Tool reported “Crawled: 3 weeks ago”; observation date is 24 October 2026, publisher/cache acquisition time unknown. Rendered text is not native XML. |

See the [acquisition record](INV-001-acquisition-v0.2.md) and
[v0.2 evidence manifest](INV-001-evidence-manifest-v0.2.json) for exact response
details and explicit missing values. No original was reconstructed, parsed,
hashed or substituted with a web view. No external entity, schema, stylesheet
or other remote XML resource was resolved. XML safety/structure validation is
**not performed**, rather than passed. The indexed size alone cannot validate
compatibility with the existing 16 KiB UTF-8 local capture component.

## Finding ledger

Document-scoped identities: **P** = the filing's Giancarlo Devasini;
**H** = Tether Holdings, S.A. de C.V.; **I** = Tether Investments, S.A. de C.V.;
**R** = Rumble Inc. These labels do not merge identities across sources.
Dates below describe the February 2025 filing, not current roles or holdings.
All three remain provisional rendered-passage references.

### F1 — P → reported President of → H

- **Reported source assertion:** the H signature block names P as President,
  dated **7 February 2025**. Item 2(c) describes the same occupation.
- **Independently checked attribution:** the index identifies this filing and
  H as filer; the rendered Signature section places the name/title/date under
  H. Item 2(c) is a second passage in the same source, not corroboration by an
  independent source.
- **Exact original-byte evidence:** unavailable; native quotation/range null.
- **Interpretation:** a reported corporate role at the filing date. No tenure
  interval, equity interest or present-day role is established.
- **Unresolved:** native mapping and independent corroboration of the role;
  G1 has no verified cross-source identity bridge.

### F2 — P → reported Sole Administrator of → I

- **Reported source assertion:** the I signature block identifies P with the
  role **Sole Administrator**, dated **7 February 2025**.
- **Independently checked attribution:** the rendered Signature section puts
  this name/title/date under I, separately from H's President block. Item 2(a)
  names I among the reporting persons.
- **Exact original-byte evidence:** unavailable; native quotation/range null.
- **Interpretation:** retain the source's role label; it does not establish
  ownership, beneficial ownership or an equivalent director classification.
- **Unresolved:** role tenure, legal powers, native mapping, independent
  corroboration and any reliable G2 identity bridge.

### F3 — I → reported purchase of R's securities → R

- **Reported source assertion:** Item 3 says I, as **successor in interest to
  Tether Investments Limited**, purchased **103,333,333 Class A Common Stock
  shares on 7 February 2025** pursuant to the transaction agreement dated
  **20 December 2024**. Item 1 identifies R as issuer and the class as having
  $0.0001 par value per share.
- **Independently checked attribution:** the rendered Item 3 transaction
  paragraph is read with Item 1 and the index's issuer identity. The purchaser
  named for the 2025 closing is I; the 2024 agreement names Tether Investments
  Limited. The two company names are not silently treated as interchangeable.
- **Exact original-byte evidence:** unavailable; native quotation/range null.
- **Interpretation:** a dated purchase assertion, not present holdings,
  personal acquisition by P or proof of control. No percentage is added to
  this purchase finding from the separate beneficial-ownership discussion.
- **Unresolved:** legal succession beyond the filing's assertion, native
  mapping and independent transaction corroboration. Incorporated agreements
  were not acquired or reviewed in this cycle.

The inferred path **P → I → R** depends on F2 and F3 and compatible time/identity
context. It is an interpretation, excluded from the three-item reference count;
it establishes no additional ownership, control or wrongdoing assertion.

## GLEIF dispositions

| Candidate | Proposed filing identity, carried from v0.1 | v0.2 disposition |
| --- | --- | --- |
| G1: `2549009GCAXB65G4OZ82` | Possible H record | **UNRESOLVED** — official record request blocked; neither confirmed nor rejected. |
| G2: `984500967FB0F9003A22` | Possible I record | **UNRESOLVED** — official record request blocked; neither confirmed nor rejected. |

The [GLEIF validation record](INV-001-gleif-validation-v0.2.md) distinguishes
unavailable names, jurisdictions, registration identifiers, dates, status,
relationship records and reporting exceptions. A local checksum check passes
for both candidate strings; it cannot establish official assignment or identity.
No official snapshot was available locally. Names and checksum validity cannot
replace a reliable registration-identifier bridge to the SEC identity. Current
GLEIF data, if later obtained, needs its own observation/record dates and cannot
silently establish the February 2025 situation. Accounting consolidation does
not establish beneficial ownership or control. Blocked retrieval is no evidence
that an entity, parent or relationship does not exist.

## Changes from v0.1 and frozen status

F1–F3 identities, direction and meanings are retained; F3 now makes the different
agreement/closing dates and predecessor name explicit. This is a clarification,
not independent verification of succession. Attribution and rendered context
were rechecked; **3/3 rendered passages, 0/3 native byte locations verified**.
No new business finding, accepted LEI match or application result was produced.

The new observations are three timestamped acquisition failures, renewed web
attribution checks and local LEI checksums. v0.1's failed acquisitions and missing
measurements are preserved, not repaired retrospectively. Git pins this version
and its descriptive manifest before any future system-output comparison. Later
captures, disputes or corrections require a new attributable reference version.
There is no offline-reproducible original-evidence benchmark in v0.2.

**INV-001-01 cannot begin on this reference:** mandatory original acquisition,
encoding/structure validation and F1–F3 byte mappings remain blocked, and the
user has not authorized implementation. GLEIF enrichment also remains unresolved.
Next action: obtain the exact original and official GLEIF records/snapshot in an
authorized environment, then complete the missing checks. Do not implement a
network workaround or expand this task. The
[capability assessment](INV-001-capability-and-next-task.md) remains a proposal;
[cycle 02](../research/INV-001-cycle-02.md) records effort and limitations.

No full original is redistributed. This documentation contains factual research,
citations and limited source terminology; no filing-specific open licence was
established. The repository licence does not relicense third-party filings.
Applicable capture, retention, disclosure and processing restrictions remain.
