"""K3a (#198 section 4.11, acceptance test T9, finding B-09): what a person is told when the knowledge database
is busy, by the moment the failure comes. Red on the starting point ``e65bf29``.

Today ``sqlite3.OperationalError: database is locked`` is caught by no entry point: the Redaktion answers with
HTTP 500 without a text, the page of a background job likewise, the command line ends in a traceback. K3a
changes no lock, no time limit and no transaction; it only says what happened, and what it says depends on what
the call had stored by then:

- (a) before the call's write transaction begins (at ``BEGIN IMMEDIATE`` or at a read before it): nothing was
  stored, and the message says so;
- (b) inside a write transaction, no transaction of the call committed before: that transaction is rolled back,
  the message is the one of (a);
- (b2) inside the second transaction of a call whose first one is committed: the first stays, the second is
  rolled back, and the message says that something **was** stored, never „nichts gespeichert“;
- (c) in a later step after a successful ``COMMIT``: the same message as (b2);
- (d) every other database error (damaged, read-only, I/O, full) is no „belegt“.

Busy is ``SQLITE_BUSY`` or ``SQLITE_LOCKED`` by the primary result code (``sqlite_errorcode & 0xFF``), so the
extended codes count too. Each case for the three entry points: the Redaktion (``_guarded``), the page of a
background job (``job_page``) and the command line. The wording of the messages is the one of section 4.11.

(a) and (b) are also shown with a **real** lock held by another connection (the wait for it shortened in the
test, the stores' five seconds unchanged); every other moment is reached with ``k3a_faults``, which raises what
SQLite raises at a counted place and replaces nothing of the code under test.

Every test marked ``not_yet`` fails today at its assertion about what the person is told (never at an import or
in the set-up); the mark goes with the commit that makes the test pass. The tests of (d) pass already: no other
error is called „belegt“ today, and K3a must keep it so.

**Open:** the case „unbekannt, ob ein ``COMMIT`` erfolgt ist“ of section 4.11 („Ergebnis ungewiss“) has no test
yet. It stands at the end of this file as a skipped test („Open proofs“) and is written before the messages are
built."""

import contextlib
import html
import io
import re
import shutil
import sqlite3
import time
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from open_intelligence import cli_common
from open_intelligence.cli_common import context
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion.app import Config, create_app
import k3a_faults as faults
from test_knowledge import AUTHORITY, QUOTE, STATEMENT, put

not_yet = pytest.mark.xfail(strict=True, reason="K3a: this guarantee does not hold yet")

TOKEN = "t" * 43
BASE = "http://127.0.0.1:8123"
# The messages of #198 section 4.11.
NOTHING_SAVED = "Der Speicher ist gerade belegt; nichts wurde gespeichert, bitte erneut versuchen"
SAVED = ("Gespeichert; ein Folgeschritt konnte nicht ausgeführt werden (Speicher belegt). Bitte den Stand prüfen "
         "und den Folgeschritt erneut auslösen")
BUSY_CODES = [faults.BUSY, faults.LOCKED, faults.BUSY_SNAPSHOT, faults.BUSY_TIMEOUT, faults.LOCKED_SHAREDCACHE]
OTHER_CODES = [faults.CORRUPT, faults.READONLY, faults.IOERR, faults.FULL]
_real_connect = sqlite3.connect


def _name(fault) -> str:
    return fault[1]


# -- the store of every test ------------------------------------------------------------------------

@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    """Built once and copied for every test: the workspace ``fall`` with two claims, ``first`` with a quote
    from an original of the workspace, ``second`` with a quote from an original of the public area, and the
    article ``a`` that cites both."""
    root = tmp_path_factory.mktemp("k3a-belegt") / "store"
    WorkspaceRegistry(root).create("fall", actor="jutta", purpose="test", protection="standard")
    own = put(root, STATEMENT, "stellungnahme.txt")
    public = put(root, "Amtlich: " + STATEMENT, "amtlich.txt", None)
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    first = knowledge.add_claim("Der Verband fordert einen Kostendeckel.", kind="quellenaussage",
                                rendering="sinngemaess", actor="jutta")
    knowledge.add_quote(first, sha256=own.sha256, quote=QUOTE, actor="jutta")
    second = knowledge.add_claim("Der Verband will die Positivliste erweitern.", kind="quellenaussage",
                                 rendering="sinngemaess", actor="jutta")
    knowledge.add_quote(second, sha256=public.sha256, quote="Positivliste um Aktienfonds", actor="jutta")
    articles = Articles(knowledge)
    articles.create("a", title="A", actor="jutta")
    articles.save("a", f"# A\n\nErstens [[A{first}]]. {{: .quellenaussage}}\n\n"
                       f"Zweitens [[A{second}]]. {{: .quellenaussage}}\n", actor="jutta")
    return SimpleNamespace(root=root, first=first, second=second, own=own, public=public)


@pytest.fixture
def world(tmp_path, prepared):
    root = tmp_path / "store"
    shutil.copytree(prepared.root, root)
    return SimpleNamespace(root=root, path=context(root, "fall").directory / "wissen.sqlite3", first=prepared.first,
                           second=prepared.second, own=prepared.own, public=prepared.public,
                           exports=tmp_path / "exporte")


def two_transactions_to_sweep(world) -> None:
    """After this, bringing the evidence of both claims up to date (``_sweep``, before every read of several
    claims) takes two write transactions: the original of ``first`` is gone (its evidence is withdrawn: the
    first transaction), and the public area has blocked the text of the original of ``second`` (its claim gets
    a new evidence state: the second transaction, ``_sweep_blocks``)."""
    context(world.root, "fall").originals().delete(world.own.retrieval_id, authority=AUTHORITY)
    public = KnowledgeStore(context(world.root, None), AUTHORITY)
    version = public.prepare_text(world.public.sha256, actor="jutta")
    public.block("text_version", version["id"], reason="privacy", actor="jutta")


def rows(world, sql: str, *parameters) -> list[tuple]:
    """Read the knowledge database as it is, without anything the knowledge store does before a read."""
    db = _real_connect(f"file:{world.path}?mode=ro", uri=True)
    try:
        return [tuple(row) for row in db.execute(sql, parameters)]
    finally:
        db.close()


@contextlib.contextmanager
def writing_elsewhere(world):
    """Another connection holds the write lock of the knowledge database (a second writer)."""
    holder = _real_connect(world.path, isolation_level=None)
    try:
        holder.execute("BEGIN IMMEDIATE")
        yield
    finally:
        holder.execute("ROLLBACK")
        holder.close()


@contextlib.contextmanager
def reading_elsewhere(world):
    """Another connection reads the knowledge database and has not finished: a writer gets the write lock and
    may change, but its ``COMMIT`` cannot take the database for itself."""
    holder = _real_connect(world.path, isolation_level=None)
    try:
        holder.execute("BEGIN")
        holder.execute("SELECT count(*) FROM claims").fetchall()
        yield
    finally:
        holder.execute("ROLLBACK")
        holder.close()


# -- the three entry points -------------------------------------------------------------------------

def browser(world):
    """The Redaktion of the workspace, logged in. A failure no handler catches is the answer HTTP 500, as a
    browser gets it, not an exception in the test."""
    app = create_app(Config(str(world.root), "fall", "jutta", TOKEN, export_dir=str(world.exports)))
    client = TestClient(app, base_url=BASE, follow_redirects=False, raise_server_exceptions=False)
    assert client.get(f"/?token={TOKEN}").status_code == 303
    return client, app.state.config.csrf


def post(client, csrf: str, path: str, **fields):
    return client.post(path, data={"csrf": csrf, **fields}, headers={"Origin": BASE})


def told(response) -> str:
    """What a page says to the person: its text without markup, white space collapsed, with the HTTP status."""
    text = re.sub(r"<(style|head)\b.*?</\1>", " ", response.text, flags=re.S)
    return f"[{response.status_code}] " + " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def job_page(client, started, wait: float = 20.0):
    """The page of a started background job once the job has ended, as the self-refreshing page shows it."""
    assert started.status_code == 303 and "/auftrag/" in started.headers["location"], told(started)
    deadline = time.monotonic() + wait
    while True:
        page = client.get(started.headers["location"])
        if 'http-equiv="refresh"' not in page.text:
            return page
        assert time.monotonic() < deadline, "the job did not end"
        time.sleep(0.02)


def command(world, *arguments):
    """``open-intelligence knowledge …`` in the workspace: exit code, everything it wrote, and the database
    error it ended with if it caught none (what the shell shows as a traceback)."""
    out, err, code, error = io.StringIO(), io.StringIO(), None, None
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = knowledge_cli.main([*arguments, "--actor", "jutta", "--store", str(world.root),
                                       "--workspace", "fall"])
    except sqlite3.Error as raised:
        error = raised
    return SimpleNamespace(code=code, text=" ".join((out.getvalue() + err.getvalue()).split()), error=error)


def assess(world, claim: int):
    return command(world, "assess", str(claim), "--decision", "uncertain", "--note", "noch unklar", "--state", "2")


def assessments(world) -> list[tuple]:
    return rows(world, "SELECT claim, decision FROM assessments")


def says_nothing_saved(text: str) -> bool:
    return "nichts wurde gespeichert" in text or "nichts gespeichert" in text


# -- (a) before the write transaction begins ----------------------------------------------------------

@not_yet
def test_t9a_redaktion_a_second_writer_holds_the_lock_and_the_form_says_nothing_was_stored(world, monkeypatch):
    plan = faults.watch(monkeypatch, faults.Plan(world.path, wait=0.05))
    client, csrf = browser(world)
    with writing_elsewhere(world):
        answer = post(client, csrf, f"/aussage/{world.first}/pruefen", decision="uncertain", note="noch unklar",
                      state="2")
    assert plan.begun == 0 and assessments(world) == []       # the transaction never began: holds today
    assert NOTHING_SAVED in told(answer), told(answer)


@not_yet
def test_t9a_redaktion_a_page_that_cannot_read_says_nothing_was_stored(world, monkeypatch):
    """Busy at a read, in a request that stores nothing at all (the page of a claim)."""
    client, _ = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, after_commit=0))
    answer = client.get(f"/aussage/{world.first}")
    assert plan.raised and plan.begun == 0
    assert NOTHING_SAVED in told(answer), told(answer)


@not_yet
def test_t9a_job_whose_first_transaction_cannot_begin_says_nothing_was_stored(world, monkeypatch):
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, at_begin=1))
    page = job_page(client, post(client, csrf, "/artikel/a/vorpruefung", purpose="Weitergabe", basis_version="1"))
    assert plan.raised and plan.committed == 0 and rows(world, "SELECT id FROM verifications") == []
    assert NOTHING_SAVED in told(page), told(page)


@not_yet
def test_t9a_command_line_a_second_writer_holds_the_lock_and_the_command_says_nothing_was_stored(world, monkeypatch):
    plan = faults.watch(monkeypatch, faults.Plan(world.path, wait=0.05))
    with writing_elsewhere(world):
        said = assess(world, world.first)
    assert plan.begun == 0 and assessments(world) == []
    assert said.error is None, f"the command ended in a traceback: {said.error!r}"
    assert NOTHING_SAVED in said.text and said.code != cli_common.OK, said


@not_yet
def test_t9a_command_line_a_command_that_cannot_read_says_nothing_was_stored(world, monkeypatch):
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, after_commit=0))
    said = command(world, "claim", "list")
    assert plan.raised and plan.begun == 0
    assert said.error is None, f"the command ended in a traceback: {said.error!r}"
    assert NOTHING_SAVED in said.text and said.code != cli_common.OK, said


# -- (b) inside the write transaction, nothing committed before ---------------------------------------

@not_yet
def test_t9b_redaktion_a_commit_that_fails_leaves_the_state_before_the_transaction(world, monkeypatch):
    """A real one: a reader that has not finished keeps the ``COMMIT`` from taking the database."""
    plan = faults.watch(monkeypatch, faults.Plan(world.path, wait=0.05))
    client, csrf = browser(world)
    with reading_elsewhere(world):
        answer = post(client, csrf, f"/aussage/{world.first}/pruefen", decision="uncertain", note="noch unklar",
                      state="2")
    # the transaction began, did not commit and was rolled back: holds today
    assert (plan.begun, plan.committed, plan.rolled_back) == (1, 0, 1) and assessments(world) == []
    assert NOTHING_SAVED in told(answer), told(answer)


@not_yet
def test_t9b_job_whose_first_transaction_fails_inside_says_nothing_was_stored(world, monkeypatch):
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, in_transaction=1))
    page = job_page(client, post(client, csrf, "/artikel/a/vorpruefung", purpose="Weitergabe", basis_version="1"))
    assert plan.raised and (plan.committed, plan.rolled_back) == (0, 1)
    assert rows(world, "SELECT id FROM verifications") == []
    assert NOTHING_SAVED in told(page), told(page)


@not_yet
def test_t9b_command_line_a_commit_that_fails_leaves_the_state_before_the_transaction(world, monkeypatch):
    plan = faults.watch(monkeypatch, faults.Plan(world.path, wait=0.05))
    with reading_elsewhere(world):
        said = assess(world, world.first)
    assert (plan.begun, plan.committed, plan.rolled_back) == (1, 0, 1) and assessments(world) == []
    assert said.error is None, f"the command ended in a traceback: {said.error!r}"
    assert NOTHING_SAVED in said.text and said.code != cli_common.OK, said


# -- (b2) the first transaction of the call is committed, the second fails inside ---------------------

def _first_kept_second_undone(world, plan) -> bool:
    """The withdrawal of the first transaction is stored, the new evidence state of the second is not."""
    return (plan.raised and (plan.committed, plan.rolled_back) == (1, 1)
            and len(rows(world, "SELECT evidence FROM invalidations")) == 1
            and rows(world, "SELECT count(*) FROM evidence_states WHERE claim = ?", world.second) == [(2,)])


@not_yet
@pytest.mark.parametrize("fault", [faults.BUSY_SNAPSHOT, faults.LOCKED_SHAREDCACHE], ids=_name)
def test_t9b2_redaktion_what_the_first_transaction_stored_is_never_called_nothing(world, monkeypatch, fault):
    """The list of cases brings the evidence of every claim up to date first; here that takes two transactions
    (``two_transactions_to_sweep``), and the second fails inside, with an extended result code."""
    two_transactions_to_sweep(world)
    client, _ = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, in_transaction=2))
    answer = client.get("/faelle")
    assert _first_kept_second_undone(world, plan)             # holds today
    assert SAVED in told(answer) and not says_nothing_saved(told(answer)), told(answer)


@not_yet
@pytest.mark.parametrize("fault", [faults.BUSY_SNAPSHOT, faults.LOCKED_SHAREDCACHE], ids=_name)
def test_t9b2_job_what_the_first_transaction_stored_is_never_called_nothing(world, monkeypatch, fault):
    """The preflight records the check of each cited claim in a transaction of its own: the checks of the first
    claim are stored, the transaction for the second fails inside."""
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, in_transaction=2))
    page = job_page(client, post(client, csrf, "/artikel/a/vorpruefung", purpose="Weitergabe", basis_version="1"))
    assert plan.raised and (plan.committed, plan.rolled_back) == (1, 1)
    assert len(rows(world, "SELECT id FROM verifications")) == 1
    assert SAVED in told(page) and not says_nothing_saved(told(page)), told(page)


@not_yet
@pytest.mark.parametrize("fault", [faults.BUSY_SNAPSHOT, faults.LOCKED_SHAREDCACHE], ids=_name)
def test_t9b2_command_line_what_the_first_transaction_stored_is_never_called_nothing(world, monkeypatch, fault):
    two_transactions_to_sweep(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, in_transaction=2))
    said = command(world, "claim", "list")
    assert _first_kept_second_undone(world, plan)
    assert said.error is None, f"the command ended in a traceback: {said.error!r}"
    assert SAVED in said.text and not says_nothing_saved(said.text), said


# -- (c) a later step after a successful COMMIT ---------------------------------------------------------

@not_yet
def test_t9c_redaktion_a_step_after_the_commit_fails_and_the_result_is_reported_as_stored(world, monkeypatch):
    """The status of an article version is stored; reading the version again for the answer fails."""
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, after_commit=1))
    answer = post(client, csrf, "/artikel/a/status", to="in_review", basis_version="1")
    assert plan.raised and plan.committed == 1
    assert rows(world, "SELECT status FROM article_events") == [("in_review",)]          # stored: holds today
    assert SAVED in told(answer) and not says_nothing_saved(told(answer)), told(answer)


@not_yet
def test_t9c_redaktion_the_second_transaction_cannot_begin_and_the_first_is_reported_as_stored(world, monkeypatch):
    two_transactions_to_sweep(world)
    client, _ = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, at_begin=2))
    answer = client.get("/faelle")
    assert plan.raised and (plan.committed, plan.rolled_back) == (1, 0)
    assert len(rows(world, "SELECT evidence FROM invalidations")) == 1
    assert SAVED in told(answer) and not says_nothing_saved(told(answer)), told(answer)


@not_yet
def test_t9c_job_a_step_after_the_first_commit_fails_and_the_result_is_reported_as_stored(world, monkeypatch):
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, at_begin=2))
    page = job_page(client, post(client, csrf, "/artikel/a/vorpruefung", purpose="Weitergabe", basis_version="1"))
    assert plan.raised and (plan.committed, plan.rolled_back) == (1, 0)
    assert len(rows(world, "SELECT id FROM verifications")) == 1
    assert SAVED in told(page) and not says_nothing_saved(told(page)), told(page)


@not_yet
def test_t9c_command_line_a_step_after_the_commit_fails_and_the_result_is_reported_as_stored(world, monkeypatch):
    """The assessment is stored; reading the claim's status for the answer fails."""
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, after_commit=1))
    said = assess(world, world.first)
    assert plan.raised and plan.committed == 1 and assessments(world) == [(world.first, "uncertain")]
    assert said.error is None, f"the command ended in a traceback: {said.error!r}"
    assert SAVED in said.text and not says_nothing_saved(said.text), said


# -- busy by the primary result code: the extended codes too ------------------------------------------

@not_yet
@pytest.mark.parametrize("fault", BUSY_CODES, ids=_name)
def test_t9_redaktion_every_busy_or_locked_code_is_reported_as_busy(world, monkeypatch, fault):
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, at_begin=1))
    answer = post(client, csrf, f"/aussage/{world.first}/pruefen", decision="uncertain", note="noch unklar",
                  state="2")
    assert plan.raised and assessments(world) == []
    assert NOTHING_SAVED in told(answer), told(answer)


@not_yet
@pytest.mark.parametrize("fault", BUSY_CODES, ids=_name)
def test_t9_job_every_busy_or_locked_code_is_reported_as_busy(world, monkeypatch, fault):
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, at_begin=1))
    page = job_page(client, post(client, csrf, "/artikel/a/vorpruefung", purpose="Weitergabe", basis_version="1"))
    assert plan.raised and rows(world, "SELECT id FROM verifications") == []
    assert NOTHING_SAVED in told(page), told(page)


@not_yet
@pytest.mark.parametrize("fault", BUSY_CODES, ids=_name)
def test_t9_command_line_every_busy_or_locked_code_is_reported_as_busy(world, monkeypatch, fault):
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, at_begin=1))
    said = assess(world, world.first)
    assert plan.raised and assessments(world) == []
    assert said.error is None, f"the command ended in a traceback: {said.error!r}"
    assert NOTHING_SAVED in said.text, said


# -- (d) every other database error is no „belegt“ (holds today; K3a must keep it) ---------------------

def _calls_it_busy(text: str) -> bool:
    return "belegt" in text.lower()


@pytest.mark.parametrize("fault", OTHER_CODES, ids=_name)
def test_t9d_redaktion_another_database_error_is_not_reported_as_busy(world, monkeypatch, fault):
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, at_begin=1))
    answer = post(client, csrf, f"/aussage/{world.first}/pruefen", decision="uncertain", note="noch unklar",
                  state="2")
    assert plan.raised and assessments(world) == []
    assert answer.status_code >= 400 and not _calls_it_busy(told(answer)), told(answer)


@pytest.mark.parametrize("fault", OTHER_CODES, ids=_name)
def test_t9d_job_another_database_error_is_not_reported_as_busy(world, monkeypatch, fault):
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, at_begin=1))
    page = job_page(client, post(client, csrf, "/artikel/a/vorpruefung", purpose="Weitergabe", basis_version="1"))
    assert plan.raised and rows(world, "SELECT id FROM verifications") == []
    assert page.status_code >= 400 and not _calls_it_busy(told(page)), told(page)


@pytest.mark.parametrize("fault", OTHER_CODES, ids=_name)
def test_t9d_command_line_another_database_error_is_not_reported_as_busy(world, monkeypatch, fault):
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, at_begin=1))
    said = assess(world, world.first)
    assert plan.raised and assessments(world) == []
    assert said.code != cli_common.OK and not _calls_it_busy(said.text), said


@pytest.mark.parametrize("fault", OTHER_CODES, ids=_name)
def test_t9d_another_database_error_after_a_commit_is_not_reported_as_busy_either(world, monkeypatch, fault):
    """Also not as „Gespeichert; … (Speicher belegt)“: the message of (c) is for a busy database only."""
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, after_commit=1))
    answer = post(client, csrf, "/artikel/a/status", to="in_review", basis_version="1")
    assert plan.raised and rows(world, "SELECT status FROM article_events") == [("in_review",)]
    assert answer.status_code >= 400 and not _calls_it_busy(told(answer)), told(answer)


# == Open proofs ============================================================================================
# Acceptance tests of #198 that are **not written yet**. Each stands here as a skipped test so that every run of
# the suite names it; it is written, red first, before the part of K3a it guards is built, and the skip goes
# with it. A skipped test proves nothing.

def open_proof(what: str, before: str):
    return pytest.mark.skip(reason=f"K3a, Nachweis offen ({what}); zu schreiben vor: {before}")


@open_proof("T9, 4.11 (d): Ergebnis ungewiss", "Meldungen bei belegter Datenbank (4.11, Arbeitspaket 2)")
def test_t9_open_a_result_that_is_uncertain_is_reported_as_uncertain():
    """When it is not known whether a ``COMMIT`` took place (the failure comes from the ``COMMIT`` itself, or\n    the entry point cannot tell), the message is „Ergebnis ungewiss; bitte den Stand prüfen“, never „nichts\n    gespeichert“ and never „gespeichert“. For the Redaktion, the page of a job and the command line."""
    raise NotImplementedError
