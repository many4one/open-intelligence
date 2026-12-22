# ADR-080: Deletion Complete Only When Proven, Traceable Erasure of Historical Versions, and a Content Contract for Every Store

Status: Accepted

Decision context: Architecture and code audit II after C2.3 ([report](../../audits/architecture-audit-after-c2-3.md),
findings B-02, B-03, B-11, B-24, B-25, B-29) and the owner's architecture approval of the correction plan on
28 November 2026 (decision E5, binding addition 4). Correction step K2 of
[docs/audits/korrekturplan-vor-c2-4.md](../../audits/korrekturplan-vor-c2-4.md). Accepted by the owner on 28 November 2026 with the
implementation conditions in section 6. Accepted means decided, not built: the implementation is correction step K2.

Historical relationship: Supplements [ADR-040](0040-revocation-and-derived-information-lifecycle.md) and
[ADR-061](0061-persistence-backup-and-deletion-lifecycle.md) (deletion of derived data, #163) and
[ADR-070](0070-durable-identifiers-for-knowledge-objects.md) (durable uids). It does not change what is deleted; it changes when a deletion
counts as complete and how historical versions may change.

## Context

Deleting an original writes a journal, deletes the original and cleans every affected workspace. Three gaps were
confirmed: a text file stays on disk when the process ends between the commit of the block and the removal of the
file, and the deletion is still reported as complete (B-02); deleted wording stays in seven free-text columns that
the hand-kept list `WORDING` does not name (B-03); the case database keeps erased text in free pages because it does
not set `secure_delete` (B-11).

The erasure itself (`_erase_wording`) rewrites historical rows: article versions, passages, review notes, export
manifests. It recomputes some hashes so that approvals bound to the old state lapse, which is right, but records
nothing about the rewrite (B-29), and it computes the hash of an article version as `digest(new)` for whatever
column it changed. Today it only changes `body`, whose digest is the version hash; if `title` were added to
`WORDING`, the version hash would be computed from the title. Collection versions forbid any change by trigger, so
adding their title to `WORDING` would make every affected deletion fail.

## Decision

### 1. A deletion is complete only when every step is proven

Each deletion has a fixed list of steps per affected workspace. The journal records a step only when it is proven:
a file step when the file is gone and its directory has been synchronised (`fsync`), a database step when its
transaction has committed. The journal entry is removed only when every step is recorded. Running the same deletion
again (`originals purge-derived`) checks every step again, also those already recorded, and changes nothing when all
hold.

**Journal format 2: the decision on backing copies** (owner's decision of 2 December 2026, on 72c46bd). When a
deletion begins, under its exclusive lock, before its journal entry is written and before the bytes are removed, it
decides per affected workspace which permitted copies of the same bytes back the original (`_backing_copies`), and
writes that decision into the entry with it: `"format": 2` and `"backing": {scope id: [retrieval ids]}`, ids only, no
free text. Every run of the deletion, also a resumed one, keeps derived content in a scope only on a copy named there
that is still stored and still permits reading, processing and keeping it now (`_backed`). So a copy imported after
the decision never backs the original, whenever it arrives (between the entry and the removal of the bytes, after
the removal, after the marks of D3, between stopped runs), and a recorded copy that lost its permission no longer
does. A scope without a valid decision (an entry written before format 2, a damaged or unknown decision, a scope
missing from it, a store that could not be read when the deletion began) is cleaned as not backed; the result says
so per scope (`decision`). The decision is a snapshot: a concurrent import cannot change it afterwards, because it is
written before anything is deleted and never taken again.

A text file is removed when no **non-deleted** text version names it (today any row counts, also a deleted one). The
same rule applies to object files without a row. Copies that may still be used (a permitted copy of the same bytes
in the same partition, ADR-036) keep what rests on them, as today.

### 2. Historical versions change only through a recorded erasure

Erasing deleted wording from a historical row is the only change allowed to versions, events, passages, reviews and
recorded exports. Each such change is bound to one erasure record:

| Field | Content |
|---|---|
| `uid` | durable identifier of the erasure record |
| `cause` | uid of the block (deletion) that caused it; the block must have mode `deleted` |
| `target_table`, `target_uid`, `target_column` | the one cell that changes |
| `before` | the hash that was **already stored** for the row before (version SHA-256, passage text SHA-256, manifest SHA-256); empty for cells without a stored hash |
| `after` | the same kind of hash after the erasure, computed by the row's own hash rule (section 3) |
| `state` | `open` until the change is applied, then `applied`; never reset |
| `at` | time |

Triggers on the protected tables refuse every update except one for which an erasure record with matching table,
uid and column is `open` in the same transaction; an after-update trigger sets it to `applied`. A record is used once
and cannot be reused to change a historical row again. A second deletion that touches the same cell needs a new
record with a new cause. The triggers protect against program errors, not against someone who can edit the database
file; `knowledge verify` recomputes the current hash of every erased row and compares it with the last `after`.

**What `knowledge verify` covers (Paket 12, owner decisions of 19 December 2026).** Because the triggers protect only
against program errors, `knowledge verify` also says whether the store is whole: before anything opens them it checks
every database its area reads with SQLite's full `integrity_check`, read only (`data/store_check.py`), names a damaged
one with its file (nothing is repaired; the way back is the last full backup) and rolls an interrupted write back to
the last saved state through the store's own connection, only while no other program writes and without bringing a
database to a newer schema. It then compares the whole structure of every database of its area, every table, index
and trigger (not only the erasure triggers), with a recorded catalog shipped in the package and held equal by a test
to what the schema steps make. The same integrity check runs before every output to third parties for the databases
that output reads (never the document index) and refuses the output on any finding; an interrupted write is refused
there, not restored. Not covered: foreign keys, the content of the full-text indexes against their texts, the files
that are not databases.

**What the record does not store.** It never stores the deleted wording, and it never stores a new hash of a value
that had no stored hash before. A hash of a short value (a title, a purpose, a note) would let anyone holding the
database confirm a guessed text. Where a stored hash already existed (version, passage, manifest), recording it as
`before` reveals nothing new. The original SHA-256 kept in the tombstone of a deleted original remains a documented
limit (plan, "Tombstone-Metadaten").

### 3. One hash rule per table, used by saving and by erasure

The hash of a row is computed by one function per table, called both when the row is written and when it is
erased:

| Table | Stored hash | Rule today | Consequence of an erasure |
|---|---|---|---|
| `article_versions` | `sha256` | `digest(body)`; the title is not part of it | an erased body gives a new `sha256`; an erased **title** keeps `sha256` but the version's approvals lapse through the erasure record (approval checks treat any applied erasure after the approval as lapsing it) |
| `passages` | `text_sha256`, `context_sha256` | text: `canonical([kind, label, text])`; context: from neighbouring text hashes and, for taken-over passages, the section | an erased text gives a new `text_sha256`, and the `context_sha256` of every neighbour is recomputed; an erased section or table head recomputes the context where it is part of it |
| `collection_versions` | `sha256` | `_sha(kind, title, parts)`; the title is part of it | an erased title gives a new `sha256`; approvals bound to the old one lapse |
| `exports`, `collection_exports` | `manifest_sha256` | SHA-256 of the manifest as written | the stored manifest is erased inside its JSON strings; the export is reported as "affected by a deletion", not just "manifest changed" |

`_erase_wording` stops computing hashes itself; it calls the table's rule. Each rule has a test that saving and
erasing produce the same hash for the same content, and a test for each column of the table that an erasure of that
column gives the expected hash and lapses what it must.

### 4. Content contract for every store

A test reads the schema of every database (`wissen.sqlite3`, `cases.sqlite3`, `documents.sqlite3`,
`graph.sqlite3`, `index.sqlite3`, `aussagenindex.sqlite3`) and requires exactly one classification for **every
column of every type**, including columns without a declared type (full-text tables), BLOB columns (embedding
vectors, full-text index data) and JSON stored in text columns:

| Classification | Meaning | Handling on deletion |
|---|---|---|
| wording | free text that may repeat a source's wording | erased (`WORDING`), inside JSON strings for JSON columns |
| content of the row | content of an original or derived from it (quotes, chunks, snapshots, vectors, full-text index data) | the row is deleted or emptied; full-text indexes are optimised afterwards (the document index: overwritten at once instead, see the amendment of Paket 11) |
| without content | codes, hashes, times, uids, names of the operator | kept |
| exception | free text that is kept, with a written reason | kept, reason in the code |

The same contract covers **files** per directory of the store (objects, text versions, analyses, reports, journal,
workspace manifest, research releases, staging of outputs) with the same four classifications. A new column or a
new kind of file without a classification fails the test. The classification is a table in the code beside
`WORDING`.

### 5. SQLite settings and their limits

Every connection of every store sets `secure_delete=ON` explicitly, because whether SQLite does it by default depends
on how it was built (Ubuntu's SQLite: yes; the Python that `uv` installs: no). A test opens every store through its
own connection function and requires it; a second test requires that every `sqlite3.connect` in the package goes
through such a function.

Limits that stay documented: the rollback journal holds the old pages during a transaction and is deleted, not
overwritten, after the commit; `secure_delete` overwrites freed pages in the database file but not remnants in the
file system, on SSDs, in backups or in Time Machine. All stores use the journal mode `DELETE`. If step D introduces
WAL, deleted content stays in the `-wal` file until a checkpoint; that decision belongs to D and must add a
`wal_checkpoint(TRUNCATE)` after every deletion.

Limit at file level, unused page space (finding E1 of Paket 13; owner decision of 20 December 2026, way B): when
SQLite rebuilds a page of a table it can leave older copies of cells of rows that are still there in the unused space
of that page (between its cell pointers and its cell content). `secure_delete` overwrites a row where it is when it is
deleted, not such an older copy, so a piece of a deleted text can stay in the bytes of any database file although no
row holds it. This is recorded as a limit, like the journal: what this ADR promises about deleted content holds for
the rows of every store (no row, no hit, no vector, no key holds it), not for every byte of the file. Every deletion's
output (command line and Redaktion) says so in one German sentence that names the command that closes it.
`knowledge compact` writes every database of the scope anew (`VACUUM` in place, through each store's own connection,
under the exclusive deletion lock taken without waiting): afterwards no such piece is left in the database files. It
refuses, changing nothing, while a deletion runs or is open, while another program writes a database and when the
free space is too small; it changes no content (row counts compared, a table whose row ids `VACUUM` would number anew
is not compacted, `integrity_check` after each database; a count changed by another program's write between counting
and `VACUUM`, which SQLite reports, is said as such and is not taken for damage; a database written anew whose
check after it could not run is said as compacted and not checked, never as unchanged); an ended run leaves each database either as it was (its
rollback journal brings it back) or compacted. The rollback journal of the compaction itself, the file system, SSDs
and backups keep what this section says above.

### 6. Implementation conditions for K2 (owner, 28 November 2026)

1. **An open erasure record does not allow an arbitrary change.** The concrete change is bound to the permitted
   erasure: the record fixes, before the update, what the cell must become (for a cell with a stored hash the
   `after` hash; for every cell the rule that the new value is the old value with the deleted wording replaced by
   the fixed marker), and the trigger or the erasure function refuses any other new value.
2. **Complete and atomic.** All erasure records of one deletion in one database are written and applied in one
   transaction. After a successful deletion no record is open and none can be used again; a test and
   `knowledge verify` check that no open record exists outside a running transaction.
3. **Running background jobs.** No job may write deleted content back into the store, an index or the staging
   area after a deletion has completed. Every write of derived content, including text versions, document and
   claim indexes and staged outputs, checks under the shared deletion lock that its original is still held (as
   `ScopeContext.holds` does today for derived writes); jobs that started before the deletion fail at that check.
4. **Existing guarantees stay.** The deletion locks, the revocation guarantees and the rules for copies that may
   still be used are kept unchanged; their tests stay unchanged and green.
5. **Hash rules fully tested.** The tests cover every rule of section 3 and the lapsing of affected approvals, in
   particular a title change that leaves the article text hash unchanged, and the context hashes of the
   neighbours of an erased passage.

## Consequences

- A schema migration adds the erasure table and the triggers; it runs in one transaction and can run again.
- Deletions take longer under the write lock where more columns are erased; K3a limits the cost of the pattern.
- Reports of affected exports and lapsed approvals name a deletion as the cause.
- New columns and new files need a classification before their tests pass.

## Non-Decisions

- Deleting the paraphrased content of claims written in a person's own words (`docs/plan.md`, security strand).
- Physical deletion beyond the database file, backups and the backup format (D).
- Recalling exported folders, case packages or content sent to model providers.

## Amendment K2 (accepted by the owner on 30 November 2026)

Decided with correction step K2 (implementation order #192, version 4 with supplement A; amendments E-2, E-3 and
E-4). Sections 1 to 6 stand.

**E-2: erasure records beyond the database, enforced by triggers.**
1. Erasure records also cover fields outside the database (`model-run-proof`, `model-run-proof-v1`), but are kept
   **in** `wissen.sqlite3` with the same triggers. Every change of such a file is bound beforehand to an **erasure
   order** (`erasure_orders`) stored and committed before the file changes: cause (a block with mode `deleted`),
   run, core digest, fields with their commitments, SHA-256 of the old and of the new file, predecessor order,
   name of the intermediate file. The intermediate file and its directory are synchronised before that commit.
   States: `planned → done` (by inserting its records) or `planned → abandoned` (only while the file is unchanged);
   never deleted or replaced. Without an order there is never a record.
2. The orders of one run form one chain (each order's old digest is its predecessor's new digest); a later erasure
   never invalidates an earlier one. A missing intermediate file is derived again deterministically from the
   unchanged file and the deletion; a file that matches neither the old nor the new digest of its order is damaged or
   manipulated and never becomes a valid erasure.
3. Proofs of format v1 hold free text in their core. Before the core is overwritten, the order stores its old
   digest and identity (device, inode, number of names, size, time of change), also for proofs no stored run uses.
   The core is overwritten **in place** (same inode, all names kept), so an unconfirmed core stays unconfirmed; the
   overwritten core has the format `…/v1-bereinigt` and is never a proof again. An intermediate file without a stored
   order is never adopted: the erased bytes are derived again from the unchanged core and the authorised deletion.
4. Triggers enforce the rules for direct SQL as well: a BEFORE UPDATE trigger on each protected table admits a
   change only for an open record of exactly that table, row, column and new value; records are inserted only
   `open` with a deletion as cause, change only `open → applied` with every other field equal and the target cell
   already holding the fixed value, and are never deleted; a deferred foreign key makes a commit with an open record
   fail; every protected table and both record tables have a BEFORE INSERT trigger against replacement (SQLite fires
   no DELETE trigger when `REPLACE` resolves a conflict without `recursive_triggers`); the assignment of a uid by
   `*_uid_given` stays possible. Every connection sets `foreign_keys=ON`; `knowledge verify` checks that the
   triggers are present and unchanged and that no record is open. Against someone who edits the file with the
   operator's rights this protects nothing (trust model, ADR-079 section 9).

**E-3** (deletion identifier, order of outputs, removal of stagings) is recorded in ADR-079, amendment K2; for this
ADR it means that the staging of outputs and the deletion identifier are part of the content contract (section 4).

**E-4: the operator's name is wording.** Section 4 classified "names of the operator" as without content.
`--actor` has no format limit, so wording can technically stand there. `actor` is therefore classified as
**wording** in every table and file and erased with a record; `--actor` keeps no format limit.

## Determinations of check point 3 of K2 (owner's decisions of 1 December 2026)

Determinations made while building work package 3 of K2 and put to the owner at check point 3 (PR #195). They are
decisions about the design, recorded here apart from the approval of the code, which is given at the end of K2.
**State of 2 December 2026:** the owner's final independent code review of `d56b91e`
(`d56b91ef35dc048f90dffdca4667f0bb4f7a9483`) is passed; D1 and D3 are accepted, every earlier remaining condition
is closed, and K2 is released for the binding acceptance on the MacBook
([guide](../../audits/k2-abnahme-macbook.md)); that acceptance was passed on 5 December 2026 (all criteria A1 to A10,
protocol in the same file). With the merge of PR #195 (merge commit `06cbc81`, 5 December 2026, after the owner's
explicit release) ADR-080 is **aktiv** in **Geltungsstatus heute**.

| | Determination | Status |
|---|---|---|
| D1 | A deletion of a **knowledge object** by a person (`knowledge block --delete`, the Redaktion, `knowledge prune --apply`) has no journal entry. Its erasure context is bound to the exclusive deletion lock (taken by `block`, or held by the caller), it writes a new deletion identifier on every path before anything is deleted, it never runs while a deletion of an original is open, and its cause is the block the context inserts itself. What it leaves unfinished after its commit (a text file, the claim index, an erasure of a proof of a model run) is found from the stored state alone (the claim index entry by entry against what the store would index now, whatever its fingerprint says; review of 90a5263): `knowledge verify` reports it, `originals purge-derived --confirm` and every later deletion finish it (finding P3-R1). | **accepted** (owner, 2 December 2026, after the independent code review of `d56b91e`) |
| D2 | In a proof of a model run, a field that holds deleted wording is erased **whole** (its text becomes `[gelöscht]`, its random value goes); in a v1 core every text. The new bytes follow from the file and the order alone, so a lost intermediate file can be derived again after the commit without the deleted wording. | **accepted** |
| D3 | A proof of a run that processed the deleted original itself is erased whole and is no proof from then on, without an order and without a record in a database, also where the scope has no knowledge database. Before its texts are erased the run gets the mark `<run>.geloescht` beside its proof (the run's id, nothing else): it stays no proof when the same original is imported again and earlier proof files are put back. A proof over an original deleted without that mark (before K2) is reported by `knowledge verify` and marked and erased by `originals purge-derived --confirm` (review of 90a5263). Copies that back the original (owner's decisions on 894aa96 and 72c46bd): only a permitted copy that the deletion recorded when it began (journal format 2, section 1) and that still permits it backs the original; its derived data and proofs stay. A new import during an open deletion never backs it; a set mark binds the whole erasure of that proof, whatever is imported later (every run of the deletion erases marked proofs, also where a recorded copy backs the original). While any deletion of the store is open, `read_run` (and so `use_run`) reads no proof at all: between the removal of the bytes and the marks a new import would otherwise make the old proof one again (owner's counter-check on 313504c); the deletion's own steps read no proof. | **accepted** (owner, 2 December 2026, after the independent code review of `d56b91e`) |
| D4 | An erasure record of a database cell has its `expected` cleared when it becomes `applied` (amendment E-2 point 4 says "every other field equal"); a cell with a stored hash keeps `before` and `after`. Otherwise the record would keep the erased text, and with it wording of a later deletion. | **accepted** |
| D5 | (core of a proof: `operation` as an identifier of the caller's choice, `permit` 16–64 hex characters) | **withdrawn** after finding P3-R2: `operation` and `permit` are 32 hexadecimal characters as the system makes them; a model request with another operation is refused when it is decided, a core with another value is no proof |
| D6 | (`KnowledgeStore.propose` with an optional `since`) | **withdrawn** after finding P3-R3: `since` is required; a result of a run with a proof is also bound to the deletion identifier its proof recorded, on the path of success and on the path of a failed run |

## Amendment Paket 11 (accepted by the owner on 19 December 2026)

Section 4 says that full-text indexes are optimised after a deletion. In the document index (`documents.sqlite3`)
that one `optimize` rewrites the whole full-text table in one transaction and holds every reader and writer: about
9 s at 10,000 documents and 37 s at 30,000, with "database is locked" for every other program after 5 s (measured
for Paket 11). It is replaced there, without weakening what a deletion leaves:

- The full-text table of the document index overwrites the entries of a deleted row in its own segments at once
  (FTS5 `secure-delete`). A new index has it from its creation. An index made before is converted once: `secure-delete`
  on and one `optimize`, in one transaction, as a reported step of the first removal of an indexed original from it,
  under the exclusive deletion lock; never silently on opening. Until it is converted nothing indexed is removed from
  it, so a deletion that cannot convert stays unfinished.
- The chunks of an original go in small transactions (about 0.1 s each); the rows that say the original is indexed
  (its captures, its aborted runs, its document row) go last, in one transaction, so a stopped removal is found again
  and finished.
- The marker test of section 4 holds unchanged: after a removal the deleted text is in no chunk, no full-text hit and
  no vector. (This amendment also said "nowhere in the bytes of the database file"; that does not hold for single
  words, see the amendment of Paket 13, and not for unused page space, the limit at file level in section 5.)
- FTS5 knows `secure-delete` from SQLite 3.42.0 on. With an older library no document index is made and nothing is
  removed from an older one (the deletion stays unfinished); the command says why.
  *Note of 20.12.2026:* the minimum is now SQLite 3.46.1. Up to 3.46.0 deleting from an FTS5 index in
  `secure-delete` mode can damage the index (found on Linux with SQLite 3.45.1; the boundary was measured with
  3.45.1 to 3.47.0). The rule is the same, only the version is higher; see `docs/documents.md`.

The other full-text tables keep the rule of section 4.

## Amendment Paket 13, stage E: separator keys of the full-text index (20 December 2026, for the owner's acceptance of Paket 13)

The amendment of Paket 11 promised that a removed text is nowhere in the bytes of the document index. That did not
hold for single words (finding W3 of the review of the wait step, also on the code before Paket 12): FTS5 keeps,
for every leaf page of a segment, a separator key in `chunks_fts_idx`, the beginning of the page's first term (up to
the character that sets it apart from the page before, often the whole word). `secure-delete` removes a deleted term
from the page but leaves that key. FTS5 also keeps the keys of pages that an incremental merge has taken over and
dropped from the front of a segment. So a word that occurred only in a removed original could stay in plain text in
the file, as a whole word or its beginning; on the synthetic index of 100,000 documents one marker word of three
removed documents did.

Decided and built (no change to section 4; the promise of the amendment of Paket 11 that the bytes of the file hold
nothing of a removed text does not hold for one case, E1 below, recorded in section 5 as a limit at file level and
closed by `knowledge compact`):

- Every step of a removal (`DocumentIndex._remove_chunks`), after it has deleted its chunks and before its COMMIT,
  writes the deletions into the segments (`flush`), takes the terms of the deleted text and heading path from
  FTS5's own tokenizer (in a database that lives in memory only and is emptied after every step), and for every
  removed term and every segment looks at the key that could have stood for it. A key that is the beginning of a
  removed term but not of its page's present first term is replaced by that first term; a key of a page a merge has
  dropped is deleted (FTS5 starts every search in a segment at its first page left). The leaf pages are read in
  FTS5's file format as SQLite's source describes it; where a page does not look so, the step derives the whole
  full-text table again from the chunks (`rebuild`), which leaves no such key either but is slow on a large index.
- It is part of the step's transaction: a step that is stopped leaves nothing committed, a committed one leaves no
  such key. A removal that is killed stays open (the index still holds the original, `knowledge verify` and the
  deletion journal find it) until it is run again; the next run finishes it.
- Consumed segments (correction 1 of Paket 13). An incremental merge takes its input segments over into its output
  a few pages per write and marks an input it has taken over whole as empty in FTS5's structure record (first and
  last page 0); its pages and keys stay in the file until the merge ends, which can be many writes later.
  `secure-delete` overwrites a removed row in the output, where the merge put it, not the copy in the consumed
  input, so every word of a removed original that such an input held stayed in plain text (also before Paket 12; in
  a synthetic test 86 of 576 words of three removed originals). Nothing reads a consumed input (FTS5 skips a segment
  whose first page is 0 and deletes its pages itself when the merge ends), so every step of a removal deletes the
  pages and keys of consumed segments, a portion at a time within the step's time; a removal ends only when none is
  left, and until then the original's document row is there and the removal is open, like a stopped one. The
  structure record is read in FTS5's format as SQLite's source describes it; a record that does not look so makes
  the step derive the full-text table again (`rebuild`).
- What the tests show: after a removal no row of the full-text table (no page, no key) and no chunk holds a word of
  the removed original, also not as a key or the beginning of one; tests give the index small pages so that many
  keys fall on such words. No row holds it; the bytes of the file can still hold pieces of it in unused page space
  (E1, below), also without another program writing beside the removal.
- The claim index (`aussagenindex.sqlite3`, `claims_fts`) is never thinned out: every block or deletion removes the
  file and it is built again from what is usable, so it has no such key. No other database has a full-text table.

Keys and consumed segments that removals before this change left in an index are cleaned once, automatically
(owner decision of 20.12.2026): as a reported step of the next removal of an indexed original from that index, under
the exclusive deletion lock, never on opening, like the conversion of Paket 11. Every key is looked at in the steps
of that removal; a key that is not the beginning of its page's first term is replaced by it, a key of a dropped page
goes; a page that does not look as FTS5 writes it makes it derive the table again (`rebuild`; the owner accepted
that this reads FTS5's file format). Its last step sets a mark in FTS5's configuration table; one that is ended starts
again at the next removal. `documents rebuild-index` sets the mark too. The journal and the file system keep what
section 5 says.

Decided by the owner on 20 December 2026, way B (finding E1 of the review of stage E, also before Paket 11): SQLite itself,
when it rebalances the pages of a table, can leave old copies of cells in the unused space of a page. `secure_delete`
overwrites a cell that is deleted, not such a copy of it made earlier. So a piece of a removed text (a few words of a
chunk, or a term of the full-text table) can stay in the bytes of `documents.sqlite3` although no row holds it; it
happened in 3 of 26 runs of the reviewer's probe of stage E and in 1 of 20 runs of the probe of correction 1, both
without a second program writing beside the removal. The promise of the amendment of Paket 11 ("nowhere in the
bytes of the database file") does not hold for this case. It is recorded in section 5 as a limit at file level, for
every database; every deletion says so, and `knowledge compact` rewrites the files (`VACUUM`; at 100,000 documents
the document index of 49 GB is held for the time docs/deployment.md and README give).
