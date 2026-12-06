"""K3a, sub-package „Änderungserfassung“ (#198 section 4.11): a busy database is worded by what the call had
**actually changed** by then, in every database and file of the store, not only by the commits of the knowledge
database.

Before, only ``KnowledgeStore._transaction`` counted, and every ``COMMIT`` of it, also an empty one. So a request
that changed another store first (an upload with a case: original store, then case store; a document added to a
case; a deletion, whose K2 erasure commits the other databases first) said „nichts wurde gespeichert“ although
something had changed, and an empty transaction made „Gespeichert“ of a call that had changed nothing.

The five states of a call (``data.sqlite_busy``): 1 nothing changed, 2 content stored and a later step failed,
3 a deletion partly carried out with its end pending, 4 uncertain, 5 completed. After an erasure it is never said
that nothing changed. Derived state (schema upgrade, claim index, search index) is not counted.

Each counter-proof failed on the starting point at its assertion about what the person is told or what the call
recorded (never at an import or in the set-up); the guards at the end held before too. Every fault is raised with
``k3a_faults`` at a named statement; nothing of the code under test is replaced."""

import contextlib
import html
import io
import re
import shutil
import sqlite3
import threading
import time
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from open_intelligence import cli_common
from open_intelligence.acquisition.deletion import PURGE_OPERATIONS, delete_original, pending
from open_intelligence.acquisition.imports import import_original
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.data import scope as scopes
from open_intelligence.data import sqlite_busy
from open_intelligence.data.scope import WorkspaceRegistry, deletion_lock
from open_intelligence.documents import service
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.extract import ExtractionConfig
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge import erasure
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion.app import Config, create_app
import k3a_faults as faults
from test_knowledge import AUTHORITY, QUOTE, STATEMENT, put

TOKEN = "t" * 43
BASE = "http://127.0.0.1:8123"
# The sentences of the five states, as the owner decided them (#198 4.11, Änderungserfassung).
NOTHING_SAVED = "Der Speicher ist gerade belegt; nichts wurde gespeichert, bitte erneut versuchen"
SAVED = ("Gespeichert; ein Folgeschritt konnte nicht ausgeführt werden (Speicher belegt). Bitte den Stand prüfen "
         "und den Folgeschritt erneut auslösen")
PARTLY_DELETED = ("Löschung teilweise durchgeführt, Abschluss ausstehend (Speicher belegt). Bitte dieselbe Löschung "
                  "erneut auslösen: sie setzt fort, was fehlt; meldet sie dann, es sei schon gelöscht, ist die "
                  "Löschung abgeschlossen")
UNCERTAIN = "Ergebnis ungewiss; bitte den Stand prüfen"
COMPLETED = "Auftrag vollständig abgeschlossen"
# What a repetition does, for the requests where it differs from the sentence of the state.
NOT_AGAIN = "Bitte nicht erneut hochladen (das legte einen weiteren Abruf derselben Datei an)"
NO_SECOND_MEMBER = "eine Wiederholung legt keine zweite an"
FIRST = "Der Verband fordert einen Kostendeckel."            # the text of claim ``first`` and the title of case c1
SECOND = "Der Verband will die Positivliste erweitern."       # the text of claim ``second``, the name of an original
_real_connect = sqlite3.connect
ERASED_ROW = r"UPDATE \w+ SET \w+ = \? WHERE rowid = \?"     # the erasure of a deletion in another database


# -- the store of every test ------------------------------------------------------------------------

@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    """Built once and copied for every test: the workspace ``fall`` with the originals ``own`` (quoted by claim
    ``first``, member of case c1, whose title repeats the claim and whose label the quote), ``other`` (in no case) and ``named`` (stored
    under a name that repeats claim ``second``, a hypothesis without a quote)."""
    root = tmp_path_factory.mktemp("k3a-aenderungen") / "store"
    WorkspaceRegistry(root).create("fall", actor="jutta", purpose="test", protection="standard")
    own = put(root, STATEMENT, "stellungnahme.txt")
    other = put(root, "Zweites Dokument: " + STATEMENT, "zweites.txt")
    named = put(root, "Ein Dokument über die Positivliste.", SECOND)
    ctx = context(root, "fall")
    knowledge = KnowledgeStore(ctx, AUTHORITY)
    first = knowledge.add_claim(FIRST, kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    knowledge.add_quote(first, sha256=own.sha256, quote=QUOTE, actor="jutta")
    second = knowledge.add_claim(SECOND, kind="hypothese", rendering="sinngemaess", actor="jutta")
    cases = CaseStore(ctx)
    cases.create("c1", title=FIRST, actor="jutta")
    cases.add("c1", own.sha256, role="source", label=f"Stellungnahme: {QUOTE}", authority=AUTHORITY, actor="jutta",
              found_by=FoundBy.of("manual"))
    return SimpleNamespace(root=root, first=first, second=second, own=own, other=other, named=named)


@pytest.fixture
def world(tmp_path, prepared):
    root = tmp_path / "store"
    shutil.copytree(prepared.root, root)
    directory = context(root, "fall").directory
    return SimpleNamespace(root=root, directory=directory, knowledge=directory / "wissen.sqlite3",
                           cases=directory / "cases.sqlite3", first=prepared.first, second=prepared.second,
                           own=prepared.own, other=prepared.other, named=prepared.named, apps=[])


@pytest.fixture(autouse=True)
def _jobs_end(world):
    """A job a request started (text version and search index of an upload) ends before the store goes."""
    yield
    for app in world.apps:
        wait_for_jobs(app)


def rows(path, sql: str, *parameters) -> list[tuple]:
    db = _real_connect(f"file:{path}?mode=ro", uri=True)
    try:
        return [tuple(row) for row in db.execute(sql, parameters)]
    finally:
        db.close()


def index_path(world):
    return context(world.root, "fall").originals().index


def retrievals_of(world, sha256: str) -> int:
    return rows(index_path(world), "SELECT count(*) FROM retrievals WHERE sha256 = ?", sha256)[0][0]


def identifier(world) -> str:
    return scopes.deletion_identity(world.root)[0]


# -- the entry points ---------------------------------------------------------------------------------

def browser(world):
    app = create_app(Config(str(world.root), "fall", "jutta", TOKEN, export_dir=str(world.root.parent / "exporte")))
    world.apps.append(app)
    client = TestClient(app, base_url=BASE, follow_redirects=False, raise_server_exceptions=False)
    assert client.get(f"/?token={TOKEN}").status_code == 303
    return client, app.state.config.csrf


def wait_for_jobs(app, wait: float = 30.0) -> None:
    deadline = time.monotonic() + wait
    while any(job.running for job in list(app.state.jobs._jobs.values())):
        assert time.monotonic() < deadline, "a job did not end"
        time.sleep(0.02)


def post(client, csrf: str, path: str, files=None, **fields):
    return client.post(path, data={"csrf": csrf, **fields}, files=files, headers={"Origin": BASE})


def upload(client, csrf: str, content: bytes = b"Ein neuer Text ueber den Kostendeckel im Depot.", **fields):
    return post(client, csrf, "/quellen", files={"datei": ("neu.txt", content)}, fall="c1", titel="Neu", **fields)


def told(response) -> str:
    text = re.sub(r"<(style|head)\b.*?</\1>", " ", response.text, flags=re.S)
    return f"[{response.status_code}] " + " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def command(world, *arguments):
    out, err, code, error = io.StringIO(), io.StringIO(), None, None
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = knowledge_cli.main([*arguments, "--actor", "jutta", "--store", str(world.root),
                                       "--workspace", "fall"])
    except sqlite3.Error as raised:
        error = raised
    return SimpleNamespace(code=code, text=" ".join((out.getvalue() + err.getvalue()).split()), error=error)


def says_nothing_changed(text: str) -> bool:
    return "nichts wurde gespeichert" in text.lower() or "nichts gespeichert" in text.lower()


def delete_claim(client, csrf, claim: int):
    return post(client, csrf, "/sperren", kind="claim", id=str(claim), claim=str(claim), reason="privacy",
                delete="ja", confirm="ja")


# -- (1) an upload with a case: the original is stored, the case store is busy -------------------------------

def test_1_upload_with_a_case_whose_store_is_busy_after_the_original_was_stored_says_stored(world, monkeypatch):
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.cases, faults.BUSY, at_statement=r"INSERT INTO members"))
    answer = upload(client, csrf)
    assert plan.raised and rows(world.cases, "SELECT count(*) FROM members") == [(1,)]
    assert rows(index_path(world), "SELECT count(*) FROM retrievals") == [(4,)]          # the upload is stored
    assert answer.status_code == 503
    assert SAVED in told(answer) and not says_nothing_changed(told(answer)), told(answer)
    assert NOT_AGAIN in told(answer), told(answer)


def test_1_the_hint_holds_a_new_upload_stores_the_bytes_again_and_the_document_page_adds_it_once(world,
                                                                                                monkeypatch):
    """What the hint of (1) says, checked: the same file uploaded again is a further retrieval of the same bytes;
    the way the hint names (the case on the page of the document) adds it once, and a second time refuses. (A new
    upload with the case is refused at the case, as the document is a member by then, but its bytes are stored
    again.)"""
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.cases, faults.BUSY, at_statement=r"INSERT INTO members"))
    content = b"Ein Text, der zweimal hochgeladen wird."
    upload(client, csrf, content)
    assert plan.raised
    [(sha, rid)] = rows(index_path(world), "SELECT sha256, retrieval_id FROM retrievals ORDER BY stored_at DESC "
                                           "LIMIT 1")
    monkeypatch.setattr(sqlite3, "connect", _real_connect)
    assert post(client, csrf, f"/quelle/{rid}/fall", zielfall="c1", rolle="source").status_code == 303
    again = post(client, csrf, f"/quelle/{rid}/fall", zielfall="c1", rolle="source")
    assert again.status_code == 400
    assert rows(world.cases, "SELECT count(*) FROM members WHERE sha256 = ?", sha) == [(1,)]
    assert upload(client, csrf, content).status_code == 400 and retrievals_of(world, sha) == 2


# -- (2) a document added to a case: busy after the member row ---------------------------------------------

def test_2_adding_a_document_to_a_case_busy_after_the_member_row_says_stored(world, monkeypatch):
    """After the member row is inserted (and committed: the case store writes outside a transaction), the case
    store is read again for the answer; that read is busy. (The knowledge database is not read after the member
    row in this request, so the busy read is the case store's own.)"""
    client, csrf = browser(world)
    plan = faults.Plan(world.cases, faults.BUSY, at_statement=r"SELECT",
                       when=lambda: plan.saw(r"INSERT INTO members"))
    faults.watch(monkeypatch, plan)
    answer = post(client, csrf, f"/quelle/{world.other.retrieval_id}/fall", zielfall="c1", rolle="hint")
    assert plan.raised and rows(world.cases, "SELECT count(*) FROM members") == [(2,)]
    assert answer.status_code == 503
    assert SAVED in told(answer) and not says_nothing_changed(told(answer)), told(answer)
    assert NO_SECOND_MEMBER in told(answer), told(answer)
    monkeypatch.setattr(sqlite3, "connect", _real_connect)
    again = post(client, csrf, f"/quelle/{world.other.retrieval_id}/fall", zielfall="c1", rolle="hint")
    assert again.status_code == 400 and rows(world.cases, "SELECT count(*) FROM members") == [(2,)]


# -- (3) the deletion of a knowledge object: busy after the erasure's first commit ----------------------------

def _knowledge_busy_once_the_cases_committed(world):
    cases = faults.Plan(world.cases)
    knowledge = faults.Plan(world.knowledge, faults.BUSY, at_statement=r"COMMIT",
                            when=lambda: cases.saw(ERASED_ROW))
    return cases, knowledge


def test_3_deleting_a_claim_busy_after_the_erasure_committed_the_case_store_says_partly_deleted(world, monkeypatch):
    client, csrf = browser(world)
    before = identifier(world)
    cases, knowledge = _knowledge_busy_once_the_cases_committed(world)
    faults.watch(monkeypatch, cases)
    faults.watch(monkeypatch, knowledge)
    answer = delete_claim(client, csrf, world.first)
    assert knowledge.raised == ["COMMIT"] and knowledge.rolled_back >= 1
    assert rows(world.cases, "SELECT title FROM cases") != [(FIRST,)]                      # erased: committed
    assert rows(world.knowledge, "SELECT text FROM claims WHERE id = ?", world.first) == [(FIRST,)]   # rolled back
    assert identifier(world) != before
    assert answer.status_code == 503
    assert PARTLY_DELETED in told(answer) and not says_nothing_changed(told(answer)), told(answer)


def test_3_the_same_deletion_repeated_finishes_it(world, monkeypatch):
    """The way the message names: the same deletion again, without a fault, deletes the claim; nothing is left
    unfinished."""
    client, csrf = browser(world)
    cases, knowledge = _knowledge_busy_once_the_cases_committed(world)
    faults.watch(monkeypatch, cases)
    faults.watch(monkeypatch, knowledge)
    assert delete_claim(client, csrf, world.first).status_code == 503
    monkeypatch.setattr(sqlite3, "connect", _real_connect)
    assert delete_claim(client, csrf, world.first).status_code == 303
    assert rows(world.knowledge, "SELECT text FROM claims WHERE id = ?", world.first) == [("",)]
    assert KnowledgeStore(context(world.root, "fall"), AUTHORITY).unfinished_deletions() == []


def test_3_a_deletion_committed_in_the_knowledge_database_with_a_later_step_busy_is_partly_done_and_repeatable(
        world, monkeypatch):
    """The text version of ``own`` is deleted and committed; the read after it (whether another text version
    still names the text file) is busy, so the file stays. The same deletion repeated finishes it (the file goes)
    and then says that the text version is deleted already."""
    knowledge = KnowledgeStore(context(world.root, "fall"), AUTHORITY)
    [version] = knowledge.text_versions_of(world.own.sha256)
    text_file = world.directory / "wissen" / "texte" / f"{version['sha256']}.txt"
    assert text_file.is_file()
    client, csrf = browser(world)
    plan = faults.Plan(world.knowledge, faults.BUSY, at_statement=r"SELECT id FROM text_versions WHERE sha256",
                       when=lambda: plan.committed >= 1 and plan.saw(r"INSERT INTO blocks"))
    faults.watch(monkeypatch, plan)
    answer = post(client, csrf, "/sperren", kind="text_version", id=str(version["id"]), claim=str(world.first),
                  reason="privacy", delete="ja", confirm="ja")
    assert plan.raised and text_file.is_file()
    assert answer.status_code == 503 and PARTLY_DELETED in told(answer), told(answer)
    monkeypatch.setattr(sqlite3, "connect", _real_connect)
    again = post(client, csrf, "/sperren", kind="text_version", id=str(version["id"]), claim=str(world.first),
                 reason="privacy", delete="ja", confirm="ja")
    assert f"Textfassung {version['id']} ist schon gelöscht" in told(again), told(again)
    assert not text_file.exists() and knowledge.unfinished_deletions() == []


# -- (4) a deletion across the original store and the knowledge database ----------------------------------------

def test_4_deleting_a_claim_whose_wording_names_an_original_busy_after_the_original_store_committed(world,
                                                                                                   monkeypatch):
    """Claim ``second`` repeats the name of the stored original ``named``: its erasure changes the index of the
    original store (``index.sqlite3``) and commits it before the knowledge database, which is then busy."""
    client, csrf = browser(world)
    originals = faults.Plan(index_path(world))
    knowledge = faults.Plan(world.knowledge, faults.BUSY, at_statement=r"COMMIT",
                            when=lambda: originals.saw(ERASED_ROW))
    faults.watch(monkeypatch, originals)
    faults.watch(monkeypatch, knowledge)
    answer = delete_claim(client, csrf, world.second)
    assert knowledge.raised == ["COMMIT"]
    assert rows(index_path(world), "SELECT count(*) FROM retrievals WHERE record_id = ?", SECOND) == [(0,)]
    assert rows(world.knowledge, "SELECT text FROM claims WHERE id = ?", world.second) == [(SECOND,)]
    assert answer.status_code == 503
    assert PARTLY_DELETED in told(answer) and not says_nothing_changed(told(answer)), told(answer)


def test_4_the_deletion_of_an_original_records_its_erasure_in_the_call(world, monkeypatch):
    """``originals delete`` is no entry point of ``sqlite_busy`` (it reports every step itself and leaves the
    deletion pending in its journal). In a call, though, what its erasure changed is recorded: the knowledge
    database busy after the case store committed the erasure is a deletion partly carried out, never
    „nichts“."""
    cases, knowledge = _knowledge_busy_once_the_cases_committed(world)
    faults.watch(monkeypatch, cases)
    faults.watch(monkeypatch, knowledge)
    ctx = context(world.root, "fall")
    purger = cli_common.operator_authority("jutta", PURGE_OPERATIONS)
    busy = faults.error_of(faults.BUSY)
    with sqlite_busy.call():
        done = delete_original(ctx, purger, world.own.retrieval_id, actor="jutta")
        recorded = sqlite_busy.message(busy)
    assert knowledge.raised and not done.complete and pending(world.root)
    assert recorded == PARTLY_DELETED


# -- (5) busy at BEGIN in step 4 of the erasure of a proof, after step 3 ------------------------------------------

def test_5_busy_at_begin_after_the_proof_was_replaced_is_uncertain(tmp_path, monkeypatch):
    from test_k2_run_proofs import AUTH, LOCAL_URL, WORDS, quoted, record, runs_of, stored
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("alpha", actor="tester", purpose="K2", protection="standard")
    WorkspaceRegistry(root).register_local_runtime(
        context(str(root), "alpha").scope.split(":", 1)[1], base_url=LOCAL_URL, runtime="ollama", model="m",
        actor="tester")
    ctx = context(str(root), "alpha")
    first, = quoted(ctx, WORDS[:1])
    kept = stored(ctx, "Ein anderer Satz ohne Bedeutung für die Löschung", "anderes.txt")
    run = record(ctx, kept.sha256, purpose=f"Prüfe {WORDS[0]}")["run"]
    real = erasure.complete_run_proofs
    monkeypatch.setattr(erasure, "complete_run_proofs", lambda *a, **k: [])   # set-up: the process stops after step 2
    delete_original(ctx, AUTH, first.retrieval_id, actor="tester")
    monkeypatch.setattr(erasure, "complete_run_proofs", real)
    proof = runs_of(ctx) / f"{run}.texte.json"
    assert WORDS[0] in proof.read_text()
    knowledge = KnowledgeStore(ctx, AUTH)
    plan = faults.watch(monkeypatch, faults.Plan(knowledge.path, faults.BUSY, at_begin=1))
    with pytest.raises(sqlite3.OperationalError) as caught:
        with sqlite_busy.call(), deletion_lock(ctx.root, exclusive=True):
            knowledge.complete_run_proofs()
    assert plan.raised == ["BEGIN IMMEDIATE"]
    assert WORDS[0] not in proof.read_text()                         # step 3 ran: the proof file is erased
    assert rows(knowledge.path, "SELECT state FROM erasure_orders") == [("planned",)]
    assert sqlite_busy.message(caught.value) == UNCERTAIN


# -- (6) busy whose context is a failed ROLLBACK -------------------------------------------------------------------

def test_6_a_transaction_busy_inside_whose_rollback_is_busy_too_is_uncertain(world, monkeypatch):
    """Inside the transaction of the assessment the database is busy, and the ``ROLLBACK`` after it fails as
    well: the error ends the request while another busy error was being handled."""
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.knowledge, faults.BUSY, in_transaction=1, rollback_too=True))
    answer = post(client, csrf, f"/aussage/{world.first}/pruefen", decision="uncertain", note="noch unklar",
                  state="2")
    assert len(plan.raised) == 2 and plan.raised[1].startswith("ROLLBACK")
    assert answer.status_code == 503
    assert UNCERTAIN in told(answer) and not says_nothing_changed(told(answer)), told(answer)


@pytest.mark.parametrize("rollback", ["succeeds", "fails"])
def test_6_a_deletion_whose_erasure_in_the_case_store_is_busy(world, monkeypatch, rollback):
    """The erasure's transaction in the case store is busy at its first change. Its ``ROLLBACK`` succeeds: the
    case store is as before, the knowledge transaction is rolled back, but the new deletion identifier is written
    (a deletion partly carried out). Its ``ROLLBACK`` fails: uncertain."""
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.cases, faults.BUSY, at_statement=ERASED_ROW,
                                                 rollback_too=rollback == "fails"))
    answer = delete_claim(client, csrf, world.first)
    assert plan.raised and rows(world.cases, "SELECT title FROM cases") == [(FIRST,)]
    assert rows(world.knowledge, "SELECT text FROM claims WHERE id = ?", world.first) == [(FIRST,)]
    assert answer.status_code == 503 and not says_nothing_changed(told(answer)), told(answer)
    assert (PARTLY_DELETED if rollback == "succeeds" else UNCERTAIN) in told(answer), told(answer)


def test_6_a_busy_error_raised_while_a_busy_error_was_handled_is_uncertain():
    with pytest.raises(sqlite3.OperationalError) as caught:
        with sqlite_busy.call():
            try:
                raise faults.error_of(faults.BUSY)
            except sqlite3.OperationalError:
                raise faults.error_of(faults.LOCKED)            # the ROLLBACK after it
    assert sqlite_busy.message(caught.value) == UNCERTAIN


# -- (7) an empty transaction is no change ------------------------------------------------------------------------

def test_7_an_empty_transaction_then_busy_says_nothing_was_stored(world, monkeypatch):
    knowledge = KnowledgeStore(context(world.root, "fall"), AUTHORITY)
    plan = faults.watch(monkeypatch, faults.Plan(world.knowledge, faults.BUSY, at_begin=2))
    with pytest.raises(sqlite3.OperationalError) as caught:
        with sqlite_busy.call():
            with knowledge._transaction() as db:
                db.execute("SELECT count(*) FROM claims").fetchall()
            knowledge.assess(world.first, decision="uncertain", note="noch unklar", actor="jutta", state=2)
    assert plan.committed == 1 and plan.raised == ["BEGIN IMMEDIATE"]
    assert sqlite_busy.message(caught.value) == NOTHING_SAVED


# -- (8) a text file written, then busy before the commit ------------------------------------------------------

def test_8_a_text_file_written_and_a_commit_busy_is_never_called_nothing(world, monkeypatch):
    texts = world.directory / "wissen" / "texte"
    before = sorted(p.name for p in texts.iterdir())
    plan = faults.watch(monkeypatch, faults.Plan(world.knowledge, faults.BUSY, at_commit=1))
    said = command(world, "text", "prepare", world.other.sha256)
    assert plan.raised == ["COMMIT"] and plan.rolled_back == 1
    assert len(sorted(p.name for p in texts.iterdir())) == len(before) + 1         # the file is written
    assert rows(world.knowledge, "SELECT count(*) FROM text_versions WHERE original_sha256 = ?",
                world.other.sha256) == [(0,)]
    assert said.error is None and not says_nothing_changed(said.text), said
    assert SAVED in said.text and said.code == cli_common.PARTIAL, said


# -- (9) a file removed, then busy -------------------------------------------------------------------------------

def test_9_a_text_file_removed_and_a_commit_busy_is_never_called_nothing(world, monkeypatch):
    """A text file no text version names (a write that stopped before its commit) is removed by ``knowledge prune
    --apply`` inside its transaction; that transaction's ``COMMIT`` is busy (it changed no row)."""
    stray = world.directory / "wissen" / "texte" / f"{'ab' * 32}.txt"
    stray.write_text("Ein Text, den keine Textfassung nennt.")
    plan = faults.watch(monkeypatch, faults.Plan(world.knowledge, faults.BUSY, at_statement=r"COMMIT",
                                                 when=lambda: not stray.exists()))
    said = command(world, "prune", "--apply")
    assert plan.raised == ["COMMIT"] and not stray.exists()
    assert said.error is None and not says_nothing_changed(said.text), said
    assert PARTLY_DELETED in said.text and said.code == cli_common.PARTIAL, said


# -- (10) a new deletion identifier, then busy ---------------------------------------------------------------------

def test_10_a_deletion_busy_right_after_its_new_deletion_identifier_is_never_called_nothing(world, monkeypatch):
    client, csrf = browser(world)
    before = identifier(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.knowledge, faults.BUSY, at_statement=r"BEGIN IMMEDIATE",
                                                 when=lambda: identifier(world) != before))
    answer = delete_claim(client, csrf, world.first)
    assert plan.raised == ["BEGIN IMMEDIATE"] and identifier(world) != before
    assert rows(world.knowledge, "SELECT text FROM claims WHERE id = ?", world.first) == [(FIRST,)]
    assert answer.status_code == 503
    assert PARTLY_DELETED in told(answer) and not says_nothing_changed(told(answer)), told(answer)


def test_10_command_line_a_deletion_partly_done_ends_with_exit_code_3(world, monkeypatch):
    before = identifier(world)
    faults.watch(monkeypatch, faults.Plan(world.knowledge, faults.BUSY, at_statement=r"BEGIN IMMEDIATE",
                                          when=lambda: identifier(world) != before))
    said = command(world, "block", "claim", str(world.first), "--reason", "privacy", "--delete")
    assert said.error is None and PARTLY_DELETED in said.text and said.code == cli_common.PARTIAL, said


# -- (11) two calls at the same time ------------------------------------------------------------------------------

def test_11_two_calls_in_two_threads_each_get_their_own_state(world):
    """One thread stores an original and then meets a busy database; the other, at the same moment, meets a
    busy database before it changed anything. Neither counts for the other."""
    stored, told_by = threading.Event(), {}

    def changing():
        try:
            with sqlite_busy.call():
                put(world.root, "Ein Text des ersten Aufrufs.", "erster.txt")
                stored.set()
                assert other_done.wait(10)
                raise faults.error_of(faults.BUSY)
        except sqlite3.OperationalError as error:
            told_by["changing"] = sqlite_busy.message(error)

    def idle():
        try:
            with sqlite_busy.call():
                assert stored.wait(10)
                raise faults.error_of(faults.BUSY)
        except sqlite3.OperationalError as error:
            told_by["idle"] = sqlite_busy.message(error)
        finally:
            other_done.set()

    other_done = threading.Event()
    threads = [threading.Thread(target=changing), threading.Thread(target=idle)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    assert told_by == {"changing": SAVED, "idle": NOTHING_SAVED}


def test_11_a_job_a_request_starts_records_for_itself_not_for_the_request(world, monkeypatch):
    """The upload starts the job of the text version in a thread of its own; what the job stores is not counted
    for the request: busy before the request stored anything, the request says „nichts gespeichert“."""
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.cases, faults.BUSY, at_statement=r"SELECT"))
    answer = upload(client, csrf)                  # the case is read first: busy before anything is stored
    assert plan.raised and NOTHING_SAVED in told(answer), told(answer)


# -- (12) recording that fails is no new error ---------------------------------------------------------------------

class _Broken:
    """A record that cannot be reached: every access fails."""

    def get(self, *_):
        raise RuntimeError("no record")

    def set(self, *_):
        raise RuntimeError("no record")


def test_12_recording_that_fails_raises_nothing_and_changes_no_result(world, monkeypatch):
    monkeypatch.setattr(sqlite_busy, "_CALL", _Broken())
    ctx = context(world.root, "fall")
    knowledge = KnowledgeStore(ctx, AUTHORITY)
    claim = knowledge.add_claim("Eine neue Aussage.", kind="hypothese", rendering="sinngemaess", actor="jutta")
    retrieval = put(world.root, "Ein weiterer Text.", "weiter.txt")
    member = CaseStore(ctx).add("c1", retrieval.sha256, role="hint", label="Weiter", authority=AUTHORITY,
                                actor="jutta", found_by=FoundBy.of("manual"))
    version = knowledge.prepare_text(retrieval.sha256, actor="jutta")
    deleted = knowledge.block("claim", world.first, reason="privacy", actor="jutta", delete=True)
    assert rows(world.knowledge, "SELECT text FROM claims WHERE id = ?", claim) == [("Eine neue Aussage.",)]
    assert member.sha256 == retrieval.sha256 and version["id"] and deleted["mode"] == "deleted"
    assert rows(world.knowledge, "SELECT text FROM claims WHERE id = ?", world.first) == [("",)]
    assert rows(world.cases, "SELECT title FROM cases") != [(FIRST,)]


def test_12_outside_any_call_nothing_is_recorded_and_nothing_fails(world):
    retrieval = put(world.root, "Ein Text ohne Aufruf.", "ohne.txt")
    assert KnowledgeStore(context(world.root, "fall"), AUTHORITY).prepare_text(retrieval.sha256, actor="jutta")
    assert sqlite_busy.message(faults.error_of(faults.BUSY)) == UNCERTAIN


# -- (13) a call that ends without an error ------------------------------------------------------------------------

def test_13_a_complete_call_is_completed(world):
    ctx = context(world.root, "fall")
    with sqlite_busy.call() as record:
        done = import_original(ctx, AUTHORITY, content=b"Ein vollstaendig gespeicherter Text.", name="voll.txt",
                               imported_by="test")
        CaseStore(ctx).add("c1", done.retrieval.sha256, role="source", label="Voll", authority=AUTHORITY,
                           actor="jutta", found_by=FoundBy.of("manual"))
    assert getattr(record, "state", None) == "done"
    assert getattr(sqlite_busy, "MESSAGES", {}).get("done") == COMPLETED


def test_13_redaktion_a_complete_upload_with_a_case_answers_as_before(world):
    client, csrf = browser(world)
    answer = upload(client, csrf)
    assert answer.status_code == 303 and "/quellen/auftrag/" in answer.headers["location"]
    assert rows(world.cases, "SELECT count(*) FROM members") == [(2,)]


# -- derived state is not counted (guards) --------------------------------------------------------------------------

def test_derived_a_new_schema_then_busy_is_no_change(tmp_path, monkeypatch):
    """A workspace without a knowledge database: the first transaction creates its schema (derived); the
    transaction of the topic is busy at its begin."""
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("leer", actor="jutta", purpose="test", protection="standard")
    path = context(root, "leer").directory / "wissen.sqlite3"
    assert not path.exists()
    plan = faults.watch(monkeypatch, faults.Plan(path, faults.BUSY, at_begin=2))
    with pytest.raises(sqlite3.OperationalError) as caught:
        with sqlite_busy.call():
            KnowledgeStore(context(root, "leer"), AUTHORITY).add_topic("depot", title="Depot", actor="jutta")
    assert plan.committed == 1 and path.exists()
    assert sqlite_busy.message(caught.value) == NOTHING_SAVED


def test_derived_the_claim_index_then_busy_is_no_change(world, monkeypatch):
    knowledge = KnowledgeStore(context(world.root, "fall"), AUTHORITY)
    plan = faults.watch(monkeypatch, faults.Plan(world.knowledge, faults.BUSY, at_begin=1))
    with pytest.raises(sqlite3.OperationalError) as caught:
        with sqlite_busy.call():
            knowledge.rebuild_claim_index()
            knowledge.assess(world.first, decision="uncertain", note="noch unklar", actor="jutta", state=2)
    assert plan.raised and context(world.root, "fall").claim_index().meta() is not None
    assert sqlite_busy.message(caught.value) == NOTHING_SAVED


def test_derived_the_search_index_then_busy_is_no_change(world, monkeypatch):
    ctx = context(world.root, "fall")
    plan = faults.watch(monkeypatch, faults.Plan(world.knowledge, faults.BUSY, at_begin=1))
    with pytest.raises(sqlite3.OperationalError) as caught:
        with sqlite_busy.call():
            outcome = service.process(ctx, world.other.retrieval_id, authority=AUTHORITY,
                                      extraction=ExtractionConfig(), chunking=ChunkConfig())
            KnowledgeStore(ctx, AUTHORITY).assess(world.first, decision="uncertain", note="noch unklar",
                                                  actor="jutta", state=2)
    assert plan.raised and outcome.status in ("indexed", "partial")
    assert sqlite_busy.message(caught.value) == NOTHING_SAVED


# -- the sentences and the exit codes --------------------------------------------------------------------------------

def test_the_five_states_have_their_fixed_german_sentences():
    assert getattr(sqlite_busy, "MESSAGES", None) == {"nothing": NOTHING_SAVED, "saved": SAVED,
                                                      "partly_deleted": PARTLY_DELETED, "unknown": UNCERTAIN,
                                                      "done": COMPLETED}


def test_a_deletion_that_finished_is_no_longer_partly_done(world, monkeypatch):
    """After the deletion has finished every step, a busy database later in the same call is no partial deletion
    (the deletion is complete): stored, a later step failed."""
    knowledge = KnowledgeStore(context(world.root, "fall"), AUTHORITY)
    with pytest.raises(sqlite3.OperationalError) as caught:
        with sqlite_busy.call():
            knowledge.block("claim", world.first, reason="privacy", actor="jutta", delete=True)
            raise faults.error_of(faults.BUSY)
    assert sqlite_busy.message(caught.value) == SAVED
