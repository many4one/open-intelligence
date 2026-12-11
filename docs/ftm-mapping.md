# Entity store and FollowTheMoney mapping

The entity store (`src/open_intelligence/graph/`, SQLite at `<store>/graph.sqlite3`)
keeps entities, relationships and the source assertions behind them. FollowTheMoney
(FtM) is the exchange format. FtM is not a runtime dependency: the store uses a
vendored subset of the FtM 4.11.1 schemas (`graph/ftm_schema.json`, MIT, regenerated
with `scripts/extract_ftm_schema.py`). CI checks the export against the real library.

## Model

| OI table | Content | FtM |
|---|---|---|
| `entities` | canonical entity: id, FtM schema, hard identifier or source scope | entity (`Person`, `Company`, `LegalEntity`, `Organization`) |
| `relationships` | canonical relationship: schema, source, target, normalized role | interval entity (`Directorship`, `Ownership`, `UnknownLink`) |
| `assertions` | one source's statement: original SHA-256, locator, exact quotation, quotation status, extractor/model, semantic-support verdict, note, asserted values | not representable (sidecar) |
| `statements` | property values, each tied to an assertion | merged property values |
| `sources` | original: SHA-256, retrieval id, provider, URL, retrieval time, restrictions | `Document` (fileName, sourceUrl, retrievedAt, publisher, mimeType), linked via `proof` |

## Identity and idempotency

- Hard identifiers give the entity id: `oi-lei-<LEI>`, `oi-sec-cik-<CIK>`, `oi-icij-<node_id>`.
  The same identifier from any source is the same entity.
- Without one, the entity is scoped to its source document
  (`oi-name-<hash(normalized name, source SHA-256)>`). Equal names in different
  sources are never merged; `name_candidates` reports them as hypotheses only. A GLEIF
  LEI entity and an SEC CIK entity for "Tether Holdings" therefore stay two entities.
- A canonical relationship is `(schema, source, target, normalized role)`. Dates,
  amounts and percentages belong to assertions, so different or conflicting values
  from different sources are kept side by side under one relationship.
- Assertion ids hash target, source SHA-256, locator, quotation and asserted values,
  never the import time. Re-importing the same original adds nothing.
- `graph revoke-source <sha256>` removes everything derived from one original
  (ADR-040), including entities and relationships no other assertion supports.

## Mapped sources

| Source | Mapping | Evidence |
|---|---|---|
| GLEIF LEI record | `LegalEntity` (name, leiCode, jurisdiction, address, ...) | JSON pointer, `registry_field` |
| GLEIF reporting exception | extension on the LEI entity | JSON pointer |
| GLEIF relationship record | `Ownership` parent → child | JSON pointer |
| SEC Schedule 13D XML | issuer `Company`; reporting persons `Person`/`Company`; `Ownership` with shares and percentage; signature titles → `Directorship` (only if signer and organization match reporting persons of the same filing exactly) | exact element bytes, `exact_in_original` |
| AI analysis (files written by `analyze-original`, removed on 2026-12-11) | verified entity findings; relationships as `UnknownLink` with the predicate as role; claims are not imported | quotation bytes, model, prompt version, support verdict |
| ICIJ Offshore Leaks CSV | nodes → `Company`/`LegalEntity` with `icij` identity; edges → `UnknownLink` with ICIJ's label; address nodes skipped | archive SHA-256, member, row |

SEC 13D and GLEIF parsing is format-specific parsing of structured sources, not
document understanding. AI findings stay AI interpretations: a verified quotation
shows the source contains the text, the support verdict is a model judgment, and
neither is corroboration.

## Evidence and disclosure checks

- `graph import-analysis` does not trust the `verified` flag, status or byte range in
  an analysis file. Each quotation is checked again against the original bytes at the
  stated range (`ai.evidence.Verifier.check_location`); findings that fail are skipped
  and counted, and the stored status is the one determined at import.
- `graph show` and `graph export-ftm` use the original store's permission check for
  every original that contributes to the output (for `show` including name
  candidates): the operator authority and both the restrictions stored with the
  original and the provider's current trusted restrictions must permit `read` and
  `reference`. Restrictions only narrow, they never authorize. If any contributing
  original is not permitted, deleted from the original store, or its provider has no
  trusted restrictions, nothing is shown or written.
- Limits: `--actor` is a recorded name, not authentication; there is no user or tenant
  model. The original store has no dedicated export operation, so `export-ftm` checks
  `read` and `reference`; files it writes are outside the system's control. A graph
  rebuilt from an FtM export in another store fails these checks until its originals
  are stored there too.

## What FtM cannot carry (sidecar `oi-sidecar.json`)

`graph export-ftm` writes `entities.ftm.json` (FtM JSON lines) and the sidecar.
FtM plus sidecar rebuilds the store exactly (tested); FtM alone loses:

- source SHA-256 (FtM `contentHash` has no algorithm), locator (byte range / JSON pointer), quotation status
- the exact quotation (FtM `proof` points to a document, not a passage)
- extractor and model provenance, semantic-support verdicts, notes
- which source asserted which value (FtM merges values per property)
- OI extensions without an FtM property: Person CIK (FtM `Person` has no `cikCode`),
  voting/dispositive powers, GLEIF reporting exceptions, ICIJ extra columns
- original values before FtM normalization (e.g. country `SV` → `sv`)
- identity basis (source-scoped vs. hard identifier)

## Tether demo

`python scripts/tether_graph_demo.py STORE_DIR` stores the verified fixtures, imports
them twice and shows that the second import adds nothing (7 sources, 6 entities,
5 relationships, 15 assertions). `open-intelligence graph show Devasini` then lists the
two `Directorship` relationships (President of Tether Holdings, Sole Administrator of
Tether Investments) and the `Ownership` of Rumble shares, each with the quoted XML
element and its byte range in the SEC filing.

## Offshore Leaks status

Only a format check: `.github/workflows/ftm-compat.yml` downloads the published CSV
archive, checks each member's columns against `graph/offshore_leaks.py` and imports
only rows whose name contains "tether" or "devasini" into a temporary store. No full
import yet. First run (archive sha256 `9e5faeed…`, 71.9 MB): all six members have the
required columns; 6 name-matched nodes and 19 of their relationships were imported, none
with a name identical to the SEC entities, so no candidate hints and no merges. The data is licensed ODbL / CC BY-SA and requires attribution to ICIJ;
its presence in the leaks does not imply wrongdoing.
