"""K2 (ADR-080 section 4, amendments E-2 and E-4): the content contract against the stores as they are.

Every column of every database a store creates and every file of a filled store must have exactly one
classification in ``data/content_contract.py``. The tests read the schemas from the stores themselves (the stores
create them) and walk a store that went through the ways that leave files behind, so a new column or a new kind of
file without a classification fails here.

Which wording columns the deletion actually erases is demanded too. On the starting point of K2 (``3d3cc43``) the
knowledge store's ``WORDING`` misses 61 of the columns the contract classifies as wording (the seven of audit
finding B-03, the operator's name in 31 columns under E-4, and 23 more free texts); the other stores erase no free
text but the removal reasons of cases. ``xfail(strict=True)`` records that while K2 is built; the mark goes with
the commit that closes the gap."""

import os
from pathlib import Path
import sqlite3

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition.imports import import_original
from open_intelligence.cases.store import CaseStore
from open_intelligence.core.foundation import Operation
from open_intelligence.data import content_contract as contract
from open_intelligence.data import output
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.graph.store import EntityStore
from open_intelligence.knowledge.store import WORDING, KnowledgeStore
from model_runs import proven

ACTOR = "tester"
AUTH = cli_common.operator_authority(ACTOR, {Operation.READ, Operation.PROCESS, Operation.PERSIST,
                                             Operation.REFERENCE, Operation.DELETE})
not_yet = pytest.mark.xfail(strict=True, reason="K2: the deletion does not erase every wording column yet")


def every_store(root: Path):
    """A workspace in which every store has created its schema; returns its context."""
    WorkspaceRegistry(root).create("w", actor=ACTOR, purpose="Inhaltsvertrag", protection="standard")
    ctx = cli_common.context(str(root), "w")
    with KnowledgeStore(ctx, AUTH)._transaction():
        pass
    with CaseStore(ctx)._db(create=True):
        pass
    with EntityStore(ctx.graph_path, scope=ctx.scope)._db():
        pass
    with ctx.document_index()._db(create=True):
        pass
    with ctx.originals()._db(create=True):
        pass
    with ctx.claim_index()._db(write=True):
        pass
    return ctx


def schema_of(path: Path) -> dict[str, list[str]]:
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
        return {t: [r[1] for r in db.execute(f"PRAGMA table_xinfo('{t}')")] for t in tables}


def unclassified(databases: dict[str, Path]) -> list[str]:
    """Every column of these databases without exactly one classification, and every contract entry that names
    a column the database does not have."""
    problems = []
    for name, path in databases.items():
        schema = schema_of(path)
        listed = contract.COLUMNS.get(name, {})
        for table, columns in schema.items():
            for column in columns:
                if contract.classify_column(name, table, column) is None:
                    problems.append(f"{name}: {table}.{column} has no classification")
        for table, columns in listed.items():
            for column in columns:
                if column not in schema.get(table, []):
                    problems.append(f"{name}: {table}.{column} is classified but does not exist")
    return problems


def databases_of(ctx) -> dict[str, Path]:
    found = {p.name: p for p in ctx.directory.glob("*.sqlite3")}
    assert set(found) == set(contract.COLUMNS), f"stores in a workspace: {sorted(found)}"
    return found


def test_every_column_of_every_store_has_exactly_one_classification(tmp_path):
    ctx = every_store(tmp_path / "store")
    assert unclassified(databases_of(ctx)) == []


def test_a_new_column_without_classification_fails_the_contract(tmp_path):
    ctx = every_store(tmp_path / "store")
    databases = databases_of(ctx)
    with sqlite3.connect(databases["wissen.sqlite3"]) as db:
        db.execute("ALTER TABLE claims ADD COLUMN neue_spalte TEXT")
    with sqlite3.connect(databases["documents.sqlite3"]) as db:
        db.execute("ALTER TABLE embeddings ADD COLUMN zweiter_vektor BLOB")
    assert sorted(unclassified(databases)) == [
        "documents.sqlite3: embeddings.zweiter_vektor has no classification",
        "wissen.sqlite3: claims.neue_spalte has no classification"]


def test_every_exception_is_given_a_reason_and_every_reason_names_an_exception():
    marked = {(db, t, c) for db, tables in contract.COLUMNS.items() for t, cols in tables.items()
              for c, cls in cols.items() if cls == contract.EXCEPTION}
    assert marked == set(contract.EXCEPTIONS)
    assert all(reason.strip() for reason in contract.EXCEPTIONS.values())


def filled_store(root: Path):
    """A store that went through the ways that leave files: an original, its text version and a verbatim claim,
    a case, an entity store, a staging of an output that ended without cleaning up, the proof of a model run and
    a deletion that stopped halfway."""
    from open_intelligence.acquisition.deletion import delete_original
    ctx = every_store(root)
    made = import_original(ctx, AUTH, content=b"Stellungnahme. Der Verband fordert einen Kostendeckel. Ende.",
                           name="quelle.txt", public_url="https://www.bundestag.de/quelle").retrieval
    knowledge = KnowledgeStore(ctx, AUTH)
    knowledge.add_verbatim_claim(sha256=made.sha256, quote="Der Verband fordert einen Kostendeckel", actor=ACTOR)
    CaseStore(ctx).create("f", title="Fall", actor=ACTOR)
    proven(ctx, AUTH, {"provider": "local", "model": "m"}, [made.sha256])
    stage = output.Staging(ctx)                       # an output whose process ended: staging and lock stay
    (stage.path / "index.html").write_text("Seite")
    import fcntl
    fcntl.flock(stage._lock, fcntl.LOCK_UN)
    os.close(stage._lock)
    stage._lock = None
    other = import_original(ctx, AUTH, content=b"Zweites Dokument zum Loeschen.", name="zwei.txt",
                            public_url="https://www.bundestag.de/zwei").retrieval
    original = KnowledgeStore._text_users

    def stop(self, sha, except_id):                   # the deletion stops after the block is committed
        KnowledgeStore._text_users = original
        raise KeyboardInterrupt
    KnowledgeStore._text_users = stop
    try:
        with pytest.raises(KeyboardInterrupt):
            knowledge.add_verbatim_claim(sha256=other.sha256, quote="Zweites Dokument zum Loeschen", actor=ACTOR)
            delete_original(ctx, AUTH, other.retrieval_id, actor=ACTOR)
    finally:
        KnowledgeStore._text_users = original
    return ctx


def test_every_file_of_a_filled_store_has_a_classification(tmp_path):
    root = tmp_path / "store"
    filled_store(root)
    files = [str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()]
    kinds = {contract.classify_file(f)[1] for f in files if contract.classify_file(f)}
    assert [f for f in files if contract.classify_file(f) is None] == []
    for expected in ("Originale", "Textfassungen", "Inhalt einer Ausgabe", "Sperre einer Ablage",
                     "Laufnachweis v1: Freitext im Kern (E-1, E-2)", "Journal: Kennungen, SHA-256, Zeit, Bedienperson (E-4)"):
        assert expected in kinds, f"the filled store has no file of the kind {expected!r}"


def test_a_file_of_an_unknown_kind_has_no_classification(tmp_path):
    ctx = every_store(tmp_path / "store")
    for place in (ctx.root / "fremd.bin", ctx.directory / "wissen" / "notiz.txt", ctx.root / "ausgaben" / "x.tmp"):
        assert contract.classify_file(str(place.relative_to(ctx.root))) is None


@not_yet
def test_the_knowledge_store_erases_every_column_the_contract_classifies_as_wording():
    assert sorted(contract.wording_columns("wissen.sqlite3") - set(WORDING)) == []


@not_yet
def test_every_other_store_erases_every_column_the_contract_classifies_as_wording():
    erased = {("cases.sqlite3", "member_removals", "reason")}          # ``forget_removal_reasons``, today the only one
    wanted = {(db, t, c) for db in contract.COLUMNS if db != "wissen.sqlite3"
              for t, c in contract.wording_columns(db)}
    assert sorted(wanted - erased) == []
