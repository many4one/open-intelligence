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

The store contains no absolute paths, so it does not depend on where it is
mounted.
