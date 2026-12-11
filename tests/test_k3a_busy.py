"""K3a (#198 section 4.11, acceptance test T9, finding B-09): what a person is told when the knowledge database
is busy, by the moment the failure comes.

Before K3a ``sqlite3.OperationalError: database is locked`` was caught by no entry point: the Redaktion answered
with HTTP 500 without a text, the page of a background job likewise, the command line ended in a traceback. K3a
changes no lock, no time limit and no transaction; it only says what happened, and what it says depends on what
the call had stored by then:

- (a) before the call's write transaction begins (at ``BEGIN IMMEDIATE`` or at a read before it): nothing was
  stored, and the message says so;
- (b) inside a write transaction, no transaction of the call committed before: that transaction is rolled back,
  the message is the one of (a);
- (b2) inside the second transaction of a call whose first one is committed: the first stays, the second is
  rolled back, and the message says that something **was** stored, never „nichts gespeichert“;
- (c) in a later step after a successful ``COMMIT``: the same message as (b2);
- (d) every other database error (damaged, read-only, I/O, full) is no „belegt“;
- not known whether a ``COMMIT`` took place (section 4.11 (d)): „Ergebnis ungewiss; bitte den Stand prüfen“,
  with no word about what is stored. Reached here as the issue's other cases leave it: the ``COMMIT`` fails
  **and** the ``ROLLBACK`` after it fails too, so the call has no answer about its transaction. (A ``COMMIT``
  that fails while the ``ROLLBACK`` succeeds is (b): the transaction is known to be undone.)

Busy is ``sqlite3.OperationalError`` with ``SQLITE_BUSY`` or ``SQLITE_LOCKED`` as primary result code
(``sqlite_errorcode & 0xFF``), so the extended codes count too, and the wording of an error never does. Each
case for the three entry points: the Redaktion (``_guarded``), the page of a background job (``job_page``) and
the command line. The wording of the messages is the one of section 4.11.

(a) and (b) are also shown with a **real** lock held by another connection (the wait for it shortened in the
test, the stores' five seconds unchanged); every other moment is reached with ``k3a_faults``, which raises what
SQLite raises at a counted place and replaces nothing of the code under test.

Every test here but those of (d) failed on the starting point at its assertion about what the person is told
(never at an import or in the set-up). The tests of (d) are guards: no other error was called „belegt“ before,
and K3a keeps it so."""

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
from open_intelligence.data import sqlite_busy
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion.app import Config, create_app
import k3a_faults as faults
from test_knowledge import AUTHORITY, QUOTE, STATEMENT, put

TOKEN = "t" * 43
BASE = "http://127.0.0.1:8123"
# The messages of #198 section 4.11.
NOTHING_SAVED = "Der Speicher ist gerade belegt; nichts wurde gespeichert, bitte erneut versuchen"
SAVED = ("Gespeichert; ein Folgeschritt konnte nicht ausgeführt werden (Speicher belegt). Bitte den Stand prüfen "
         "und den Folgeschritt erneut auslösen")
BUSY_CODES = [faults.BUSY, faults.LOCKED, faults.BUSY_SNAPSHOT, faults.BUSY_TIMEOUT, faults.LOCKED_SHAREDCACHE]
UNCERTAIN = "Ergebnis ungewiss; bitte den Stand prüfen"
OTHER_CODES = [faults.CORRUPT, faults.READONLY, faults.IOERR, faults.FULL, faults.ERROR_WORDED_AS_LOCKED]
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

def test_t9a_redaktion_a_second_writer_holds_the_lock_and_the_form_says_nothing_was_stored(world, monkeypatch):
    plan = faults.watch(monkeypatch, faults.Plan(world.path, wait=0.05))
    client, csrf = browser(world)
    with writing_elsewhere(world):
        answer = post(client, csrf, f"/aussage/{world.first}/pruefen", decision="uncertain", note="noch unklar",
                      state="2")
    assert plan.begun == 0 and assessments(world) == []       # the transaction never began
    assert NOTHING_SAVED in told(answer), told(answer)


def test_t9a_redaktion_a_page_that_cannot_read_says_nothing_was_stored(world, monkeypatch):
    """Busy at a read, in a request that stores nothing at all (the page of a claim)."""
    client, _ = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, after_commit=0))
    answer = client.get(f"/aussage/{world.first}")
    assert plan.raised and plan.begun == 0
    assert NOTHING_SAVED in told(answer), told(answer)


def test_t9a_job_whose_first_transaction_cannot_begin_says_nothing_was_stored(world, monkeypatch):
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, at_begin=1))
    page = job_page(client, post(client, csrf, "/artikel/a/vorpruefung", purpose="Weitergabe", basis_version="1"))
    assert plan.raised and plan.committed == 0 and rows(world, "SELECT id FROM verifications") == []
    assert NOTHING_SAVED in told(page), told(page)


def test_t9a_command_line_a_second_writer_holds_the_lock_and_the_command_says_nothing_was_stored(world, monkeypatch):
    plan = faults.watch(monkeypatch, faults.Plan(world.path, wait=0.05))
    with writing_elsewhere(world):
        said = assess(world, world.first)
    assert plan.begun == 0 and assessments(world) == []
    assert said.error is None, f"the command ended in a traceback: {said.error!r}"
    assert NOTHING_SAVED in said.text and said.code != cli_common.OK, said


def test_t9a_command_line_a_command_that_cannot_read_says_nothing_was_stored(world, monkeypatch):
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, after_commit=0))
    said = command(world, "claim", "list")
    assert plan.raised and plan.begun == 0
    assert said.error is None, f"the command ended in a traceback: {said.error!r}"
    assert NOTHING_SAVED in said.text and said.code != cli_common.OK, said


# -- (b) inside the write transaction, nothing committed before ---------------------------------------

def test_t9b_redaktion_a_commit_that_fails_leaves_the_state_before_the_transaction(world, monkeypatch):
    """A real one: a reader that has not finished keeps the ``COMMIT`` from taking the database."""
    plan = faults.watch(monkeypatch, faults.Plan(world.path, wait=0.05))
    client, csrf = browser(world)
    with reading_elsewhere(world):
        answer = post(client, csrf, f"/aussage/{world.first}/pruefen", decision="uncertain", note="noch unklar",
                      state="2")
    # the transaction began, did not commit and was rolled back: held before K3a too
    assert (plan.begun, plan.committed, plan.rolled_back) == (1, 0, 1) and assessments(world) == []
    assert NOTHING_SAVED in told(answer), told(answer)


def test_t9b_job_whose_first_transaction_fails_inside_says_nothing_was_stored(world, monkeypatch):
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, in_transaction=1))
    page = job_page(client, post(client, csrf, "/artikel/a/vorpruefung", purpose="Weitergabe", basis_version="1"))
    assert plan.raised and (plan.committed, plan.rolled_back) == (0, 1)
    assert rows(world, "SELECT id FROM verifications") == []
    assert NOTHING_SAVED in told(page), told(page)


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


@pytest.mark.parametrize("fault", [faults.BUSY_SNAPSHOT, faults.LOCKED_SHAREDCACHE], ids=_name)
def test_t9b2_redaktion_what_the_first_transaction_stored_is_never_called_nothing(world, monkeypatch, fault):
    """The review list brings the evidence of every claim up to date first; here that takes two transactions
    (``two_transactions_to_sweep``), and the second fails inside, with an extended result code."""
    two_transactions_to_sweep(world)
    client, _ = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, in_transaction=2))
    answer = client.get("/pruefungen")
    assert _first_kept_second_undone(world, plan)             # held before K3a too
    assert SAVED in told(answer) and not says_nothing_saved(told(answer)), told(answer)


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


@pytest.mark.parametrize("fault", [faults.BUSY_SNAPSHOT, faults.LOCKED_SHAREDCACHE], ids=_name)
def test_t9b2_command_line_what_the_first_transaction_stored_is_never_called_nothing(world, monkeypatch, fault):
    two_transactions_to_sweep(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, in_transaction=2))
    said = command(world, "claim", "list")
    assert _first_kept_second_undone(world, plan)
    assert said.error is None, f"the command ended in a traceback: {said.error!r}"
    assert SAVED in said.text and not says_nothing_saved(said.text), said


# -- (c) a later step after a successful COMMIT ---------------------------------------------------------

def test_t9c_redaktion_a_step_after_the_commit_fails_and_the_result_is_reported_as_stored(world, monkeypatch):
    """The status of an article version is stored; reading the version again for the answer fails."""
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, after_commit=1))
    answer = post(client, csrf, "/artikel/a/status", to="in_review", basis_version="1")
    assert plan.raised and plan.committed == 1
    assert rows(world, "SELECT status FROM article_events") == [("in_review",)]          # stored: held before K3a too
    assert SAVED in told(answer) and not says_nothing_saved(told(answer)), told(answer)


def test_t9c_redaktion_the_second_transaction_cannot_begin_and_the_first_is_reported_as_stored(world, monkeypatch):
    two_transactions_to_sweep(world)
    client, _ = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, at_begin=2))
    answer = client.get("/pruefungen")
    assert plan.raised and (plan.committed, plan.rolled_back) == (1, 0)
    assert len(rows(world, "SELECT evidence FROM invalidations")) == 1
    assert SAVED in told(answer) and not says_nothing_saved(told(answer)), told(answer)


def test_t9c_job_a_step_after_the_first_commit_fails_and_the_result_is_reported_as_stored(world, monkeypatch):
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, at_begin=2))
    page = job_page(client, post(client, csrf, "/artikel/a/vorpruefung", purpose="Weitergabe", basis_version="1"))
    assert plan.raised and (plan.committed, plan.rolled_back) == (1, 0)
    assert len(rows(world, "SELECT id FROM verifications")) == 1
    assert SAVED in told(page) and not says_nothing_saved(told(page)), told(page)


def test_t9c_command_line_a_step_after_the_commit_fails_and_the_result_is_reported_as_stored(world, monkeypatch):
    """The assessment is stored; reading the claim's status for the answer fails."""
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, after_commit=1))
    said = assess(world, world.first)
    assert plan.raised and plan.committed == 1 and assessments(world) == [(world.first, "uncertain")]
    assert said.error is None, f"the command ended in a traceback: {said.error!r}"
    assert SAVED in said.text and not says_nothing_saved(said.text), said


# -- busy by the primary result code: the extended codes too ------------------------------------------

@pytest.mark.parametrize("fault", BUSY_CODES, ids=_name)
def test_t9_redaktion_every_busy_or_locked_code_is_reported_as_busy(world, monkeypatch, fault):
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, at_begin=1))
    answer = post(client, csrf, f"/aussage/{world.first}/pruefen", decision="uncertain", note="noch unklar",
                  state="2")
    assert plan.raised and assessments(world) == []
    assert NOTHING_SAVED in told(answer), told(answer)


@pytest.mark.parametrize("fault", BUSY_CODES, ids=_name)
def test_t9_job_every_busy_or_locked_code_is_reported_as_busy(world, monkeypatch, fault):
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, at_begin=1))
    page = job_page(client, post(client, csrf, "/artikel/a/vorpruefung", purpose="Weitergabe", basis_version="1"))
    assert plan.raised and rows(world, "SELECT id FROM verifications") == []
    assert NOTHING_SAVED in told(page), told(page)


@pytest.mark.parametrize("fault", BUSY_CODES, ids=_name)
def test_t9_command_line_every_busy_or_locked_code_is_reported_as_busy(world, monkeypatch, fault):
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, at_begin=1))
    said = assess(world, world.first)
    assert plan.raised and assessments(world) == []
    assert said.error is None, f"the command ended in a traceback: {said.error!r}"
    assert NOTHING_SAVED in said.text, said


# -- (d) every other database error is no „belegt“ (held before; K3a keeps it) ---------------------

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


# -- 4.11 (d): not known whether a COMMIT took place ---------------------------------------------------

def _no_answer_at_commit(plan, commit: int) -> bool:
    """The ``COMMIT`` failed and so did the ``ROLLBACK`` after it: the call got no answer about its transaction."""
    return (len(plan.raised) == 2 and plan.raised[0].upper().startswith("COMMIT")
            and plan.raised[1].upper().startswith("ROLLBACK") and (plan.committed, plan.rolled_back) == (commit - 1, 0))


def _claims_nothing_about_what_is_stored(text: str) -> bool:
    return "gespeichert" not in text.lower()


@pytest.mark.parametrize("fault", [faults.BUSY, faults.LOCKED_SHAREDCACHE], ids=_name)
def test_t9_redaktion_a_commit_without_an_answer_is_reported_as_uncertain(world, monkeypatch, fault):
    """The ``COMMIT`` of the assessment fails as busy, and the ``ROLLBACK`` after it fails too. The typed note is
    not shown again under „Nichts wurde gespeichert“ either: the page claims nothing about what is stored."""
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, at_commit=1, rollback_too=True))
    answer = post(client, csrf, f"/aussage/{world.first}/pruefen", decision="uncertain", note="noch unklar",
                  state="2")
    assert _no_answer_at_commit(plan, 1)                      # held before K3a too
    assert UNCERTAIN in told(answer), told(answer)
    assert _claims_nothing_about_what_is_stored(told(answer)), told(answer)


def test_t9_job_a_commit_without_an_answer_is_reported_as_uncertain(world, monkeypatch):
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, at_commit=1, rollback_too=True))
    page = job_page(client, post(client, csrf, "/artikel/a/vorpruefung", purpose="Weitergabe", basis_version="1"))
    assert _no_answer_at_commit(plan, 1)
    assert UNCERTAIN in told(page), told(page)
    assert _claims_nothing_about_what_is_stored(told(page)), told(page)


def test_t9_command_line_a_commit_without_an_answer_is_reported_as_uncertain(world, monkeypatch):
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, at_commit=1, rollback_too=True))
    said = assess(world, world.first)
    assert _no_answer_at_commit(plan, 1)
    assert said.error is None, f"the command ended in a traceback: {said.error!r}"
    assert UNCERTAIN in said.text and said.code != cli_common.OK, said
    assert _claims_nothing_about_what_is_stored(said.text), said


def test_t9_redaktion_an_uncertain_second_transaction_is_not_reported_as_stored_or_as_nothing(world, monkeypatch):
    """The first transaction of the call is committed, the ``COMMIT`` of the second has no answer: neither
    „Gespeichert; ein Folgeschritt konnte nicht ausgeführt werden“ (the step may have been carried out) nor
    „nichts gespeichert“."""
    two_transactions_to_sweep(world)
    client, _ = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, at_commit=2, rollback_too=True))
    answer = client.get("/pruefungen")
    assert _no_answer_at_commit(plan, 2) and len(rows(world, "SELECT evidence FROM invalidations")) == 1
    assert UNCERTAIN in told(answer), told(answer)
    assert _claims_nothing_about_what_is_stored(told(answer)), told(answer)


def test_t9_job_an_uncertain_second_transaction_is_not_reported_as_stored_or_as_nothing(world, monkeypatch):
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, at_commit=2, rollback_too=True))
    page = job_page(client, post(client, csrf, "/artikel/a/vorpruefung", purpose="Weitergabe", basis_version="1"))
    assert _no_answer_at_commit(plan, 2) and len(rows(world, "SELECT id FROM verifications")) == 1
    assert UNCERTAIN in told(page), told(page)
    assert _claims_nothing_about_what_is_stored(told(page)), told(page)


def test_t9_command_line_an_uncertain_second_transaction_is_not_reported_as_stored_or_as_nothing(world, monkeypatch):
    two_transactions_to_sweep(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, at_commit=2, rollback_too=True))
    said = command(world, "claim", "list")
    assert _no_answer_at_commit(plan, 2) and len(rows(world, "SELECT evidence FROM invalidations")) == 1
    assert said.error is None, f"the command ended in a traceback: {said.error!r}"
    assert UNCERTAIN in said.text and said.code != cli_common.OK, said
    assert _claims_nothing_about_what_is_stored(said.text), said


# -- what the answer carries besides the message --------------------------------------------------------

def test_t9a_redaktion_what_was_typed_is_shown_again_when_nothing_was_stored(world, monkeypatch):
    """As for every refused form: the note is on the page, to be copied. The answer is HTTP 503."""
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, at_begin=1))
    answer = post(client, csrf, f"/aussage/{world.first}/pruefen", decision="uncertain", note="noch ganz unklar",
                  state="2")
    assert plan.raised and assessments(world) == []
    assert NOTHING_SAVED in told(answer) and "noch ganz unklar" in told(answer), told(answer)
    assert answer.status_code == 503


def test_t9c_redaktion_a_stored_form_is_never_shown_under_nothing_was_stored(world, monkeypatch):
    """The page of a refused form shows what was typed under „Nichts wurde gespeichert“. After a ``COMMIT`` that
    sentence would be false: here the new version **is** stored, and the page says so in no other words than those of
    the message."""
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, after_commit=1))
    answer = post(client, csrf, "/artikel/a/speichern", basis_version="1",
                  body="# A\n\nEin neuer Absatz ohne Beleg. {: .meinung}\n")
    assert plan.raised and plan.committed == 1
    assert rows(world, "SELECT count(*) FROM article_versions") == [(2,)]                # stored: held before K3a too
    assert SAVED in told(answer), told(answer)
    assert "nichts wurde gespeichert" not in told(answer).lower(), told(answer)


def test_t9_command_line_the_exit_code_tells_stored_from_not_stored(world, monkeypatch):
    """Nothing stored: 4 (failed). Stored, a later step not carried out: 3 (partial success). Never 0."""
    faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, at_begin=1))
    nothing = assess(world, world.first)
    faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, after_commit=1))
    stored = assess(world, world.first)
    assert (nothing.error, stored.error) == (None, None), (nothing, stored)
    assert (nothing.code, stored.code) == (cli_common.FAILED, cli_common.PARTIAL)


def test_t9_what_one_call_stored_is_not_counted_for_the_next(world, monkeypatch):
    """Each request is a call of its own: after a request that stored something, a later request that finds the
    database busy before its own transaction says „nichts gespeichert“, not „Gespeichert“."""
    client, csrf = browser(world)
    assert post(client, csrf, "/artikel/a/status", to="in_review", basis_version="1").status_code == 303
    plan = faults.watch(monkeypatch, faults.Plan(world.path, faults.BUSY, at_begin=1))
    answer = post(client, csrf, f"/aussage/{world.first}/pruefen", decision="uncertain", note="noch unklar",
                  state="2")
    assert plan.raised and assessments(world) == []
    assert NOTHING_SAVED in told(answer) and SAVED not in told(answer), told(answer)


# -- (d) once more: only the result code makes an error „belegt“ ------------------------------------------

@pytest.mark.parametrize("fault", OTHER_CODES, ids=_name)
def test_t9d_command_line_another_database_error_after_a_commit_is_not_reported_as_busy_either(world, monkeypatch,
                                                                                              fault):
    """It stays the error it is (the command ends with it, as before), with no word about „belegt“."""
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, after_commit=1))
    said = assess(world, world.first)
    assert plan.raised and assessments(world) == [(world.first, "uncertain")]
    assert said.code != cli_common.OK and not _calls_it_busy(said.text), said
    assert isinstance(said.error, sqlite3.Error) and said.error.sqlite_errorcode == fault[0]


@pytest.mark.parametrize("fault", OTHER_CODES, ids=_name)
def test_t9d_job_another_database_error_after_a_commit_is_not_reported_as_busy_either(world, monkeypatch, fault):
    client, csrf = browser(world)
    plan = faults.watch(monkeypatch, faults.Plan(world.path, fault, at_begin=2))
    page = job_page(client, post(client, csrf, "/artikel/a/vorpruefung", purpose="Weitergabe", basis_version="1"))
    assert plan.raised and len(rows(world, "SELECT id FROM verifications")) == 1
    assert page.status_code >= 400 and not _calls_it_busy(told(page)), told(page)


# -- the rule itself (``data.sqlite_busy``): guards, written with the module ------------------------------

def test_t9_the_messages_of_the_rule_are_those_of_the_issue():
    assert (sqlite_busy.NOTHING_STORED, sqlite_busy.STORED, sqlite_busy.UNCERTAIN) == (NOTHING_SAVED, SAVED, UNCERTAIN)


def test_t9_busy_is_an_operational_error_with_a_busy_primary_code_and_nothing_else():
    assert all(sqlite_busy.is_busy(faults.error_of(fault)) for fault in BUSY_CODES)
    assert not any(sqlite_busy.is_busy(faults.error_of(fault)) for fault in OTHER_CODES)
    other_class = sqlite3.DatabaseError("database is locked")           # the code of busy, not the class
    other_class.sqlite_errorcode = faults.BUSY[0]
    assert not sqlite_busy.is_busy(other_class)
    assert not sqlite_busy.is_busy(sqlite3.OperationalError("database is locked"))      # no result code at all
    assert sqlite_busy.message(other_class) is None and sqlite_busy.message(ValueError("database is locked")) is None


def test_t9_outside_any_call_nobody_counted_and_the_result_is_uncertain():
    assert sqlite_busy.message(faults.error_of(faults.BUSY)) == UNCERTAIN


def test_t9_an_error_keeps_what_its_own_call_had_stored_wherever_it_is_shown():
    """As for a job: its error is shown by a later request, which has stored nothing itself."""
    error = faults.error_of(faults.BUSY)
    with pytest.raises(sqlite3.OperationalError):
        with sqlite_busy.call():
            sqlite_busy.committed()
            raise error
    with sqlite_busy.call():
        assert sqlite_busy.message(error) == SAVED
        assert sqlite_busy.message(faults.error_of(faults.BUSY)) == NOTHING_SAVED


def test_t9_a_call_inside_another_hands_its_commits_on():
    with sqlite_busy.call():
        with sqlite_busy.call():
            sqlite_busy.committed()
            assert sqlite_busy.message(faults.error_of(faults.BUSY)) == SAVED
        assert sqlite_busy.message(faults.error_of(faults.BUSY)) == SAVED
