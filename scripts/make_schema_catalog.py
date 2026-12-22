"""Write the recorded structure of the six databases of a partition (``data/schema_catalog.json``, #207 Paket 12,
owner decision 2 of 19.12.2026, variant B).

``knowledge verify`` compares the structure of every database of its partition with this catalog. The catalog is
not kept by hand: this script makes a fresh store in an empty folder through the stores' own connection functions
(every step of every schema runs, as for a new store) and records what SQLite holds then: per database its schema
version and every table, index, trigger and view with its text. ``tests/test_p12_structure.py`` holds the shipped
catalog equal to what the steps make now; after a change of a schema, run

    python scripts/make_schema_catalog.py src/open_intelligence/data/schema_catalog.json

and commit the file with the change. Nothing of a store's content is in it, only names and schema texts."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile


def fresh_catalog(work: Path) -> dict:
    """The catalog of a store made fresh under ``work`` (an empty folder), public area and one workspace; both must
    agree, or this raises."""
    from open_intelligence import cli_common
    from open_intelligence.cases.store import CaseStore
    from open_intelligence.core.foundation import Operation
    from open_intelligence.data import sqlite_schema
    from open_intelligence.data.scope import WorkspaceRegistry
    from open_intelligence.graph.store import EntityStore
    from open_intelligence.knowledge.store import KnowledgeStore

    authority = cli_common.operator_authority("catalog", set(Operation))
    root = Path(work) / "store"
    WorkspaceRegistry(root).create("catalog", actor="catalog", purpose="catalog", protection="standard")
    made = []
    for workspace in (None, "catalog"):
        ctx = cli_common.context(root, workspace)
        for open_ in (lambda: KnowledgeStore(ctx, authority)._db(),
                      lambda: CaseStore(ctx)._db(create=True),
                      lambda: ctx.document_index()._db(create=True),
                      lambda: EntityStore(ctx.graph_path, scope=ctx.scope)._db(),
                      lambda: ctx.originals()._db(create=True),
                      lambda: ctx.claim_index()._db(write=True)):
            with open_():
                pass
        found = {}
        for name in ("index.sqlite3", "documents.sqlite3", "wissen.sqlite3", "cases.sqlite3", "graph.sqlite3",
                     "aussagenindex.sqlite3"):
            db = sqlite_schema.open_read_only(Path(ctx.directory) / name)
            try:
                version = db.execute("PRAGMA user_version").fetchone()[0]
                rows = db.execute("SELECT type, name, tbl_name, sql FROM sqlite_master "
                                  "ORDER BY type, name").fetchall()
            finally:
                db.close()
            found[name] = {"version": version, "objects": [list(row) for row in rows]}
        made.append(found)
    if made[0] != made[1]:
        raise RuntimeError("a fresh public area and a fresh workspace differ in the structure of their databases")
    return {"databases": made[0]}


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="oi-catalog-") as work:
        catalog = fresh_catalog(Path(work))
    Path(argv[0]).write_text(json.dumps(catalog, indent=1, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
