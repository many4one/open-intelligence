# Running Open Intelligence in Docker

One image, one service, one mounted data directory. The container opens no
network port. It makes outgoing requests only to the sources a command fetches
from (SEC EDGAR, GLEIF, the Bundestag documentation DIP, court decisions, the
Lobbyregister, LDA and FARA, and the public web pages you fetch); no command sends
content to a model today. The intended server setup is a private host (for
example a Hetzner VPS) reachable only through a VPN such as Tailscale.

## Start

```sh
cp .env.example .env            # fill in OI_SEC_USER_AGENT and the model settings
mkdir -p data
# The container runs as OI_UID:OI_GID (default 10001). Either set them in .env to
# your own user (id -u / id -g) or give the directory to 10001:
#   sudo chown 10001:10001 data
docker compose build
docker compose run --rm oi research "Company Name" --source sec --actor "$USER"
docker compose run --rm oi acquire sec <CIK> --form 10-K --max-filings 1 --actor "$USER"
docker compose run --rm oi originals verify --actor "$USER"
```

- Store location in the container: `/data/store` (`OI_STORE`). On the host it is
  `OI_DATA_DIR/store` (default `./data/store`): the public area's `index.sqlite3`
  and `objects/`, its knowledge, case and graph databases, and one folder per
  workspace under `workspaces/`.
- Secrets come only from `.env` (git-ignored) or the environment; nothing is
  baked into the image.
- The root filesystem is read-only, all capabilities are dropped and no ports
  are published. To use your own model server (for example in your tailnet),
  list its exact base URL in `OI_TRUSTED_MODEL_ENDPOINTS`; any endpoint not
  listed is treated as external (no command sends content to a model today). A listed endpoint is
  administratively trusted, not local: it gets content only of originals that permit external
  processing, and a workspace at `keine_externe_ki` does not use it (README, "What is sent to a
  model").
- The image builds for linux/amd64 (and arm64). Dependencies are installed from
  `uv.lock`.
- The document index needs SQLite 3.46.1 or newer (FTS5 `secure-delete`, ADR-080
  amendment of Paket 11). Up to 3.46.0, `secure-delete` can damage the full-text
  index when rows are deleted from it; 3.46.1 fixed that. Python takes SQLite
  from the system library; check it with
  `python -c "import sqlite3; print(sqlite3.sqlite_version)"` in the image.
- **The current image cannot hold a document index.** Its base image
  `python:3.12.14-slim-bookworm` brings Debian bookworm's SQLite 3.40, which is
  too old: `documents process` refuses to make an index, nothing is removed from
  an index made elsewhere, and a deletion that has to remove an indexed original
  stays open, each with a message that names the need. Nor can it search an
  index made elsewhere from which anything was ever removed: the first removal
  raises the format version of the full-text table to one that SQLite before
  3.42 refuses to read. (SQLite 3.42 to 3.46.0 can still search such an index.)
  A base image whose SQLite is 3.46.1 or newer (for example
  on Debian trixie) would meet it; that change of the image is still open (not
  built or tested here).

Removing or rebuilding the container does not touch the data directory.

## Move the store to another Linux host

There is one way, and it is the consistent full backup below: a copy of the whole
data directory while nothing writes. Copying only `index.sqlite3` and `objects/`
loses every workspace, the knowledge databases with their blocks, cases, text
versions and the deletion journal, and `originals verify` does not notice it.

1. Stop every writer: the Redaktion, every command, every job (`acquire`,
   `research`, `knowledge`, `documents`, `case` …).
2. Finish open deletions until none is pending:
   ```sh
   docker compose run --rm oi originals purge-derived --confirm --actor "$USER"
   ```
3. Copy the whole data directory, nothing running:
   ```sh
   rsync -a --numeric-ids data/ newhost:/srv/open-intelligence/data/
   ```
   Never copy a single database file while a command is writing to it.
4. On the new host set `OI_DATA_DIR=/srv/open-intelligence/data` and the owner
   (`OI_UID`/`OI_GID` or `chown 10001:10001`).
5. Check every original against its recorded SHA-256, the public area and each
   workspace:
   ```sh
   docker compose run --rm oi originals verify --actor "$USER"
   docker compose run --rm oi workspace list --actor "$USER"
   docker compose run --rm oi originals verify --workspace <name> --actor "$USER"   # for each workspace
   ```
   Compare the number of originals and workspaces with the old host.
6. Write a new deletion identifier (see "Backups and restores" below):
   ```sh
   docker compose run --rm oi originals verify --repair --actor "$USER"
   ```

The originals, text versions and databases address each other by digests and
identifiers, so moving the store does not break them. Absolute paths stand in a
few records about places outside the store: the folder of a recorded export
(`exports.out_dir`, `collection_exports.out_dir`) and the target of an
interrupted copy of an output (`ausgaben/<uid>.ziel`). After a move they name
the old host's folders; nothing inside the store depends on them. A recorded
export whose folder moved is shown as „Ordner nicht gefunden oder nicht erreichbar
(verschoben?) – Dateien nicht geprüft“: neither valid nor affected, its files are not
checked (Audit II, B-12; owner decision 8 of 19.12.2026). The recorded folder cannot be
pointed at the new place.

The image installs neither Poppler (`pdftotext`) nor Docling: inside the container
no PDF text version can be made.

## After a crash, a disk fault or a move

Before the Redaktion opens, check the store of originals of the public area:

```sh
uv run open-intelligence originals verify --actor "your-name"
```

If it reports an error, or suddenly far fewer originals: keep the Redaktion
closed, fetch nothing and import nothing. The register of originals
(`index.sqlite3`) is damaged; `documents rebuild-index` does not repair it (it
rebuilds the document search). Copy the store as it is, then restore the last
complete backup (below). While the register is damaged, claims resting on its
originals are hidden and not usable; nothing is withdrawn or deleted for that
alone (#207, Paket 3). Do not run `knowledge prune --apply` until the check
passes again.

**A program ended in the middle of writing** (killed, a crash, the power gone): it leaves its rollback journal
(`<name>.sqlite3-journal`) beside the database. That is the last saved state, not damage, and nothing is lost that
was saved. Until the journal is rolled back, workspaces may refuse with "the blocks of store cannot be read", and
every output to third parties that reads that database refuses with "a write was interrupted … 'knowledge verify'
restores the last saved state" (no output reads `documents.sqlite3` or `aussagenindex.sqlite3` for this check, and
only the FtM export reads `graph.sqlite3`). Close every other program and run:

```sh
uv run open-intelligence knowledge verify --actor "your-name"                       # the public area
uv run open-intelligence knowledge verify --workspace NAME --actor "your-name"      # a workspace
```

`knowledge verify` first checks every database it reads, read only, before anything opens one (#207, Paket 12). An
interrupted write it rolls back through the store's own connection, only while no other program writes, and says
so ("the last saved state is restored"); this changes nothing else, and no database is brought to a newer schema
version by it. The public area's verify checks every workspace too, but restores none of them; a workspace's verify
restores its own databases and the two of the public area it reads (`index.sqlite3`, `wissen.sqlite3`). An output to
third parties never restores anything itself. Do not restore a backup for an interrupted write.

The content of the document index (`documents.sqlite3`) is checked only on request, because at 100,000 documents
that check takes minutes and writers of the index wait meanwhile (#207 Paket 13, stage D): without the option the
output says so in one line („Der Dokumentindex … wurde nicht auf Schäden geprüft, nur ob er sich lesen lässt“), and
an interrupted write, another program writing it or a file that is no database are still found. After a crash or a
disk fault, check it too, with the Redaktion closed:

```sh
uv run open-intelligence knowledge verify --documents-index --actor "your-name"                  # the public area
uv run open-intelligence knowledge verify --documents-index --workspace NAME --actor "your-name"  # a workspace
```

`originals verify` never checks the document index's content; it points to this command.

What the exit code says: 0 whole (perhaps with a note that a write was restored), 5 a database is **damaged** (named
with its file; nothing is repaired, the way back is the last complete backup below), 3 a database was **not checked**
(another program writes it now, an interrupted write could not be restored, it cannot be opened for lack of
permission, or a workspace's folder is a link). For exit 3 close the other programs, check owner and permissions of
the store's files, and run it again.

**Never delete a `-journal` file by hand,** and never put a backup of a database back while a journal of the
database it replaces lies beside it: SQLite would apply that journal to the restored file and damage it. Put a
backup back only with the program closed and with no `-journal` file beside the restored database (move a leftover
journal away together with the database it belongs to).

## When to compact

SQLite overwrites a deleted row in the file (`secure_delete`), but when it rebuilds a page it can leave an older copy
of a row that is still there in the unused space of that page; if that row is deleted later, the older copy stays in
the file although no row holds it (finding E1 of #207, ADR-080 section 5). Every deletion therefore says, in one
sentence, that pieces of the deleted text may remain in the free space of the database files until the store is
compacted. `knowledge compact` writes every database anew (`VACUUM`); afterwards none is left in the files:

```sh
uv run open-intelligence knowledge compact --actor "your-name"                       # the public area and every workspace
uv run open-intelligence knowledge compact --workspace NAME --actor "your-name"      # one workspace's own databases
```

Compact after deletions that must not stay readable in the files (a revoked permission, a legal request), and before
a store or a single database is passed on, copied off the machine or backed up for long. Close the Redaktion and
other programs first: each database is locked while it is written anew (seconds for most, minutes for a large
document index; at 100,000 documents see README), and readers of it wait or fail meanwhile. It refuses, changing
nothing, while a deletion runs or is open (finish it with `originals purge-derived --confirm`), while another program
writes a database, and when the free space is too small: it needs about twice the size of the largest database
(the rollback journal beside it and SQLite's temporary copy in the folder for temporary files, `SQLITE_TMPDIR` or
`TMPDIR`). It changes no content (every row and row id is kept, the row counts are compared and SQLite's full check
runs after each database), and an ended run leaves each database either as it was or compacted: the next
`knowledge verify` rolls an interrupted one back. What the file system, the disk or a backup kept earlier (also the
deleted rollback journal) is not reached.

Exit code: 0 every database compacted; 4 refused before anything was written; 3 a database was not compacted (too
little space, another program, a table it would number anew): those before it are compacted, those after it are not
run; also 3 when another program wrote a database while it was compacted and its row count differs (SQLite reports
such a write, `PRAGMA data_version`): the count is then not comparable, which is no damage; close the other programs
and compact again (a write that leaves the count as it was is not told apart: the database counts as compacted). Also
3 when a database was written anew but the check after it could not run (mostly another program held the file
longer than 5 seconds): the line says "verdichtet, doch … nicht geprüft"; `knowledge verify --documents-index`
checks its structure afterwards, but cannot compare the row counts, which are gone (provisional, question to the
owner). A failure of the `VACUUM` itself (another program holds the file) changes nothing: "nicht verdichtet: …;
nichts geändert". 5 a row count differed although no other program wrote, or the check after it found something
(run `knowledge verify --documents-index`). With `--json` every database has `rewritten`: true when its file was
written anew, also when its `state` is `refused` because the check after it could not run, found something, or a
count differed.

## Backups and restores

There are two kinds of backup, and only one of them gives a store whose parts fit
together.

**Consistent full backup** (the only one that fits together across databases and
files):

1. Stop every writer: the Redaktion, every command, every job.
2. Finish open deletions: `open-intelligence originals purge-derived --confirm`
   until it reports none pending (the journal `deletions/` is empty).
3. Copy the whole store directory (for example with `rsync -a`).

Only this copy holds databases, original files, text versions, the deletion
journal, the workspace manifests, the proofs of model runs and the staging of
outputs as they belong to each other.

**Single database backup** (`sqlite3 <file> ".backup '<target>'"` for each
`*.sqlite3`, possible while writers run): each copy is consistent in itself,
**not across databases and files**. Restored together, text files can stand
without a text version that names them, a deletion journal can name a deletion
whose cleanup the databases already show (or not yet), and proofs of model runs
can lack the erasure records that confirm them (they are then no proof).

**Mac:** Time Machine copies open SQLite files without coordinating with the
writers. Exclude the store from Time Machine and make full backups by the rule
above. On macOS the program does not force writes through to the storage medium
(`F_FULLFSYNC`); a power cut right after a write can lose that write, also a block, a
protection level or a deletion that was reported as complete.

Exported folders, case packages and compare pages are written outside the store
(by `--out`); back them up on their own.

**Restoring brings back what was blocked, deleted or ended since.** A backup made
before a deletion holds the deleted original and everything derived from it;
restoring it restores them. The same holds for blocks, ended shares and withdrawn
approvals of research releases made after the backup: the restored databases no
longer know them, and nothing reports it. Keep your own list of every block,
deletion and ended share with date and identifier outside the store, and after a
restore repeat everything on it since the day of the backup (`originals delete`,
`knowledge block …`, ending the share again). A technical answer (a list kept
outside the restorable store) is package 17 of the simplification plan
(`docs/audits/vereinfachungsplan.md`).

**After every restore**, before the Redaktion or any command writes again, write
a new deletion identifier:

```sh
uv run open-intelligence originals verify --repair --actor "your-name"
```

Every output or model run that began before the restore is then refused, also if
a file system reused an inode (ADR-079, amendment E-3). The same command is needed
once for a store made before K2 (it has no deletion identifier yet).
