# Running Open Intelligence in Docker

One image, one service, one mounted data directory. The container opens no
network port; it only makes outgoing requests to SEC EDGAR, GLEIF and the model
endpoint you configure. The intended server setup is a private host (for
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
docker compose run --rm oi analyze-original <ID> --model <model> --allow-external --actor "$USER"
```

- Store location in the container: `/data/store` (`OI_STORE`). On the host it is
  `OI_DATA_DIR/store` (default `./data/store`): `index.sqlite3` plus `objects/`.
  Analysis results are written to `store/analyses/`.
- Secrets come only from `.env` (git-ignored) or the environment; nothing is
  baked into the image.
- The root filesystem is read-only, all capabilities are dropped and no ports
  are published. To use your own model server (for example in your tailnet),
  list its exact base URL in `OI_TRUSTED_MODEL_ENDPOINTS`; any endpoint not
  listed is treated as external and needs `--allow-external`. A listed endpoint is
  administratively trusted, not local: it gets content only of originals that permit external
  processing, and a workspace at `keine_externe_ki` does not use it (README, "What is sent to a
  model").
- The image builds for linux/amd64 (and arm64). Dependencies are installed from
  `uv.lock`.

Removing or rebuilding the container does not touch the data directory.

## Move the store to another Linux host

1. Stop all writers: no `acquire`, `research` or `analyze-original` may run.
2. Copy the data directory. Either copy everything while nothing runs:
   ```sh
   rsync -a --numeric-ids data/ newhost:/srv/open-intelligence/data/
   ```
   or, if you cannot stop writers completely, take a consistent SQLite copy
   first and copy the object files afterwards (objects are written before the
   index refers to them, so this order is safe):
   ```sh
   sqlite3 data/store/index.sqlite3 ".backup '/tmp/index.sqlite3'"
   rsync -a data/store/objects/ newhost:/srv/open-intelligence/data/store/objects/
   scp /tmp/index.sqlite3 newhost:/srv/open-intelligence/data/store/index.sqlite3
   ```
   Never copy `index.sqlite3` alone while a command is writing to it.
3. On the new host set `OI_DATA_DIR=/srv/open-intelligence/data` and the owner
   (`OI_UID`/`OI_GID` or `chown 10001:10001`).
4. Check every original against its recorded SHA-256:
   ```sh
   docker compose run --rm oi originals verify --actor "$USER"
   ```

The originals, text versions and databases address each other by digests and
identifiers, so moving the store does not break them. Absolute paths stand in a
few records about places outside the store: the folder of a recorded export
(`exports.out_dir`, `collection_exports.out_dir`) and the target of an
interrupted copy of an output (`ausgaben/<uid>.ziel`). After a move they name
the old host's folders; nothing inside the store depends on them.

5. Write a new deletion identifier (see "Backups and restores" below):
   ```sh
   docker compose run --rm oi originals verify --repair --actor "$USER"
   ```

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
above.

Exported folders, case packages and compare pages are written outside the store
(by `--out-dir`); back them up on their own.

**Restoring brings deleted content back.** A backup made before a deletion holds
the deleted original and everything derived from it. Restoring it restores them;
deletions made after the backup are **not** repeated. Delete them again by hand
(`originals delete`). A technical answer (a list of deletions that is applied
again after a restore) is planned for step D (`docs/plan.md`).

**After every restore**, before the Redaktion or any command writes again, write
a new deletion identifier:

```sh
uv run open-intelligence originals verify --repair --actor "your-name"
```

Every output or model run that began before the restore is then refused, also if
a file system reused an inode (ADR-079, amendment E-3). The same command is needed
once for a store made before K2 (it has no deletion identifier yet).
