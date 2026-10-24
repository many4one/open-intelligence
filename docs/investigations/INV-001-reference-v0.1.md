# INV-001 — Source selection and provisional reference v0.1

**Status: preparation complete with blocked validation; not an execution-ready
benchmark.** Reviewed 24 October 2026 (Europe/Berlin) by Codex. Three SEC documents
were inspected through the web tool's official-host rendered views and filing
indexes. Original downloads and direct GLEIF records were unavailable. The task
owner explicitly chose: “Document the blocked captures and finish the draft.”
No Open Intelligence INV-001 Run has been executed.

## Question and scope

The [existing INV-001 definition](INV-001-tether-devasini.md) remains the broader
investigation of Giancarlo Devasini's economic network. The task's question,
“Which legal entities, individuals, and relationships can be identified in a real
public document, and which findings can be independently verified or enriched
using GLEIF?”, becomes its **first document-level subquestion**. It does not
replace the starting person or imply coverage of the whole network.

This cycle selects one historical SEC document, establishes three reference
assertions independently of application output, and investigates GLEIF enrichment
feasibility. The intended reader is an investigator without programming expertise.
The document's historical reporting context, not today's network, is the scope.
GLEIF observations, when obtainable, require their own observation date; current
records cannot silently verify historical identities or roles.

## Three candidates actually inspected

Each source is attributable to named reporting persons through SEC EDGAR, rather
than authored or fact-certified by the SEC. Official hosting and a filing index
support attribution; they do not authenticate every signature or prove the claims.
The sizes below are **SEC index values**, not locally measured captures.

| Candidate and exact version | Expected useful content and GLEIF relevance | Stability and technical complexity | Decision |
| --- | --- | --- | --- |
| **A: Rumble Schedule 13D**, accession `0001104659-25-010616`, filed 7 February 2025; `primary_doc.xml`; issuer CIK `0001830081`, filed by Tether Holdings CIK `0002025889`. [Index](https://www.sec.gov/Archives/edgar/data/1830081/0001104659-25-010616-index.htm), [readable view](https://www.sec.gov/Archives/edgar/data/1830081/000110465925010616/xslSCHEDULE_13D_X01/primary_doc.xml). | Devasini's corporate roles and a dated securities transaction; legal-entity names provide GLEIF lookup leads. No LEI bridge is established. | Accession-bound initial filing; native XML **14,450 bytes**. The full submission is 39,246 bytes and is a different resource. XML text fields and signature context require exact native-byte mappings. No OCR needed. | **Recommended**, subject to the blocked capture checks below. It combines the starting person, distinct relationship meanings and a transaction in one small primary document. |
| **B: Gold.com Form 3**, accession `0001193125-26-054687`, filed 17 February 2026; `ownership.xml`; issuer CIK `0001591588`. [Index](https://www.sec.gov/Archives/edgar/data/1591588/000119312526054687/0001193125-26-054687-index.htm), [readable view](https://www.sec.gov/Archives/edgar/data/1591588/000119312526054687/xslF345X02/ownership.xml). | Devasini, TPM and Tether Global Investments Fund; footnotes describe control and holdings. Potential legal-entity enrichment, with a former-name issue. | Accession-bound XML **5,313 bytes**. Smaller than A, but a different form/schema and a mixture of closed and prospective transaction details. Historical renaming and the difference between direct and beneficial interests need care. | Good later case. A offers a simpler first explanation of person–company roles alongside a transaction; size alone does not determine suitability. |
| **C: Metalla Joint Filing Agreement**, Exhibit 99.1, `tm2614084d1_ex99-1.htm`, accession `0001104659-26-058902`, filed 12 May 2026; agreement dated 11 May. [Index](https://www.sec.gov/Archives/edgar/data/2025889/000110465926058902/0001104659-26-058902-index.htm), [exhibit](https://www.sec.gov/Archives/edgar/data/1722606/000110465926058902/tm2614084d1_ex99-1.htm). | Devasini, Omar Rossi and named Tether entities; roles and joint-filing participation. GLEIF could enrich organizations, not verify individual identities. | Accession-bound HTML **7,049 bytes**, attached to a Schedule 13D/A. Table/signature context must survive text conversion. The exhibit alone does not establish investment ownership. | Useful role-extraction case, but narrower financial meaning and more rendering work than A's native XML. |

All three are publicly readable in the web tool. All three direct original
captures remain unavailable. None has an identified document-specific open
licence. Third-party filings must not be described as automatically public domain
because the SEC hosts them. This PR publishes factual analysis, citations and
brief verification excerpts; it does not redistribute the filings or apply the
repository's software licence to them. Full-original redistribution, retention
terms and any external processing need an applicable basis before those operations.

## Selected resource and reproducibility boundary

Select **only A's native primary XML**, not its exhibits, complete submission,
stylesheet, or a reconstructed subset. Schedule A and incorporated agreements
are outside this first reference set. Its exact native URL is:

<https://www.sec.gov/Archives/edgar/data/1830081/000110465925010616/primary_doc.xml>

The [evidence manifest](INV-001-evidence-manifest-v0.1.json) records the selected
version, acquisition outcome and explicit missing values. Filing date and subject
identity were checked against the index; the signature and transaction passages
were checked in the SEC rendered view. The web tool may use cached content and
does not expose original response bytes or a publisher observation timestamp.

Direct HTTPS acquisition in this cloud environment returned a proxy CONNECT
403 for `www.sec.gov` and separately for `api.gleif.org`. This is an access
failure, not an empty source, missing entity, or successful capture. The web tool
could not supply native XML bytes and could not read the GLEIF API's JSON media
type. No alternative proxy, host-policy bypass or reconstructed original was used.

Consequently **captured length, SHA-256, encoding, native XML structure, byte
offsets and exact original-to-rendered mappings remain unverified**. The index's
14,450-byte size suggests compatibility with the existing 16 KiB capture API;
it does not prove successful decoding or processing. No `SourceVersion` or Core
Evidence object is claimed to exist for this source. This reference is versioned
in Git and independently checkable online, but not yet reproducible offline or
validated against retained original bytes.

## Reference ledger: statements in the source

Author/method: Codex, 24 October 2026, manual inspection of the official-host
rendered document and index, before any application extraction. This is
independent of **system output**, not an independent human/expert review or a
second witness to the underlying events. The following are three distinct
reference assertions; repeated signature and narrative mentions are deduplicated.

Use these labels: **P** = the individual named Giancarlo Devasini in this filing;
**H** = Tether Holdings, S.A. de C.V.; **I** = Tether Investments, S.A. de C.V.;
**R** = Rumble Inc. They are document-scoped identities, not cross-source merges.
Item 1 identifies R as a Delaware corporation; the reporting-person cover pages
identify H and I with El Salvador and P with Italy. Other named entities include
Tether Investments Limited and 1000045728 Ontario Inc.; their identity and
relationships are outside the three-item scoring set, not proven absent.

All locations below refer to [A's readable SEC view](https://www.sec.gov/Archives/edgar/data/1830081/000110465925010616/xslSCHEDULE_13D_X01/primary_doc.xml).
Find the named section, then the named person/company; do not rely on browser
line numbers, which can change with rendering.

| ID | Subject → precise relationship → object | Date and exact evidence location | Brief excerpt; qualification |
| --- | --- | --- | --- |
| F1 | P → reported President of → H | Signature section, H block, name/title and date; also Item 2(c). Signature dated 7 February 2025. | “Name: Giancarlo Devasini, Title: President”. Role as reported then; no tenure interval or present-day role established. |
| F2 | P → reported Sole Administrator of → I | Signature section, I block, name/title and date, dated 7 February 2025. | “Name: Giancarlo Devasini, Title: Sole Administrator”. Preserve this role label; do not translate it automatically into ownership, beneficial ownership or director status. |
| F3 | I → reported purchase of R's securities → R | Item 3, transaction paragraph, interpreted with Item 1's issuer/class definition. Purchase dated 7 February 2025. | “purchased 103,333,333 shares of Class A Common Stock”. Retain the paragraph's successor-in-interest qualification concerning Tether Investments Limited; this is a purchase assertion, not an assertion of current holdings or control. |

These entries are **passage-checked: 3/3; original-byte-checked: 0/3**. Each
role/purchase statement still has a single reporting source. No independent
corroboration of these underlying roles or transaction has been established.
Native byte quotations and ranges must be added after capture; readable excerpts
above must not be submitted as if they were byte-exact Core Evidence.

## Independently checked context, inference and unresolved claims

**Independently checked context:** the SEC index identifies the accession,
filing date, subject CIK and native document/size. These corroborate document
attribution, not the underlying relationships. GLEIF's
[data terms, section II.3](https://www.gleif.org/en/meta/lei-data-terms-of-use)
provide LEI/reference data under CC0, with service conditions and warranty limits.
Its [Level 2 explanation](https://www.gleif.org/en/lei-data/access-and-use-lei-data/level-2-data-who-owns-whom)
defines direct and ultimate **accounting consolidating parents**. Neither fact
establishes a match or a relationship in this investigation.

**Inferred connection I1, excluded from scoring:** F2 plus F3 describes a
role-to-investee path P → I → R in the filing's date context. This is an
investigative connection, not proof that P personally purchased the securities,
owns I, controls R, or engaged in wrongdoing. The inference depends on both
document-scoped links; it must not become an additional extracted fact.

**GLEIF leads, unresolved:** external LEI mirrors surfaced the following IDs:

| Lead | Discovery citation; authoritative check still required | Identity outcome |
| --- | --- | --- |
| G1: possible H record, `2549009GCAXB65G4OZ82` | [OpenCorpData mirror](https://opencorpdata.com/lei/2549009GCAXB65G4OZ82); [GLEIF record endpoint](https://api.gleif.org/api/v1/lei-records/2549009GCAXB65G4OZ82) | Candidate only. No original GLEIF response captured or verified. |
| G2: possible I record, `984500967FB0F9003A22` | [LEI Register mirror](https://www.leinumber.com/leicert/984500967FB0F9003A22/); [GLEIF record endpoint](https://api.gleif.org/api/v1/lei-records/984500967FB0F9003A22) | Candidate only. No original GLEIF response captured or verified. |

The mirrors are discovery aids, not GLEIF-authenticated captures. No GLEIF entity
record, Level 2 relationship or reporting exception is independently validated
here. A broader web search for Rumble/LEI did not establish an authoritative
record; no exhaustive GLEIF search was possible. No absence claim follows.
Standard LEI reference data does not identify natural persons or prove their
corporate roles; no personal LEI is expected for P in this profile.

Before accepting G1/G2, compare legal/other names, jurisdiction, registration
authority and local identifier, address, entity events/successor context, record
dates and validation sources. Seek an authoritative bridge to the SEC identity
(e.g. the same registration number in a dated register record); names alone,
including abbreviations, and a shared city/address are insufficient. Without
that bridge retain the candidates separately. Capture direct/ultimate-parent
records **and reporting exceptions**, following actual API links with pagination
and explicit search scope. Consolidation is not equity ownership or beneficial
control. A reporting exception or no returned parent is not proof of no parent.

Other unresolved questions are current roles/holdings, historical company
continuity, complete tenure dates, corporate control and the broader network.
Neither the three-item reference nor the current candidate shortlist answers them.

### Search and access log

All observations below were made on 24 October 2026 through the named tools.
Queries can be repeated, but search indexes and live GLEIF responses change;
they cannot reproduce an uncaptured historical response exactly.

| Examined scope/method | Observed result and boundary |
| --- | --- |
| Web queries `site:sec.gov/Archives/edgar "Giancarlo Devasini" "Title"` and `site:sec.gov/Archives/edgar "Giancarlo Devasini" Tether agreement` | Located candidate filings; inspected A–C and their indexes. Other returned hits were not a comprehensive network review. |
| Web queries `site:gleif.org "Tether" LEI` and `site:gleif.org "Rumble Inc."` | No primary entity record established; this is indexed-web search, not GLEIF dataset coverage. |
| Web queries `"Tether Investments" "LEI"`, `"Tether Holdings" "LEI"`, `"Rumble Inc" "LEI"` | Located G1/G2 mirror leads. No authoritative Rumble record established. Returned web snippets are not official API responses. |
| Web open of `https://api.gleif.org/api/v1/lei-records` | Tool reported unsupported `application/vnd.api+json`; no record contents/counts retained. |
| Web open and direct HTTPS request for G2's official endpoint | No usable web record content; direct request failed with proxy CONNECT 403. This is not a zero-match response. G1's official endpoint is a follow-up citation, not a successfully examined record. |
| Direct HTTPS request for A's native URL | Proxy CONNECT 403. Subsequent capture attempts were stopped after the owner's instruction to finish with the block documented. |

Official company registers, ICIJ and historical GLEIF snapshots were not examined.
No entity-level parent/exception response was available for assessment.

## Finish validation without implementing a capability

1. In an authorized environment, acquire the exact native XML unchanged. Record
   requested/final URL, acquisition time/method, response type, length, SHA-256,
   restrictions and local capture context. Compare the length to the index;
   investigate any difference instead of forcing a match. Do not fetch exhibits
   or referenced resources automatically. Preserve originals separately from views.
2. Decode/inspect the whole bounded original without executing its stylesheet,
   resolving external entities or loading remote schemas. Check all F1–F3 context
   and map each quotation to a precise version-bound byte range. An XML-decoded
   string is a derivative; escaped markup must not be substituted for raw bytes.
3. Acquire G1/G2 through the official GLEIF API, retaining exact responses,
   timestamps/digests, JSON pointers, queries, returned counts/pagination,
   record update/validation dates, related records and exceptions. Keep later
   observations distinct from the February 2025 filing. Record unsuccessful
   queries and rejected matches. Do not convert API JSON into “original CDF”.
4. Publish a new attributable reference version after review. Preserve v0.1 and
   explain corrections/disputes; do not adjust references to fit later system
   output. A second reviewer can follow the citations without reading JSON.

See the [capability assessment and next-task proposal](INV-001-capability-and-next-task.md)
and [cycle observations/measurement plan](../research/INV-001-cycle-01.md).
