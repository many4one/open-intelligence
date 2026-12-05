"""K2 (audit II, ADR-080 with amendment K2): regression tests, red on the starting point ``3d3cc43``.

The reproductions of ``scripts/audit/reproduce.py`` for B-02, B-03 and B-11 (L9) and the findings N1 to N6 of the
implementation order #192, each as the guarantee K2 has to give. On ``3d3cc43`` every test marked ``not_yet``
fails because the guarantee does not hold (an assertion, never an import or set-up error); ``xfail(strict=True)``
records that while K2 is built, and a mark goes with the commit that makes its test pass (a test that passes while
still marked fails the suite). The finished K2 has no such mark left.

The test of N6 passes already: it holds a property of K1 that the erasure of K2 must not break."""

import contextlib
import fcntl
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import sqlite3
import threading
import time
import uuid

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition import cli as acquisition_cli
from open_intelligence.acquisition.deletion import delete_original, pending
from open_intelligence.acquisition.imports import import_original
from open_intelligence.cases.store import CaseStore
from open_intelligence.data import output, protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.protection import Output, originals_subject
from open_intelligence.data.scope import WorkspaceRegistry, deletion_lock
from open_intelligence.knowledge.store import KnowledgeStore
from model_runs import LOCAL_URL, PASSED
from protection_fixtures import AUTHORITY, PURPOSE, make_store, original


def _ledger(ctx):
    """The erasure ledger of the store of ``ctx``: ``read_run`` and ``use_run`` require it (review of 90a5263)."""
    return KnowledgeStore(ctx, AUTHORITY).ledger()


_spec = importlib.util.spec_from_file_location("audit_reproduce",
                                               Path(__file__).resolve().parents[1] / "scripts/audit/reproduce.py")
rep = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rep)
os.environ.pop("OI_AUDIT_PLAIN", None)

not_yet = pytest.mark.xfail(strict=True, reason="K2: this guarantee does not hold yet")
MARKER = "Der Verband fordert einen Kostendeckel von zwölf Promille"


def workspace(root: Path, name="alpha"):
    WorkspaceRegistry(root).create(name, actor=rep.ACTOR, purpose="K2", protection="standard")
    return cli_common.context(str(root), name)


def statement(ctx):
    return import_original(ctx, rep.AUTH, content=f"Stellungnahme. {MARKER}. Ende.".encode(), name="quelle.txt",
                           public_url="https://www.bundestag.de/quelle").retrieval


def files_holding(folder: Path, needle: str) -> list[str]:
    data = needle.encode()
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file() and data in p.read_bytes())


# -- L9: the reproductions of the audit --------------------------------------------------------------

def test_b02_a_deletion_stopped_before_the_text_file_is_removed_is_finished_by_purge_derived(tmp_path):
    root = tmp_path / "store"
    ctx = workspace(root)
    made = statement(ctx)
    KnowledgeStore(ctx, rep.AUTH).add_verbatim_claim(sha256=made.sha256, quote=MARKER, actor=rep.ACTOR)
    original_users = KnowledgeStore._text_users

    def stop(self, sha, except_id):   # the process ends after the commit of the block, before the file is removed
        KnowledgeStore._text_users = original_users
        raise KeyboardInterrupt
    KnowledgeStore._text_users = stop
    try:
        with pytest.raises(KeyboardInterrupt):
            delete_original(ctx, rep.AUTH, made.retrieval_id, actor=rep.ACTOR)
    finally:
        KnowledgeStore._text_users = original_users
    assert len(pending(root)) == 1
    code, line = rep.quiet(acquisition_cli.main, ["originals", "purge-derived", "--confirm", *rep.common(root, "alpha")])
    assert code == 0, line
    assert pending(root) == []
    assert files_holding(ctx.directory / "wissen", MARKER) == [], "the text version of the deleted original stays"


def test_b03_no_wording_of_a_deleted_original_stays_in_any_text_column(tmp_path, capsys):
    rep.deletion_free_text(tmp_path)
    said = capsys.readouterr().out
    assert "Wortlaut noch gespeichert" not in said, said


def test_b11_an_erased_removal_reason_is_not_left_in_the_bytes_of_the_case_database(tmp_path, capsys):
    rep.case_database_remnants(tmp_path)
    said = capsys.readouterr().out
    assert "in den Bytes der Datei cases.sqlite3 noch enthalten: False" in said, said


# -- L8: secure_delete in every store and every connection through a store's own function ------------

def _stores(root: Path):
    ctx = workspace(root)
    k = KnowledgeStore(ctx, rep.AUTH)
    with k._transaction():
        pass
    from open_intelligence.graph.store import EntityStore
    return {
        "wissen": lambda: k._db(),
        "cases": lambda: CaseStore(ctx)._db(create=True),
        "graph": lambda: EntityStore(ctx.graph_path, scope=ctx.scope)._db(),
        "documents": lambda: ctx.document_index()._db(create=True),
        "index": lambda: ctx.originals()._db(create=True),
        "aussagenindex": lambda: ctx.claim_index()._db(write=True),
    }


@pytest.mark.parametrize("store", ["wissen", "graph", "documents", "index", "aussagenindex",
                                   "cases"])
def test_every_store_connection_sets_secure_delete(tmp_path, store):
    with _stores(tmp_path / "store")[store]() as db:
        assert db.execute("PRAGMA secure_delete").fetchone()[0] == 1


def test_every_sqlite_connection_of_the_package_goes_through_a_store_function():
    """ADR-080 section 5: no ``sqlite3.connect`` outside the connection functions of the stores, but the read-only
    exception of the frozen evaluation (F6), which has its own test."""
    package = Path(__file__).resolve().parents[1] / "src" / "open_intelligence"
    allowed = {("knowledge/store.py", "_db"), ("cases/store.py", "_db"), ("graph/store.py", "_db"),
               ("documents/index.py", "_db"), ("data/original_store.py", "_db"), ("data/claim_index.py", "_db"),
               ("data/sqlite_schema.py", "open_read_only"), ("evaluation/comparable.py", None)}
    import ast
    found = []
    for path in sorted(package.rglob("*.py")):
        relative = str(path.relative_to(package))
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            for call in ast.walk(function):
                if isinstance(call, ast.Call) and getattr(call.func, "attr", None) == "connect" \
                        and getattr(call.func.value, "id", None) == "sqlite3":
                    if (relative, function.name) not in allowed and (relative, None) not in allowed:
                        found.append(f"{relative}:{call.lineno} in {function.name}")
    assert sorted(set(found)) == []


# -- N1: the deletion reaches the staging of outputs ------------------------------------------------

def _staging_left_by_an_ended_process(ctx, text: str) -> Path:
    stage = output.Staging(ctx)
    (stage.path / "index.html").write_text(text, encoding="utf-8")
    fcntl.flock(stage._lock, fcntl.LOCK_UN)     # the process ends: its lock is gone, its staging stays
    os.close(stage._lock)
    stage._lock = None
    return stage.directory


def test_n1_a_staging_left_by_an_ended_output_holds_nothing_of_the_original_after_its_deletion(tmp_path):
    root = tmp_path / "store"
    ctx = workspace(root)
    made = statement(ctx)
    _staging_left_by_an_ended_process(ctx, f"<p>{MARKER}</p>")
    delete_original(ctx, rep.AUTH, made.retrieval_id, actor=rep.ACTOR)
    assert files_holding(root / output.STAGING, MARKER) == []


def test_n1_a_deletion_is_not_complete_while_a_running_output_may_hold_the_original(tmp_path):
    root = tmp_path / "store"
    ctx = workspace(root)
    made = statement(ctx)
    with output.staging(ctx) as stage:          # a running output: its lock is held
        (stage.path / "index.html").write_text(f"<p>{MARKER}</p>", encoding="utf-8")
        result = delete_original(ctx, rep.AUTH, made.retrieval_id, actor=rep.ACTOR)
        assert not result.complete
        assert len(pending(root)) == 1


# -- N2: sealing, deciding and placing run under the deletion lock -----------------------------------

def test_n2_an_output_is_not_released_while_a_deletion_holds_the_lock(tmp_path):
    root = make_store(tmp_path)
    sha = original(root, "offen", b"Ein Dokument mit Inhalt.").sha256
    ctx = cli_common.context(str(root), "offen")
    target = tmp_path / "ziel"
    finished = threading.Event()
    errors = []

    def put_out():
        try:
            with output.staging(ctx) as stage:
                (stage.path / "index.html").write_text("Seite", encoding="utf-8")
                stage.release(AUTHORITY, originals_subject([sha]), Output.THIRD_PARTY, PURPOSE, target)
        except Exception as error:   # noqa: BLE001 - reported below
            errors.append(error)
        finally:
            finished.set()
    with deletion_lock(root, exclusive=True):
        worker = threading.Thread(target=put_out)
        worker.start()
        released_meanwhile = finished.wait(1.0)
    worker.join(10)
    assert not released_meanwhile, "the output was placed while a deletion held the lock"
    assert errors == []


# -- N3, N4: the proofs of model runs ---------------------------------------------------------------

def _decided(ctx, sha256: str, purpose: str):
    """A permit of one local model request over ``sha256``, used, as the guard of the adapter leaves it."""
    WorkspaceRegistry(ctx.root).register_local_runtime(ctx.scope.split(":", 1)[1], base_url=LOCAL_URL,
                                                       runtime="ollama", model="m", actor=rep.ACTOR)
    endpoint = protection.ModelEndpoint(LOCAL_URL + "/chat/completions", ("127.0.0.1",))
    body, operation = hashlib.sha256(uuid.uuid4().bytes).hexdigest(), uuid.uuid4().hex
    permit = protection.decide_model_request(ctx, rep.AUTH, originals_subject([sha256]), endpoint, body,
                                             operation=operation, purpose=purpose, checks=PASSED, env={})
    protection.redeem(permit, ctx=ctx, authority=rep.AUTH, way=permit.way, operation=operation,
                      content_sha256=body, endpoint=endpoint)
    return permit


def _answered(permit):
    return [{"permit": permit, "transmission": protection.ANSWERED,
             "response_sha256": hashlib.sha256(b"r").hexdigest(), "answer_sha256": hashlib.sha256(b"a").hexdigest()}]


def test_n3_no_wording_of_a_deleted_original_stays_in_the_proofs_of_model_runs(tmp_path):
    """Since work package 3 ``record_run`` takes the deletion identity read before the run (E-1 point 4)."""
    root = tmp_path / "store"
    ctx = workspace(root)
    made = statement(ctx)
    since = output.begin(ctx)
    permit = _decided(ctx, made.sha256, purpose=f"Prüfung des Satzes: {MARKER}")
    protection.record_run(ctx, rep.AUTH, uuid.uuid4().hex, _answered(permit), since=since)
    assert files_holding(ctx.directory / protection.RUNS, MARKER)
    delete_original(ctx, rep.AUTH, made.retrieval_id, actor=rep.ACTOR)
    assert files_holding(ctx.directory / protection.RUNS, MARKER) == []


def test_n4_a_run_whose_original_was_deleted_meanwhile_gets_no_proof(tmp_path):
    """Since work package 3 ``record_run`` takes the deletion identity the run read before it began (E-1 point 4),
    here before the deletion."""
    root = tmp_path / "store"
    ctx = workspace(root)
    made = statement(ctx)
    since = output.begin(ctx)
    permit = _decided(ctx, made.sha256, purpose="Analyse")
    delete_original(ctx, rep.AUTH, made.retrieval_id, actor=rep.ACTOR)
    with pytest.raises(StoreError) as refused:
        protection.record_run(ctx, rep.AUTH, uuid.uuid4().hex, _answered(permit), since=since)
    assert refused.value.code == "protection"
    assert not (ctx.directory / protection.RUNS).exists() or list((ctx.directory / protection.RUNS).iterdir()) == []


# -- N6: a property of K1 the erasure must keep -------------------------------------------------------

def test_n6_a_proof_with_a_second_name_is_no_proof_and_a_deletion_does_not_make_it_one(tmp_path):
    """The unfinished companion of a proof is a second name of the same file (``record_run``); ``read_run`` takes
    no proof that has one. K2 erases such files only in place, so this stays true after a deletion."""
    root = tmp_path / "store"
    ctx = workspace(root)
    made = statement(ctx)
    run = uuid.uuid4().hex
    since = output.begin(ctx)                      # K2: the deletion identity before the run (E-1 point 4)
    protection.record_run(ctx, rep.AUTH, run, _answered(_decided(ctx, made.sha256, purpose="Analyse")), since=since)
    proof = ctx.directory / protection.RUNS / f"{run}.json"
    os.link(proof, proof.with_name(f"{run}.0123456789abcdef.unfertig"))     # as the multiple failure leaves it
    with pytest.raises(StoreError), deletion_lock(root, exclusive=False):   # read under the lock (E-1)
        protection.read_run(ctx, run, ledger=_ledger(ctx))
    delete_original(ctx, rep.AUTH, made.retrieval_id, actor=rep.ACTOR)
    with pytest.raises(StoreError), deletion_lock(root, exclusive=False):
        protection.read_run(ctx, run, ledger=_ledger(ctx))
    assert os.stat(proof).st_nlink == 2


# -- F6: the frozen evaluation opens the document index read-only --------------------------------------

@pytest.mark.parametrize("statement", [
    "INSERT INTO partition (singleton, scope) VALUES (2, 'x')", "UPDATE chunks SET text = 'x'", "DELETE FROM chunks",
    "CREATE TABLE neu (a)", "DROP TABLE chunks", "PRAGMA user_version = 99", "VACUUM",
    "INSERT INTO chunks_fts (chunks_fts) VALUES ('optimize')"])
def test_f6_the_evaluation_connection_cannot_write(tmp_path, statement):
    """Owner's decision F6: ``evaluation/comparable.py`` may open a database directly because the connection
    is read-only (``mode=ro``). Every kind of write through it fails, and the file is unchanged."""
    from open_intelligence.evaluation import comparable
    ctx = workspace(tmp_path / "store")
    with ctx.document_index()._db(create=True):
        pass
    path = ctx.document_index().path
    before = path.read_bytes()
    db = comparable._open(path)
    try:
        with pytest.raises(sqlite3.OperationalError, match="readonly|read-only|read only"):
            db.execute(statement)
            db.commit()
    finally:
        db.close()
    assert path.read_bytes() == before


# -- R2: wording in the keys of JSON columns ------------------------------------------------------------

def test_r2_wording_in_a_key_of_a_json_column_is_erased(tmp_path):
    """The erasure before K2 erased JSON columns inside their strings, but only in values (``{k: erase(v)}``); a key
    kept the wording. Keys of manifests are set by the code, keys of ``model_runs.configuration`` by the caller,
    so wording in a key is technically possible. Shown on a recorded export's manifest (a wording column).

    Since work package 3 the wording reaches the erasure only from the deletion of its original (L32c: no caller
    passes wordings any more), and a recorded export changes only through an erasure record. So the manifest is
    planted with the operator's rights (the store's trigger lifted and made again by its repeatable migration
    step) and the original whose sentence it repeats is deleted; the assertions are unchanged."""
    import json as _json
    import sqlite3 as _sqlite3
    from open_intelligence.knowledge import erasure
    measure, build = rep.tiny_store(tmp_path)
    library = measure.LIBRARY
    wording = measure.quote(library, 0, 0)
    ctx = cli_common.context(str(build.root), library)
    path = ctx.directory / "wissen.sqlite3"
    with _sqlite3.connect(path) as db:
        uid, manifest = db.execute("SELECT uid, manifest FROM exports LIMIT 1").fetchone()
        record = _json.loads(manifest)
        record["notes"] = {f"Notiz zu: {wording}": "Wert ohne Wortlaut", "anderer Schlüssel": f"Wert mit {wording}"}
        db.execute("DROP TRIGGER exports_fixed")
        db.execute("UPDATE exports SET manifest = ? WHERE uid = ?", (_json.dumps(record, ensure_ascii=False), uid))
        erasure.install(db)
    retrieval = ctx.originals().list(authority=rep.AUTH, sha256=measure.sha_of(library, 0))[0]
    assert delete_original(ctx, rep.AUTH, retrieval.retrieval_id, actor=rep.ACTOR).complete
    with _sqlite3.connect(path) as db:
        after = db.execute("SELECT manifest FROM exports WHERE uid = ?", (uid,)).fetchone()[0]
    assert f"Wert mit {wording}" not in after, "values are erased already (control)"
    assert wording not in after, "the wording stays in a key"


# -- N21: deleting a case (a guarantee that holds already and must keep holding) ------------------------

def test_n21_an_output_of_a_case_begun_before_its_deletion_is_refused_after_it(tmp_path):
    """Deleting a case removes every row of the case (ON DELETE CASCADE) but no original. An output bound to the
    case (``CaseSubject``, bound to its incarnation) that began before the deletion is refused by the decision
    afterwards; the deletion of a case therefore needs no new deletion identifier (#192, N21)."""
    from open_intelligence.cases.store import FoundBy
    root = make_store(tmp_path)
    ctx = cli_common.context(str(root), "offen")
    sha = original(root, "offen", b"Ein Dokument des Falls.").sha256
    cases = CaseStore(ctx)
    cases.create("fall", title="Titel des Falls", actor="tester")
    cases.add("fall", sha, role="source", label="Quelle", authority=AUTHORITY, actor="tester",
              found_by=FoundBy.of("manual"))
    subject = cases.output_subject("fall")
    subject.made_from()
    cases.delete("fall", authority=AUTHORITY, actor="tester")
    with pytest.raises(StoreError) as refused:
        protection.decide_output(ctx, AUTHORITY, subject, Output.THIRD_PARTY, PURPOSE,
                                 files=[("index.html", "0" * 64, 1)], target=None, operation=uuid.uuid4().hex)
    assert refused.value.code == "protection"
    assert protection.outstanding() == 0
    with sqlite3.connect(cases.path) as db:
        for table in ("cases", "members", "member_removals", "reviews", "searches", "releases", "assignments"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0, table
