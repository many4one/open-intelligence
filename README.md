# Open Intelligence

Open Intelligence watches public sources through their official interfaces and tells a
person what is new or has changed on their topics and names: Bundestag documents, lobbying
registers, court decisions, company and identifier registers, later tenders and funding
calls. Every hit leads to the exact place in the stored original. A person decides what
matters; the system finds, sorts and cites, it does not judge.

Throughout, it must stay clear what a structured source reports, what a document claims,
what an AI interpreted and what is still an unverified hypothesis. A register entry is a
self-declaration; a quotation found in the original shows what the source says, not that it
is true.

**Status:** the project's state, goal, building blocks and order stand in one place,
[docs/plan.md](docs/plan.md) (German). Terms: [CONTEXT.md](CONTEXT.md); which architecture decisions apply now:
[docs/architecture/decisions/README.md](docs/architecture/decisions/README.md#geltungsstatus-heute-stand-25112026).
The frozen components (gold standard, report pipeline, `analyze-original`, review interface) were removed
on 2026-12-11; their last complete state is the tag `archive/eingefroren-vollstaendig-2026-12-11`. Parts kept without an active user today
(U.S. sources, the entity store) are listed in [docs/eingefroren.md](docs/eingefroren.md), as are the
`archive/*` tags of earlier experiments.

## Parliamentary documents and court decisions

```sh
export DIP_API_KEY=...   # personal key from parlamentsdokumentation@bundestag.de, or the public key on dip.bundestag.de
uv run open-intelligence dip search "Cum-Cum" "Cum-Ex" --from 2015-01-01 --actor "your-name"
uv run open-intelligence dip acquire "Cum-Cum" "Cum-Ex" --max-documents 30 --actor "your-name"
uv run open-intelligence dip acquire --number 20/1234 --actor "your-name"
uv run open-intelligence caselaw search "Cum-Cum" --court BFH --actor "your-name"
uv run open-intelligence caselaw acquire "Cum-Ex" --from 2020-01-01 --max-documents 10 --actor "your-name"
uv run open-intelligence caselaw acquire --file-number "I R 88/13" --actor "your-name"
uv run open-intelligence caselaw acquire "Wertpapierleihe" --source rii --court "BFH 1. Senat" --from 2014-01-01 --actor "your-name"
python scripts/source_pilot.py examples/pilot-cum-cum.json STORE OUT   # query file -> stored originals + inventory
```

- Every term is searched as a phrase; several terms are combined with OR.
  `search` lists, `acquire` stores; `--max-documents` is a hard limit.
- **DIP** (`search.dip.bundestag.de/api/v1`, API key required): searches
  document titles (the API has no full-text search) and adds documents of
  procedures (Vorgänge) whose title matches, within a separate limit
  (`--procedure-documents`, default 10). Per document it stores the
  metadata response, DIP's full-text response when available, and the official
  PDF. `--updated-since` restricts to recently updated documents.
- **Court decisions**, `--source neuris` (default): the API of the
  Rechtsinformationsportal des Bundes (test phase, incomplete data set;
  full-text search, court, date, file number). Stores the metadata response and
  the LegalDocML XML. `--source rii`: rechtsprechung-im-internet.de has no
  search API; candidates come from its official table of contents
  (court, date, file number), terms are matched locally in the downloaded
  XML, and only matching decisions are stored. That site refuses many cloud
  networks. A NeuRIS search ends after 20 pages, or when the service names a
  page it already sent; the output then says so in a note („stopped after 20
  pages, the search may have more results“). A field of a result in an
  unexpected format is passed over, not read as something else.
- Every fetch ends: an attempt that takes longer than 15 minutes is broken off
  and not retried, and a body cut short is never stored as complete. When a
  stored copy had failed verification and the fetched bytes replace it, the
  output says „replaced a stored copy that had failed verification“; in a case
  collection the note names no title.
- Decision date, document date, distribution date, record update and retrieval
  time are kept as separate fields.
- Repeated acquisition does not fetch a document part again while its source
  version marker is unchanged (DIP `aktualisiert`, RII `modified`). Parts
  without a marker (NeuRIS) are fetched again on every run; `--refresh`
  fetches everything again. Identical bytes are never stored twice; changed
  bytes become a new original. Keyword counts in the output are occurrences in the source
  text, not findings.
- Cite DIP as "Deutscher Bundestag/Bundesrat – DIP" with document type and number.
- The pilot exits with 0 (success), 2 (only optional sources failed), 3 (a
  required source failed) or 4 (failed). In the GitHub Actions pilot the store
  exists only on the ephemeral runner during the run; the artifact keeps the
  inventory and SQLite index for seven days, not the originals. A green run shows
  that storage works, not that a durable archive exists; durable storage needs a
  persistent `--store` (e.g. the Docker data volume on a server).

## Lobbying and foreign-agent registers

```sh
export LOBBYREGISTER_API_KEY=...   # required for the German register; LDA_API_KEY is optional
uv run open-intelligence lobby de search "Siemens" --actor "your-name"
uv run open-intelligence lobby de acquire "Siemens" --max-documents 10 --versions 1 --pdf --actor "your-name"
uv run open-intelligence lobby de acquire --number R001234 --actor "your-name"
uv run open-intelligence lobby us search "Microsoft" --actor "your-name"
uv run open-intelligence lobby us acquire "Microsoft" --year 2025 --type Q2 --max-documents 10 --actor "your-name"
uv run open-intelligence lobby us acquire --filing-id <UUID> --actor "your-name"
uv run open-intelligence lobby fara bulk --dataset registrants --dataset foreign-principals --actor "your-name"
uv run open-intelligence lobby fara search "Example Organization" --actor "your-name"   # local search in bulk data
uv run open-intelligence lobby fara acquire --registration-number 1234 --pdf 1 --actor "your-name"
uv run open-intelligence lobby fara list --status new --from 01-01-2026 --to 03-31-2026 --actor "your-name"
python scripts/lobby_pilot.py examples/pilot-lobby-registers.json STORE OUT
```

- Official interfaces, authentication, rate limits and storage rules:
  [docs/lobby-registers.md](docs/lobby-registers.md).
- The FARA API has no name search; `lobby fara search` searches the official
  bulk datasets stored locally and says so.
- Records are stored as served, with SHA-256 and the source's own dates and
  version markers; equal names across registers are never merged. A register
  entry is not a finding about a person or organisation.

## What exists

- **Source acquisition** with change detection by the source's own version markers: Bundestag
  DIP, federal court decisions (NeuRIS, rechtsprechung-im-internet.de), Lobbyregister des
  Bundestages, U.S. LDA and FARA, GLEIF, SEC EDGAR. Originals are stored with SHA-256, source
  URL, retrieval time and source restrictions, in a public area or private workspaces.
- **Earlier freedom-of-information requests** on FragDenStaat, searched and read through its public API; nothing
  is stored and no request can be sent: `python -m open_intelligence.acquisition.fragdenstaat suche "WORDS"`, or
  `anfrage NUMBER` for one request with its messages and attachments. The fields naming the requester
  are left out; a name written in a message can still appear.
- **Documents from internet addresses** (ADR-084): a person approves a list of addresses once, then each document is
  stored, given a text version and put into a case. robots.txt and its waiting time are kept; sign-ins, paywalls and
  bot checks are never passed; a page that reserves its text against AI is stored but not given to an external model
  (if its robots.txt expressly allows Claude and shuts out others only, Claude alone may read it).
  Documents go into the public area unless marked private. What failed is listed with the case. In the Redaktion on
  the page „Quellen“, or with `python -m open_intelligence.cases.addresses holen CASE ADDRESS …`: it first shows the
  list and prints the code that approves it; `liste CASE` shows what became of the addresses. Known limits: the terms
  of use of a site are not read, only listed AI services are recognised in robots.txt, sign-ins, paywalls and bot
  checks are recognised by simple marks, a consent page without a redirect not at all, and pages that build their text in the browser give no text.
- **The law as it was before a change:** the same command puts a page of gesetze-im-internet.de, or its copy in the Web Archive,
  into a case as „Bisheriges Recht“, also one saved by hand; how, says [docs/agents/lesung.md](docs/agents/lesung.md). It takes no part
  in comparisons or marks, and its text goes into no case package; while it is blocked as a whole, no package of the
  case is made. A reservation against AI stored for a page holds for the copies stored under their archive address too; the
  program does not know it if the page was never fetched, or if it was found in private in another workspace only. A research result shows old and new wording side by side under „Bisher und
  neu“. The program does not check that a copy is from before the change came into force; the texts are not the
  official publication.
- **Search** over stored documents: local extraction, structure-aware chunks, SQLite full-text
  index, optional semantic search with a local embedding model.
- **Exact evidence:** quotations are checked against the stored original and resolved to
  byte offsets; source integrity only, not meaning or truth.
- **Shared-wording detection** between two stored documents, without a language model
  (see [Find shared wording](#find-shared-wording-between-documents)).
- **Cases** (documents per research question with role, how each was found, and confirmation),
  collected from a DIP procedure and the Lobbyregister, compared over the Fassungen of a law.
- **Knowledge layer**: claims with quote or history evidence, evidence states, reviews, blocking and
  deletion; **articles** with passage review, versions, approval per purpose and a checked export; the
  **Redaktion** in the browser (127.0.0.1 only). The command line and the Redaktion use the same rules.
  On macOS `scripts/redaktion-starten.sh STORE_DIR` starts it without typing: a dialog offers the public area,
  the store's private workspaces or a new workspace with its protection level.
  For a double click, put a file `NAME.command` on the desktop that calls the script with the store directory.
  `scripts/uebungsbestand-anlegen.sh NEW_DIR` makes a practice store with three invented documents and a case;
  a short guide in German is [docs/redaktion-kurzanleitung.md](docs/redaktion-kurzanleitung.md).
  The writer and the checker of a flowing text (ADR-082) are started with `scripts/fliesstext.sh`: an order to a
  model outside this machine is estimated first, and sent only with a stated upper limit of its cost; the guide
  says how, and how the key is entered with `scripts/claude-schluessel.sh`.
- **Reading a case with a Claude session** (ADR-083): three readings and a checker collect rules, positions and their
  results as entries with verbatim quotes; code checks the quotes and makes a detailed report by time, result and
  party, and fills the quotes of a short reading version. The command `artikel` makes a finished article out of a draft and
  its quotes: numbered notes with pages, the list of sources, and the quotes on it (ADR-082). `python -m open_intelligence.redaktion.lesung_cli --help`;
  the rules for the readers: [docs/agents/lesung.md](docs/agents/lesung.md). Every command needs your
  consent, because what is read goes to an external model. Only documents whose source permits that are given out, and every output is recorded first.
- **Entity store** (SQLite) with FollowTheMoney export; equal names are never merged (kept, no active
  user today).
- **Docker** setup with a mounted data directory: [docs/deployment.md](docs/deployment.md).
- Safe XML processing, provenance records and replaceable model adapters.

Not built, and not planned now: monitoring orders, incremental runs, digests and the Lobbyregister compliance layer (they wait until
needed); server operation and tenants (dropped on 2026-12-31). See [docs/plan.md](docs/plan.md).


## Quick start

Requires macOS or Linux, Python 3.12 and [uv](https://docs.astral.sh/uv/). PDF text versions need `pdftotext`
(Poppler); on macOS it must lie under `/opt/homebrew`.

```sh
git clone https://github.com/many4one/open-intelligence.git
cd open-intelligence
uv sync --locked
uv run --locked pytest -q
```

Upgrading Python: `uv run --locked pytest -q tests/test_k3a_quote_compat.py` must pass before a new Python
version is accepted (the quote matcher relies on internals of `re` and was checked for Unicode 15.0; see
`documents/quote_match.py`).

Try it without network access: `uv run --locked python scripts/tether_graph_demo.py DIR`
stores retrieved SEC and GLEIF originals, builds the entity store and exports
FollowTheMoney. See [DEVELOPMENT.md](DEVELOPMENT.md) for details.

## Search and download sources

SEC requires a declared User-Agent with your name and contact email:

```sh
export OI_SEC_USER_AGENT="Your Organisation you@example.org"
```

```sh
# 1. Find candidates (nothing is downloaded except SEC's official name list)
uv run open-intelligence research "Company Name" --source all --actor "your-name"
uv run open-intelligence research --cik 320193 --form 10-K --actor "your-name"   # exact SEC lookup + filings
uv run open-intelligence research --lei 529900T8BM49AURSDO55 --actor "your-name"  # exact GLEIF lookup

# 2. Download and store originals for the company you chose
uv run open-intelligence acquire gleif <LEI> --actor "your-name"
uv run open-intelligence acquire sec <CIK> --form 10-K --max-filings 2 --actor "your-name"

# 3. Work with stored originals
uv run open-intelligence originals list --actor "your-name"
uv run open-intelligence originals show <ID> --actor "your-name"
uv run open-intelligence originals export <ID> --output copy.htm --actor "your-name"   # a personal working copy
uv run open-intelligence originals verify --actor "your-name"
uv run open-intelligence originals delete <ID> --confirm --actor "your-name"
```

- **Is the store whole?** (#207, Paket 12) `knowledge verify` and `originals verify` first check, read only and before
  anything opens them, every database the area reads: its own six (`index`, `documents`, `wissen`, `cases`, `graph`,
  `aussagenindex`), for a workspace also the public `index.sqlite3` and `wissen.sqlite3`, for the public area also
  every workspace's (for wholeness only, each named by its id). Each database gets SQLite's full `integrity_check`,
  except the document index (`documents.sqlite3`): by default it is only opened and its catalog read (a header that
  is no database, a file cut short, an interrupted write, another program writing it are found), and one line says
  „Der Dokumentindex … wurde nicht auf Schäden geprüft“; `knowledge verify --documents-index` checks its content too
  (exit 5 on damage; minutes at 100,000 documents). `originals verify` never checks its content and points to
  `knowledge verify --documents-index` (with the same `--workspace`) (#207 Paket 13, stage D).
  A damaged one is named with its file and not opened (exit 5; nothing is repaired, the way back is the last full
  backup); an interrupted write (a program that wrote was ended) is rolled back to the last saved state through the
  store's own connection, only while no other program writes, and said in a note; a database another program writes
  now, or one that cannot be opened for lack of permission, is "not checked" without waiting (exit 3).
  `originals verify --workspace NAME` names no file of another workspace. `knowledge verify` then compares the
  whole structure of every database of its area (each table, index and trigger) with the list shipped in the
  program (`data/schema_catalog.json`): a missing, changed or unknown object is a problem; a database of an older
  schema version is not compared (a note). **Before every output to third parties** (article and collection
  export, case package, comparison order, coverage page, FtM export, copy of an original to hand on) the same
  integrity check runs for the databases that output reads (never the document index), waiting up to 5 s for a
  writer, together with a check that every claim text and quote has the mark of its wording; anything found refuses
  the output with the file named, and nothing is written. An article's approval is refused too while a mark is
  missing (a collection's approval is not; its export is).
  **Limits:** foreign keys are not checked; the content of the search indexes is not compared with their texts
  (the output says „Inhaltsabgleich des Suchindex nicht geprüft“); with SQLite older than 3.44 (possibly in the
  Docker image) the search indexes are not checked at all, and the output says so; the files that are not databases
  (the deletion journal `deletions/*.json`, `workspace.json`, `research_releases/*.json`) are not checked; on a
  network drive SQLite's locks may not hold, so "nobody writes now" cannot be relied on there. A workspace's verify
  does not check the public `documents.sqlite3`, although the workspace's search reads it; the check before an export
  does not check the knowledge database of another workspace whose share it reads (one that cannot be read refuses
  the export as "unavailable"). The full check reads
  every page: with 100,000 documents `knowledge verify --documents-index` takes minutes because of the document
  index (without the option a fraction of a second); the check before an export reads only the smaller databases. What to do after a killed program: `docs/deployment.md`.
- **Names of a blocked original** (Paket 8): `originals list` (also `--json`) and `originals show ID` list an
  original whose text is blocked here in the knowledge layer (its own block or the public area's) by retrieval id,
  SHA-256, length, kind, times and restrictions only; its names (record id, for an imported file the file name, the
  addresses, and the metadata that names or describes it: file name, title, author, date, stated public address,
  who imported it, the site and the details of its checks) are withheld in the output and stay stored. Of its
  metadata only the rules stay visible (an allow-list: the decision on external AI without its site and reason, the
  ban on passing on in full (that it applies, without its source and reason), the workspace protection level, the
  source's terms). If the block data cannot be read, every name is withheld and the text line says „(name withheld)“
  without claiming a block. `documents status` uses the same rule for the captures of its records. These are
  inventory listings for the operator, who needs to act on the original: `originals list`, `show`, `legacy-list`
  and `verify`, and the document lines of `documents status` (text and `--json`), keep its SHA-256 and retrieval
  id; a blocked original's `STALE` line of `documents status` names no SHA-256 („(blocked original)“, with the
  same hint to run `documents rebuild-index`), while its entry in `stale_or_not_permitted` of `documents status
  --json` keeps it. In these listings the row of a blocked original is marked as blocked: „(blocked)“ at the end of
  its line of `originals verify` and of its document line of `documents status`, `"blocked": true` in `originals
  list --json`, `show` and the `documents_detail` of `documents status --json` (absent for any other original, and
  while the block data cannot be read). Known limit, kept by the owner's decision of 18.12.2026: an export obstacle
  for a blocked internal upload may still name it by the first digits of its SHA-256.
- **Deleting an original** (`originals delete ID --confirm`) works on three levels; keep them apart:
  1. *Logical deletion of the original*: its retrieval is removed from the store, and its bytes too once
     no other retrieval references them.
  2. *Cleanup of derived content*, in every affected scope (where it was stored and, for an original of
     the public area, every workspace):
     - the document index (chunks, full-text index, embedding vectors);
     - the knowledge layer: text versions, quotes, history snapshots and review notes are deleted, and
       every repetition of a deleted quote of 20 characters or more in claims, articles, passages,
       comments, notes and export records is replaced by `[gelöscht]`, also where it is written without the
       quotation marks and sentence punctuation at its ends (see "No reuse of blocked content"). A verbatim claim resting on it is
       deleted with its source reference. A changed article version loses its approvals and passage
       reviews;
     - the entity store, analysis results, and stored reports that used this original (other reports
       are not touched). A report that itself recorded another capture of the same bytes stays while that
       capture is stored and permitted. Its provenance is not rewritten: `captures`, quotes, byte offsets
       and the rendered pages stay as they were made, and the deleted capture is listed under
       `withdrawn_captures`. A report that recorded only the deleted capture is removed; no other copy is
       named as its source.
     **Not deleted:** claims a person wrote in their own words on this source stay. Any quoted wording
     in them is replaced, and they are hidden until a person releases their text (`claim release`),
     but a paraphrase or summary of the source is still stored. Deleting such claims too is planned in
     the security strand (`docs/schutzziele.md`). The cleanup is therefore not a complete deletion of
     everything that was ever said about the source.
     **Identifiers are never erased:** the short names of articles and collections (slugs) and the names of
     cases consist only of lowercase letters, digits and hyphens and are keys of links, addresses, exports and
     the case checks. The recognition of deleted wording needs spaces between words and never matches them, so
     nothing in them is erased, whatever they say. Put nothing confidential into these names (a project's
     secret name, a sentence from a source). A case name stays even after its case is deleted (in the record
     of deleted cases, which keeps a later case of the same name apart), and an article or a collection keeps
     its slug (`data/content_contract.py`, `EXCEPTIONS`).
     Derived content stays only where another copy of the same bytes *backs* it: a copy in the same
     partition (for an original of the public area also another public one) that permits reading,
     processing and keeping it. A public copy never backs a workspace's own deletion. Deletions and every write of
     derived content (indexing, a text version, a graph import, a report, an analysis) are serialized
     across processes by one lock: a write checks under it that its original is still stored and commits
     before any deletion can run, so nothing of a deleted original is stored again.
  3. *Physical destruction* is kept apart, in two parts:
     - inside the database files, SQLite `secure_delete` overwrites deleted rows (original store, document
       index, knowledge layer, entity store). The full-text table of the document index overwrites the
       entries of a removed original at once (FTS5 `secure-delete`) and removes it in small transactions, so
       a deletion holds no other program for long; an index made before 19.12.2026 is converted once, at its
       first removal, and the command says so (it needs SQLite 3.46.1 or newer, docs/deployment.md). Each
       step also replaces the separator keys FTS5 keeps per page of the index, so no word of the removed
       original stays there as a key, and deletes the segments a running merge has already copied (since
       20.12.2026; what removals before left is cleaned once, at the next removal from that index, and the
       command says so, docs/documents.md).
       A limit at file level (ADR-080 section 5): older copies of cells that SQLite leaves in the unused
       space of its pages when it rebuilds them are not overwritten, so pieces of a deleted text can stay in
       the bytes of a database file although no row holds them. Every deletion says so in one German
       sentence; `knowledge compact` writes every database of the scope anew (`VACUUM`), after which none
       is left (docs/deployment.md, "When to compact"). It refuses, changing nothing, while a deletion runs
       or is open, another program writes or the free space is too small (about twice the largest
       database), and changes no content. At 100,000 documents the document index (49 GB) took 16 minutes,
       during which nothing else can use it, and needed about 100 GB of free space;
     - on the storage medium (journal files that were already deleted, file-system copies, SSD cells,
       backups) nothing is guaranteed.

  No partial cleanup is silent. Every failure is shown (`NOT CLEANED: …`), the command ends with exit
  code 4, and the deletion stays pending in its journal (`<store>/deletions/`). `originals purge-derived
  --confirm` finishes pending deletions, also after a stopped process or a restart, and can be run again
  (`purge-derived ID [--sha256 SHA] --confirm` only one of them). It runs only for a deletion the journal
  records, with that retrieval id, SHA-256 and scope, and never touches an original that is still
  stored. Other `originals` commands warn while one is pending. While the cleanup is incomplete, nothing of the
  original is shown: every read checks the original first.

  **Not reached, and not reversible by this command** (besides claims in a person's own words, above):
  - exported folders, case packages, compare pages and folders the removed `report --out-dir` wrote outside the store;
  - copies outside the database files: backups, Time Machine, file-system and SSD remnants, journals;
  - content already sent to an external model provider (it cannot be recalled; ADR-039 records what was
    sent).

  **What remains as a tombstone:**
  - the ground code, time and actor;
  - in the knowledge layer: the SHA-256, size and page count of the text version, character positions,
    the retrieval id and the Vorschrift labels of history references;
  - in the journal, until the cleanup is complete: retrieval id, SHA-256, scope, time and actor;
  - case members naming the original (label, note, address), which are reported, not removed; they stay stored,
    but the case page, its document pickers and `case show` do not show them, and `case order` refuses while a
    member names such an original (see „Fälle“ and „Documents that may not be shown“).

  This metadata is no content, but it can confirm that a known document was used. Quotes shorter than 20
  characters are deleted with their evidence but not searched for elsewhere.

  **Erasure of historical rows (K2, ADR-080).** Article versions, passages, reviews, approvals and recorded
  exports (of articles and collections) never change, except that deleted wording is erased from them, and each
  such change is bound to an erasure record in `wissen.sqlite3`: the deletion as its cause, the one cell, and for
  a cell with a stored hash the hash before and after (computed by the table's one hash rule). Triggers refuse
  every other change, also by direct SQL. An approval whose version or record was erased afterwards no longer
  counts (listed as lapsed, with the deletion as cause); an export whose record was erased is reported as
  "affected by a deletion". The wording erased is the one the deletion removes from the knowledge layer (the
  quotes of the deleted original and the verbatim claims on it); the same wording is erased from every wording
  column of every database of the workspace (cases, document index, entity store, index of originals).
  `knowledge verify` checks that the triggers are present and unchanged, that no record is open and that every
  erased hash follows its rule.

  **Proofs of model runs (K2, ADR-079 E-1).** A proof is a core without free text (`<run>.json`) and its texts
  (`<run>.texte.json`); the core holds each text only as a commitment. A deletion erases a text that holds the
  deleted wording **whole** (bound to an erasure order and records in `wissen.sqlite3`; the proof stays valid);
  a proof of a run that processed the deleted original is erased whole and is no proof any more. Proofs written
  before K2 (format v1) are overwritten in place when they hold deleted wording and are no proof from then on.

  **After updating to K2, once:** `originals verify --repair --actor "your-name"` writes the store's first
  deletion identifier; until then no output starts and no model run is recorded. Do the same after every
  restore of a backup (`docs/deployment.md`, "Backups and restores").
- A name can match several companies. Candidates are listed, never chosen
  automatically; you acquire by LEI or CIK.
- GLEIF: the LEI record plus direct and ultimate parent information. A
  reported reporting exception (for example "natural persons") is stored as
  such; no parent is ever inferred.
- SEC: name search uses SEC's official `cik-lookup-data.txt` (cached in the
  store for 24 hours). The submissions API is CIK-based. Only the most recent
  filings listed by SEC (`filings.recent`) are offered.
- Originals are stored under `--store` (default `./open-intelligence-store`, or
  `$OI_STORE`): `index.sqlite3` for metadata and `objects/` for the bytes,
  addressed by SHA-256. Identical bytes are stored once per scope (see below);
  every retrieval is recorded. There is no automatic expiry.
- The output says clearly whether nothing was found, several candidates
  exist, the provider is unavailable or rate-limiting, a download failed, an
  original was stored, or identical bytes were already stored. Exit codes:
  0 success, 1 nothing found, 2 usage/authorization, 3 partial, 4 failed,
  5 integrity check failed.
- Stored data is what the registry or filer reports, not verified fact.

## Public area and private workspaces

```sh
uv run open-intelligence workspace create case-1 --protection standard --actor "your-name"
uv run open-intelligence workspace protect case-1 --protection keine_externe_ki --actor "your-name"
uv run open-intelligence originals import notes.pdf --title "Notes" --author "Team" --date 2026-11 --workspace case-1 --actor "your-name"
uv run open-intelligence originals import paper.pdf --public-url https://example.org/paper.pdf --workspace case-1 --actor "your-name"
uv run open-intelligence acquire sec <CIK> --workspace case-1 --actor "your-name"
uv run open-intelligence graph import <ID> --workspace case-1 --actor "your-name"
```

- Without `--workspace` every command works in the **public area** (the store
  root). Only what the program itself fetched from public sources can be stored there (the official sources above,
  hearings, ministry pages, approved internet addresses), never an imported file.
- Every folder the store creates is readable only by its operator (mode 0700), also the parent folders of a
  store path that does not exist yet, whichever command comes first (also an export refused on a missing store); a folder that exists already keeps its
  permissions. The Redaktion's default export folder `exporte/` is ignored by Git (#207, Paket 5).
- `originals import` stores a file you chose in a workspace through the one import core
  (`acquisition/imports.py`), which the Redaktion uses as well. Its content type is decided from
  its content, not its name, and only the file's own name is kept.
- Every workspace has a **protection level** (ADR-071), set by you when it is created or later, and
  only ever made stricter: `standard` (external model processing only where you switch it on and
  every source permits it) or `keine_externe_ki` (no external model processing, whatever the sources
  permit). A workspace **without a level lets nothing out**: no released export, no external AI;
  workspaces created before this existed must be given one (`workspace protect`, or on the
  Redaktion's overview). No level permits upload, publication or sending content over the network.
  One check (`data/protection.py`) decides every way out; nothing is copied to temporary files
  outside the workspace.
- A **workspace** (`<store>/workspaces/<id>/`) holds one private investigation:
  its own originals, analyses and entity graph. Local files can only be
  imported into a workspace. A workspace can use public originals as inputs;
  everything it derives stays in the workspace. It cannot see other
  workspaces, and the public area cannot see it. Identical bytes in two scopes
  are stored separately.
- A file you downloaded from a public page is imported with `--public-url URL`:
  the URL is stored as its source. The URL is what you state; it is not fetched or
  verified, so **it never permits external model processing by itself** (ADR-072):
  add `--allow-external-processing` to permit it, which is refused if that website
  forbids it or the workspace's level is `keine_externe_ki`. Files imported earlier
  with an address alone lose that permission until imported again with the opt-in. A file from a website whose documents must not be
  passed on in full (bundestag.de hearing statements, ministry consultation
  statements) keeps that ban: it is marked `full_text_disclosure: false` and
  `case package --full-text` is refused for it.
- Any other imported file is internal material: it may not be sent to external
  model services unless you import it with `--allow-external-processing`. The
  output of a plain import says so.
- Analysis files are imported into the graph only from the same scope's
  `analyses/` directory.
- Stores created before this version: their originals become
  `unclassified` and are not used. `originals classify-public` shows which can
  become public (trusted public source, unchanged restrictions, SHA-256
  verified); `--confirm` classifies them and records who did it, when and why.
  No bytes or metadata are changed.
- This separates data for **one local operator**. It is not access control:
  `--workspace` and `--actor` are not authentication, and anyone who can read
  the store directory can read every workspace. There is no multi-user or
  multi-tenant security.

## Search stored documents

```sh
uv run open-intelligence documents process --all --actor "your-name" [--workspace case-1]
uv run open-intelligence documents search 'Mueller "40 percent"' --actor "your-name" [--workspace case-1]
# optional: search by meaning with a local embedding model (CPU or Apple GPU)
uv run --group embeddings python scripts/fetch_embedding_model.py ~/oi-embedding-model   # once, Qwen3-Embedding-0.6B
export OI_EMBEDDING_MODEL=~/oi-embedding-model
uv run --group embeddings open-intelligence documents embed --actor "your-name"
uv run --group embeddings open-intelligence documents search 'Wer ist verantwortlich?' --mode hybrid --actor "your-name"
```

Local extraction (HTML/XML/text/JSON deterministic; PDF and DOCX with the optional Docling
group), structure-aware chunks and a SQLite FTS5 index per scope; optional semantic and
hybrid search with a local embedding model. Results are shown only
if their originals are still stored and permitted. An original whose text version is blocked or deleted in the
knowledge layer (in the scope, or for a workspace in the public area) is not processed: `documents process`,
`documents rebuild-index --reprocess` and the Redaktion refuse it (`REFUSED`, without its wording), because the
owner's decision of 17.12.2026 allows it only with a recorded permission and none can be recorded yet. A deletion
while an original is extracted leaves nothing of it in the index. Details, formats and the offline
Docling installation: [docs/documents.md](docs/documents.md).

Embedding compatibility checks the model files and the full profile (including prefixes
and token limit). The existing `digest` field keeps its file-digest meaning; `profile_digest`
is separate. Matching legacy indexes remain usable without migration. Replacing an
incompatible profile requires `documents embed --replace`; stale batches cannot write
vectors after a profile change or into a different chunk under a reused SQLite row ID.

## Find shared wording between documents

```sh
uv run open-intelligence compare examples/vergleich-jstg2007.json --out NEW_DIR --workspace fall-jstg2007 --actor "your-name"
```

A comparison order (JSON, format `open-intelligence/comparison-order/v1`) names source
documents (for example lobby letters) and target documents (draft, committee report,
enacted law) by the SHA-256 of their stored originals. The workspace is the one of the command line
(`--workspace`); an order that names another one is refused.
`compare` checks every source against every target and writes static pages to `--out`:
`index.html` (a matrix of passages and shared words per pair), one side-by-side page per
pair with matches (`paar-S1-T2.html`; differing words marked, page and character range
on both sides, link to the original at that page) and `ergebnis.json` (all locations,
parameters and the hash of the order). The pages need no server, network or JavaScript;
open `index.html` in a browser. Passages made only of statute references (`§ 43 Abs. 1
Satz 1 Nr. 1 …`) are counted separately and folded away.

### What leaves a workspace as a file (ADR-079)

Every command that writes content out of the store asks one decision first (`data/protection.py`) and
writes through one writer (`data/output.py`). There are two kinds of output, and a command produces one of
them, never the other instead:

| Kind | Commands | Decided for |
|---|---|---|
| **Internal working output** (yours, not for passing on) | `compare`, `case compare` (the local view), `originals export` (a personal working copy), the preview and the Markdown working copy of an article (also as downloads in the Redaktion) | the workspace's level and its blocks |
| **Output to third parties** | `case package`, `case coverage --out`, `case order --output`, `originals export --for-third-parties`, `graph export-ftm`, the released exports of articles and collections | the same, and the rules for passing on |

What this means when you use them:

- **A workspace needs a protection level.** Without one, or with one this version does not know, none of
  these commands writes anything (`workspace protect`).
- **Nothing is overwritten.** The target must be a new file, or a new or empty folder. `compare` and
  `case compare` have no `--replace` any more; write a second run into a new folder. The same holds for
  a preview, a working copy, a coverage page and an order file.
- **The content is made inside the store** (`<store>/ausgaben/`), decided for exactly its files, and only
  then moved to the target. A refusal leaves nothing in the target.
- **Outputs to third parties** are refused if an original they rest on is blocked, no longer stored, has a
  stored copy whose rules do not permit reading and referencing, or is an internal upload without a public
  origin (import it with `--public-url` if it comes from a public page). A case counts with all its
  members, also proposed ones, and must not change while its output is made.
- **Full texts handed on.** An original goes to third parties in full only if its source is official, or
  with a permission you recorded for it (`case package --full-text KEY=REASON`; the release note and the
  decision name it as your statement). A ban of the source on passing its documents on in full is never
  lifted by a reason. `originals export --for-third-parties` hands on official documents only.
- **The local compare view** shows the stored texts in full, also of internal uploads. Its start page and
  its `ergebnis.json` say that it is an internal working view. To hand a comparison on, build a package.
- **Reports in a package** (`--report`) are your own text. A file inside the store, a working copy of an
  article, a text that cites claims or shares, and a text that repeats wording that is blocked here or
  shared by another workspace are refused. What you write in your own words is not checked.
- If recording a released export or a package fails after its files were moved, the files are removed
  again (only what was placed, nothing else at that name), or the error says where they lie. A process
  killed between the move and the record leaves files without a record; check the target then.
- A workspace at `keine_externe_ki` writes nothing into a folder a synchronization service uploads
  (iCloud Drive, Dropbox, OneDrive, Google Drive and similar; recognized by the path, a heuristic).

Once a file lies in its target, the system cannot take it back; what you do with it is yours to decide.

### What is sent to a model (ADR-079)

No `open-intelligence` command sends text to a chat model (`analyze-original` and `report`, which did,
were removed on 2026-12-11). Writer and checker of a flowing text (`scripts/fliesstext.sh`) and the buttons „Kurz
nachfragen“ and „Anderer Stil“ of the Redaktion do, through the adapter and its guard. Every single request through the adapter, also a repeated one, is
decided right before it is sent, for exactly its bytes and the address it goes to; the connection is made
directly (no proxy, no redirect followed). Where a model runs decides what it may get:

| Endpoint | How it is recognized | `standard` | `keine_externe_ki` |
|---|---|---|---|
| **local** | registered for the workspace with its literal loopback address, and before every request: connected to that address, the registered process holds the port, the registered model is served | allowed; if the process cannot be checked: sent and recorded as "not verified" | only if the process check passed |
| **administratively trusted** | listed in `OI_TRUSTED_MODEL_ENDPOINTS` (your own remote machine, also behind a tunnel on `localhost`) | only originals that permit external processing | refused |
| **external** | everything else | only with the operator's express permission for the call, and only originals that permit external processing | refused |

```sh
uv run open-intelligence workspace register-model-runtime fall-2 --base-url http://127.0.0.1:11434/v1 \
  --runtime ollama --model qwen3.6:27b [--model-digest SHA256] --actor NAME
```

A registration is your statement. "Local" says that the endpoint is registered and addressed on this
machine; it is **not** proof that the runtime sends nothing on, and network isolation is not enforced: keep
the runtime without network access while it serves protected content. **Enforced network isolation is an
open requirement: it has to be implemented and accepted before this is used productively with confidential
documents** (`docs/schutzziele.md`). A listing in
`OI_TRUSTED_MODEL_ENDPOINTS` never makes an endpoint local. Every run leaves a proof in the workspace
(`modell-laeufe/`): which requests were decided and sent, to which class of endpoint, with which checks; it
holds digests, no text. Error messages and logs hold neither the text of a request nor a key.

A registered local runtime gets passages of internal files; its plain-HTTP loopback address is accepted. The
process at the port is looked at before the request and again after the answer; if it changed, the answer is
not used and the proof says "not verified" (the request itself is out by then). **Without the proof of its
run there is no result:** a caller of the adapter that cannot record the proof keeps nothing of that run.

### Cases: collect documents under a question, generate the order

Instead of writing the order by hand, collect the documents in a case. A case lives in
the area it was created in (`cases.sqlite3` of the public area or of a private
workspace), so it can only contain originals that area may read.

```sh
uv run open-intelligence case create jstg2007 --title "…" --question "Wer hat mitgewirkt?" --workspace fall-1 --actor NAME
uv run open-intelligence case add jstg2007 SHA256 --role source --label "Brief, 20.12.2002" --found-by "UA-Akten" --workspace fall-1 --actor NAME
uv run open-intelligence case import jstg2007 examples/vergleich-jstg2007.json --workspace fall-1 --actor NAME
uv run open-intelligence case show jstg2007 --workspace fall-1 --actor NAME
uv run open-intelligence case compare jstg2007 --out ANSICHT_DIR --workspace fall-1 --actor NAME
```

Each member records its role (`source`, `target`, or `hint`, which is not compared), how
it was found and by whom, and whether it is `proposed` or `confirmed` (`case confirm`). Every
confirmation is recorded with who confirmed which member and when, and an optional `--note` saying
why (as `case project --confirm` does for a whole Regelungsvorhaben).
A collection run (`case collect`, `case hearing`, `case consultation`) adds nothing twice; when it
finds an original that is already a member in the same role but was found another way, its notes
name that member and how it was found.
When a run stores a **newer version** of a document that is already a member (a corrected Drucksache, a
changed register statement, a new `v=` version of a ministry statement, or a register statement whose text
was missing at first and is published later), the member keeps the version it has, so comparisons and
packages stay reproducible, but never silently: the run's output names the member („member 5 (…): the
source has a newer version …“ or „the register now has a text for this statement“), once per member, also a
member the run did not find again (a register statement the newly stored entry no longer contains: „… no
longer contains it“) and also when a source ended the run half way, and so do `case show`
(a `note:` line under the member, `newer_versions` in `--json`), the case page of the Redaktion and
`case package` (a note before the package is made, and the section „Neuere Fassungen der Quellen“ in the
release note, `newer_versions` in `freigabe.json`, without the newer original's checksum). A register
statement is compared field by field (found again by its number), so a change of another statement of the
same entry is not named. To use the newer version, remove the member (`case remove … --reason`) and collect
again: the newer version is proposed for confirmation. Nothing is said about a newer version that may not be
shown here (blocked, withdrawn, or not readable now), nor about a member that may not be shown; hand imports
are never compared. Every source that holds the member's bytes is looked at (the same Drucksache reached
through DIP and through a hearing page, or also imported by hand), and in a run also the source of the
document it just stored if it is of the same kind (DIP's full text beside a member's PDF is another part of the
same document, not a newer version of it), but of each source only its newest stored version. Only the confirmed sources and
targets a package compares are named in the package and its release note.
`case compare` compares confirmed sources against confirmed targets (targets with a date in
date order, so the earliest version comes first) and writes the generated order
(`auftrag.json`) next to the pages. Membership in a case only says that a document was
collected for the question; it does not say the author took part in the law. `case delete`
removes a case and its member list; the stored originals stay. It also removes the record of the packages
released from the case (owner decision 16 of 19.12.2026): they are no longer listed or checked anywhere. The
release note `freigabe.json` in each package folder stays as it was.
`case correct NAME` corrects what was typed into a case in place: `--title` and `--question` of the case,
`--label` and `--note` of a member (`--member ID`), `--query` and `--note` of a recorded search (`--search N`,
counted from 1). Member ids, S1, T1 … and every decision on a member stay; earlier packages and their release
notes keep what they said. A corrected label is recorded as a person's; for a DIP document the printed-matter
number of its old label is kept, so `case collect` still finds the bill's versions by it; a number a person types
into a label never drives a search. A member whose document may not be shown here now (blocked, withdrawn or
deleted, or a copy whose rules no longer permit reading) is not corrected; the message points to `case remove`.
Every corrected field is one line: no control character and no line or paragraph separator. A corrected field that
repeats hidden or shared wording, or holds `[[`, is refused (see „Fields beside the text“ below). A corrected member
records who corrected it last and when (with its Fundweg); what it said before is not kept, and a correction of the
case's title or question or of a search is not recorded at all (known limit; no schema step in Paket 9).

The pages follow the German UX standard KERN (<https://www.designsystem.gov.de>): Fira Sans,
KERN colours in light and dark mode, and a visible keyboard focus. `case compare` copies the
KERN stylesheet and fonts into `kern/` next to the pages (about 900 KB); nothing is loaded
from the network and the pages still need no script. Licences: KERN EUPL-1.2, Fira Sans
SIL OFL 1.1 (see `src/open_intelligence/comparison/kern/README.md`).

A target can carry its kind of version (`referentenentwurf`, `gesetzentwurf`,
`beschlussempfehlung`, `gesetzesbeschluss`; `case add … --kind`, or `kind` in an order).
Targets collected with `case collect` get it from the DIP procedure position or, for a
draft bill, from the register; `case show` prints it, and the order and `ergebnis.json`
carry it. A Beschlussempfehlung is the committee's synopsis, not a complete version of the
law (see [CONTEXT.md](CONTEXT.md)).

For each target with a kind, `ergebnis.json` also holds its structure (`structure`): the
Artikel, the Vorschriften (§) and annexes (Anlagen) of every Artikel that enacts a law, and
the Begründung sections (`Zu Artikel …`, `Zu § …`), each with character and UTF-8 byte
offsets into the text as compared. Amending Artikel stay one block; tables of contents, page
numbers and division headings are not part of a Vorschrift. Annexes placed after the closing
Artikel (as in ministry drafts) belong to the law before them. For a Beschlussempfehlung only the
Begründung sections of its report are read. This is format-specific parsing of German
statute texts (`comparison/structure.py`), without a model.

For each version of the law, `ergebnis.json` also lists its amending instructions
(`amendments`, `comparison/amendments.py`, without a model): each numbered instruction of an
amending Artikel with the amended law (name from the Artikel title, abbreviation from a
maintained table, e.g. BGB, KWG, EStG) and the amended provision it targets: `BGB|§ 356b`,
`EGBGB|Artikel 247 § 6`, `EGBGB|Anlage 9`, or `BGB|sonstige` for the table of contents,
headings and anything without a recognisable target. Numbered lists inside quoted new text
are not instructions; an Artikel with a single unnumbered instruction is read too. When the
PDF extraction moved an instruction's number into the quoted text before it, the number is
inferred between its neighbours from the unnumbered instruction after the quote and marked
`number_inferred`. When it put numbers ahead of their heads (among the sub-items of the
instruction before, after its head ending in a colon, or several numbers in a row), the
numbers get the next heads that name a § in order, marked `head_moved`. A title wrapped onto
the next line ("… der Bundesanstalt" / "für Finanzdienstleistungsaufsicht") is read to its end. A note after the Artikel title ("[1.1.2027]") is not part of the law's name.
`history.amended` follows these amended provisions through the versions, matched by law and
number: `erste Fassung`, `neu geändert`, `geändert` (the wording of its instructions differs),
`redaktionell geändert` (only the spelling differs), `unverändert` or `Änderung entfallen` (the
version no longer amends it), with a word diff of the instructions. The state is always against
the version before: a provision amended again after a version that did not amend it is `neu
geändert`. Its page adds a reading aid for that step, its instructions marked against the last
version that amended it ("markiert gegenüber T1"); the reading aid is shown only, not stored in
`ergebnis.json`. Instruction numbers, page
headers and hyphenation do not count. A difference that is only a space between the same letters
("Abga benordnung" / "Abgabenordnung") comes from the PDF extraction and does not count either,
except for words that German spelling writes apart or together and that are printed so ("zu
Grunde" / "zugrunde", "auf Grund", "darauf folgend", "bereit zu stellen"; a short list in
`history._SPELLING`): that is a spelling change. One other difference makes the step `geändert`;
the diff marks spelling changes (`"kind": "Schreibweise"`) apart from changed wording, and the
detail page marks exactly the same words. An instruction number the extraction moved elsewhere is
left out of the comparison (`blank`); the stored text and its positions stay as they are. A page number
the extraction glued to an instruction number at a page start ("-56." for page 5, instruction
6) is read when it continues the counting; an Artikel that names its § once ("§ 5 wird wie
folgt geändert: 1. Absatz 1 …") gives that § to its instructions, and an instruction naming
only an Absatz gets the § of the one before.
A Gesetzesbeschluss "mit beigefügten Maßgaben, im Übrigen unverändert angenommen" is read as the
last step of both histories (`comparison/massgaben.py`, without a model): each Maßgabe is
traced to what it changes in the previous version (an instruction "Artikel 1 Nummer 28", a
Vorschrift "Artikel 3 § 2", a whole Artikel replaced or inserted, instructions it inserts),
those units get `durch Maßgabe geändert` (or `neu geändert` for what a Maßgabe adds), all
others `unverändert` (adopted unchanged); Maßgaben that name nothing traceable (the title of
the bill, Inkrafttreten) are listed under `history.massgaben.unresolved`.

`ergebnis.json` then holds the history of every Vorschrift and annex across the versions
(`history`; Referentenentwurf, Gesetzentwürfe and Gesetzesbeschluss in date order, never the
Beschlussempfehlung). A version that is not a complete text is left out and listed under
`skipped` with the reason, e.g. a Gesetzesbeschluss "mit beigefügten Maßgaben" that holds only
amending instructions, or a document in which no Vorschrift is found while the others have
some. Consecutive versions are matched Vorschrift by Vorschrift by title and
shared wording, not by number, so a renumbered § keeps its history; each match says whether
it is certain or a proposal to confirm. Each step has a state: `neu`, `geändert` (at least
one word differs; page headers, page numbers, hyphenation and spacing from the extraction do not
count), `redaktionell geändert` (only a listed spelling differs, as above), `unverändert`
or `gestrichen`, a word diff, and splits (`split_from`) and merges (`merged_into`) are
named rather than assigned to one side (`comparison/history.py`, without a model). A line with a
long run of spaces or tabs (an extraction artefact) no longer stalls the Verlauf or the search for
references: the patterns for page headers, page numbers, headings and citations take time linear in the
line and find what they found before (#207, Paket 5).

Each step of a Vorschrift's history also lists the statements that refer to it
(`statements`, `comparison/references.py`, without a model):

- **zitiert:** the statement cites it (`§ 12 Abs. 3`, `§§ 12–15 StromVKG`, `Artikel 1 § 12`,
  `Anlage 2`). The number is read in the version that was the latest on the statement's date
  and follows the Vorschrift through renumbering. A citation naming this law is `named`; one
  naming no law counts too (the statement belongs to the law's procedure) but is marked; one
  naming another law (`§ 13 EnWG`, `CEEAG § 341`, `§ 771 des Bürgerlichen Gesetzbuchs`, also at
  the end of a chain with `i. V. m.` or `und`: `§ 6 und § 61 VVG`) does not count, unless the bill
  amends that law (below). The law is read also after a line break, after `und Absatz 5a`, with an
  ordinal (`5. VermBG`) or split at a line end (`Bürger-lichen Gesetzbuche`). A marginal number
  (`§ 22, Rn. 3`) cites a commentary and does not count.
  A citation naming no law counts for a law of the bill the statement names somewhere: the
  only one it names, or, if it names several, the only one that has this number in the
  version (in a Mantelgesetz a bare `§ 1` can mean any amended law); not if it starts a
  heading line whose title does not fit the Vorschrift
  (`§ 1 Sachkundeprüfung` in a statement on another regulation). Citations without a date,
  from before the first version, or with a number the version lacks are listed under
  `unclear` with the reason, never guessed.
- **Wortlaut geteilt:** passages the text comparison found between the statement and the
  version, attached to the Vorschrift or annex that holds them.

Neither shows that a statement caused a change.

Citations of the laws a bill amends (`§ 356b BGB`, `§ 491 BGB-E`, `§ 34l GewO-neu`,
`Art. 247 § 6 EGBGB`, `§ 5 des Bürgerlichen Gesetzbuchs`) attach to the amended provision in
`history.amended`, as do passages a statement shares with an amending instruction. A citation of
a § the bill does not amend in that law is listed under `history.amended.not_amended`: the
statement asks about something the bill leaves as it is.

`case compare` shows all this on two kinds of pages, linked from `index.html`:

- `verlauf.html`: one row per Vorschrift and annex of the enacted law with its state in every
  version (renumbering, splits, merges and matches still to decide marked) and how many
  statements cite it or share wording with it; below it one collapsible block per amended law
  (laws with most references from statements first) with its amended provisions, the list
  "Im Entwurf nicht geändert", Maßgaben without a traceable target, and unclear citations.
- `geaendert-A….html`: one page per amended provision, its amending instructions in each
  version with a word diff, Maßgaben, and the statements in date order.
- `vorschrift-V….html`: one page per Vorschrift or annex, its text in each version with the
  words added or changed since the version before marked and removed words struck through,
  its Begründung, and the statements that refer to it, in date order between the versions,
  each citation shown in context and each shared passage linked to its side-by-side page.

```sh
uv run open-intelligence case matches stromvkg --workspace fall-2 --actor NAME
uv run open-intelligence case match stromvkg T1 "§ 42" T2 "§ 40" --same --workspace fall-2 --actor NAME
uv run open-intelligence case match stromvkg T1 "§ 25" T2 "§ 70" --different --workspace fall-2 --actor NAME
```

`case matches` lists what a person should decide: uncertain matches, splits and merges,
step by step through the versions, and the decisions already taken. `case match` records
that two Vorschriften (or annexes, `"Anlage 2"`; `"Artikel 1 § 40"` where a number occurs in
several Artikel) of consecutive versions are the same or not; a new decision on the same pair
replaces the old one. Decisions are kept in the case (schema v3; older case databases are
upgraded on first use), named by the version's SHA-256, carried in the generated order
(`assignments`) and applied by `case compare`: a confirmed match is certain, a rejected one is
never made.

#### Collect a law and the statements on it

```sh
uv run open-intelligence case create stromvkg --title "…" --anchor dip-vorgang:334922 --workspace fall-2 --actor NAME
uv run open-intelligence case collect stromvkg --dip-vorgang 334922 --workspace fall-2 --actor NAME [--draft-bill]
uv run open-intelligence case show stromvkg --workspace fall-2 --actor NAME
uv run open-intelligence case confirm stromvkg --role target --workspace fall-2 --actor NAME
uv run open-intelligence case confirm stromvkg --role source [--match printed-matter] --workspace fall-2 --actor NAME
uv run open-intelligence case coverage stromvkg [--out abdeckung.html] --workspace fall-2 --actor NAME
uv run open-intelligence case compare stromvkg --out ANSICHT_DIR --workspace fall-2 --actor NAME
```

`case collect` needs `DIP_API_KEY` and `LOBBYREGISTER_API_KEY` and calls the official
interfaces (one request per second). What it fetches is stored in the public area, as is what `case hearing` and
`case consultation` fetch: every workspace of this store can use it, nothing is put on the internet (ADR-084). It
stays in the workspace if that has the level `keine_externe_ki` or no level, or has blocked the document, deleted its
text, or done so with something resting on it (deleting a whole original is no block: fetched again it is
public, unless its text had been prepared and the very same file comes back). Copies a workspace already holds stay there; collecting again adds the public one.
Everything it finds is added as `proposed`:

- **DIP:** every document the procedure cites. Bill versions (Gesetzentwurf,
  Beschlussempfehlung und Bericht, Gesetzesbeschluss) become targets, compared as the
  official PDF; everything else (Bundesrat recommendations, plenary protocols, …) is a hint.
- **Lobbyregister:** entries found by searching the bill's printed-matter numbers and the
  short titles and abbreviations DIP gives in parentheses in the procedure's title or
  abstract (`--lobby-term` adds more), kept only if
  one of their regulatory projects names the printed matter (`match: printed-matter`) or
  the law in its title (`match: title`, weaker). `--topic-term Altersvorsorge` (repeatable) also
  searches a broader topic and proposes projects whose title or description contains it
  (`match: topic`): entries that lobby on the law without naming it. Their statements stay
  proposed until a person reviews them (see the review by Regelungsvorhaben below). Every search is recorded in the case with the number of hits the register
  reports and the number looked at; a search cut off by `--max-entries` (default 100) is
  reported. Each statement with text becomes a source,
  read from the stored register entry by JSON pointer; each entry is a hint. Entries and
  statements are self-declarations; the register notes that statements may be protected by
  copyright and may only be used within its limits.
- **Draft bill:** the register names the ministry's Referentenentwurf. With `--draft-bill`
  it is downloaded as the earliest target, but only if the PDF lies on the ministry website
  the register gives for it and the response is a PDF; without the option the links are
  listed. If the register names the ministry's page for the draft instead (BMJV does), the
  one PDF that page links on the same host is downloaded; the page is recorded with the
  original as the way to it, and the case member links the PDF. A page with no or several
  PDF links stores nothing and lists what it found. A draft bill whose title shares no word on
  its subject with the procedure's title (a register entry may name the draft of another law) is
  added as a hint, not as a version.

**Written statements of Bundestag hearings.** `case hearing NAME URL [--block N]` reads a public
hearing page on bundestag.de (a committee's hearing page, or a text-archive page that may describe
several hearings) and proposes its written statements as sources: only the documents the page lists
under "Stellungnahmen", never its agenda, record, list of experts or other links. Each statement is
stored as an original with the hearing's date, committee, topic and the printed matters the page
names; with several printed matters the note says that only the statement's text shows which one it
addresses. A page with several hearings is split into blocks (agenda, record, experts, statements);
`--block` takes one of them. The document's `resource/blob` id is its version marker, so a repeated
run downloads and adds nothing twice. Then every hearing statement is matched with the case's other
sources (5-word shingles): *already in the case* (Jaccard ≥ 0.8), *another version of a paper in the
case* (≥ 50 % of the shorter), or *new to the case*; `--match-only` repeats the match without network (the
page is not fetched, and a note says so).
Terms of bundestag.de (checked 23.11.2026): content may be downloaded for private use only; written
statements are works of their authors, stored on your own machine for analysis (text and data mining, § 44b
UrhG), quoted within § 51 UrhG and never passed on in full (packages show excerpts). The terms do not
forbid processing by external AI models, so it is permitted (ADR-067) when the operator switches it on.

**Statements from a ministry's consultation (Verbändebeteiligung).** `case consultation NAME URL`
reads a federal ministry's page of a bill (e.g. `…/0-Gesetz.html` on bundesfinanzministerium.de) and
proposes the statements it publishes on the draft: only the PDFs in a section titled "Stellungnahmen …"
(a heading or a collapsible panel), never the drafts, the ministry's cover letter to the associations
or links to other sites. Each statement is stored with ministry, bill, date of the draft and the author
the link names; the `v=` marker of the download link is its version, so a repeated run downloads and
adds nothing twice and a new version on the site is downloaded again. The statements are matched with
the case's other sources as hearing statements are (*already in the case*, *another version*, *new to
the case*; `--match-only` without network: also with a URL the page is not fetched, and a note says so).
`case consultation NAME` without URL lists the ministry
pages that the case's register entries name for their draft bills (no request). The connector reads
each site's robots.txt first, also that of a site a link redirects to (bmj.de now redirects to
bmjv.de), fetches nothing it excludes (bmas.de excludes every address with a query, so its download
links are not fetched) and waits 180 seconds between requests, as bundesfinanzministerium.de asks;
nothing is read from a site asking for longer or whose robots.txt cannot be read. Rules and addresses are
compared as octets after percent-decoding, as RFC 9309 asks (`Disallow: /geschützt/` also excludes
`/gesch%C3%BCtzt/`); in doubt the site's exclusion wins: a `Disallow` also applies when it matches only once
reserved escapes such as `%2F` are decoded, or only once an address encoded twice (`%25C3%25BC`) is decoded
again, an `Allow` only opens what it names exactly (`Allow: /a%2Fb/` does not open `/a/b/`, and an escape that is
not UTF-8, such as `%E4`, stays its own octet). The longest rule decides: an `Allow` counts with its decoded
length, a `Disallow` with its length as written; `Allow` wins a tie. A `%2A` or `%24` in a rule is a character,
not a wildcard. An answer that arrives
compressed (`Content-Encoding` other than `identity`, also when the header is repeated) is refused and not
stored, because its bytes are not the original (#207, Paket 5). A statement whose
link redirects to such an address is not fetched and is listed as a problem ("redirected to
www.bmjv.de: robots.txt of the site excludes this address"). Terms (checked 23.11.2026): the
imprint of bundesfinanzministerium.de forbids reproducing or distributing its texts without consent;
the statements are works of their authors, stored on your own machine for analysis (text and data mining,
§ 44b UrhG), quoted within § 51 UrhG and never passed on in full. External processing by AI models
is permitted for every ministry unless its website explicitly forbids it (ADR-067). The imprints of BMF,
BMAS, BMJV and BMG were checked and forbid nothing (23.11.2026); BMI and the economics ministry were not
checked (their sites answer automated requests with a bot check) and are permitted like any public website.

**External AI processing of public sources (ADR-067, amending ADR-066; ADR-072 for imported files).** A
document a connector read from a public website may be sent to an external model unless the website
explicitly forbids it; no check of the website is needed. A file downloaded by hand and imported with
`--public-url` needs the explicit `--allow-external-processing` in addition, because the address is only
stated (ADR-072). A recorded
prohibition (a `TermsCheck` with a quoted prohibition in `acquisition/common.py`, covering the site and its
subdomains; host names are compared in lower case, without "www." and a final dot) wins, also for
originals stored before it was recorded: before external processing both the restrictions stored with
the original and the current rule for its website are checked, so a later prohibition blocks an earlier
import and a more generous current rule never lifts a stored prohibition. A document reached through a
redirect (e.g. from bmj.de to bmjv.de) is decided by both websites, the one it was requested from and the
one that served it: a prohibition of either applies, when it is collected and before external
processing. Every stored original records the decision, the website (after a redirect each website),
the check if one was made and what was not checked (the documents' own text, and without a check the
website's terms). Files imported
without a public URL are internal and need `--allow-external-processing`. The operator still switches
external processing on per run, and permitting it never permits passing the full text on to people.
Originals stored before keep their stored, narrower restrictions.

**Review by Regelungsvorhaben.** A broad search proposes many statements; most can be judged by
the project they were filed under. `case projects NAME [--all]` lists the register statements
grouped by the project's register id (`RV…`), open groups first: organisation, project title,
how it was found, number of papers, date range and state. `case project NAME RV0008823` shows
one group in full: organisation and register number, title and description of the project as
the stored register entry gives them (self-declarations), the printed matters it names, and
every statement with its date and state (open, confirmed, rejected, with who and when).

```sh
uv run open-intelligence case project altersvorsorge RV0008823 --confirm --except SG2505300003   # preview
uv run open-intelligence case project altersvorsorge RV0008823 --confirm --except SG2505300003 --yes \
    --note "Stellungnahmen zum Referentenentwurf und Gesetz"
uv run open-intelligence case project altersvorsorge RV0008803 --reject --yes --note "Kleinanlegerstrategie"
```

Without `--yes` nothing changes; the group and what would happen are shown. `--confirm`
confirms the group's papers (they are compared), `--reject` records that they are about
something else (they are not compared, and a later collection does not propose them again);
`--except` (statement number or member id, repeatable) leaves a paper as it is. Excepted papers
and groups nobody decided stay open. Every decision is recorded per paper with the project,
the person, the time and the note.

A rejection stays until a person names the paper again. `case confirm NAME --role source`
confirms only papers nobody has decided yet; papers whose latest decision is a rejection are left
out, and the output says how many (`2 member(s) confirmed; 2 rejected left out …`). If only
rejected papers remain, it records nothing and ends with an error that names their number. To
confirm a rejected paper, name its member id (`case confirm NAME 9`) or confirm its group with
`case project NAME RV… --confirm --yes`. `case show` marks such a paper `[verworfen]` (`state:
rejected` with `--json`), and the case page of the Redaktion shows it as „verworfen“ and counts it
separately; the decision under each status is named in German too („verworfen von …“, „bestätigt von …“).

`case coverage NAME [--out abdeckung.html] [--json]` shows the source coverage of a case,
computed only from what is stored: which organisations from the register the case knows,
grouped into compared (a confirmed statement), to confirm, rejected, statement without text in the
register, and entry without a statement on the project; which papers are the same or nearly
the same (5-word shingles, Jaccard ≥ 0.8) and which stand largely in a longer one (≥ 90 % of the
shorter paper, e.g. a part of a joint paper or the paper with a cover letter) – a text match,
not evidence of coordination; which
searches it rests on, and which were cut off; how many statements the case holds from hearings
and ministry consultations and from how many pages (only the pages a person named; others stay
unchecked); and the sources without a connector (lists of experts, papers to other bodies), which
stay unchecked. Cases
collected before searches were recorded say so. Every package contains the page as
`abdeckung.html`, linked from the start page; the release note records the counts.

**Documents that may not be shown.** Coverage, `case projects`, `case project`, and the matches of
`case hearing` and `case consultation` are computed over every member, as before; then a finished row that
names a document that may not be shown here now (blocked in the knowledge layer, withdrawn, or not checkable at
the moment) is left out whole: an organisation's row, a line of same or contained papers, a Regelungsvorhaben, a
match whose statement or closest paper is such a document. No number changes; the output says how many rows it
leaves out (on the error output for lists), and nothing more about them. `case project NAME RV…` for such a group
refuses to show or decide it. `case order` (with or without `--output`) refuses when the order would name such a
document and names the members by number only. The coverage page written with `case coverage --out` and case
packages are not filtered: their release decision refuses them as before when the case holds such a document.
Label, note, link and Fundweg stay stored.

Each document also gets a page with its full stored text as compared (`text-S1.html` …),
with page breaks and every shared range highlighted; document names in the overview and on
the pair pages link there, the outside source is a separate link. A register "statement" can
be anything its author uploaded (in one case the ministry's draft bill), so the text page is
what to check. If the register is slow, `--no-lobbyregister --draft-bill` downloads the draft
bills named by the register entries already stored for the case.

The pages mark each passage: **new compared to earlier versions** (its wording in this
version is not found in any earlier one), **in N sources** (several statements share the
same place, e.g. the law's title), and per source the **share of its text found in the
target** (a statement that is mostly bill text is a synopsis or quotation). The overview
lists wording that first appears in a later version, with whether the statement is older
than that version. This shows when wording appears, not who caused it; changes made in
committee via amendments (Ausschussdrucksachen) are not collected; hearing statements and
ministry consultations only from the pages named with `case hearing` and `case consultation`.

#### Package the pages for a recipient (web version)

```sh
uv run open-intelligence case package stromvkg --out PAKET_DIR --recipient "Finanzwende" \
    --purpose "Hilfestellung zur Recherche" [--full-text S3="Erlaubnis des Verbands vom …"] \
    [--hosting "Cloudflare Pages mit Cloudflare Access"] --workspace fall-2 --actor NAME
```

Writes a folder that opens in any browser without the software: the same pages as
`case compare`, the official documents (DIP, ministry draft bills) in full with their stored
originals in `originale/`, a list of sources (`quellen.html`) and a release note
(`freigabe.html`, `freigabe.json`) naming recipient, purpose, actor, software version, the
SHA-256 of every document and of every file in the folder. Statements from the
Lobbyregister and other documents that may be protected by copyright are included only as
**excerpt pages**: the passages with shared wording, a few hundred characters around them,
the checksum of the stored original and the link to the document in the register; every
jump from a pair or Vorschrift page still lands on its passage. `--full-text KEY=REASON`
includes one such document in full (as its compared text, never the stored register entry)
and records the permission. It is refused for sources whose terms do not allow passing a document
on in full (written statements of Bundestag hearings and ministry consultations, `sources.NO_FULL_TEXT`) and for any original
marked `full_text_disclosure: false`, whatever permission is entered: those stay excerpts. A marked
original stays an excerpt also in the default export, even from an official source such as DIP: no
original file, no full text page. An excerpt
is a quotation; whether passing it on is covered by § 51 UrhG depends on the purpose the report gives
it. Every page carries `noindex`. The release is recorded in the
case. `--out` must be new or empty; recipient and purpose are required. Uploading or sending
the folder is up to you. The local `case compare` view is unchanged.

**Hidden places.** A quote blocked for `privacy`, `other` or `editorial_withdrawal` keeps its document in the
package, without the blocked place (the other reasons refuse the package, see `block`). The package is made
from texts in which every hidden place found in that original, blocked in the workspace or in the public area,
reads `[gesperrt]` (a place too short for it leaves a cut mark or a gap): excerpts and their surroundings,
pair pages, full text pages, the text file given with `--full-text`, the Verlauf, `ergebnis.json`, print
versions and PDFs. An original a hidden quote rests on is not copied into `originale/`, also when its source
allows it, because the place cannot be taken out of the file; `quellen.html`, `freigabe.html` and
`freigabe.json` (`passages_withheld`) say so. The comparisons are computed from these texts, so at a hidden
place „neu“, „geändert“ or „gleich“ may differ from the original; every page of such a package says it. A
report with a quote that overlaps a hidden place stops the build (a quote may end or begin right beside it).
No package is made when what is hidden cannot be read, when it changes before the release is decided, when a
hidden quote was never found in its original (check status `not_found`, for example because a name is split at
a line end there or was mistyped; this holds also when the quote was corrected later, its claim was rejected
or its wording was deleted, because nobody can tell which place was meant), or when a hidden quote was taken
from another reading of the same text and its place is not certain now: not every place with these letters is
found again with the same letters before and after it, or one text is a field of a record and the other its
whole file. In the last two cases the message names the document (S1, T1), its member number and the number of
the evidence; a package can then only be made without that document (`case remove NAME ID --reason TEXT`),
with another confirmed source and target in the case. A block cannot be lifted, so check a quote before you
block it. Limits: the block keeps its scope, so the same words in another document or elsewhere in the same
text stay, also where a page sets two versions side by side (a quote taken from another field or an earlier
reading of the same original is left out wherever its wording stands, from an earlier reading also where it is
written otherwise now, for example split at a line end; only letters and digits count there, so a short quote
such as „5,3 %“ takes „53“ in other numbers with it, and a sign that stands on the other side of the words
now, such as a ticked box, stays; of two blocks with the same 30 letters before and after the same words, one
misread earlier and the other now, the hidden one can stay as it is misread now); labels, notes, links and the
text of a report are checked for blocked wording of 20 characters or more only, blocked in the workspace or in
the public area, not for one whose wording was deleted; a blocked history comparison (`history_ref`, or
evidence and claims that rest on one) hides the stored comparison, not the wording of the law in the Verlauf
pages; packages already handed out do not change, and `case show` does not mark them for such a block.

Released packages are listed in `case show` (and its `--json`, key `releases`) and in the section
„Freigegebene Pakete“ of the case page in the Redaktion: recipient, purpose, date and whether the package still
holds, read now from its stored release note (owner decisions 5 to 7 of 19.12.2026). A package is *betroffen*,
with the reasons, when the workspace's protection level no longer lets anything out to third parties, when one of
its documents is blocked (here or in the public area), withdrawn, deleted or cannot be checked now, when the
decision would now refuse to pass one of its documents on (the source rules, a claim or quote on it blocked for a
reason that forbids passing it on, a full text that may no longer go out), or when its recipient, purpose, hosting
or the reason for a full text now repeats hidden wording (that field is then shown as `[gesperrt]`). A document that
may not be shown here is named only by its key and state (`S1: gesperrt`, `entzogen`, `derzeit nicht prüfbar`),
never by its label or SHA-256. The other documents of the case that the package names on its coverage page (a hint
from a register, by its name and link) are checked the same way: one that is blocked, withdrawn, cannot be checked now
or may no longer be passed on makes the package *betroffen*, counted („weitere Dokumente des Falls im Paket
(Abdeckungsseite): 1 gesperrt“), never named. A package released before this check was added carries the notice that
these documents are not checked. A newer stored version of a document in the package is a notice, not a reason. If
the shares addressed to the workspace cannot be read, recipient and purpose are shown as `[gesperrt]`. Limits: the
package folder is not recorded, so its files are not checked („Dateien im Paketordner werden nicht geprüft“; in
`--json` the key `files`); a file changed or removed there afterwards is not noticed. The case title and the labels,
notes and links of the documents that went out with the package are not checked again: a package stays *gilt* when
one of them repeats wording hidden later, as long as its document may still be shown.

`--keep-page-names OLD/ergebnis.json` keeps the page names of a package already handed out:
every Vorschrift gets the page name (`geaendert-A20.html`, `vorschrift-V3.html`) it had there,
new ones get the next free numbers, and a page that no longer has a Vorschrift of its own points
to the one that now holds its instructions (same text in the same version), so links already
sent still lead to the same Vorschrift. A number used twice (§ 1 struck, later a new § 1) stays
two Vorschriften with two pages: they are told apart by the version each first appears in, and
no old page name is given to two Vorschriften. The release note records what was kept and moved.

With `--report BERICHT.md` (repeatable) the package gets reports written in Markdown. A report is a
text from outside the store, so you confirm its origin expressly with `--confirm-report-origin`: that the
reports are your texts, or texts of persons who allowed their use, and hold no content of another workspace
and nothing that may not be passed on to the recipient. The statement is recorded in the release note.
Without it no package with reports is built. The checks that run on a report (above) recognize hidden and
shared wording, not paraphrases and not content of a workspace that shared nothing with this one. The
first one becomes the start page (the case overview moves to `uebersicht.html`), each one is
also printed as a PDF with the installed Google Chrome (`auswertung.pdf`, or the report's
`Kurzname`; `--no-pdf` skips it, and without Chrome a print page is written instead). Chrome works in the
staging of the store (profile, cache, temporary files), which is removed afterwards; what a report names on
the network (an image, a font) is not fetched for the PDF. A report
starts with the facts `Autorin`, `Stand`, `Hilfsmittel` and `Geprüft durch`; they appear in a
box on top, and a section "Wie dieser Bericht entstanden ist" is added at the end. Marks tie
the text to the case and are checked strictly: `[[S16]]` (a document), `[[S16 > "wörtliches
Zitat"]]` (a passage, found verbatim in the stored text; it becomes visible and linked on the
excerpt page) and `[[MinStG § 87]]` (a Vorschrift page); `[[…|eigener Text]]` sets the link
text. An unknown mark, a quote that is not verbatim in the text or a missing fact stops the
build and names the line. So does a mark in the title of the report: a title is shown as plain
text and is not linked to a source, so a quote there would not be verified. In the web version marks link to the case pages, in the PDF only to
the official sources; the PDF contains no originals and no text comparisons. The release note
lists every checked quote with its byte offsets in the compared text.

For a single pair as text output:

```sh
uv run python scripts/text_reuse.py SOURCE_ID TARGET_ID --actor "your-name" [--workspace case-1] [--source-range START:END]
```

Compares two stored originals (for example a lobby submission and a draft law) and lists
every passage of the source that reappears exactly or nearly in the target, with retrieval
id, SHA-256, character and byte ranges and PDF page on both sides, plus every changed,
dropped or inserted word. No language model; deterministic (`documents/reuse.py`). Reads
DIP full text, PDFs with a text layer and plain text; a PDF without one (an image only) needs OCR first. PDFs are
read by the same guarded `pdftotext` child as everywhere else (isolated, within limits; without isolation it is not
started). Each id is read through the retrieval it names; an original blocked here in the knowledge layer, or one of
whose copies in the same partition does not permit reading and processing, is refused and nothing of it is printed.
An id that names no stored retrieval here is told so (not as a refusal). The store defaults to `$OI_STORE`. Shared wording shows that text is shared, not who wrote it first,
why, or what effect it had. Worked example:
[docs/fallbeispiel-jstg2007.md](docs/fallbeispiel-jstg2007.md).

## Knowledge: claims, evidence and reviews

A claim is one checkable statement with evidence in the stored originals and a person's review
of it ([ADR-068](docs/architecture/decisions/0068-knowledge-layer-and-editorial-workplace.md);
terms in [CONTEXT.md](CONTEXT.md), section „Wissen und Redaktion“). It lives in
`wissen.sqlite3` of the workspace, next to the cases; cases and their outputs are not changed.

```sh
uv run open-intelligence knowledge claim add --kind quellenaussage --rendering sinngemaess --case altersvorsorge \
  --text "Der vzbv hielt den Kostendeckel von 1,5 Prozent für zu hoch." --workspace fall-altersvorsorge --actor NAME
uv run open-intelligence knowledge evidence add 2 --doc S58 \
  --quote "Kostendeckel von 1,5 Prozent pro Jahr ist deutlich zu hoch" --workspace fall-altersvorsorge --actor NAME
uv run open-intelligence knowledge evidence history 4 --recompute --vorschrift "AltZertG § 1" --fassung T6 \
  --workspace fall-altersvorsorge --actor NAME
uv run open-intelligence knowledge assess 2 --decision confirmed --state 2 --note "Kernforderung, S. 1" \
  --workspace fall-altersvorsorge --actor NAME
uv run open-intelligence knowledge show 2 --verify --workspace fall-altersvorsorge --actor NAME
```

- **Every claim says how it renders its source** (`--rendering sinngemaess | zusammenfassung |
  interpretation | quellenuebergreifend`, required; in the Redaktion a required choice). Each needs a
  person's decision to become usable. A verbatim claim is never typed: it is made from a verified quote.
- **The same rules on every entry point** (C1.0e). The command line, the Redaktion and any later
  entry point call the same knowledge-store functions. A blocked claim, or one whose own text is hidden,
  takes no assessment, evidence, link or successor from anywhere until its text is released
  (`claim release N`); blocking, deleting, releasing and `show --verify` stay possible. Evidence for a
  claim of a case comes only from a confirmed document of that case.
- **A corrected version replaces at once.** `claim add --supersedes N` (in the Redaktion „Korrigierte Fassung
  anlegen“) makes claim N unusable from that moment, before the new claim has evidence or a decision: approvals
  of articles citing N no longer hold and their exports are affected. Rejecting, blocking or deleting the new
  claim does not bring N back. The form warns before, both entry points say it after, and an article obstacle
  names the successor („superseded by A6“, „ersetzt durch A6“).
- **The way back is a recorded decision, never automatic** (owner decision 5). `claim end-supersession --claim N
  --successor M --reason CODE` (in the Redaktion „Ersetzung beenden“ next to „Ersetzt durch“, with an explicit
  confirmation) records who ended the replacement of N by M, when, and why: a code of a fixed list
  (`korrektur_irrtuemlich`, `falsche_aussage_ersetzt`, `korrektur_verworfen`, `eigenstaendige_aussage`), no free
  text. It is refused unless M is a corrected version of N, the pair was not ended before and N is neither blocked
  nor protected. N is then no longer replaced by M (other corrected versions of N still replace it) and gets a new
  evidence state: its earlier review decisions, the reviews of passages citing it and its shares were made for the
  earlier state, so N needs a person's decision again and no article approval comes back by itself. M keeps
  everything it has. The decision is kept (schema 18, table `supersession_ends`: never changed or deleted; only the person's name is replaced when personal data are erased) and
  shown in `show N`, `show M` and on both pages.
- **Evidence** is a quote looked up in the document's stored **text version** (`--doc S58` names
  the document as the case pages do), or a **history reference** to a finding of a Verlauf. The
  text version is stored as a file (`wissen/texte/`) with tool and tool version, so a quote check
  repeats even when `pdftotext` has changed or is gone.
- **A stored text version is reused** (K3a, issue #198). A new quote, a verbatim claim, a quote mark of an
  article and today's check of an older HTML quote read the stored text version of the original (the one made
  last for the original, its text field and the form today's extraction would give); the text is not extracted
  again at every use. Checked at every use: the original may still be read, the text version is not blocked,
  and its file is a regular file with the recorded SHA-256. A text version that is blocked or deleted, or whose
  file is missing or damaged, is an error that says so; no new one is made in its place. `knowledge verify`
  also reports text files that are missing, are a link or do not match their SHA-256 (it reports, it repairs
  nothing).
- **Repairing a text file, checking and renewing text versions** (K3a, command line only):
  - `knowledge text repair ID` is the only way a missing or damaged file of a text version is written again;
    nothing else does it as a side effect (gaining the same text for another text version used to). The text is
    extracted from the stored original with today's tool and written only if it has exactly the SHA-256 the text
    version names; the text version itself (id, tool, tool version, time) is not changed. If today's tool gives
    another text or none: „Nicht exakt wiederherstellbar.“, nothing is written, exit code 4. Refused, before
    extracting and again under the locks before writing: a text version that is blocked or deleted (also by the
    public area, or through another text version of the same original), an original that is gone or no longer
    permitted, and any repair while a deletion of an original is unfinished. The store keeps no record of the
    repair; who repaired what and when is the command's output.
  - `knowledge text check SHA256` (or `--all`) extracts today's text of the text version that counts for each
    original and field and reports: identical, differs (characters and tool version then and now), not
    extractable today (reason code), not checked (blocked, original not readable or not permitted), and a
    missing or damaged file. It only reads: no text version, file or failure entry is made, and no text is
    shown. Exit code 3 unless everything is identical and intact.
  - `knowledge text renew SHA256 [--pointer /p]` shows what is stored and what today's tool would give
    (representation, tool version, characters, and how many active quotes on the stored version also stand
    verbatim in today's text; numbers only) and writes nothing. With `--yes` it makes today's text version,
    after checking again under the locks that the original is still held, its text is not blocked and the text
    versions are those the preview saw. The new one counts from then on (the rule is unchanged: the text
    version made last for the original, the field and today's form). Earlier text versions keep their rows,
    tool versions and files, and every quote stays bound to its own text version; identical text shares one
    file. If today's text is the stored one, nothing is written. Without a text version of today's form there
    is nothing to renew (`knowledge text prepare` makes the first one).
- **Where text is extracted.** On the command line as before: `evidence add` extracts and stores the text
  version if none is stored; `knowledge text prepare SHA256` makes it on request. In the Redaktion only the job
  „Textfassung und Suchindex nachholen“ extracts (see below). Nothing is extracted and no text version is made
  where a store is only read (shares, research across workspaces, the check of a package) or inside the last
  check of an approval. Two consequences are **stricter than before**:
  - a claim whose quote rests on an older HTML text version is not usable in the Redaktion until today's text
    version of that page is stored; the claim page says „Derzeit nicht prüfbar – aktuelle Textfassung fehlt.“
    and links to the page of the document;
  - an article that cites a document without a stored text version cannot be approved in the Redaktion until
    the job has run. On the command line an approval is refused in the same way when a cited claim rests on an
    older HTML text version and today's text version is not stored; the refusal names
    `knowledge text prepare SHA256`.
- **A new quote has at most 2,000 characters** (white space collapsed), on the command line and in the
  Redaktion. Stored quotes, quotes in articles and deletions are not affected.
- **Limits of the PDF text extraction.** `pdftotext` runs as a child process in its own process group; the PDF
  goes to it on standard input. The values are **provisional**: they rest on runs with synthetic PDFs on one
  MacBook, not on a measurement of real originals.
  - Text output at most 64 MiB; wall time at most 300 s; CPU time at most 300 s (`RLIMIT_CPU`).
  - Memory is **watched**, not limited, on macOS: the child's memory is read every 10 ms and the child is
    ended once it holds more than 1,024 MiB. That is an end after the fact; nothing bounds what the child
    holds until then, and macOS enforces no hard memory limit here. On Linux the child also gets an address
    space limit of 2,048 MiB (`RLIMIT_AS`); that limit has not been run or proven on Linux yet.
  - A limit passed, an end by a signal or a return code other than 0 ends the extraction: nothing of the text
    is used, no text version is stored, and the message names the reason (never what `pdftotext` wrote to
    standard error).
  - **The child is started isolated, and without isolation it is not started.** If the isolation of the
    platform is missing or cannot be applied, no PDF is read (reason code `isolation_unavailable`: „Die
    Textgewinnung wurde nicht gestartet, weil sich pdftotext auf diesem Rechner nicht abgeschottet starten ließ
    …“); there is no fallback to an unprotected run and no setting, environment variable or option that turns
    the isolation off. What is achieved differs by platform (`source_text.protection_level()` names it):
    - **macOS: `macos-sandbox`.** `pdftotext` runs under `sandbox-exec` with a profile that denies everything
      and then allows: executing the one resolved `pdftotext` binary, and reading files in
      `/opt/homebrew/Cellar` and `/opt/homebrew/opt` (where Poppler and its libraries lie). So it cannot read
      the home folder, a workspace or the store, write any file, open a network connection, start a process or
      become another program; the PDF reaches it on standard input and the text leaves on standard output.
      Under the profile a limit of one process (`RLIMIT_NPROC`) refuses a `fork` a second time.
      **Not protected, and to be known:** `sandbox-exec` is marked as deprecated by Apple; if a later macOS
      drops it, no PDF is read until another mechanism is built. The protection is exactly this profile. There
      is no hard memory limit on macOS; memory stays watched as described above. The profile does not keep the
      child from leaving its process group; because it cannot start a process, nothing but the child itself
      could leave, and it is ended by its process id. A `pdftotext` installed outside `/opt/homebrew`
      (MacPorts, Homebrew on Intel) does not start under the profile and is refused.
    - **Linux: `linux-seccomp`.** Before it becomes `pdftotext`, the child puts a seccomp filter on itself
      (x86_64 and aarch64; any other architecture is refused): no new process (`fork`, `vfork`, `clone` other
      than for a thread, `clone3`), no other program (`execve`, `execveat`), no leaving of the process group.
      **This is no isolation of the file system or the network:** under Linux the child can still read and
      write what the user can and open connections. Something like Landlock is a prerequisite before
      Open Intelligence is used productively under Linux; it is not built. The `execve` rule is a hurdle, not a
      wall (it recognises the one permitted call by the addresses of its arguments). Its tests pass under Linux (the
      whole suite ran there on 11.12.2026); that proves the filter as written, **not** an isolation of files or
      the network, which does not exist under Linux here.
  - The process group of the child is ended after every run, a good one included, before the text is
    returned, and always before the child is waited for: no signal goes to a process id or a process group that
    was given back to the system.
  - Not detected: `pdftotext` can end with return code 0 for a damaged PDF and leave out pages; that text is
    stored as it came.
  - A PDF whose text has no character other than white space gets no text version: „Keine extrahierbare
    Textebene gefunden.“ (reason code `no_text_layer`). The message names no cause: the pages may be images,
    empty, or use fonts that could not be read, and nothing here tells these apart; in particular nothing
    says that a document is scanned. A PDF with little text (one word) gets a text version, and so does one
    of which only some pages gave text. (Before, a PDF with fewer than 100 characters of text was refused.)
  - A PDF that needs a password to be opened is reported as such („pdftotext meldet, dass das PDF mit einem
    Kennwort geschützt ist …“, reason code `pdf_password`). It is told by return code 1 together with one fixed
    phrase at the beginning of a line of standard error (`Command Line Error: Incorrect password`, as Poppler
    26.11 writes it); only that yes or no is taken, the line is not kept. Without the phrase, for example with
    another version of Poppler, the general message of return code 1 stays (damaged, incomplete or protected
    by a password).
- **Limits of Docling (search index, K3a F6).** Docling, which prepares PDF, DOCX, PPTX and XLSX for the search,
  runs in a child process with the same protection as `pdftotext` (isolated, its own process group ended as a
  whole, the original on standard input), never in the Redaktion or the command line itself. Values are
  provisional: wall time 30 min, CPU time 4 × 30 min (hard), 4 threads, memory budget 24 GiB (**watched on macOS
  and Linux, no hard limit**; under Linux also an address-space limit of 64 GiB), one file 1 GiB (hard), its
  temporary folder 2 GiB (a folder whose size cannot be checked counts as past it), output 256 MiB (enforced while
  it is read; what taking over such an output costs the Redaktion or the command line is not bounded beyond that:
  measured up to 7.2 GiB for made-up outputs of 256 MiB, 0.3 GiB for a generated table of 1.2 million cells),
  one run at a time per store. More than 50 warnings of a partial result are shortened to 49 and a sentence with
  their number; the result stays partial. Its temporary folder is a staging in the
  store, removed after every run. If the Redaktion or the command line is killed, the child ends with it (measured
  within a quarter of a second; delayed while native code holds Python's interpreter lock). A run past a limit, one
  that cannot be isolated, and one that ends without a result (an error or a failure in Docling, Docling or its
  models not available, memory exhausted) is ended and nothing of it is used; an earlier search index of the
  document stays, and the page of the document says why the last attempt
  was ended (a fixed German sentence, never what Docling wrote). Under Linux the child can still write outside its
  folder and open connections (seccomp is no file or network isolation). Docling always runs on the CPU: the Apple
  GPU is not reachable under the sandbox of macOS. Details: [docs/documents.md](docs/documents.md).
- **Pages of a PDF text version, as a hint**: „Seiten laut Textfassung: N, davon A mit Text, B ohne Text.“,
  counted from the stored text (`pdftotext` ends every page with a form feed). Shown on the page of the
  document, on the page of the text version and by `knowledge text list` (text output). It is not a proof of
  completeness: a page that `pdftotext` left out without a message is missing in these numbers too, and a
  page without text is not said to be scanned. „Seiten: unbekannt“ where the count is not reliable: a text
  that does not come from `pdftotext`, a `pdftotext` text without any form feed, and a text version that
  cannot be read now.
  - The column `pages` of a text version stored one page too many for every PDF (three pages were stored as
    four). New text versions store the right number. Existing rows are not rewritten and keep their value;
    nothing shown reads the column, and `knowledge text list --json` still returns it as stored. The page
    number of a quote was not affected and is unchanged.
- **What `pdftotext` reported is recorded with the text version** (schema version 16), as numbers only: how
  many lines it wrote to standard error, by class (Syntax Error, Internal Error, Syntax Warning, other), and
  whether standard error was read whole. The lines themselves are never stored, shown or logged. A text version
  is in exactly one of three states:
  - *nothing reported*: „pdftotext meldete keine Fehler; das ist kein Nachweis der Vollständigkeit.“ A page can
    be missing without any message.
  - *something reported*: the text version is marked as possibly incomplete: „pdftotext meldete beim Lesen N
    Fehler; der Text kann unvollständig sein (Umfang nicht feststellbar).“ („Meldungen“ when warnings or other
    lines are among them; „mindestens N“ when standard error was longer than 64 KiB or was not read to its
    end.) The mark does not say what is missing, how much, or that anything is; it is what the program said,
    not a check. The text version stays stored and usable, and quotes are verified in it as before.
  - *not recorded*: text versions made before schema version 16 and every text that does not come from
    `pdftotext` (HTML, plain text). Shown as „Meldungen des Leseprogramms sind für diese Textfassung nicht
    erfasst; das sagt nichts über Fehler oder Vollständigkeit.“, never as „keine Fehler“. Nothing is read
    again to fill it in.

  Where the mark is shown: on the page of the document (at the text version) and of the text version, on the
  page of a claim at each quote that rests on such a text, in `knowledge text list` and `knowledge text
  prepare` (all three states), and as a **notice that is no obstacle** („Hinweis“) on the article page before
  the approval, in `knowledge article problems` and `knowledge article preflight`, on the export page and in
  the manifest of an export (`preflight.notices`). It is not shown in lists, search results, the research
  view, collections pages, shares or packages, and quotes written into an article as a source mark
  (`[[S1 > "…"]]`) are not covered by the notice.
- **A busy database** is reported by what the call had **actually changed** by then, in every database and file
  of the store (original store, cases, knowledge database, text files, the erasure of a deletion in the other
  databases, the deletion identifier), in the Redaktion (HTTP 503, also on the page of a job) and by the
  `knowledge` commands. Five states, each with a fixed sentence: nothing changed – „Der Speicher ist gerade
  belegt; nichts wurde gespeichert, bitte erneut versuchen“ (exit code 4, the form is shown again); content
  stored, a later step failed – „Gespeichert; ein Folgeschritt konnte nicht ausgeführt werden (Speicher belegt).
  Bitte den Stand prüfen und den Folgeschritt erneut auslösen“ (exit code 3); a deletion partly carried out –
  „Löschung teilweise durchgeführt, Abschluss ausstehend (Speicher belegt). Bitte dieselbe Löschung erneut
  auslösen: sie setzt fort, was fehlt; meldet sie dann, es sei schon gelöscht, ist die Löschung abgeschlossen“
  (exit code 3); not known – „Ergebnis ungewiss; bitte den Stand prüfen“ (exit code 4, also when a `ROLLBACK`
  failed or the erasure of a proof of a model run was under way); completed – the usual answer. After an
  erasure it is never said that nothing changed. An empty transaction counts as no change; a schema upgrade,
  the claim index and the search index are derived and not counted. Where a repetition does something else
  than the sentence says, the Redaktion adds it: an upload stored with its case not assigned must not be
  uploaded again (that stores a further retrieval of the same file) – the case is assigned on the page of the
  document; a document added to a case is added only once. Every other database error stays the error it is;
  the original store still reports a busy index as „nicht lesbar“, and other commands (`originals`, `cases`, …)
  keep their behaviour. No lock, waiting time, transaction or deletion step was changed.
- The text version of an **HTML page** is a deterministic HTML text extraction, not the page as a browser
  shows it: the markup is read as the HTML standard tokenizes it, markup removed, entities decoded, and
  what the markup itself marks as not displayed left out: `hidden`, inline `display: none` / `visibility:
  hidden`, everything in a closed `details` but its summary, scripts, styles, the page head and title,
  `template`, form and fallback content (`textarea`, `object`, `canvas` …), SVG and MathML. Where a hidden
  element ends follows the tree a browser builds, to the safe side: an end tag a browser would ignore does
  not end it, and where the end is not clear (it never ends, SVG or MathML read two ways) nothing after
  its start is shown. The extraction may therefore leave out text a browser shows; it is built never to
  show text a browser hides by these rules. Blocks are separated by an empty line, `<br>` is a line break. A quote is verified there only as one
  contiguous passage of one block: one space or line break between words, soft hyphens tolerated, never
  across two blocks, never with words or spaces added.
- Not evaluated, by design: style sheets (content hidden only by a CSS class stays; two elements set apart
  only by CSS stand together, as in the markup), other ways an inline style can hide text (size, position,
  colour), scripts and anything a page loads or changes when it is displayed. No browser, no JavaScript
  and no network are used for the extraction.
- Text versions made before (the page source) stay as they are, with their quotes and character positions,
  and are re-verified against that text. A quote in such a version that is not in today's extraction (for
  example only in the page title or in hidden content) is shown as **neu zu belegen** (`recheck`): the
  claim is not usable for a new publication until a person quotes again from the current text version
  (`evidence add … --replaces N`). If today's text cannot be read at all (the original's bytes are
  not readable, the stored text version is damaged, the extraction fails, or in the Redaktion no text version
  of today's form is stored yet), the quote is **derzeit nicht prüfbar** (`unavailable`) and the claim
  is not usable either, until the check works again: a failed check never passes. Both are told apart on
  the claim page and in `knowledge show` (`status.quote_today`); in both cases the quote stays
  reproducible in its own text version. `knowledge text list SHA256` shows superseded versions; `knowledge text
  prepare SHA256` (or the button on the document page in the Redaktion) makes the new text version, with
  its own id and SHA-256. The stored original never changes. A history reference keeps a stable key
  (geänderte Vorschrift, or Vorschrift as the Fassung names it, plus the Fassung's SHA-256), the
  input hashes, the method versions and a snapshot of the finding.
- **Only a computation by the store itself checks a finding.** `--recompute` computes the claim's
  case now; `--result ergebnis.json` takes the finding from a file and leaves it *ungeprüft* until
  `show --verify` computes the case and finds the same finding. A different finding invalidates the
  reference for good. `show` reports quotes (*Zitat*) and computed findings (*Verlaufsbefund*)
  separately. The finding is compared by what it says, not by how the result numbers its documents: a
  document key in it (the Fassung a Zuordnung, split or merge names, `T1`) counts as that Fassung's SHA-256,
  the Fassung it is compared against counts too, and who confirmed a Zuordnung and when does not count
  (whether it is certain does). Adding an earlier Fassung to the case, or confirming with `case match --same`
  a Zuordnung the finding rests on that was already certain, leaves an unchanged finding usable. Confirming a
  proposed, uncertain Zuordnung makes it certain, and that is a change: the claim must be reviewed again.
  Another previous Fassung, Zustand, similarity, certainty or wording is a change too (#207, Paket 7). The stored snapshot is not changed.
- Each change of a claim's evidence makes a new **evidence state**; an assessment names the state
  it judged (`--state`, shown by `show`), and is only accepted for the current one. **A confirmation
  is accepted only once the evidence is technically verified** (quote found, finding recomputed);
  rejections, doubts (`uncertain`) and corrections can be recorded before. A confirmation
  of an earlier state counts as *erneut zu prüfen*; disagreeing assessments make it *strittig*,
  never confirmed. A claim is usable only when all its supporting evidence is checked and its
  support is confirmed. A quote that is not found, or a finding not yet checked, leaves it a
  hypothesis. A check that cannot run (tool missing, stored text damaged) is *derzeit nicht prüfbar*:
  the claim is not usable until a check succeeds, but nothing is invalidated.
- **Current source rules on every read.** Each read checks the originals of every piece of evidence
  against their stored and current restrictions. An original that is gone or no longer permitted
  withdraws the evidence at once (no `prune` needed): its quote and snapshot are no longer shown, the
  claim gets a new evidence state, and lifting the restriction later does not revive it. The claim's
  own text is hidden too, because it may repeat what the source says, until a person decides it does
  not (`claim release N --note REASON`). If a permission cannot be checked at all (store unreadable), the content
  is hidden and the claim not usable until a check succeeds; nothing is withdrawn or deleted for that.
- **Knowledge entries** (`entry add --identity lobbyregister:R… | vorschrift:EStG § 10a | …`) and
  **links** (`link claim:3 concerns entry:…`, `contradicts` between claims) join claims across
  cases of one workspace; `entry show` lists them with their cases and contradictions.
- `block KIND ID --reason CODE` blocks a claim, evidence, text version, history reference or entry: it
  is shown nowhere (text, quotes, snapshots and the review notes that judged it read as
  `[gesperrt]`). The reason is a fixed code (`source_withdrawn`, `permission_revoked`,
  `terms_changed`, `privacy`, `legal_requirement`, `editorial_withdrawal`, `other`), never free text.
  The answer names which ways the block closed and which stay open (the blocked place; case packages, copies
  for third parties and requests to models outside this machine with the whole document; the document for one's
  own use; the other places of the document; with the limits of a package that stays open, see
  „Hidden places“), on the command line and in the Redaktion, whose block form says
  the same per reason before; `--json` gives the codes under `ways`.
  `--delete` also removes that content from the database (with SQLite `secure_delete`) and the text
  files; the block row stays as a tombstone with the code. Deleting a text version also takes its original
  out of the document index of the scope at once and, for a deletion in the public area, out of every
  workspace's index together with the workspace's own text files of it; ended stagings of outputs are
  swept. If one of these steps fails, the deletion still stands: the answer says what is left (numbers and
  scope names, never wording or paths), `knowledge verify` reports it, and `originals purge-derived --confirm`
  finishes it (`documents rebuild-index` too, for the index). What deletions before 19.12.2026 left in an
  index is reported once by `knowledge verify` and removed the same way. **Limit:** this does not reach copies outside
  the database file (backups, Time Machine, file-system or SSD remnants); complete physical deletion
  and tenant isolation follow in the later security work.
  `prune` lists text versions and history references whose original is gone or no longer permitted
  (`--apply` deletes their content). Model proposals are stored only as unconfirmed claims with
  their model run; a failed run stores none. A run is taken over whole or not at all: one proposal that
  is refused (for example a quote of more than 2,000 characters) fails the run, nothing is shortened or
  left out. The stored run records how many proposals were handed in and how many were stored (0 for a
  failed run), the reason of a failure as a fixed code with numbers (which proposal, its length, the
  limit; never a wording) and the earlier run over the same originals; a failed run is never changed by a
  later one. `knowledge verify` reports a run whose record contradicts itself. Runs stored before have no
  such record and stay valid. The record says what was stored, not whether a quote supports its claim.
- **Durable identifiers (ADR-070).** Every stored object (claim, evidence, evidence state, review, text
  version, history reference, model run, entry, link, article, version, passage, comment, proposal,
  export …) has a random `uid` that never changes and survives copies and migrations; `A7` stays the
  local short name. Released export manifests (format `article-export/v2`) name what they rest on by
  uid. The new schema (version 5) is applied when a store is first opened, in one transaction;
  `knowledge migrate` applies it on request and shows that no row or value was lost (row counts and
  checksums before and after, every row with a valid uid, no uid changed). A uid opens nothing: every
  read is checked as before.
- **Schema version 18** (#207, owner decision 5) adds the table `supersession_ends`: one row per ended
  replacement of a claim by its corrected version (claim, successor, reason code, time, person), never changed
  or deleted (only the person's name is replaced when personal data are erased). The step adds the empty table with its index and triggers and changes no other row; it runs when
  a workspace is next opened for writing or with `knowledge migrate`. Until then a store that is only read
  refuses the database, as at every schema step.
- **Schema version 17** (#204, ADR-081) adds a mark for every claim text and every quote: a short fingerprint of
  the beginning of its wording, in a table of its own that the database keeps in step with the texts. With it,
  the check „does this text repeat a hidden wording“ looks up the few claims and quotes whose beginning occurs
  in the text and decides them as before; it no longer reads every claim of the workspace. **After updating,
  once:** open each workspace for writing (start the Redaktion on it) or run `knowledge migrate`; on large
  holdings this takes a while and reads every wording once. Until then a store that is only read (a share, the
  research across workspaces, the check of a package) refuses the database, as at every schema step. A mark that
  is missing never reads as „nothing found“: the question is refused. `knowledge verify` recomputes every mark
  and names each that does not belong to its text; `knowledge migrate` makes the marks anew.
- **Schema version 16** (K3a) makes the representation (PDF text layer, HTML text extraction, page source,
  plain text) part of what identifies a text version, next to the SHA-256 of the text, the SHA-256 of the
  original and the pointer. Before, a page whose HTML text extraction was byte for byte the same as its older
  page-source text never got today's text version, and the Redaktion kept reporting it as missing; now
  „Textfassung und Suchindex nachholen“ stores it as a text version of its own. Text versions with the same
  text share one file under `wissen/texte/`, which is removed with the last of them. A block or a deletion of
  one of them holds for the others of the same original with the same text, and no further text version of an
  original is made while one of its text versions is blocked or deleted there. The step rebuilds the table
  `text_versions` in one transaction and adds the six columns for what `pdftotext` reported (see above); no
  existing row changes a value, and an interrupted migration leaves the database at its earlier version.
- **Why no text version was made is kept** (schema version 16, table `text_failures`). When „Textfassung und
  Suchindex nachholen“ or `knowledge text prepare` gains no text, the knowledge database of the workspace keeps
  the reason for the document: one entry for the original, the field and the kind of text that was tried,
  holding a reason code of a fixed set, the one figure that belongs to it (the limit that was passed, the return
  code, the signal), the tool and its version, the time and who asked. Nothing the document or `pdftotext`
  wrote is kept, no message and no path.
  - The reason is shown on the page of the document („Letzter Versuch: …“), also after the Redaktion
    was started again, and by `knowledge text list` and a failing `knowledge text prepare`. The German sentence
    follows from the code and is the one the failing job or command reports. `knowledge text list --json`
    still lists the text versions only.
  - The next attempt replaces the entry; a text version of the same original, field and kind of text removes
    it in the same transaction. An entry never stands beside such a text version: an attempt that fails while
    another one succeeded is not kept, and a failed attempt at today's kind of text leaves an older text
    version and its quotes as they are.
  - The entry is shown only while the original may be read and its text is not blocked here, and none is
    written for a blocked original. Deleting the original removes its entries in every workspace that tried,
    also when the deletion was interrupted and is finished later; a workspace that keeps a copy of the same
    bytes keeps its entry, like everything else it derived from them. `knowledge prune --apply` removes the
    entries of originals that are gone or no longer permitted, and `knowledge verify` reports an entry
    without its original or beside a text version.
  - If the reason cannot be kept (the database is busy, for example), the job or command still reports the
    error of the extraction; on the command line with the note „Der Grund wurde nicht gespeichert.“
  - Reason codes: `pdf_not_opened` (return code 1 of `pdftotext`), `pdf_password` (return code 1 and the
    fixed phrase of a password, see above), `pdf_text_not_permitted` (return code 3; its meaning is taken from
    the manual and not confirmed by a run), `pdftotext_failed` (any other return code), `time_limit`,
    `text_limit`, `cpu_limit`, `memory_budget`, `watch_lost`, `signal`, `output_held`,
    `limits_not_set`, `isolation_unavailable`, `memory_unreadable`, `pdftotext_missing`, `no_text_layer`,
    `no_json_text`, `text_not_decodable`, `other`.
  - A knowledge database that reached version 16 before this table existed, or with an earlier set of reason
    codes (the set is a CHECK of the table), gets today's table when its workspace is next opened for writing,
    with every entry it held; a store that is only read refuses it until then.
- **Schema version 15** (K3a) adds indexes only: no table, column, trigger or row changes. It is applied like
  every step, when the workspace is opened for writing in its own scope or by `knowledge migrate`. A store that
  is only read (a share, the research across workspaces, the check of a package) refuses a database on another
  schema version and changes nothing; what it would have shown is unavailable until the workspace was opened
  once itself.

## Articles: write, review passages, approve

An article (also a dossier or a book chapter) is a sequence of immutable versions in Markdown, kept in
the workspace's `wissen.sqlite3` next to the claims (ADR-068). Texts written with ChatGPT or Claude
are imported as they are; the file is not changed.

```sh
uv run open-intelligence knowledge article import BERICHT.md --slug altersvorsorge --tools "Claude (Anthropic)" \
  --workspace fall-altersvorsorge --actor NAME
uv run open-intelligence knowledge article passages altersvorsorge --workspace fall-altersvorsorge --actor NAME
uv run open-intelligence knowledge article review altersvorsorge 3 --asserts-fact --basis belegt --result ok \
  --workspace fall-altersvorsorge --actor NAME
uv run open-intelligence knowledge article problems altersvorsorge --workspace fall-altersvorsorge --actor NAME
uv run open-intelligence knowledge article status altersvorsorge approved --purpose "Weitergabe an Finanzwende" \
  --workspace fall-altersvorsorge --actor NAME
uv run open-intelligence knowledge article export altersvorsorge --out ENTWURF.md --workspace fall-altersvorsorge \
  --actor NAME
```

- **Passages** are every part with content: the title, each heading, each table header, paragraphs,
  list items, table rows and block quotes. Body passages are labelled at their end (for the title,
  headings and table headers a label is optional): `{: .tatsache}`, `.quellenaussage`, `.hypothese`, `.meinung`,
  `.einordnung` or `.ueberleitung`. Claims are cited with `[[A7]]` or `[[A7|shown text]]`, shares with
  `[[G:<uid>]]`; other report marks (`[[S16 > "…"]]`, `[[MinStG § 87]]`) are kept and checked on export (B4).
  A mark that the checks and the pages would read differently is refused with a message. For a claim or share
  mark: white space inside the brackets or before `|`, a `]` or a `[[` in the shown text (a link such as
  `[Quelle](…)` holds a `]`; a single `[` is kept as written, so `[[A7|Text [ offen]]` cites A7). For every mark:
  not closed with `]]` on its line, a third bracket at its beginning (`[[[A7]]`), a mark inside another mark. A
  single `[` inside a source mark is its text, so a quote that holds square brackets can be cited as it stands
  (`[[S16 > "die Liste [um] Fonds"]]`); a quote cannot hold `]]`. Source marks are read by the checks exactly as the page reads them (per paragraph with its
  lines joined, per list item, per table cell; a link or code span that begins first takes its characters), so a
  quote may run over a line break of a paragraph and is verified all the same. A released page is refused if it
  would show a source mark that was not verified as written, key and quote together; a verified mark of the same
  document does not cover another quote from it. Only a preview shows such a mark, with „(nicht geprüft)“. A source mark in the title of an article is refused
  (a title is shown as plain text and carries no note; cite the source in the text), wherever the title comes
  from (the first heading of the text, the title the article was created with, the `Titel` line of an imported
  file) and also inside a code span: creating and saving refuse it, and a
  version stored earlier with one has a problem, so it is not approved, an earlier approval no longer holds and it
  is not exported; the text itself is never changed. Two `[` in a row always begin a mark, also inside a code span (an index such as `x[[0]]`,
  or the form of a mark itself). `[ [` with a space is accepted instead, but only as a substitute: the page shows
  `[ [`, not `[[`; a passage cannot show `[[` unchanged: also not in the label of a link (`[a [[S1|](…)`) and not
  with invisible characters (zero width space, soft hyphen …) between the two brackets, which the page does not
  show (#207, Paket 9). **Quotation marks and shown texts** (owner decision of 19.12.2026, a strict rule): when a
  passage holds a double quotation mark anywhere, every source mark with a shown text of its own (`[[S16|…]]`,
  `[[S16 > "…"|…]]`) in it may show only a part of the quote of the same mark, from word boundary to word boundary
  (`*`, `_`, `~` and quotation marks are left out on both sides, white space is joined; `„liste um Aktien“` is not
  part of „Positivliste um Aktienfonds“). A mark with a shown text and no quote (`[[S16|Stellungnahme]]`, a
  Vorschrift) is refused in such a passage. A shown text that holds a quotation mark itself is held to the same.
  A block quote (a passage of `>` lines, in an article and in a report of a case) counts the same, since a page
  shows it as a quotation: `> [[S16|frei erfunden]]` is refused, `> [[S16 > "…"]]` and `> [[S16 > "…"|part of the
  quote]]` are kept (owner decision of 19.12.2026). Outside a block quote and without any double quotation mark in
  the passage nothing changes. Read as quotation marks are the double forms `"`
  `«` `»` `“` `”` `„` `‟`, the fullwidth `＂`, the CJK `〝` `〞` `〟`, `⹂` and the double comma ornaments `❝` `❞` `❠`
  (U+1F676–U+1F678), wherever they stand: in the text, in a shown text, in a link (label and target) and in a code
  span; only the inside of a mark before `|` (its key and quote) is not read. Where they stand and how they pair is
  not read, so this refuses more than a reader would take for a quote (false refusals): `„Zitat“ [[S16|so der
  Verband]]`, `[[S16|…]]“ und weiter`, `Ein 5"-Display und [[S16|…]]`, a mark far from the quotation marks or in
  another sentence of the passage. A source mark without a shown text whose quote itself holds a double quotation
  mark (`[[S16 > "sagte „"]]`) counts as one, since the page shows it. Not read: the „ and “ the page draws around
  the quote of a mark without a shown text, so `[[S16 > "…"]] und [[S16|frei erfunden]]` is kept although the page
  shows „…“ next to it (the invented text stands outside the drawn marks, as text outside the marks does); a
  quotation mark in the label of a document or Vorschrift the page shows for `[[S16]]`; single quotation marks
  (`‚…‘`, `‹…›`, `'…'`, also doubled: `‘‘…’’`, `‚‚…‘‘`) and look-alike signs (`″` U+2033, `〃`, `ʺ`, `ˮ`, the corner
  brackets `「」` `『』`, `‶` U+2036, `¨`, `˝`) and the keyboard substitutes `,,…''`, `''…''` (two ASCII
  apostrophes) and ``` ``…'' ``` (`,,frei erfunden [[S16|x]]''` is kept); text outside the marks: the rule checks
  only the shown text of each mark, not other words between the quotation marks (`„frei erfunden [[S16 >
  "…"|Positivliste]]“` is kept when „Positivliste“ is part of the quote); a mark
  without a shown text (`„[[S16]]“` shows its quote or the label of the document, which may be one a person typed);
  claim and share marks; a table cell is a passage of its own, and in reports each list item too. Reports of a case read the same, each part
  `Renderer.inline` shows. That a shown part keeps the meaning of the
  quote (a dropped „nicht“) is semantic support, which no check here assesses. A message about a mark that holds
  `>` names its key and `> …` (`[[S16 > …]]`), never what follows; a mark that is neither a short key (`[[S16]]`)
  nor a Vorschrift with `§` and a number (`[[MinStG § 87]]`) or an `Anlage` (`[[Anlage 3]]`) is named `[[…]]`. The last guard of a released page refuses a part with such a mark on its own, also when the checks
  before it let it pass. A version saved
  before this rule that holds one has the problem „fehlerhafte Marke“: it is not approved, an earlier approval
  no longer holds, and it is not exported (K3a, #201). A released page never refers to a claim the check before the export did not check.
- **Every passage is reviewed**, not only marked ones: does it assert a checkable fact, and on what
  basis (`belegt` – it cites usable claims, `allgemein_bekannt`, or `keine_tatsache`)? A factual
  assertion labelled as opinion, hypothesis or assessment is the finding `relabelled_fact` and never
  passes. A review holds for the passage's text and label, its context (the article title, the full
  heading hierarchy, the table header for a row, and its direct neighbours in the same section) and
  the evidence states of the claims cited by it and by those neighbours; if one of them changes, the
  passage must be reviewed again, also with unchanged text (a new title changes every context).
  Unchanged passages keep their review in a new version. Nothing is inferred automatically.
- **Status**: draft → in_review → approved (only without `problems`), back to draft, or withdrawn
  (with a note). An approval is for one version (by SHA-256) and a stated purpose (`--purpose`); an
  approved version can be approved for a further purpose. A new version starts as draft. A withdrawn version
  stays withdrawn; a new version (a changed text or changed tools) starts again as draft. The Redaktion offers
  only the steps possible from the present status, and a refused step names the way (#207, Paket 6).
  `approval` checks again whenever it is read: a claim blocked after approval makes it no longer hold. Approval
  is neither export nor publication (B4).
- **Tools** („Hilfsmittel“, named on the released page): an entry given replaces the latest version's, an empty
  entry in the Redaktion clears it, and an entry not given keeps it (command line without `--tools` and without a
  `Hilfsmittel` line; a `Hilfsmittel: keine angegeben` line, as the working copy writes it, clears it). Changed
  tools alone make a new version: unchanged passages keep their review, the version needs a new approval.
- **Fields beside the text** (#207, Paket 9, owner decisions 7 and 17): a title given beside the text (not the
  text's own `# ` heading, which is a passage), the tools entry, the purpose of an approval or export, the title and
  purpose of a collection, and the case labels a released page names (one per document and per Vorschrift mark) follow
  one rule. A field may not repeat hidden wording or the wording of a share the text cites or rests on, and a field a person typed may not hold
  `[[`, also with invisible characters (zero width space, soft hyphen …) between the brackets. Saving, approving
  and creating refuse such a field and name the field, never its wording. What was stored before: a version whose
  tools repeat hidden wording shows them as `[gesperrt]` and has the problem „the tools entry is hidden“, `[[` in
  its tools or in a title beside the text is a malformed mark (no approval, an earlier one lapses, no export); an
  approval whose purpose repeats hidden wording no longer holds and is listed as `[gesperrt]`, in every view of the
  version (its approvals, lapsed approvals, status changes and their problems). The preflight and the last check of
  an export (inside the transaction that records it) ask again, against hidden wording and the shares the version
  (for a collection: its parts) cites or rests on: the purpose, the label of every case document and Vorschrift the
  page and the manifest name, the title and purpose of a collection; a case label that repeats hidden wording holds the
  export until it is corrected with `case correct`. The label and Fassung of a stored Verlauf finding are printed
  neutrally instead (the unit key, the kind of the Fassung or the beginning of its SHA-256); the stored snapshot is
  not changed. When the wording marks are incomplete, a field cannot be checked and is refused („cannot be checked
  now“), never passed. A released page whose title is not a passage says that the title was checked for hidden
  wording, not reviewed as a passage. The same rule holds for what leaves outside an article: the recipient,
  purpose, hosting and every `--full-text` reason of an Auswertungspaket, and what was typed into its case (title,
  question, the labels, notes and links of its members, the queries and notes of its searches; `[[` only where a
  person typed it: not in a label a source gave, in a note or in a link), asked before the package is built and again
  by the decision inside the transaction that records the release. The order file (`case order --output`) and the
  coverage page (`case coverage --out`) check the whole case the same way (Paket 10, owner decision 3 of 19.12.2026),
  also a field they do not show (a coverage page is refused for a member's note too), once before the file is made and
  again in the decision; the way out is `case correct` (a link cannot be corrected: remove the member and add it
  again). A member's link is checked for hidden and shared wording only, not for `[[` (owner decision 4), as written and as a reader decodes it (`%20`, `+`, and `-` or `_` between words); other encodings (twice encoded, HTML entities) are not decoded (a limit). A label counts as typed by a person (one definition,
  `CaseStore.typed_label`, owner decision of 19.12.2026) when its document came in by hand (`case add`, the
  Redaktion's upload and „Dem Fall zuordnen“), from a comparison order (`case import`), or when a person corrected it
  (`case correct`); a label a connector gave (DIP, Lobbyregister, hearing, consultation) is a source's. In the
  Redaktion, a document added to a case keeps the title it has as its label, also one a connector stored: it counts
  as typed all the same (it fails closed: `[[` there holds the output). A text of the case corrected while a package,
  an order file (`case order --output`), a coverage page (`case coverage --out`) or the comparison pages are made (the
  case's title or question, a member's label, note or link, a search's query or note, or a search added) refuses
  that output: the decision compares them with what they were when it was begun; make it again. The output is made
  from the case as read when it was begun, never from what is stored later, so a text changed and changed back
  meanwhile never enters it; the rule of typed fields is asked for that reading and for the case as stored at the
  decision. And the purpose of a share, asked when it is requested and
  again right before it is stored. A message names the field (`the label of member 3`), never the wording.
  What leaves outside an article (these fields of a package and of its case, the text and file name of a
  report with its Kurzname, the address a document was fetched from and its record id, the purpose of a new
  share) is asked for wording hidden in the workspace and in the public area: as written, with web addresses
  decoded, and a report also as its finished page shows it (a block quote over several lines, a mark written
  out as its quote). A quote whose original may no longer be used in one of the two areas counts as hidden
  there, also when the workspace holds a permitted copy of its own. A public area that cannot be read now
  refuses (after an update, run `knowledge migrate` without `--workspace` too). Limits: a wording that holds a
  hyphen itself is not found in a file name or address in which every space became a hyphen too, nor one that
  holds a `+` where spaces became hyphens or underscores.
  Articles, collections and shared claims of a workspace are asked for wording hidden in the public area too: the
  text, title and fields of a version when it is saved, shown, approved, exported or (a draft) sent to a model, the
  text and the quotes of a claim it cites, its quote marks, the title and purpose of a collection, and a claim when it
  is shared and at every reading of the share, with the names of its documents. What repeats such wording shows
  `[gesperrt]`, an approval lapses, an earlier export no longer holds, a claim shared before is `unavailable` in the
  other workspace; a message says „of the public area“ with the number there. For the quote of a cited or shared claim
  and for a quote mark the place counts, as in the workspace: the same words in another document are not the hidden
  place, and a quote is no hidden place only because the public area may no longer use its original while the
  workspace holds a permitted copy of its own. When the knowledge database of the public area is not at the current
  version or its marks are not complete, a workspace shows no text of an article (the page says why), saves, approves
  and exports nothing (a text too short to be searched is still shown and saved), and its shares give nothing; the lists say that an
  approval cannot be checked now, not that it ended. Withdrawing still works and nothing is changed or lost. **After
  an update, run `knowledge migrate` without `--workspace` too**, or start the Redaktion once on the public area. A
  hidden wording that has no mark at all stops approval, export, sharing and a request to a model. Limits: the claim
  page, the research hits, the page of an original and the list of cited claims beside the edit form still show a
  wording hidden only in the public area, and a new quote can still be taken there; all of it stays inside the
  workspace.
  The purpose of a share that repeats wording hidden later, in the workspace that shared it or in the one it is
  shared with, or that cannot be checked now, is shown as `[gesperrt]` where the share is read and where the shares
  of a workspace are listed and in what revoking it gives back (`knowledge share revoke`, also with `--json`); the
  share itself and whether it may be used do not change. The reason typed when a share is revoked is shown the same
  way in the workspace that shared (`knowledge share list`, the claim page of the Redaktion); the other workspace
  never reads it. Case labels are checked
  where they leave (the export and its last check), not when an article is approved. Notes of members and searches
  are checked for hidden and shared wording, not for `[[`. Limits: look-alike brackets (U+FF3B, U+27E6) are not `[`;
  they never open a mark on a page. Invisible format characters other than between two brackets (a right-to-left
  override in a label) are not refused. The order file and the coverage page are not recorded anywhere once they are
  written (owner decision 11 of 19.12.2026): unlike a package or an export, they are never reported as affected when
  a document or a wording in them is hidden later. The name of a case (a slug, `a-z`, `0-9` and `-`) is not
  checked.
- **No change over a newer version.** Every change of an article (save, review, joint review, comment,
  proposal and its decision, status, restore) can name the version it was made on (`--basis-version N`;
  the Redaktion always sends the version its page showed). It is compared with the latest version in the
  same transaction that stores the change; if another version was saved meanwhile, nothing is stored.
  A joint review is stored completely or not at all.
- **Comments** per passage (`comment`, `resolve`); **proposals** for a new wording of one passage
  (`propose`, `adopt`, `reject`), from a person or later a model run; nothing changes until adopted.
  **Compare** two versions passage by passage with a word diff (`diff`); **restore** an earlier one as
  a new version (`restore`). `export` writes the **internal** editable Markdown copy with a facts block
  (title, version, status, `Zweck: interne Arbeitsfassung`, author, tools, reviewers); it is never a
  release and leaves out hidden passages; comments only with `--with-comments`.
- **No reuse of blocked content**: a version may not cite a blocked, deleted or withdrawn claim, nor
  repeat a hidden claim's wording or a hidden quote word for word. Word for word means: white space and case
  do not count, and a wording of 20 characters or more also counts as repeated without the quotation marks and
  sentence punctuation at its two ends (`. , ; : ! ? …` and quotation marks; not `§`, `%` or brackets), if
  16 characters or more remain; so a blocked sentence continued with a comma, put in quotation marks or written
  as a list item is found (#207, Paket 2b). Markdown markup does not hide a wording either: emphasis,
  strike-through, code marks and escapes are left out, a link counts by its text and a mark like `[[A7|…]]` by its
  shown text, and a decomposed umlaut is the umlaut (Unicode NFC); a text is also compared as written, so a wording
  in the address of a link, which goes out with an export, is still found (#207, Paket 2c, owner decision of
  17.12.2026). Invisible characters (soft hyphen, zero width) and compatibility forms such as full-width digits
  inside the wording still hide it. The deletion erases the wording also where a stored text shows it with such
  markup: the place found in the text as the page shows it is traced back to the stored text and erased there,
  what lies around it stays (an opening `**`, the address after a link's text); where a place cannot be traced
  back, the whole value is erased. Letter case counts there as for the wording as written (`ß` is never `ss`)
  (#207, Paket 2c, part 2). The
  marks are made anew at the next opening for writing after the update; until then no question about hidden
  wording is answered. Before the update, `uv run python scripts/approvals_lapsing_visible.py --store PATH` lists
  (read only, identifiers only) the approved article and collection versions that lose their approval through
  this. The same holds for the wording of a shared claim. The same question
  is asked of every claim an article cites, by its text and its quotes (approval, export), of a claim that is
  shared (when it is shared and at every reading of the share, which then gives nothing), of source marks
  `[[S1 > "…"]]` and of comments and their resolution notes (not shown, not stored) (#207, Pakete 2a and 2d).
  For a quote the **place** counts: a quote or source mark at the place of a hidden quote of the same original,
  within it or holding it whole, is refused, not one that only overlaps it, nor the same words in another
  original. The claim page, `knowledge show`, the research hits and the page of an original do not show such a
  quote of another claim either, the context shown around a free quote shows a hidden one as `[gesperrt]`, and a
  new quote at such a place is refused. In another text of the same original a hidden quote is compared by its
  wording (a quote asked about counts within it from 20 characters on); the wording of a deleted hidden quote is
  read from its place in its own text for that, never shown. A block of a claim, a quote or a history comparison
  for one of the
  reasons `legal_requirement`, `permission_revoked`, `terms_changed` or `source_withdrawn` also keeps the whole
  document it rests on out of case packages, copies for third parties, pages made of originals for third
  parties and requests to models outside this machine (also when the claim was deleted, also from the public
  area); `privacy`, `other` and `editorial_withdrawal` keep their scope, the blocked place only (#207,
  Paket 2d, owner decision of 17.12.2026); block data that cannot be read or contradicts itself refuses. In stored
  versions a passage that
  cites such a claim (whatever its wording) or repeats it is hidden on every reading path – body
  (`[gesperrt]`), passages, comparison, internal export, comments, review notes, proposals, status
  notes and JSON output – and the version cannot be restored. The same holds for a version title that repeats
  such wording, also one taken from the article because the text has no `# ` heading: it is shown as
  `[gesperrt]` (article page, versions, command line, the parts of a collection, the uses of a share). The
  list of articles (`/artikel`, `article list`) shows the title as the article page does: the real title, and
  `[gesperrt]` only when the title itself repeats hidden wording, its heading passage is hidden or hidden wording
  runs across passages; a hidden passage of the body alone leaves the title shown (r3-alltag-10). Such a
  version cannot be approved („der Titel ist gesperrt“), an earlier approval no longer holds, the export
  preflight refuses it, and the protection decision refuses an output whose title was hidden while it was
  made; a manifest names a title only as it may be shown. The stored title of an article without a version is
  asked the same way (list, article page, the editor's first line).
  A new title that repeats such wording is refused – when an article is created, as a title given beside a text
  without heading, and as the `Titel` line of an imported file (for a new article before anything is stored);
  the message names no wording. The title of a collection itself is not checked this way.

## Preview and released export

Four things stay apart: the internal Markdown working copy (`article export`), the **preview**, the
**released export** and an actual **publication** (not built yet; nothing uploads anywhere).

```sh
uv run open-intelligence knowledge article preview kostendeckel --out VORSCHAU/seite.html \
  --workspace fall-altersvorsorge --actor NAME
uv run open-intelligence knowledge article preflight kostendeckel --purpose "Weitergabe an Finanzwende" \
  --workspace fall-altersvorsorge --actor NAME
uv run open-intelligence knowledge article release kostendeckel --purpose "Weitergabe an Finanzwende" \
  --out EXPORT_DIR --workspace fall-altersvorsorge --actor NAME
uv run open-intelligence knowledge article exports --workspace fall-altersvorsorge --actor NAME
```

- **Preview**: the page as it would look, marked *Vorschau – nicht freigegeben, nicht zur Weitergabe*,
  with the review as it stands (*3 von 7 Passagen gültig fachlich geprüft, 4 offen*); any version,
  hidden passages as `[gesperrt]`, source marks not checked, not recorded. The page needs the software's
  `kern/` folder beside it: files already there with the same content stay, missing ones are only added, and
  anything else at their place (another file, a link, a folder) stops the preview before the page is written;
  after an update with changed KERN files, use a new folder; a page named `kern` is refused. A target in the
  store leaves no folder there, also when it is spelled otherwise (`…/STORE/…` for `…/store/…` on a Mac): every
  output, the preview, the export and the case package compare the folders themselves, not only the path.
- **Approval binds the source marks**: `article status SLUG approved --purpose … [--case NAME]`
  records what each mark means then – the case, the document's SHA-256 (and text field), the quote's
  place and the SHA-256 of its text, for a Vorschrift the SHA-256 of every Fassung and a digest of the
  computed finding. A later change of the case's order (S16 now another paper), another `--case` or a
  changed finding stops the export until the version is approved again.
- **Released export**: only for a version approved for exactly this `--purpose`. Before writing, the
  **preflight** checks again: the evidence of every cited claim is **verified again** (quotes in their
  stored texts, findings by computing the case once more; a changed finding invalidates the evidence,
  so claim and passage need a new review); the approval holds; every cited claim is usable; the
  source marks resolve against the bound case as at approval; and every contributing original – also
  every Fassung behind a history reference or a `[[MinStG § 87]]` mark – is still stored and may be
  **passed on as excerpts**: reading and referencing (`REFERENCE`, which the command grants only for
  `preflight`, `release` and `exports`) permitted under its stored and current restrictions, its
  current rules known, and not an internal upload without a public origin. Reading and keeping a source
  is not permission to pass it on; in doubt there is no export. Amtliche Werke have
  current rules of their own (`acquisition/sources.py`, `OFFICIAL_WORKS`): a law promulgated in the
  Bundesgesetzblatt (`bgbl`, § 5 Abs. 1 UrhG) and a Referentenentwurf a federal ministry published on its
  website (`ministry-draft-bill`, § 5 Abs. 2 UrhG; cite the source, do not alter it), each only for that
  kind of document from that website over https. Other documents of these providers get no rule; the
  rule adds no external AI processing. Any obstacle and nothing is written;
  the folder is written next to the target and moved into place only when complete.
- The export folder (new or empty, outside the store) holds `index.html` in the KERN design, the
  `kern/` files and `manifest.json`: article, version and its SHA-256, the approval (purpose, date),
  the preflight checks, every claim with its evidence, every resolved mark, every source (SHA-256,
  provider, retrieval date, link, rule for passing it on) and the SHA-256 of every file. The page is
  the same for the same inputs. Sources appear only as excerpts and references, never in full. Not in
  the export: comments, review notes, proposals, status notes, names of reviewers.
- `exports` lists every released export and whether it still holds; it is *betroffen* when the
  approval no longer holds, a cited claim is no longer usable, a contributing original was withdrawn or
  may no longer be passed on, a file differs from the manifest, or `manifest.json` itself is missing or
  differs from the manifest recorded with the export, or the evidence state of a cited claim differs
  from the one recorded at export (confirming the claim again on other evidence does not revive it).
  A folder that is not found where it was written (moved, or not reachable now) is neither *gilt* nor, for its
  files alone, *betroffen*: the list says „Ordner nicht gefunden oder nicht erreichbar (verschoben?) – Dateien nicht
  geprüft“ (owner decision 8 of 19.12.2026, B-12), the same for `collection exports`, the Redaktion's export pages
  and the collection page; the article page lists only exports that are really affected. What the content gives
  still makes such an export *betroffen*. The recorded folder cannot be pointed at a new place.
  A failure before the export is recorded removes the folder again. An export is never a publication.

## Redaktion: the local editorial workplace

```sh
uv run open-intelligence redaktion --workspace fall-altersvorsorge --actor NAME
```

Starts the Redaktion on 127.0.0.1 only, prints the start address with a one-time random token and
opens it in the browser (`--no-browser` only prints it, `--port` fixes the port).

„Fall wechseln“ (top left) lists the workspaces of the store and the public area and opens another one without a new start.
One area is open at a time, with its own protection level. Forms of pages opened before the change are refused, so nothing is
saved into the wrong case; while a job runs, no other area can be opened, and the pages of finished jobs of the area left are gone.

The pages remember that a release holds and check it again only after something in the store changed; every release, export and
package is checked anew each time.

Part one (B5):

- **Fälle**: every case of the workspace with its question, documents and claims; a case page lists the
  claims with their checks (quote, finding, support, usable) and the documents with key (S1, T1 …),
  role, Fundweg, status and review; documents can be searched by label. A document whose original may not be
  shown here now (blocked, withdrawn, deleted, or not checkable at the moment) keeps its row, key, role and
  status, but its label, note, address, Fundweg details and SHA-256 are not shown („[gesperrt]“, or
  „[derzeit nicht prüfbar]“); the label search does not find it, and the document pickers of the case and
  claim pages leave it out without renumbering the others. `case show` (also `--json`, where the member
  gains `hidden` and `uncheckable` and its naming fields are null) follows the same rule
  (`CaseStore.members_shown`); neither names a newer version of such a member. The list of removed documents
  shows neither the reason nor the SHA-256 of such an original, and a message that a member or a document of a
  comparison cannot be read names it by its number and the state only. The values stay stored and come back when
  the block ends.
- **Rechercheaufträge** (ADR-083): put a question about a case into a tray; nothing starts by itself. A Claude session
  told „Hol die Aufträge ab“ fetches it, shows how far it is and delivers its result: the Lesefassung and the entries by
  time, by party, by outcome, the rules of the law, the wording before and after („Bisher und neu“) and what was not found. Every quote is read again in the stored
  original when the page is made and leads to its place there. An entry that may not be shown now is only counted.
  „Text anlegen“ makes a flowing text (ADR-082) of the Lesefassung: you change the text, its quotes are locked and can
  only be taken out. „In meinen Text übernehmen“ beside any quote puts it, locked, into such a text at the place you
  choose, as a new version. The tray is the folder `rechercheauftraege` beside the store; it holds the question and what the
  session said in its own words, no quotes. It is **not** reached by deletions and does not move with the store. A
  released flowing text leaves the Redaktion as a package for denkgut.eu (below).
- **The package for denkgut.eu:** „Für Denkgut ausgeben“ on the page of a released flowing text checks everything again and
  writes a folder into the export folder: the text in parts, quotes, numbered sources, pictures, the fields for search
  engines and a manifest with checksums. If anything is missing or blocked, there is no package. It contains no page and
  uploads nothing. Before the release a person chooses the licence of the article (all rights reserved, CC BY-NC or CC BY); there is
  no release without one, and it holds for that licence only. The
  same page sorts the article in by series (Kompakt, Analyse, Dossier) and topic; new topics can be added, and no release depends on them.
  For the series „Dossier“ the title, link and introduction of the dossier and the number of the part are entered there too.
  Format and rules: [docs/denkgut-paket.md](docs/denkgut-paket.md).
- **Buchprojekte** (`/buecher`): the outline of a book. Enter chapters with a working title, what they are about, what is missing and a number of
  pages; take in articles there are, move chapters, take them out. Say for each whether it is for the book alone or also gets a version for the
  site, which is a text of its own. Write either yourself, or let it be researched: that puts an order into the tray for a Claude session (ADR-083), whose text
  comes back as a proposal. The page works out how far each chapter is (planned,
  draft, released, release no longer valid, …), whether it was read against its sources and which package was made last. All texts can be
  read one after the other or printed as a draft. A chapter is written and released on the page of its article. A page of its own shows the
  sources as they will be printed (short notes, one list of sources), estimates the printed pages against a wanted maximum, puts orders into the tray to
  shorten chapters, and hands the released book out as a folder for the press ([docs/denkgut-buch.md](docs/denkgut-buch.md)). Nothing is printed or uploaded.
  The outlines lie beside the store (`einordnung/buecher`) and hold no chapter text.
- **The page of an article** (a flowing text, `/fliesstext/…`; guide: [docs/redaktion-editor.md](docs/redaktion-editor.md)):
  the article stands there finished and can be written in. What a person wrote is worked out from the versions, sentence by
  sentence, and stays word for word when the text is written anew in another style or extended by research: a model or a
  session gets a mark in its place, and an answer without one of the marks is refused. An order for research placed
  here comes back as a new version of the article with the addition in place; it is adopted or left as a whole. An order whose
  article went on meanwhile waits again. Below stand search title, description and address, saved with the version. One
  click releases the version on the page. Above it stands whether a Claude session read this version sentence by sentence against its
  sources (`lesung_cli gegenpruefung`) and what it left open; this stops nothing and confirms nothing. Locked quotes can be moved, taken out or seen in the stored
  original, never changed. A numbered note shows the quotes that hang on its source; one of them can be taken out there, and
  a blocked one hides only itself: the source stays to be read, and the text is neither saved nor released until the quote is taken
  out (one button). Models get neither the list of sources nor these quotes. Tables and pictures stand as blocks (pictures: folder `bilder` beside the store, one per workspace, not
  reached by deletions). A text that could not be saved stays on the page. The page runs one local script and works without it as
  a plain form. „Druck“ shows the text with numbered notes: a working view, no released edition.
- **„Kurz nachfragen“ and „Anderer Stil“** (ADR-083, point 7): two buttons that ask the model set up with
  `scripts/claude-schluessel.sh`. The first click sends nothing and shows what would be sent, to whom, and the most it can
  cost; the second click sends once, for at most that. A short question about a result is answered from up to 60
  entries of it, chosen by the words of the question; each paragraph names its entries, with their quotes beside it.
  Another style writes a flowing text anew as a proposal: locked quotes, interview quotes and the author's own words stay as they are, the page
  points out new numbers, new quotation marks and quotes left out, and you adopt or reject it. Whether the sentences are
  right is checked by nobody but you. What a request cost stands with its answer, also when the answer was refused.
- **Aussagen prüfen**: a claim with its status and its evidence; next to each quote the stored text
  version of the original, opened at the quote and marked, with page, tool version and SHA-256 (the
  whole text version is one click away). Record an assessment for the current evidence state (confirm
  only once the evidence is technically verified), check the evidence again, add a claim to a case, add
  a quote from a case document.
- Forms do exactly what the `knowledge` commands do, with the same rules; who decides is the operator
  given at start, never a form field.

**Quellen: the library of the workspace** (C1.2). The page lists every original stored in the workspace, also
without a case, and the public documents of its cases, marked „öffentlicher Bereich“ (ADR-084: what the connectors of
a case fetch lies there); the public area has its own library.
- Shown per document: title, author, origin, date, SHA-256, source rules (external AI now, passing on),
  protection level, text version and search index, and the cases and topics it belongs to.
- Filters: origin, format, case (or „ohne Fall“), state of text and index, words of title, author or file
  name. Full-text search in these documents only (the search index of this workspace), best first, with
  the passages found. The filters restrict the documents that are searched, so the limit of 200 evaluated
  passages counts passages of the filtered documents alone, and the page of a document searches in that
  document; if more passages match than were evaluated, or the search could not look at every one, the
  page says which.
- Only what may be read now and is not blocked is listed: an original whose source rules no longer permit
  reading, or whose text version is blocked or deleted in the knowledge layer, appears in no list, count,
  filter value or search result, and its page answers like one that does not exist. One rule for every
  entry point (`knowledge/library.py`): list, page, stored original, search and forms decide alike. The
  same bytes stored twice in the workspace are shown only if every copy may be read (what the library
  shows is derived from the bytes; the strictest copy decides).
- Blocks hold everywhere, read in one place (`data/blocks.py`): an original whose text version is blocked in
  the knowledge layer is shown by no library page, text version, claim, evidence view, stored-original
  view or search (`documents search` and every other caller, [docs/documents.md](docs/documents.md)), and by
  no `graph` command: `graph show` and `graph export-ftm` refuse, `graph import` and `graph import-analysis`
  do not take it in (see Entity store). No refusal or problem message names a blocked original by its SHA-256 or a
  part of it: it names what you can act on (S1/T1, a member, claim, piece of evidence or text version by its number)
  or just "an original". A relationship of the knowledge layer to an original that may not be shown now keeps its
  number, kind and relation, but names the original by nothing (`knowledge show --json`, `entry show --json`, the
  Redaktion); the topic's list of originals leaves it out. The inventory listings for the operator are the
  exception (`originals list`, `show`, `legacy-list` and `verify`, and the document lines of `documents status`;
  see „Names of a blocked original“ above): they keep its SHA-256 and retrieval id, never its names. A blocked or
  deleted original is not processed into the document index (Paket 11; a row written before the block stays and
  is withheld; a block set while one run extracts the original does not stop that run, the next is refused). A block set in the public area holds for every workspace that reads it; a
  workspace's own block holds in that workspace. If block data cannot be read, nothing is shown. Every
  question about blocks is read twice, through the indexes and from the tables alone; if the two readings
  differ for what is asked, the block data counts as damaged and the question is refused instead of
  answered (the command fails with `store_unavailable`) until the database is repaired. A block that is
  missing from the table and from its index alike is not noticed ([docs/audits/k3a-zurueckgestellt.md](docs/audits/k3a-zurueckgestellt.md), Prüfauftrag 4).
- The same bytes stored more than once: within a partition the strictest copy decides (ADR-036), in the
  library, the knowledge layer (text versions, evidence, claims) and the cases; one readable copy beside a
  forbidding one is not enough, and a workspace's copies and the public area's are decided separately there.
  For external AI and every output it is stricter: every stored copy in every partition the workspace reads must
  permit (ADR-079). Evidence that is no longer permitted is withdrawn like any other (it and the person's
  decisions stay stored); a permission that cannot be checked right now hides without withdrawing.
- **A fault is no withdrawal** (#207, Paket 3). Only a proven withdrawal is recorded, and it stays for good: a
  refusal by the source rules, or an original that no readable partition stores any more where the deletion
  journal names its deletion or every partition proves it is gone (a readable register that names it nowhere,
  and no file of it). A damaged entry, a missing register, a register created anew beside stored files or a
  store that cannot be read prove nothing: the evidence is hidden and not usable until a check succeeds again,
  and `knowledge prune` deletes nothing for it. A withdrawal found while reading names the system
  (`system (Abgleich beim Lesen)`) as the one who recorded it, not the person who read.
- **Changed, then withdrawn, is hidden** (#207, Paket 3 point 4). Evidence recorded as changed (a Verlauf finding
  computed differently) is still asked at every read and by the last check. If its original is no longer
  permitted, the evidence is hidden as withdrawn and the claim's text is hidden until a person releases it; if it
  cannot be checked, it is hidden as not checkable. Nothing more is recorded for it (owner decision of 17.12.2026:
  no new schema version): the „changed“ stays, and once the original is permitted again the evidence shows again.
  Checks that only read (a package text, a share) ask it as well; once a person has released the claim's text, the
  last check lets the claim through, as for a recorded withdrawal.
- **The last check before an approval, a share or a release from ended bases reads afresh** (#207, Paket 3 point
  5). Inside its write transaction it asks, without writing, for every piece of evidence of each cited claim
  (also replaced, contradicting and changed ones) whether its originals may be read now and whether a block reaches the
  current evidence state; a withdrawn or uncheckable original stops it at once. Before, such a check could wait
  about five seconds for its own lock and fail with "database is locked".
- **Large exports are not refused for a lock** (#207, Paket 3 point 1). An article or collection export whose
  manifest grew beyond about 0.8 MB (some 200 cited claims with long quotes) failed with "database is locked",
  because the transaction that records it had to write its pages out early while its own last checks read the
  database. That transaction now keeps its pages in memory until it commits; other write transactions are
  unchanged, so a large migration's memory stays bounded.
- The page of a document shows its metadata and rules, the beginning of its stored text version (and the
  whole one), the stored original, the places it is cited from (claim, quote, place in the text version)
  and search hits inside it.
- **„Aussage aus diesem Dokument“**, also without a case: a verbatim claim from a quote (the system writes
  its text), or a claim in your own words with the quote that carries it; and a quote as evidence of an
  existing claim. The same checks as everywhere: the quote is looked up in the stored text version, a
  claim in a person's words needs a person's confirmation, and a claim of a case takes evidence only from
  that case's confirmed documents. A claim without a case is reviewed under „Offene Prüfungen“ and taken
  over into an article like any other.

**Themen: topics, assignments and contradictions** (C1.3). A topic is a knowledge entry `thema:<short name>`.
- Documents, claims and cases are assigned to topics by relationships, never by copies: the same stored
  original can belong to several topics and several cases. A document is assigned on its page in the library
  (to a topic, or as a member of a further case), a claim on its page, a case on the topic's page. The
  library shows the topics of each document and can be narrowed to one.
- The page of an entry shows its claims side by side with their checks („strittig“ where people decided
  differently), the contradictions between them, its documents and its cases. Two claims are marked as
  contradicting each other on a claim's page; a contradiction changes no check, a person weighs it.
- Removing an assignment or a contradiction needs a reason and leaves a note; nothing is deleted. Removing a
  document from a case needs a reason too (`case remove NAME ID --reason TEXT`); the note is listed on the
  case's page. A reason is stored only while it could be shown: for a document that is deleted, blocked or not
  permitted now, the removal is recorded without the typed reason.
  While a permission cannot be checked (a store is unreadable), notes and reasons are hidden and a removal is
  refused; nothing is discarded.
- Claims of a deleted case keep their text, evidence and decisions, but count as claims without a case
  everywhere („früherer Fall …, gelöscht“); a new case of the same name starts without them and without the
  deleted case's assignments. If `case delete` stops half way, `case list` names the unfinished deletion and
  repeating `case delete NAME` finishes it.
- `case add` (and every other way into a case) takes only a document that may be read now and is not blocked.
  In a collection run (`case collect`, `case hearing`, `case consultation`) such a document ends nothing: it is
  not added and is reported as a problem of this one document ("original 1a2b3c4d5e6f may not be read here now
  (blocked) …", once per original, never with its title or label); the run goes on with the rest, prints its
  report and ends as partial (exit code 3). This holds also for a document that is already a member and was
  blocked since: it is refused, not found again. A register entry refused so contributes none of its statements
  and no draft bill it names, also where the draft bills are taken from the entries already stored
  (`case collect … --no-lobbyregister --draft-bill`, and `case consultation NAME` without URL, which then also
  ends as partial); a refused DIP target's printed-matter number starts no register search. `case add` by hand still ends with the error. When it cannot be checked now
  whether a document may be read (the answer is open), the run ends with an error: nothing is decided on it.
- A topic's page lists and counts only documents that may be read now and are not blocked (the library's
  gate); a claim whose text is hidden is listed without text, and the note of a relationship is hidden with
  either of its ends. The same holds for the reason of a removal (of an assignment, a contradiction or a
  case member): it is shown only while what it is about may be shown, by the one check of every reader
  (`ScopeContext.may_show` for originals). When an original, a claim or an entry is deleted, the notes and
  removal reasons of its relationships are erased; who removed what and when stays.
- The list of topics („Themen“, `/themen`) counts only what may be shown: claims that are not blocked, not
  deleted and whose text is not hidden („strittig“ only among them), contradictions only between such claims,
  and cases only when they are assigned to the topic or are the case of a counted claim. A topic's page can
  therefore show more claims (a blocked one as a box without text) than the list counts.
- Deleting a case ends its assignments to topics with a note, so a new case of the same name inherits none.
- Rules live in `KnowledgeStore` (`add_topic`, `assign`, `contradict`, `unlink`) and `CaseStore.remove`; the
  Redaktion (`redaktion/topics.py`) and the command line (`knowledge entry add`, `knowledge link`, `knowledge
  unlink`, `case remove`) are adapters.

**Recherche: search across workspaces with a research release** (C1.4). The page „Recherche“ searches the
documents (full text; semantic if a local embedding model is set up) and the usable claims of this workspace
and of the public area.
- Other workspaces are searched only with a **research release** (Recherchefreigabe): the operator's explicit
  decision that one person's research view may search the named workspaces together, for a stated purpose,
  until a date. Without a valid release no other workspace is searched, counted or named; a revocation or
  expiry holds at the next search.
- Releases are managed apart from the view: with `knowledge research release --workspaces A,B --purpose TEXT
  --valid-until YYYY-MM-DD`, `knowledge research releases` and `knowledge research revoke ID --reason TEXT`,
  or on the page „Recherchefreigaben verwalten“ of a Redaktion started with `--manage-releases`. Only there
  are the other workspaces of the store listed as possible targets („Fall wechseln“ lists them too, only to open one). A release is stored only after the claim
  index of every named workspace was built.
- The person of a release is the name given at start (`--actor`), not an authenticated user: whoever can
  start a command or a Redaktion on this store under a name has that person's view. Releases separate
  purposes and operations, not people; users and roles are a later step.
- A release permits reading in the research view only. Nothing is copied or stored in another workspace, and
  it is neither a transfer of knowledge nor a publication.
- Each workspace is asked with its own rules: a document that is blocked or may not be read there now, and a
  claim that is not usable there now (not evidenced, not decided, superseded, text hidden), is no hit and is
  not counted, in any number, facet or topic. What this workspace blocked is no hit from another one either.
- At most 200 claims are shown per workspace (and for the public area), in the order of the claim index; the
  topic filter is applied before that limit. If more usable claims match, the area says „weitere Treffer
  möglich; die Suche enger fassen“, as the document search does. Claims that are not usable never lead to it.
- Claims are found through a claim index per workspace (derived data, `knowledge claim-index` rebuilds it);
  every hit is checked again in its workspace at the moment of the search, so a block or a new decision
  takes effect without rebuilding. A hit names workspace, case, the checks, the evidence with its place and
  the topics; the same topic (`thema:<name>`) in several workspaces is one topic here.
- On the command line: `knowledge research documents QUERY` and `knowledge research claims [QUERY] [--topic
  NAME]`, with `--workspace` for the workspace the view is opened in.
- A match shows where something is written or what was checked. It does not show that a statement is true.

**Sharing single claims with another workspace** (C2.1, ADR-076). The common private library is an ordinary
private workspace. A workspace shares a claim with it explicitly:
- On a claim's page („Mit einem anderen Arbeitsbereich teilen“) or with `knowledge share add CLAIM… --to
  WORKSPACE --purpose TEXT`: exactly this claim in its current evidence state, for one target workspace and a
  stated purpose. Only a usable claim is shared; several claims are shared each on its own, never a whole
  workspace. `knowledge share list` and `knowledge share revoke SHARE --reason TEXT` show and end shares.
- Nothing is copied. The target workspace reads the claim where it is (page „Geteiltes Wissen“, `knowledge
  shared`), and every read checks the share, the evidence state, whether the claim is usable in its own
  workspace now, both protection levels and the target's own blocks. A revocation, a new evidence state, or a
  block or deletion of a source ends the use at the next read; the share is then listed without content.
- The stricter protection level goes with the claim: sharing from a stricter workspace into a less strict one
  needs the explicit decision (`--carry-protection`, or the checkbox), and the strictest level applies to
  whatever uses the claim.
- Sharing is not searching and not publishing. A research release lets a person's view read several
  workspaces; a share makes one claim visible in one workspace; neither includes the other.

**Working with shared claims** (C2.2, ADR-077). What a workspace builds on a claim shared with it, it
writes itself; the system stores a reference to the share, never a copy of the claim or its quotes:
- An article passage cites a share with `[[G:<uid of the share>]]` (the page „Geteiltes Wissen“ and `knowledge
  shared` show the mark). A text that repeats the shared claim's wording or one of its quotes is refused. The
  passage review is bound to exactly this share in exactly this evidence state.
- A claim of the workspace's own can name a share as its basis: on the claim's page („Grundlage: geteilte
  Aussagen“) or with `knowledge basis add CLAIM SHARE`; `knowledge basis list CLAIM` and `knowledge basis end ID
  --reason TEXT` show and end bases. A basis is a dependency, not evidence: the claim still needs evidence and a
  review of its own, and it is not usable while its basis may not be used.
- Ending a basis frees nothing. The basis stays on record, and the claim is usable again only after a person
  decides that it stands without it (`knowledge basis release CLAIM --reason TEXT`, or on the claim's page).
  That is possible only for a claim with verified evidence and a person's confirmation of its own, whose text
  does not repeat the shared wording; reviews, approvals and exports made with the basis do not come back, and
  the protection level that came with the share stays with the claim (the strictest one where it cannot be
  told any more). The decision holds for the evidence state it was made for; after a change of the claim's
  evidence a person decides again.
- A corrected claim keeps the bases and the protection level of the claim it corrects, never a decision made
  for it, and must not repeat the shared wording either.
- An article text that cites such a claim must not repeat the shared claim's wording either.
- When a share ends (revoked, another evidence state, a block or deletion at its origin, a withdrawn source
  permission, a missing protection level, unreadable share data), everything that rests on it is reported as
  affected at the next read: the claim, the passages citing the share or the claim, the article's approval,
  and exports already released. Nothing new is approved or released. Sharing again gives a new share; nothing
  is rebound to it.
- The strictest protection level of the shares involved goes with the claim, the passage, the article and
  every share onward: an external model proposal for such an article is refused under `keine_externe_ki`.
- An export names the share and its evidence state; it adds nothing of the shared claim or its quote. A text is
  compared with the claim wording of the shares it cites (directly or through the basis of a cited claim) only: a copy
  of a shared wording in a text that cites no share is not recognized, and its manifest says so (#207,
  Paket 2d; r3-wege-4). The
  author's own wording stays as a version after a share ends, no longer approved or usable; exported files
  that were handed on cannot be called back.

**Collections: dossier and book** (C2.3, ADR-078). A collection is an ordered list of particular
article versions of one workspace; it holds no text of its own and never has more rights than its parts:
- Page „Sammlungen“, or `knowledge collection create SLUG --title TEXT --kind dossier|buch` and `knowledge
  collection save SLUG --part ARTICLE[:VERSION] …` (the parts in their order; without a version the article's
  latest now). Every change of title, parts or order is a new version; an article appears once in a collection.
- `knowledge collection approve SLUG --purpose TEXT` approves the latest version for one purpose, and only if
  every part is approved for the same purpose and that approval holds now. The approval is bound to the version,
  the order and the SHA-256 of every part. `collection withdraw SLUG --note TEXT` withdraws a version.
- A later version of an article changes no collection and ends no approval; the collection shows that it exists.
  Taking it in is a new version of the collection and a new approval.
- `knowledge collection preflight|release SLUG --purpose TEXT [--out DIR]` check and export. Every part goes
  through the full export preflight of an article; the export is written whole or not at all: one page per part
  in the collection's order, an index and one manifest with the checksums of all parts and files.
- `knowledge collection show|problems|approval|exports` read the state now. A revoked share, a block, a deletion
  or a withdrawn permission below any part shows on the collection, its approval and its exports, part by part.

**Long lists and long checks in the Redaktion** (K3a, issue #198).
- The claims on a case page, the list of exports and the selection „Aussage übernehmen“ on an article page show
  50 rows per page (`?seite=N`, with „vorige Seite“ and „nächste Seite“) and compute the status for these rows
  only. The selection lists the claims by number; a claim that is not usable or is blocked keeps its place but
  cannot be chosen (a blocked one without its text), and a field takes the number of a claim directly. The
  selection has no text search: a match would give away words of a blocked claim. Search claims on the page
  „Recherche“ and enter the number.
- Whether a text repeats a hidden wording is found from the text (schema version 17): an article page, saving,
  approving and exporting look up the claims and quotes whose beginning occurs in the text and decide only
  these, each time anew. The time follows the length of the text, not the size of the holdings.
- The list of articles and, on the page „Dossiers“, the texts of the kind „dossier“ show 50 rows per page (`?seite=N`) and ask
  the approval question for these rows only. Above them the first page of „Dossiers“ shows each dossier of the public site with all
  its parts from this workspace, by number.
- Approving and exporting a collection run as a job with its own page, like the export of an article. A refusal
  known within three seconds is answered on the form as before; one known later is worded the same on the page
  of the job. One job per collection at a time; a second one is refused with a message.
- The list of articles and the overview say „Freigabe gilt nicht mehr“ for an approved version whose approval
  no longer holds (a block, a deletion, an ended share or a withdrawn permission below it), and the overview
  counts it no longer as approved.
- Still growing with the holdings: the overview and the page „Prüfungen“, a topic page with many claims, the
  source search, the claim search and `documents status` (measured at 10,000 and 100,000 documents:
  [docs/audits/vereinfachungsaudit-nach-k3a.md](docs/audits/vereinfachungsaudit-nach-k3a.md), section 4).

**Importing a document** (C1.1, „Dokument aufnehmen“ on the same page). The upload uses the same import core as
`originals import` and the same rules:
- PDF with a text layer, HTML, Markdown or text up to 64 MB. The kind is decided from the content, not the
  name; Word, PowerPoint, Excel, JSON and binary files are refused, because a quote from them could not be
  verified yet.
- Title, author and date are stored as you state them; so is an optional public address. Without an
  address the document is internal and confidential: its page and the lists say „Weitergabe: nicht geklärt“ while
  any stored copy of the same bytes is such an internal upload, and no export passes anything of it on. Before an
  approval, the article page and `knowledge article problems` name each passage that rests on one, as the export
  collects the originals: a supporting quote of a cited claim, the Fassungen of a cited Verlauf finding, and a
  document or quote mark (`[[S1]]`, named by its key, never with the quoted words). Nothing is named for a hidden
  passage or hidden evidence. Limit: a Vorschrift mark (`[[§ 1]]`) is checked only by the export, because its
  Fassungen are known only from the Verlauf computed again; marks are read in the case of the cited claims. The
  date is a year, a month or a day that exists (`2026`, `2026-11`, `2026-11-20`; no month 13, no 30 February), the
  same in `originals import --date`.
- External AI processing is allowed only if you choose it explicitly. A stated address never allows it by
  itself (ADR-072); a website that forbids it, or the workspace level `keine_externe_ki`, refuses it.
- If the same file is already stored where this workspace reads (its own documents or the public area, never
  another workspace), the message after the upload names the earlier copies the library shows, by upload date
  and page, and warns when the new copy changes what may be passed on: a copy without a public address bars
  passing on every copy of these bytes, so it names the command that deletes the new copy again
  (`originals delete ID --workspace NAME --confirm`). `originals import` prints the earlier copies and the
  same warning; like `originals list`, it also names copies the library hides. The file is stored
  either way; if the earlier copies cannot be looked up, only the hint is left out (#207, Paket 6).
- Optionally the document becomes a confirmed member of a case, so a quote from it can be added to the
  case's claims at once.
- Its text version (for verified quotes) and its search index are made as a background job with a
  progress page. The document page shows origin, rules, SHA-256, text version and index state, and opens
  the original (a PDF in the browser, everything else as plain text).
- **Only this job extracts text in the Redaktion** (K3a; it is started by an upload and by „Textfassung und
  Suchindex nachholen“ on the page of a document; `knowledge text prepare SHA256` does the same on the command
  line). A quote, a verbatim claim or an approval that needs the text of a document without a stored text
  version ends with a message that names the job and links to the page of the document; the quote, claim or
  approval is not stored. If the job gets no text from a PDF, the page of the document says why in German
  (not a PDF that can be opened, a password, a limit passed, no extractable text layer …); the reason is kept
  with the document as a fixed code and is still shown after a restart.
- External AI on the document page is the decision that applies now (`data/protection.py`: the workspace
  level and the stored and current rules of the original), not only what was allowed at import.
- The index state is one of: not processed yet, processing, indexed, partly indexed, failed (also when no
  section was found), format not supported (a PDF without Docling, see [docs/documents.md](docs/documents.md)).
- Whatever is missing for a stored original (the job did not start, the Redaktion was restarted, the
  case assignment failed, a text version without index) is shown on its page and caught up there with
  „Textfassung und Suchindex nachholen“; both steps are repeatable. Jobs are not kept across a restart; why
  the last attempt made no text version is kept with the document and shown on its page.
- Uploads stay in memory within the limit; a larger request is refused before it is read, and nothing is
  written to a temporary file outside the workspace.
- OCR is not offered: a PDF from which no character of text can be extracted gets no text version, and the
  message of the job says so („Keine extrahierbare Textebene gefunden.“). Whether such a PDF is a scan is not
  determined.

**Releasing a hidden claim's text**: a claim whose own text is hidden after its evidence was withdrawn can
be released on its page, as `knowledge claim release N --note …` does: with an explicit confirmation and a
reason, which is stored.

The Redaktion has three areas: on the left a permanent navigation (Übersicht, Fälle, Quellen, Themen,
Recherche, Geteiltes Wissen, Wissensbibliothek, Organisationen, Offene Prüfungen, Artikel, Dossiers,
Sammlungen, Buchprojekte, Exporte; the two areas not built yet, Wissensbibliothek and Organisationen, are marked *Phase C* and are no links), in the middle the active work, on the right the
context – evidence and original text, review decisions, later AI text proposals. On smaller screens the
context moves below the work and the navigation becomes a row at the top.

**Organisationen** (link on the page **Fälle**) shows which organisations of the Lobbyregister appear in which cases, over all
workspaces of the protection level *Standard* (ADR-085). It reads only. Workspaces with a stricter or no level, blocked entries,
rejected ones and entries of persons are left out; the page says how many.

**Termine** keeps the days on which an article is to be written or updated; what is past or due within 14 days also stands on the overview.
**Gesetze** lists the bills of the current term of the Bundestag with their stage (DIP, fetched on a click). A person marks those worth an
analysis; if the stage of a marked bill changes, the page says so after the next fetch. Marking fetches and writes nothing else. Both are the same
in every workspace and lie beside the store in `einordnung/planung/`. `scripts/bundestag-schluessel.sh` puts the DIP key into the Keychain once.
Bills that are still in a ministry, and future sitting days, are not in DIP.

**Neue Dokumente** (link on the page of a case) asks DIP for the documents of the case's procedures and the Lobbyregister with the numbers of its
printed matters, the short title of the law and the search terms recorded in the case. It stores nothing until a person ticks items of the
list; those are added as proposals, through the functions of `case collect`. Items can be set aside. The list lives in memory for an hour. Nothing
runs by itself, and draft bills, hearings and ministry pages are not looked for. `scripts/bundestag-schluessel.sh lobbyregister` puts the key of the
Lobbyregister into the Keychain once.

Part two (B6), in the same Redaktion under **Artikel**:

- **Write**: create an article, edit its Markdown in the browser (a short guide to titles, labels and marks
  sits next to the editor), save as a new version. A save based on an older version than the latest is
  refused, so no change is overwritten unnoticed. **Import** a Markdown file (e.g. from ChatGPT or Claude,
  up to 2 MB); the file is not changed and its tools are recorded.
- **Review passages**: the article page shows every passage (title, headings and table headers included)
  with its label and review and what stands in the way of approval; a passage page shows its section,
  table header, neighbours and cited claims, and takes the review (does it assert a fact, on what basis,
  in order or to change), comments and proposals for a new wording.
- **Comments** per passage or for the article, marked as resolved; never in an export. A comment left
  open stays listed in later versions (with the passage it now is, where its wording still stands)
  until it is resolved.
- A review asking for a **change** needs a note, not a fitting basis; the basis rules guard a passing
  review only.
- **Versions**: list, word-level comparison of two versions, restore an earlier one as a new version.
- **Status**: in review, approve with a purpose (and the case of the source marks), back to draft,
  withdraw with a note. The versions page lists every status change with who, when, purpose and note.
- **Preview** in the browser (marked, with the review as it stands), the internal Markdown working copy as
  a download, and the **controlled export**: *Prüfen und exportieren* runs the preflight once and, only
  without obstacles, writes the released export into a folder below the export folder chosen at start
  (`--export-dir`, default `exporte` next to the store) – the form names a folder, never a path.
  *Nur prüfen* lists every obstacle and writes nothing. Both run in the background; a progress page
  shows the step and refreshes itself (no script). Exports already made are listed with whether they
  still hold (a `.DS_Store` that macOS Finder left in the folder does not count as a change). Nothing is published or
  uploaded.
- **Review effort by kind of rendering** (C1.0d, ADR-068). The machine checks wording; people judge content.
  - **Verbatim claims:** A *verbatim claim* is made from a quote (or from a computed history finding). The system writes its text (source reference and quote) and checks it against the stored original. It is usable without a review of its wording, and only as a source statement, never as a fact. It stops being usable as soon as its quote, source or evidence state changes, or a person rejects it, doubts it or asks for more research.
  - **Where „Laut …“ comes from** (Paket 10, owner decision 15 of 19.12.2026). The source reference of a new verbatim claim names only what a source delivered, never what you typed: the label a connector gave the document in the case (DIP, Lobbyregister, hearing, consultation) if nobody corrected it; for a file you imported (Redaktion upload, `originals import`), its file name, never the title, author or date typed at the import; otherwise the title the connector stored, then the file name. A label you typed (`case add --label`, the Redaktion's upload or „Dem Fall zuordnen“, `case import`, `case correct`) still stands beside the quote as the document's name, but is not the source reference. So give files telling names: the file name, too, was chosen by a person (a limit). A claim from a history finding names the case's Verlauf. Existing claims keep their reference; `knowledge claim typed-sources [--json]` lists, read only, those whose stored reference differs from the one a new claim would get (number, case, stored and new reference; a hidden claim by number and „verborgen“ only, a reference that repeats hidden wording as [gesperrt]). It reads every verbatim claim once (about a minute for 100,000) and records nothing; what happens to each is your decision.
  - **Own claims:** Every claim in a person's own words states its rendering: paraphrase, summary, interpretation (conclusion or assessment) or cross-source analysis. Such claims, claims from before this change (rendering unknown) and model proposals need a person's decision, however many of their quotes are verified.
  - **Review view:** The claim page shows each original passage with context, the document title and page, and links to the stored text and the original document (a PDF opens at that page; other originals are shown as plain text, never as a web page).
  - **More research:** a new decision. The claim stays unusable and is listed under „Offene Prüfungen“ with its note.
  - **Take over:** puts a usable claim into an article unchanged. The passage counts as reviewed as long as its text, the claim's evidence state and its section stay the same.
  - **Joint review:** titles, headings and non-factual passages without claims are reviewed in one step. Nothing is preset, and a passage without an explicit decision stays unreviewed.
  - **Final approval:** still required. Every export checks everything again.
- **Blocking and withdrawing sources** on the claim page: a claim, a piece of evidence, a text
  version (the source withdrawn, for every claim that quotes it) or a history reference, with a ground
  code; deleting the content as well needs a second confirmation. Affected exports name the article
  passages they concern, on the export pages and the article page.
- Obstacles and refusals are shown in German; a refused form links back to its page and shows the text
  that was typed, so nothing is lost.
- Marks and references in an article (`[[A7]]`, `[[S1 > "…"]]`, `[[G:…]]`) are found in time linear in the
  length of the text, with the same results as before; a list whose first item is indented by two or more
  characters no longer makes a report, an article or an export run without end (K3a).

Protection for local use: requests for other host names than 127.0.0.1/localhost are refused; without
the start token's session cookie (`HttpOnly`, `SameSite=Strict`) nothing is shown; every form carries
a CSRF token and must come from the same origin; pages are escaped and sent with a strict
Content-Security-Policy, no caching and no referrer to other sites. These headers come with every answer,
also with refusals, 404 pages, static files and the answer to an unexpected error; an answer that sets a
stricter policy of its own (a PDF original) keeps it. A message in the address (`?ok=`) is shown only if the
Redaktion made it; a text someone puts into a link is not shown as a message of the program. Two Redaktionen
started in the same browser (for example on two ports) no longer lock each other out: the cookie keeps the
sessions of up to eight of them, and each opens only with its own. Foreign characters in the start token, the
cookie or the form key are refused, never a server error. A form may carry up to 100,000 fields (a joint review
of a long article) and a text field up to 12 MB as sent (an article as long as an importable one, URL-encoded,
in any script and with any line ends); the limit of the whole request stays. The page „Original“ shows a text
original that is not UTF-8 (for example windows-1252) with its umlauts, in the charset its content type names
or else as windows-1252 (a `charset=` written inside a plain text is not taken); the stored bytes are unchanged
(#207, Paket 5). Every request builds its own store
for the one area that is open: the workspace chosen at start, or the one opened since on „Fall wechseln“. It is **not** a multi-user application and does not protect
against other users of the same machine; users, roles and tenants are a later layer (docs/schutzziele.md).
The start address works once: it opens a session with a token of its own, and using the address
again (from the shell or browser history) is refused; restart the Redaktion for a new one. A document
chosen as evidence is bound to its original (SHA-256 and text field), not to its number S1/T3, so a
changed case order is noticed instead of citing another paper. Protected claims (blocked, or resting on
withdrawn evidence until their text is released) can be neither judged nor changed here. Wrong numbers or
malformed requests get an error page, never a server error.
The dependency group `redaktion` (Starlette, uvicorn, python-multipart) is installed by default. The tests
use Starlette's TestClient with `httpx`, which Starlette 1.10 reports as deprecated in favour of `httpx2`
(one warning in the test run); the switch is left for later on purpose.

## Removed components

`open-intelligence report`, `analyze-original`, the review interface
(`python -m open_intelligence.review`), the evaluation checks and the gold-standard tools were removed
from the repository on 2026-12-11; the tag `archive/eingefroren-vollstaendig-2026-12-11` holds their last complete state. The model comparison
(`bench`), the phase-B runner (`answer`) and the retrieval experiments were never on `main`; they are
kept as `archive/*` tags. Archive tags, raw data and removed GitHub workflows:
[docs/eingefroren.md](docs/eingefroren.md).


## Entity store

```sh
uv run open-intelligence graph import <ID>... --actor "your-name"          # stored GLEIF/SEC 13D originals
uv run open-intelligence graph import-analysis <store>/analyses/<file>.json --actor "your-name"
uv run open-intelligence graph show Devasini --actor "your-name"           # [--json]
uv run open-intelligence graph export-ftm --output DIR --actor "your-name" # FtM JSON lines + OI sidecar
uv run open-intelligence graph revoke-source <sha256> --actor "your-name"
```

- Entities with a shared identifier (LEI, SEC CIK, ICIJ node id) are one entity;
  entities without one stay scoped to their source document. Equal names are
  shown as "possible same entity (NOT merged)".
- Each relationship lists every source assertion: original SHA-256, byte range
  or JSON pointer, exact quotation, extractor or model, support verdict.
  Conflicting values from different sources stay side by side.
- From AI analyses only findings whose quotation is confirmed again against
  the original at the stated byte range are imported; the analysis file's own
  `verified` flag is not trusted.
- `show` and `export-ftm` check the source restrictions of every contributing
  original in the original store (operations `read` and `reference`) and refuse
  the whole output if one is not permitted or no longer stored. `--actor` is
  not authentication.
- Blocks of the knowledge layer hold here too (here and, for a workspace, in the
  public area): `show` and `export-ftm` refuse the whole output if one
  contributing original is blocked; a `show` whose matches all rest on blocked
  originals answers exactly as one that matches nothing (`No entity matches`,
  same exit code), and so does a name, alias or earlier name that only a blocked
  original gives, even where other originals say other things about the entity.
  The originals that name a relationship's two ends (the names printed beside
  it) get the full disclosure check too, not only the block check: if one of
  them does not permit `read` and `reference` here, `show` refuses. `import` and `import-analysis` refuse a
  blocked original (asked before its bytes are read and again just before
  anything is written). A refusal does not name a blocked original, not even by
  its SHA-256; it says how many contributing originals are blocked. A relationship
  counts the originals that name its two ends too. **A plain block deletes nothing
  from `graph.sqlite3`:** values and quotes imported before the block stay stored.
  `knowledge block ... --delete` erases there only the wording it removes from the
  knowledge layer (see the K2 erasure paragraph above); everything else derived
  from the original (entities, relationships, register values, locators) stays
  until `graph revoke-source <sha256>` removes it, with the SHA-256 of the
  original whose text version you blocked. `stats` and `revoke-source` keep
  working. If block data cannot be read, the commands refuse.
- Demo without network: `python scripts/tether_graph_demo.py DIR`.
- Mapping, identity rules and what FtM cannot carry: [docs/ftm-mapping.md](docs/ftm-mapping.md).

## Repository layout

```text
src/open_intelligence/
  acquisition/ HTTPS fetcher, collection, connectors (DIP, case law, lobbying registers, GLEIF, SEC),
               import core for local files (imports.py), CLI
  data/        original store, public/private scopes, protection levels, safe XML processing
  documents/   extraction, chunking, full-text and semantic search, text of an original (source_text.py)
  cases/       cases: members with role and how they were found, collection, reports, packages
  comparison/  comparison orders, Verlauf per Vorschrift, static HTML pages (KERN in comparison/kern/)
  knowledge/   claims, evidence states, assessments, text versions, history references, articles, export (ADR-068)
  redaktion/   the local editorial workplace (Starlette, Jinja2, KERN)
  graph/       entity/relationship store, importers, FollowTheMoney export (kept, no active user)
  ai/          document preparation (active); model adapter and byte-level quotation check (kept)
  core/        source versions, byte locations, operations, source restrictions
  reports/     store of report records (revocation of reports that existing stores hold)
  analysis/    SEC Schedule 13D signature roles (used by the SEC importer)
fixtures/      test inputs (retrieved originals, recorded source responses)
tests/         automated tests
docs/
  plan.md        current goal and order
  schutzziele.md protection goals and known limits (security strand)
  c1-plan.md     phase C, first section (import, library, topics, search)
  wissensplattform.md  target picture of the knowledge platform
  eingefroren.md removed components, parts without an active user, archive tags
  architecture/  architecture descriptions and ADRs (current applicability: decisions/README.md)
  compliance/    source-use requirements (Lobbyregister)
  mvp1/          MVP1 decision records (historical)
  archive/       history of earlier phases (not current instructions)
```

## Documentation

- [Plan](docs/plan.md): current goal, building blocks and order; [C1 plan](docs/c1-plan.md);
  [knowledge platform](docs/wissensplattform.md) (target picture); [terms](CONTEXT.md);
  [research planner](docs/rechercheplaner.md) (architecture accepted, ADR-073–075; deferred on 2026-12-31, not implemented).
- [Removed components, parts without an active user, archive tags](docs/eingefroren.md).
- [Lobbying registers](docs/lobby-registers.md) and the
  [Lobbyregister source-use requirements](docs/compliance/lobbyregister-source-use-and-reconciliation.md).
- [Documents and search](docs/documents.md), [entity store and FtM mapping](docs/ftm-mapping.md).
- [Architecture overview](docs/architecture/README.md) and
  [architecture decisions (ADRs)](docs/architecture/decisions/README.md); which ADR applies now (active,
  planned, deferred, superseded) is in its table „Geltungsstatus heute“.
- [Archive](docs/archive/README.md): earlier phases, including the
  [Datashare integration assessment](docs/archive/research/datashare-integration-assessment.md) (25.10.2026);
  experiments are on `archive/*` tags.
- [AGENTS.md](AGENTS.md): working rules for coding agents.

## License

[Apache License 2.0](LICENSE).
