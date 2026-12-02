"""K2, work package 3 (#192, supplement B; ADR-080 section 2, amendment E-2): the erasure context and its binding.

Acceptance conditions L32a–g. An erasure context is opened only

- (a) while the calling thread holds the exclusive deletion lock of **this** store;
- (b) for the deletion of an original only while its journal entry is open, names that original and names the
  deletion identifier that stands in the store (written by this deletion or the run continuing it);
- (c) with wordings it derives from the store itself, never from its caller;
- (d) inside one write transaction of its connection: before, after and on another connection nothing is admitted;
- (e) never again for a deletion that has finished (entry gone, or the scope recorded as done);
- (f) once per connection at a time;
- (g) and nothing of the wordings is stored: they live in the context's memory and go when it closes.

The direct-SQL attacks on the records are in ``test_k2_trigger_proof.py``."""

import inspect
import secrets
import sqlite3
import threading

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition import deletion
from open_intelligence.acquisition.deletion import delete_original, pending, purge_pending
from open_intelligence.acquisition.imports import import_original
from open_intelligence.core.foundation import Operation
from open_intelligence.data import scope as scopes
from open_intelligence.data.scope import WorkspaceRegistry, deletion_identity
from open_intelligence.knowledge import erasure
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore

ACTOR = "tester"
AUTH = cli_common.operator_authority(ACTOR, {Operation.READ, Operation.PROCESS, Operation.PERSIST,
                                             Operation.REFERENCE, Operation.DELETE})
MARKER = "Der Verband fordert einen Kostendeckel von zwölf Promille"
OTHER = "Eine ganz andere Formulierung aus einer zweiten Quelle"


def workspace(root, name="alpha"):
    WorkspaceRegistry(root).create(name, actor=ACTOR, purpose="K2", protection="standard")
    return cli_common.context(str(root), name)


@pytest.fixture
def made(tmp_path):
    """An original whose sentence stands in a verbatim claim and in an article (a protected table)."""
    ctx = workspace(tmp_path / "store")
    retrieval = import_original(ctx, AUTH, content=f"Stellungnahme. {MARKER}. Ende.".encode(), name="quelle.txt",
                                public_url="https://www.bundestag.de/quelle").retrieval
    other = import_original(ctx, AUTH, content=f"Zweite Quelle. {OTHER}. Ende.".encode(), name="zweite.txt",
                            public_url="https://www.bundestag.de/zweite").retrieval
    knowledge = KnowledgeStore(ctx, AUTH)
    knowledge.add_verbatim_claim(sha256=retrieval.sha256, quote=MARKER, actor=ACTOR)
    knowledge.add_verbatim_claim(sha256=other.sha256, quote=OTHER, actor=ACTOR)
    articles = Articles(knowledge)
    articles.create("bericht", title="Bericht", actor=ACTOR)
    articles.save("bericht", f"# Bericht\n\nDie Quelle sagt: {MARKER}. {{: .quellenaussage}}\n\n"
                             f"Und anderswo: {OTHER}. {{: .quellenaussage}}\n", actor=ACTOR)
    with knowledge._db() as db:
        version = db.execute("SELECT id FROM text_versions WHERE original_sha256 = ?",
                             (retrieval.sha256,)).fetchone()["id"]
    return {"ctx": ctx, "retrieval": retrieval, "other": other, "knowledge": knowledge, "text_version": version}


def begin(ctx, retrieval) -> str:
    """The state a deletion of ``retrieval`` is in right after it began: its journal entry and the new deletion
    identifier it wrote (``acquisition/deletion.py``, ``_delete``)."""
    identifier = secrets.token_hex(16)
    with scopes.deletion_lock(ctx.root, exclusive=True):
        # as ``_delete`` begins: the decision on backing copies first, then the entry with it (journal format 2)
        deletion._record(ctx, retrieval, ACTOR, identifier, deletion._decide_backing(ctx, AUTH, retrieval))
        scopes.renew_deletion_identity(ctx.root, identifier)
    return identifier


def open_context(knowledge, db, made, *, original="default", kind="text_version", target=None):
    return erasure.erasing(db, root=knowledge.ctx.root, scope=knowledge.ctx.scope, kind=kind,
                           target=made["text_version"] if target is None else target, reason="source_withdrawn",
                           actor=ACTOR, at="jetzt",
                           original=made["retrieval"].sha256 if original == "default" else original)


def refused(knowledge, made, *, lock="exclusive", root=None, **kwargs) -> str | None:
    """Try to open a context (in a transaction that is rolled back); the refusal, or None if it opened."""
    held = scopes.deletion_lock(root or knowledge.ctx.root, exclusive=(lock == "exclusive")) if lock else None
    try:
        if held:
            held.__enter__()
        try:
            with knowledge._transaction() as db:
                with open_context(knowledge, db, made, **kwargs):
                    pass
                raise _Rollback
        except _Rollback:
            return None
        except erasure.ErasureRefused as error:
            return str(error)
    finally:
        if held:
            held.__exit__(None, None, None)


class _Rollback(Exception):
    pass


def files(root) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def holding(root, needle: str) -> list[str]:
    return [name for name, data in files(root).items() if needle.encode() in data]


# -- (a) the exclusive deletion lock of this store, held by this thread --------------------------------------

def test_l32a_a_context_only_under_the_exclusive_lock_this_thread_holds_on_this_store(made, tmp_path):
    knowledge, ctx = made["knowledge"], made["ctx"]
    begin(ctx, made["retrieval"])
    assert "exclusive deletion lock" in refused(knowledge, made, lock=None)
    assert "exclusive deletion lock" in refused(knowledge, made, lock="shared")
    other_store = workspace(tmp_path / "anderer")
    assert "exclusive deletion lock" in refused(knowledge, made, root=other_store.root)
    # held by this thread, asked from another one
    answers = []
    with scopes.deletion_lock(ctx.root, exclusive=True):
        def other_thread():
            try:
                with knowledge._transaction() as db, open_context(knowledge, db, made):
                    answers.append(None)
            except erasure.ErasureRefused as error:
                answers.append(str(error))
        thread = threading.Thread(target=other_thread)
        thread.start()
        thread.join()
    assert answers and "exclusive deletion lock" in answers[0]
    assert refused(knowledge, made) is None                   # the control: this thread, exclusive, this store


# -- (b) an open deletion of exactly this original, with the identifier it wrote -------------------------------

def test_l32b_only_for_the_open_deletion_of_the_original_the_cause_rests_on(made):
    knowledge, ctx = made["knowledge"], made["ctx"]
    assert "no deletion of this original is open" in refused(knowledge, made)           # no journal entry
    begin(ctx, made["other"])                                                            # another deletion's entry
    assert "no deletion of this original is open" in refused(knowledge, made)
    assert "does not rest on" in refused(knowledge, made, original=made["other"].sha256)
    begin(ctx, made["retrieval"])
    assert refused(knowledge, made) is None
    with scopes.deletion_lock(ctx.root, exclusive=True):     # a later identifier no entry of this deletion names
        scopes.renew_deletion_identity(ctx.root)
    assert "did not write the deletion identifier" in refused(knowledge, made)
    with scopes.deletion_lock(ctx.root, exclusive=True):     # the run that continues it writes one into the entry
        deletion._renew(ctx.root, [e for e in pending(ctx.root) if e["sha256"] == made["retrieval"].sha256])
    assert refused(knowledge, made) is None


def test_l32b_a_missing_or_invalid_identifier_refuses(made):
    knowledge, ctx = made["knowledge"], made["ctx"]
    begin(ctx, made["retrieval"])
    path = ctx.root / scopes.IDENTIFIER_DIRECTORY / scopes.IDENTIFIER
    path.write_text("kein-hex")
    assert "cannot be read" in refused(knowledge, made)
    path.unlink()
    assert "cannot be read" in refused(knowledge, made)


# -- (c) the wordings come from the store ----------------------------------------------------------------------

def test_l32c_no_wording_is_taken_from_the_caller_and_the_derived_one_is_the_one_erased_before(made):
    for function in (erasure.erasing, KnowledgeStore.block, KnowledgeStore._erase_wording):
        names = set(inspect.signature(function).parameters)
        assert not names & {"wording", "wordings", "text", "texts", "quote", "quotes"}, (function, names)
    knowledge, ctx = made["knowledge"], made["ctx"]
    with knowledge._db() as db:
        derived = erasure.deleted_wordings(db, "text_version", made["text_version"])
        claim = db.execute("SELECT text FROM claims WHERE text LIKE ?", (f"%{MARKER}%",)).fetchone()["text"]
    # as ``_forget`` and ``_delete_claim`` took them before K2: the quote of the evidence and the verbatim claim
    assert sorted(set(derived)) == sorted({MARKER, claim})
    begin(ctx, made["retrieval"])
    with pytest.raises(_Rollback), scopes.deletion_lock(ctx.root, exclusive=True), knowledge._transaction() as db:
        with open_context(knowledge, db, made) as running:
            running.prepare(db)
            assert running.plan
            for (table, _uid, column), (old, new) in running.plan.items():
                assert MARKER not in str(new), (table, column)
                # only cells that hold the derived wording, and the hashes that change with them, are planned:
                # a cell with only the other original's wording can never be erased by this context
                assert MARKER.lower() in str(old).lower() or column.endswith("sha256"), (table, column)
        raise _Rollback


# -- (d) only inside the transaction of its connection ----------------------------------------------------------

def test_l32d_nothing_is_admitted_outside_the_transaction_of_the_context(made):
    knowledge, ctx = made["knowledge"], made["ctx"]
    begin(ctx, made["retrieval"])
    with knowledge._db() as db:
        assert "write transaction" in str(_raises(lambda: open_context(knowledge, db, made).__enter__(), ctx))
    with scopes.deletion_lock(ctx.root, exclusive=True):
        with knowledge._db() as db:
            registry = erasure.register(db)
            db.execute("BEGIN IMMEDIATE")
            with open_context(knowledge, db, made) as running:
                running.prepare(db)
                cell, (old, new) = next(iter(running.plan.items()))
                assert registry.value(running.cause, *cell, old, new) == 1        # inside: the planned value
                second = sqlite3.connect(knowledge.path, isolation_level=None)
                try:
                    erasure.register(second)
                    assert erasure._REGISTRIES[id(second)].value(running.cause, *cell, old, new) == 0
                finally:
                    erasure.unregister(second)
                    second.close()
                cause = running.cause
            # the context has closed (before the commit): nothing is admitted on this connection any more
            assert registry.value(cause, *cell, old, new) == 0
            db.execute("ROLLBACK")
            db.execute("BEGIN IMMEDIATE")                      # a second transaction of the same connection
            assert registry.value(cause, *cell, old, new) == 0
            refusal = _insert(db, cause, cell, new)
            db.execute("ROLLBACK")
    assert refusal and "erasure record" in refusal


def _raises(call, ctx):
    with scopes.deletion_lock(ctx.root, exclusive=True):
        try:
            call()
        except erasure.ErasureRefused as error:
            return error
    raise AssertionError("not refused")


def _insert(db, cause, cell, new) -> str | None:
    try:
        db.execute("INSERT INTO erasures (uid, cause, target_table, target_uid, target_column, before, after, "
                   "expected, state, at, guard) VALUES (?, ?, ?, ?, ?, NULL, NULL, ?, 'open', 'jetzt', 0)",
                   (secrets.token_hex(8), cause, *cell, new))
    except sqlite3.DatabaseError as error:
        return str(error)
    return None


# -- (e) a finished deletion is never a cause again --------------------------------------------------------------

def test_l32e_no_context_for_a_deletion_that_has_finished(made, monkeypatch):
    knowledge, ctx = made["knowledge"], made["ctx"]
    # stopped after its erasure committed, before the scope was recorded; continued twice more
    real = deletion._mark

    def stop(root, retrieval_id, step):
        if step.startswith("scope "):
            raise KeyboardInterrupt
        return real(root, retrieval_id, step)
    monkeypatch.setattr(deletion, "_mark", stop)
    with pytest.raises(KeyboardInterrupt):
        delete_original(ctx, AUTH, made["retrieval"].retrieval_id, actor=ACTOR)
    monkeypatch.setattr(deletion, "_mark", real)
    with sqlite3.connect(knowledge.path) as db:
        first = db.execute("SELECT count(*), count(DISTINCT cause) FROM erasures").fetchone()
    assert first[0] > 0 and first[1] == 1
    assert [r.complete for r in purge_pending(ctx, AUTH, actor=ACTOR)] == [True]
    assert purge_pending(ctx, AUTH, actor=ACTOR) == []
    with sqlite3.connect(knowledge.path) as db:
        assert db.execute("SELECT count(*), count(DISTINCT cause) FROM erasures").fetchone() == first
    before = files(ctx.root)
    assert "no deletion of this original is open" in refused(knowledge, made)
    assert files(ctx.root) == before
    # an entry that recorded this scope as done: no context either
    identifier = begin(ctx, made["retrieval"])
    with scopes.deletion_lock(ctx.root, exclusive=True):
        deletion._mark(ctx.root, made["retrieval"].retrieval_id, f"scope {ctx.scope}")
    assert "has finished this scope" in refused(knowledge, made)
    assert deletion_identity(ctx.root)[0] == identifier


# -- (f) one context per connection --------------------------------------------------------------------------------

def test_l32f_one_context_per_connection_at_a_time(made):
    knowledge, ctx = made["knowledge"], made["ctx"]
    begin(ctx, made["retrieval"])
    with scopes.deletion_lock(ctx.root, exclusive=True), knowledge._db() as db:
        db.execute("BEGIN IMMEDIATE")
        with open_context(knowledge, db, made):
            with pytest.raises(erasure.ErasureRefused, match="already running"):
                with open_context(knowledge, db, made):
                    pass
        db.execute("ROLLBACK")


# -- (g) nothing of it is stored; the whole deletion ------------------------------------------------------------

def test_l32g_after_the_deletion_no_wording_is_stored_and_every_record_is_applied(made):
    knowledge, ctx = made["knowledge"], made["ctx"]
    assert holding(ctx.root, MARKER)
    seen = []
    real = erasure.Context.close

    def close(self):
        real(self)
        seen.append((self._found, self.plan, self.open))
    erasure.Context.close = close
    try:
        result = delete_original(ctx, AUTH, made["retrieval"].retrieval_id, actor=ACTOR)
    finally:
        erasure.Context.close = real
    assert result.complete
    assert seen and all(found == [] and plan == {} and not is_open for found, plan, is_open in seen)
    assert holding(ctx.root, MARKER) == [], "the wording of the deleted original stays in the store"
    assert holding(ctx.root, OTHER), "the other original's wording must stay"
    with sqlite3.connect(knowledge.path) as db:
        rows = db.execute("SELECT e.state, e.expected, b.mode FROM erasures e JOIN blocks b ON b.uid = e.cause"
                          ).fetchall()
    assert rows and all(row == ("applied", None, "deleted") for row in rows)


def test_a_deletion_by_a_person_takes_the_lock_writes_a_new_identifier_and_records_its_erasure(made):
    knowledge, ctx = made["knowledge"], made["ctx"]
    with knowledge._db() as db:
        claim = db.execute("SELECT id FROM claims WHERE text LIKE ?", (f"%{OTHER}%",)).fetchone()["id"]
    before = deletion_identity(ctx.root)
    knowledge.block("claim", claim, reason="privacy", actor=ACTOR, delete=True)
    assert deletion_identity(ctx.root) != before
    database = knowledge.path.read_bytes()      # the original and its text version stay: only the claim went
    assert OTHER.encode() not in database and MARKER.encode() in database
    with sqlite3.connect(knowledge.path) as db:
        assert db.execute("SELECT count(*) FROM erasures WHERE state = 'applied'").fetchone()[0] > 0
    # the deletion of an original is never run as one by a person, and never under a shared lock
    with pytest.raises(KnowledgeError, match="exclusive deletion lock"):
        knowledge.block("text_version", made["text_version"], reason="other", actor=ACTOR, delete=True,
                        original=made["retrieval"].sha256)
    with scopes.deletion_lock(ctx.root, exclusive=False):
        with pytest.raises(KnowledgeError, match="shared"):
            knowledge.block("text_version", made["text_version"], reason="other", actor=ACTOR, delete=True)
