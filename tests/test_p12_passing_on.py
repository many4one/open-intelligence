"""#207 Paket 12, Teil C: the check before every output to third parties (owner decisions 1, 7 and 8 of 19.12.2026).

Each of the seven ways to third parties checks, right after its staging and outside any transaction, the databases
it reads (``Staging.check_whole`` -> ``store_check.before_passing_on``): of its own partition, and of the public
area those a workspace reads; never the document index. A database that is not whole (an index that lacks
entries, damage), an interrupted write (a hot journal: refused, nothing restored, ``knowledge verify`` named) or a
text without the mark of its wording refuses the output, and nothing is written. A release to third parties whose
caller did not check runs the check of wholeness itself; it is never refused only because the check was not run.

Synthetic stores only, network refused by the suite's guard; every child process has its own time limit."""

import json
import os
from pathlib import Path
import shutil
import sqlite3
import time

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition import cli as acquisition_cli
from open_intelligence.cases import cli as case_cli
from open_intelligence.data import output, store_check
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.protection import Output
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.graph import cli as graph_cli
from open_intelligence.knowledge import store as knowledge_store
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import Exporter
from open_intelligence.redaktion.messages import german

from test_k1_regressions import a_case, rep
from test_p12_wholeness import interrupt
from test_research import store_of
from test_shared_use import ON_CLAIM, RELEASE, library, own_claim, reviewed
from test_shares import LIBRARY

ACTOR = "jutta"


def write(root, slug, body):
    _, articles = library(root)
    articles.create(slug, title=slug.capitalize(), actor=ACTOR)
    articles.save(slug, f"# {slug.capitalize()}\n\n{body}\n", actor=ACTOR)
    reviewed(articles, slug)
    articles.set_status(slug, "in_review", actor=ACTOR)
    articles.set_status(slug, "approved", actor="anna", purpose=RELEASE)


def build(root: Path, work: Path) -> dict:
    """The library workspace with everything the seven ways put out: an approved article citing its own usable
    claim, a collection of it approved for ``RELEASE``, a case ``f`` with a statement and a bill, entities with
    their source, and in the public area an original and a claim (its index of originals and knowledge database)."""
    WorkspaceRegistry(root).create("anderer", actor=ACTOR, purpose="test", protection="standard")
    WorkspaceRegistry(root).create(LIBRARY, actor=ACTOR, purpose="Bibliothek", protection="standard")
    ctx, letter, law, _ = a_case(root, LIBRARY, work)
    claim = own_claim(root)
    write(root, "eigen", f"{ON_CLAIM} [[A{claim}]]. {{: .einordnung}}")
    collections = Collections(library(root)[1])
    collections.create("band", title="Kostenfragen", kind="buch", actor=ACTOR)
    collections.save("band", [("eigen", None)], actor=ACTOR)
    collections.approve("band", purpose=RELEASE, actor="anna")
    from open_intelligence.graph.store import EntityStore, Evidence, Identity, Source
    graph = EntityStore(ctx.graph_path, scope=ctx.scope)
    with graph.transaction() as writing:
        writing.source(Source(letter.sha256, letter.retrieval_id, "lobbyregister", "document", "x",
                              "https://example.test/stellungnahme.txt", "2026-11-17"))
        for i in range(3):
            entity = writing.entity("Company", identity=Identity("lei", f"LEI{i:016d}"))
            writing.assert_entity(entity, Evidence(letter.sha256, {"json_pointer": f"/firma/{i}"}, None,
                                                   "registry_field", {"kind": "registry-field"}),
                                  {"name": [f"Firma {i}"]})
    public = cli_common.context(str(root), None)
    rep.put(public, rep.LAW, "oeffentlich.txt", "dip")
    store_of(root, None).add_claim("Eine Aussage des öffentlichen Bereichs zum Kostendeckel.", kind="hypothese",
                                   actor=ACTOR, rendering="sinngemaess")
    return {"letter": letter.retrieval_id, "law": law.retrieval_id, "law_sha256": law.sha256}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    work = tmp_path_factory.mktemp("p12c")
    root = work / "store"
    made = build(root, work)
    return root, made


@pytest.fixture
def root(built, tmp_path):
    copy = tmp_path / "store"
    shutil.copytree(built[0], copy)
    return copy


@pytest.fixture
def made(built):
    return built[1]


def own(root: Path) -> Path:
    registry = WorkspaceRegistry(root)
    return registry.path(registry.resolve(LIBRARY).workspace_id)


# -- the seven ways, each as (code or exception, what it said); ``out`` must not exist afterwards on a refusal --

def _call(function):
    try:
        function()
        return 0, ""
    except Exception as error:          # noqa: BLE001 - the refusal is judged by the test
        return type(error).__name__, f"{getattr(error, 'code', '')}: {getattr(error, 'detail', '') or error}"


def article(root, made, out):
    return _call(lambda: Exporter(library(root)[1]).export("eigen", out, purpose=RELEASE, actor=ACTOR))


def collection(root, made, out):
    return _call(lambda: Collections(library(root)[1]).export("band", out, purpose=RELEASE, actor=ACTOR))


def package(root, made, out):
    return rep.quiet(case_cli.main, ["package", "f", "--out", str(out), "--recipient", "Empfängerin",
                                     "--purpose", "Weitergabe", *rep.common(root, LIBRARY)])


def order(root, made, out):
    return rep.quiet(case_cli.main, ["order", "f", "--output", str(out), *rep.common(root, LIBRARY)])


def coverage(root, made, out):
    return rep.quiet(case_cli.main, ["coverage", "f", "--out", str(out), *rep.common(root, LIBRARY)])


def ftm(root, made, out):
    return rep.quiet(graph_cli.main, ["export-ftm", "--output", str(out), *rep.common(root, LIBRARY)])


def copy(root, made, out):
    return rep.quiet(acquisition_cli.main, ["originals", "export", made["law"], "--output", str(out),
                                            "--for-third-parties", *rep.common(root, LIBRARY)])


WAYS = {"article": article, "collection": collection, "package": package, "order": order, "coverage": coverage,
        "ftm": ftm, "copy": copy}
# the databases of its own partition each way reads (owner decision 7); a workspace also reads the public area's
# index of originals and knowledge database
READS = {way: ("wissen.sqlite3", "cases.sqlite3", "index.sqlite3") for way in WAYS}
READS["ftm"] = READS["ftm"] + ("graph.sqlite3",)
READS["copy"] = ("index.sqlite3", "wissen.sqlite3")


def stale(path: Path) -> None:
    """An index that lacks every entry of its table: the root page of one index of a table with rows is replaced
    by the root page of an empty index (``integrity_check`` finds every row missing from it). On a copy; the stores
    never write like this."""
    db = sqlite3.connect(path, isolation_level=None)
    try:
        for name, table in db.execute("SELECT name, tbl_name FROM sqlite_schema WHERE type = 'index' "
                                      "ORDER BY sql IS NULL, name").fetchall():
            if db.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]:
                break
        else:
            raise AssertionError(f"no index of a table with rows in {path.name}")
        db.execute("CREATE TABLE p12_leer (x)")
        db.execute("CREATE INDEX p12_leer_index ON p12_leer (x)")
        page = db.execute("SELECT rootpage FROM sqlite_schema WHERE name = 'p12_leer_index'").fetchone()[0]
        db.execute("PRAGMA writable_schema = ON")
        db.execute("UPDATE sqlite_schema SET rootpage = ? WHERE name = ?", (page, name))
        db.execute("DELETE FROM sqlite_schema WHERE name = 'p12_leer_index'")
        db.execute("PRAGMA writable_schema = OFF")
    finally:
        db.close()
    check = sqlite3.connect(Path(path).absolute().as_uri() + "?mode=ro", uri=True)   # escaped: a "#" in a folder
    try:
        assert check.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
    finally:
        check.close()


def without_a_mark(root: Path) -> None:
    """One text of the workspace without any row among the marks of the wordings (``marks_open`` does not see it)."""
    db = sqlite3.connect(own(root) / "wissen.sqlite3", isolation_level=None)
    try:
        db.execute("DELETE FROM wording_marks WHERE rowid = (SELECT max(rowid) FROM wording_marks)")
    finally:
        db.close()


def refused(root, way, code, said, out, *, words):
    assert code != 0, (way, said)
    assert not os.path.lexists(out), f"{way}: something was written"
    assert all(word in said for word in words), (way, said)
    assert str(root) not in said and "Traceback" not in said


@pytest.mark.parametrize("way", sorted(WAYS))
def test_every_way_puts_out_from_a_whole_store(root, made, tmp_path, way):
    """The other side: a check that refused everything would pass every refusal below."""
    out = tmp_path / "aus"
    code, said = WAYS[way](root, made, out)
    assert code == 0, (way, said)
    assert os.path.lexists(out)


@pytest.mark.parametrize("way", sorted(WAYS))
def test_an_index_that_lacks_entries_refuses_every_way_and_nothing_is_written(root, made, tmp_path, way):
    for name in READS[way]:
        copy_root = tmp_path / name / "store"
        shutil.copytree(root, copy_root)
        stale(own(copy_root) / name)
        out = tmp_path / name / "aus"
        code, said = WAYS[way](copy_root, made, out)
        refused(copy_root, way, code, said, out, words=(f"database {name} is damaged", "nothing is put out"))


@pytest.mark.parametrize("way", sorted(WAYS))
def test_an_interrupted_write_refuses_every_way_names_knowledge_verify_and_restores_nothing(root, made, tmp_path,
                                                                                           way):
    for name in READS[way]:
        copy_root = tmp_path / name / "store"
        shutil.copytree(root, copy_root)
        path = own(copy_root) / name
        interrupt(path)
        journal = Path(f"{path}-journal").read_bytes()
        out = tmp_path / name / "aus"
        code, said = WAYS[way](copy_root, made, out)
        refused(copy_root, way, code, said, out, words=(f"database {name}: a write was interrupted",
                                                        "nothing is put out", "'knowledge verify'"))
        assert Path(f"{path}-journal").read_bytes() == journal, f"{way}: the check restored {name}"


@pytest.mark.parametrize("way", sorted(WAYS))
@pytest.mark.parametrize("name", store_check.PUBLIC_READ)
def test_a_public_database_the_workspace_reads_refuses_every_way(root, made, tmp_path, way, name):
    if name not in READS[way]:
        pytest.skip("not read by this way")
    interrupt(root / name)
    out = tmp_path / "aus"
    code, said = WAYS[way](root, made, out)
    refused(root, way, code, said, out, words=(f"database {name} of the public area: a write was interrupted",))


@pytest.mark.parametrize("way", sorted(WAYS))
def test_a_text_without_the_mark_of_its_wording_refuses_every_way(root, made, tmp_path, way):
    without_a_mark(root)
    out = tmp_path / "aus"
    code, said = WAYS[way](root, made, out)
    refused(root, way, code, said, out, words=("the marks of the wordings of", "are not complete",
                                               "nothing is put out"))


@pytest.mark.parametrize("way", sorted(WAYS))
def test_no_way_checks_the_document_index_or_a_database_it_does_not_read(root, made, tmp_path, way):
    """Never the document index (owner decision 7); the copy of an original reads no case, the other ways no
    entities, a way no database of the public area but the two a workspace reads."""
    unread = ["documents.sqlite3"] + [n for n in ("cases.sqlite3", "graph.sqlite3") if n not in READS[way]]
    for name in unread:
        path = own(root) / name
        if not path.exists():
            continue
        with open(path, "r+b") as handle:       # a header that is no database's: damage of the plainest kind
            handle.write(b"\x00" * 100)
    for name in ("cases.sqlite3", "graph.sqlite3"):
        if (root / name).exists():
            with open(root / name, "r+b") as handle:
                handle.write(b"\x00" * 100)
    out = tmp_path / "aus"
    code, said = WAYS[way](root, made, out)
    assert code == 0, (way, said)


def test_the_document_index_is_never_among_the_checked_databases(root):
    ctx = cli_common.context(str(root), LIBRARY)
    places = store_check.passing_on_places(ctx, store_check.FILES)
    assert all("documents.sqlite3" not in names for _, _, names in places)
    assert [where for where, _, _ in places] == ["", "public area"]
    assert places[1][2] == tuple(n for n in store_check.FILES if n in store_check.PUBLIC_READ)
    public = store_check.passing_on_places(cli_common.context(str(root), None), store_check.PASSING_ON)
    assert [where for where, _, _ in public] == [""]


# -- the fallback in the release ----------------------------------------------------------------------------------

def _release(root, made, tmp_path, *, check: bool, way=Output.THIRD_PARTY):
    from open_intelligence.data import protection
    ctx = cli_common.context(str(root), LIBRARY)
    tmp_path.mkdir(parents=True, exist_ok=True)
    out = tmp_path / "aus.txt"
    with output.staging(ctx) as stage:
        if check:
            stage.check_whole()
        (stage.path / out.name).write_text("Ein eigener Satz ohne Quelle.")
        try:
            stage.release(rep.AUTH, protection.originals_subject([made["law_sha256"]]), way, "Weitergabe", out,
                          single=out.name)
        except StoreError as error:
            return error, out
    return None, out


def test_a_release_to_third_parties_whose_caller_did_not_check_checks_itself(root, made, tmp_path):
    stale(own(root) / "cases.sqlite3")
    error, out = _release(root, made, tmp_path, check=False)
    assert error is not None and error.code == "store_unavailable" and "cases.sqlite3 is damaged" in str(error)
    assert not os.path.lexists(out)


def test_a_release_is_never_refused_only_because_its_caller_did_not_check(root, made, tmp_path):
    error, out = _release(root, made, tmp_path, check=False)
    assert error is None and out.is_file()


def test_the_fallback_does_not_check_an_internal_output_or_once_more_after_the_check(root, made, tmp_path, monkeypatch):
    calls = []
    real = store_check.before_passing_on
    monkeypatch.setattr(store_check, "before_passing_on", lambda *a, **k: calls.append(1) or real(*a, **k))
    assert _release(root, made, tmp_path / "a", check=True)[0] is None
    assert len(calls) == 1
    stale(own(root) / "cases.sqlite3")
    assert _release(root, made, tmp_path / "b", check=False, way=Output.INTERNAL)[0] is None
    assert len(calls) == 1


# -- what the check says, how long it waits ------------------------------------------------------------------------

def _busy_waits(monkeypatch, name: str) -> list[tuple[float, float]]:
    """(timeout, seconds) of every wait for a writer that gave up (``database is locked``) on a connection to the
    database ``name`` opened through ``sqlite3.connect`` after this call; every connection of the package is opened
    so. Counted are waits raised by the connection's ``execute``, ``executemany``, ``executescript`` and ``commit``,
    not by a cursor of its own; the timeout is the busy timeout the connection has at the moment it gives up, not the
    one given to ``connect``, so a later ``PRAGMA busy_timeout`` counts."""
    waits, connect = [], sqlite3.connect

    def counted(method):
        def run(self, *args):
            started = time.monotonic()
            try:
                return method(self, *args)
            except sqlite3.OperationalError as error:
                if "locked" in str(error) or "busy" in str(error):
                    seconds = time.monotonic() - started
                    milliseconds = sqlite3.Connection.execute(self, "PRAGMA busy_timeout").fetchone()[0]
                    waits.append((milliseconds / 1000, seconds))
                raise
        return run

    class Watched(sqlite3.Connection):
        execute = counted(sqlite3.Connection.execute)
        executemany = counted(sqlite3.Connection.executemany)
        executescript = counted(sqlite3.Connection.executescript)
        commit = counted(sqlite3.Connection.commit)

    def watched(database, *args, **kwargs):
        if Path(str(database).split("?")[0].removeprefix("file:")).name != name or "factory" in kwargs:
            return connect(database, *args, **kwargs)
        return connect(database, *args, factory=Watched, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", watched)
    return waits


def test_the_check_waits_for_a_writer_as_long_as_the_stores_and_then_refuses(root, made, tmp_path, monkeypatch):
    from test_p12_wholeness import _end, _hold
    held = _hold(own(root) / "cases.sqlite3", "exclusive")
    try:
        waits = _busy_waits(monkeypatch, "cases.sqlite3")
        started = time.monotonic()
        error, out = _release(root, made, tmp_path, check=False)
        waited = time.monotonic() - started
    finally:
        _end(held)
    assert error is not None and "another program still writes it after 5 s" in str(error)
    assert not os.path.lexists(out)
    # Exactly one wait for the writer, as long as the stores wait; nothing else in the release waits for it. SQLite
    # counts its timeout by the nominal length of its sleeps, and macOS stretches every sleep of a process it runs
    # with low priority (measured: a wait of 5 s took 10 s on a CI runner, up to 13.5 s under "taskpolicy -c
    # background"): the wall clock of the one wait is no measure of its length; the count of waits and the busy
    # timeout each one had at the moment it gave up are.
    assert [timeout for timeout, _ in waits] == [store_check.PASSING_ON_WAIT]
    one = waits[0][1]
    assert one >= store_check.PASSING_ON_WAIT - 0.5        # it waited, not 0
    assert one < 6 * store_check.PASSING_ON_WAIT           # and gave up, long before the writer ends (60 s)
    # The rest of the release waits for nobody. This is also the safety net for a wait the wrapper does not see (a
    # cursor of its own, a connection opened before): each such wait of 5 s takes at least about 5 s of wall clock.
    assert waited - one < 5


def test_the_refusals_say_where_and_never_a_path():
    lines = [store_check.refusal(store_check.Finding(name, state, ("x",), 1, where))
             for name in ("wissen.sqlite3", "index.sqlite3") for where in ("", "public area")
             for state in (store_check.DAMAGED, store_check.INTERRUPTED, store_check.BUSY, store_check.UNREADABLE)]
    assert all("nothing is put out" in line and "/" not in line.replace("w/o", "") for line in lines)
    assert sum("of the public area" in line for line in lines) == 8


def test_the_redaktion_has_its_own_sentences_for_the_refusals():
    damaged = "store_unavailable: " + store_check.refusal(store_check.Finding("cases.sqlite3", store_check.DAMAGED))
    assert german(damaged).startswith("Die Datenbank cases.sqlite3 ist beschädigt")
    marks = "store_unavailable: the marks of the wordings of claims are not complete ('knowledge migrate' makes them anew)"
    assert german(marks).startswith("Die Marken des Wortlauts sind nicht vollständig")
    assert german("store_unavailable: OperationalError") == "Der Speicher der Originale ist derzeit nicht lesbar."


# -- the marks of the wordings: at the approval, per kind, never a raw error ---------------------------------------

def test_an_approval_is_refused_while_a_text_has_no_mark(root):
    without_a_mark(root)
    _, articles = library(root)
    articles.save("eigen", f"# Eigen\n\n{ON_CLAIM} und mehr. {{: .einordnung}}\n", actor=ACTOR)
    reviewed(articles, "eigen")
    articles.set_status("eigen", "in_review", actor=ACTOR)
    with pytest.raises(StoreError) as refused_:
        articles.set_status("eigen", "approved", actor="anna", purpose=RELEASE)
    assert refused_.value.code == "store_unavailable" and "are not complete" in refused_.value.detail
    assert articles.version("eigen")["status"] == "in_review"


@pytest.mark.parametrize("kind", ["claim", "quote"])
def test_the_missing_marks_are_named_per_kind(root, kind):
    db = sqlite3.connect(own(root) / "wissen.sqlite3", isolation_level=None)
    try:
        last = "(SELECT max(rowid) FROM wording_marks WHERE kind = ?)"
        db.execute(f"UPDATE wording_marks SET mark = NULL WHERE rowid = {last}", (kind,))
        assert knowledge_store.marks_open(db) == (kind,) and knowledge_store.marks_missing(db) == ()
        db.execute(f"DELETE FROM wording_marks WHERE rowid = {last}", (kind,))
        assert knowledge_store.marks_missing(db) == (kind,) and knowledge_store.marks_open(db) == ()
        assert f"of {kind}s are not complete" in knowledge_store.marks_wanting(db)
        db.execute("UPDATE wording_marks_procedure SET procedure = 'eine andere'")
        assert knowledge_store.marks_open(db) == ("claim", "quote")
    finally:
        db.close()


@pytest.mark.parametrize("table", ["wording_marks", "wording_marks_procedure"])
def test_marks_that_cannot_be_read_are_store_unavailable_not_a_raw_error(root, table):
    db = sqlite3.connect(own(root) / "wissen.sqlite3", isolation_level=None)
    try:
        db.execute(f"DROP TABLE {table}")
        for asked in (knowledge_store.marks_open, knowledge_store.marks_missing, knowledge_store.marks_wanting):
            if asked is knowledge_store.marks_missing and table != "wording_marks":
                continue
            with pytest.raises(StoreError) as refused_:
                asked(db)
            assert refused_.value.code == "store_unavailable" and "cannot be read" in refused_.value.detail
    finally:
        db.close()


# -- each way checks itself, before it reads, the databases it reads ------------------------------------------------

@pytest.mark.parametrize("way", sorted(WAYS))
def test_every_way_checks_before_its_release_and_names_what_it_reads(root, made, tmp_path, way, monkeypatch):
    """The fallback in the release would hide a way that does not check: each way must have checked, with its own
    list of databases, before the release is reached."""
    asked, at_release = [], []
    real_check, real_release = store_check.before_passing_on, output.Staging._release
    monkeypatch.setattr(store_check, "before_passing_on",
                        lambda ctx, names=store_check.PASSING_ON, **k: asked.append(tuple(names)) or
                        real_check(ctx, names, **k))
    monkeypatch.setattr(output.Staging, "_release",
                        lambda self, *a, **k: at_release.append(self.whole) or real_release(self, *a, **k))
    code, said = WAYS[way](root, made, tmp_path / "aus")
    assert code == 0, (way, said)
    assert at_release and all(at_release), f"{way}: released without its own check"
    assert asked and set(asked) == {READS[way] if way in ("ftm", "copy") else store_check.PASSING_ON}, asked


def test_a_personal_working_copy_is_no_output_to_third_parties_and_is_not_checked(root, made, tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(store_check, "before_passing_on", lambda *a, **k: asked.append(a))
    code, said = rep.quiet(acquisition_cli.main, ["originals", "export", made["law"], "--output",
                                                  str(tmp_path / "kopie.txt"), *rep.common(root, LIBRARY)])
    assert code == 0 and asked == [], said


def test_the_marks_of_the_public_area_do_not_hold_a_workspaces_output(root, made, tmp_path):
    """A workspace looks its hidden wording up in its own knowledge database; the public area's marks are its own
    outputs' concern (it is checked for wholeness only here)."""
    db = sqlite3.connect(root / "wissen.sqlite3", isolation_level=None)
    try:
        db.execute("DELETE FROM wording_marks")
    finally:
        db.close()
    code, said = article(root, made, tmp_path / "aus")
    assert code == 0, said
