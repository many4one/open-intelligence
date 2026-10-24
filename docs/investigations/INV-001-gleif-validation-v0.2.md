# INV-001 — GLEIF validation v0.2

Author: Codex; 24 October 2026 (Europe/Berlin), independently of application
output. **G1 and G2 remain UNRESOLVED.** No official entity, relationship or
reporting-exception record was available. This is blocked validation, not a
negative GLEIF search or proof of entity/relationship absence.

## Scope and evidence

| Candidate | Proposed correspondence from v0.1 | Official endpoint and observed attempt |
| --- | --- | --- |
| G1 — `2549009GCAXB65G4OZ82` | H: Tether Holdings, S.A. de C.V. | [GLEIF entity endpoint](https://api.gleif.org/api/v1/lei-records/2549009GCAXB65G4OZ82), A-G1: proxy CONNECT 403, no origin response. |
| G2 — `984500967FB0F9003A22` | I: Tether Investments, S.A. de C.V. | [GLEIF entity endpoint](https://api.gleif.org/api/v1/lei-records/984500967FB0F9003A22), A-G2: proxy CONNECT 403, no origin response. |

The [acquisition ledger](INV-001-acquisition-v0.2.md#direct-attempt-ledger)
records the precise timestamps, headers and failures. Following the denials,
no further API request, parent/exception URL guessing or alternative transport
was attempted. No attributable official GLEIF snapshot was present in the
repository's investigation records. Existing 2021 LEI-CDF example assets concern
a fixed test corpus and provide no evidence about G1/G2. No company register,
historical snapshot, wider GLEIF query or new mirror search was performed.

The mirror discoveries recorded in [v0.1](INV-001-reference-v0.1.md) remain
discovery provenance; their names/fields are not promoted to official GLEIF
observations in v0.2. Failed requests expose no official record counts,
pagination, JSON pointers, dataset version or record dates.

## Candidate-by-candidate validation

| Required check | G1 | G2 |
| --- | --- | --- |
| Candidate string: 20 uppercase alphanumeric characters; expanded decimal value mod 97 equals 1 | Pass, locally checked | Pass, locally checked |
| Official LEI assignment/existence | Unverified: response blocked | Unverified: response blocked |
| Legal name/other names | Unavailable | Unavailable |
| Legal jurisdiction and entity form | Unavailable | Unavailable |
| Registration authority and local registration identifier | Unavailable | Unavailable |
| Registered/headquarters address; validation sources | Unavailable | Unavailable |
| Entity status; LEI registration status | Both unavailable; these statuses are distinct | Both unavailable; these statuses are distinct |
| Initial registration, last update and next renewal dates | Unavailable | Unavailable |
| Entity events, historical names and successor context | Unavailable | Unavailable |
| Direct accounting-consolidating parent record, dates/status | Not examined: required official record/links unavailable | Not examined: required official record/links unavailable |
| Ultimate accounting-consolidating parent record, dates/status | Not examined for the same reason | Not examined for the same reason |
| Reporting exceptions, category/reason and dates | Not examined for the same reason | Not examined for the same reason |
| Reliable bridge to February 2025 SEC identity | None verified | None verified |
| Identity disposition | **UNRESOLVED**, neither confirmed nor rejected | **UNRESOLVED**, neither confirmed nor rejected |

The local check expands A–Z to 10–35 and evaluates the resulting decimal string
modulo 97. It checks identifier syntax/check digits only. No official GLEIF data
is needed or implied, and a valid checksum establishes no legal name, assignment,
record validity or match. This is a research calculation, not application
processing or a new LEI integration.

No official field values are copied from a candidate's proposed SEC name. The
SEC CIK identifies an EDGAR filing context; no observed GLEIF registration
identifier links it to G1/G2. A candidate could be a differently dated entity,
renamed entity, predecessor or unrelated namesake; these possibilities are not
resolved by the available evidence.

## Identity, time and relationship interpretation

Accepting a match requires a reliable, attributable identifier bridge, such as
the same local registration number in official dated records connected to the
SEC identity. Compare name history, jurisdiction, identifiers, addresses,
validation sources and events; do not confirm from a similar name/address.
F3's successor-in-interest wording does not itself supply that bridge or merge
Tether Investments Limited with I or G2. No candidate is rejected simply because
the API is inaccessible.

The observation date is 24 October 2026; **official GLEIF record dates and
snapshot dates are unknown**. Even a later successful current record must be
distinguished from the filing's 7 February 2025 context. No LEI assignment,
historical legal continuity, corporate role or parent status as of either date
is confirmed here.

GLEIF Level 2 refers to **accounting-consolidating parents**, as explained by
its [official Level 2 guidance](https://www.gleif.org/en/lei-data/access-and-use-lei-data/level-2-data-who-owns-whom),
cited and checked in v0.1, not freshly retrieved here. These relationships
must remain distinct from beneficial ownership, equity ownership, control and
personal roles. An unavailable parent or a reporting exception would not prove
no ownership or parent relationship. GLEIF's
[data terms](https://www.gleif.org/en/meta/lei-data-terms-of-use), likewise carried
from v0.1, do not override current service/network restrictions.

**Outcome:** 0 official entity records validated, 0 relationship records
validated, 0 exception records validated and 0 confirmed cross-source matches.
These are completed-check counts, not dataset result counts. Parent, exception,
match/rejection rates and coverage of the broader network are unavailable.
Resume only with authorized official data, recording actual bytes/version,
record dates, field pointers, returned relationship/exception links and
pagination. The missing evidence remains explicit in
[reference v0.2](INV-001-reference-v0.2.md) and its
[manifest](INV-001-evidence-manifest-v0.2.json).
