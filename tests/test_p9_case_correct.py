"""Paket 9 (#207), stage 2: ``case correct`` corrects what was typed into a case in place (``CaseStore.correct``).

Numbers, decisions and earlier releases stay; a corrected label is a person's; a DIP document keeps the
printed-matter number of its old label; a member whose original may not be shown here now is not corrected (Paket 8);
the deletion lock is held from the check to the commit, the case is the one seen at the start, and the member is read
again in the transaction. The last tests end the command dead before and after its commit while a second process
writes (K4 §5.3), each child process with its own time limit."""

import contextlib
import fcntl
import json
import multiprocessing
import os
import sqlite3
import time
from pathlib import Path

import pytest

from open_intelligence.cases import collect, store as case_store
from open_intelligence.cases.store import CaseError, CaseStore, FoundBy, Method
from open_intelligence.cli_common import context, operator_authority
from open_intelligence.core.foundation import Operation
from open_intelligence.data.scope import DELETION_LOCK, holds_deletion_lock
from test_case_package import AUTHORITY, case, cli, no_network, package, put, root  # noqa: F401 - fixtures
from test_p7_gesperrt_sammeln import block

SPAWN = multiprocessing.get_context("spawn")
READ = operator_authority("tester", {Operation.READ})
CHILD_LIMIT = 60        # seconds per child process


def cases(root) -> CaseStore:
    return CaseStore(context(root, "fall"))


def correct(root, **fields):
    return cases(root).correct("f", actor="tester", authority=READ, **fields)


def member(root, number):
    return next(m for m in cases(root).members("f") if m.id == number)


def searched(root, query="Altersvorsorge"):
    cases(root).record_search("f", source="lobbyregister", query=query, found=3, taken=3, actor="tester")


# -- what it corrects -----------------------------------------------------------------------------------------------

def test_the_case_title_and_question_are_corrected_in_place(root, case, capsys):
    before = cases(root).get("f")
    assert cli(root, "correct", "f", "--title", "Fall Paket, berichtigt", "--question", "Wer schlug was vor?") == 0
    assert capsys.readouterr().out == "f, case: question, title corrected\n"
    after = cases(root).get("f")
    assert (after["title"], after["question"]) == ("Fall Paket, berichtigt", "Wer schlug was vor?")
    assert {k: v for k, v in after.items() if k not in ("title", "question")} \
        == {k: v for k, v in before.items() if k not in ("title", "question")}


def test_a_label_is_corrected_in_place_and_marked_as_a_person_s(root, case, capsys):
    before = cases(root).members("f")
    assert cli(root, "correct", "f", "--member", "1", "--label", "Verband X: Stellungnahme", "--json") == 0
    assert json.loads(capsys.readouterr().out) == {"case": "f", "corrected": ["label"]}
    after = cases(root).members("f")
    assert [m.id for m in after] == [m.id for m in before]
    assert after[0].label == "Verband X: Stellungnahme"
    at = after[0].found_by.get("corrected_at")
    assert after[0].found_by == before[0].found_by.with_(label_origin="person", corrected_by="tester", corrected_at=at)
    assert at[:4] == "20" + at[2:4] and at.endswith("+00:00")       # who corrected it last, and when (UTC)
    assert (after[0].sha256, after[0].role, after[0].status, after[0].note) \
        == (before[0].sha256, before[0].role, before[0].status, before[0].note)
    assert after[1] == before[1]


def test_a_note_alone_does_not_make_the_label_a_person_s(root, case):
    before = member(root, 1)
    assert correct(root, member=1, note="") == {"note": ""}
    after = member(root, 1)
    assert after.note == "" and after.label == before.label
    assert after.found_by.get("label_origin") is None and after.found_by.get("corrected_by") == "tester"


def test_a_recorded_search_is_corrected_by_its_number(root, case, capsys):
    searched(root, "Altersvorsoge")
    searched(root, "Riester")
    assert cli(root, "correct", "f", "--search", "1", "--query", "Altersvorsorge", "--note", "Tippfehler") == 0
    assert capsys.readouterr().out == "f, search 1: note, query corrected\n"
    rows = cases(root).searches("f")
    assert [(r["query"], r["note"]) for r in rows] == [("Altersvorsorge", "Tippfehler"), ("Riester", "")]
    assert [r["found"] for r in rows] == [3, 3]


def test_numbers_decisions_and_earlier_releases_stay(root, case, tmp_path):
    first = tmp_path / "paket-1"
    assert package(root, first) == 0
    written = {p.name: p.read_bytes() for p in first.rglob("*") if p.is_file()}
    releases, reviews = cases(root).releases("f"), cases(root).reviews("f")
    order = cases(root).order("f", workspace=None)

    correct(root, member=1, label="Verband X: Stellungnahme")
    after = cases(root).order("f", workspace=None)
    assert after["sources"] == [dict(order["sources"][0], label="Verband X: Stellungnahme")]
    assert after["targets"] == order["targets"]
    assert cases(root).releases("f") == releases and cases(root).reviews("f") == reviews
    assert {p.name: p.read_bytes() for p in first.rglob("*") if p.is_file()} == written
    second = tmp_path / "paket-2"
    assert package(root, second) == 0
    pages = (second / "quellen.html").read_text()
    assert "Verband X: Stellungnahme" in pages and "S1" in pages


def test_a_dip_document_keeps_its_printed_matter_number_when_its_label_is_corrected(root, case):
    law = put(root, b"Gesetzentwurf der Bundesregierung. Begruendung.", "btd-21-7.txt", "dip")
    added = cases(root).add("f", law.sha256, role="target", label="Gesetzentwurf, BT-Drs. 21/7 (2026-03-01)",
                            authority=AUTHORITY, actor="tester",
                            found_by=FoundBy.of(Method.DIP, position="Gesetzentwurf", date="2026-03-01"))
    assert collect.printed_matters_of(cases(root), "f", AUTHORITY) == {"21/7"}
    correct(root, member=added.id, label="Regierungsentwurf zur Altersvorsorge")
    assert member(root, added.id).found_by.get("printed_matter") == "21/7"
    assert collect.printed_matters_of(cases(root), "f", AUTHORITY) == {"21/7"}
    # a number a person typed into a label later never replaces the one DIP gave
    correct(root, member=added.id, label="Regierungsentwurf, BT-Drs. 99/1 (vertippt)")
    correct(root, member=added.id, label="Regierungsentwurf, zweite Berichtigung")
    assert member(root, added.id).found_by.get("printed_matter") == "21/7"
    assert collect.printed_matters_of(cases(root), "f", AUTHORITY) == {"21/7"}


def test_a_corrected_label_of_another_member_records_no_printed_matter_number(root, case):
    correct(root, member=2, label="Entwurf, BT-Drs. 21/9")        # imported, not collected from DIP
    assert "printed_matter" not in member(root, 2).found_by.fields


# -- what it refuses ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("fields, message", [
    ({}, "for the case correct --title or --question"),
    ({"label": "x"}, "for the case correct --title or --question; --label not here"),
    ({"member": 1, "title": "x"}, "for a member (--member) correct --label or --note; --title not here"),
    ({"search": 1, "label": "x"}, "for a search (--search) correct --query or --note; --label not here"),
    ({"member": 1, "search": 1, "note": "x"}, "correct either a member or a search, not both at once"),
    ({"title": " "}, "--title cannot be empty"),
    ({"member": 1, "label": ""}, "--label cannot be empty"),
    ({"member": 1, "label": "zwei\nZeilen"}, "--label is one line of at most 500 characters"),
    ({"member": 1, "note": "x\x7f"}, "--note is one line of at most 500 characters"),
    ({"title": "x" * 501}, "--title is one line of at most 500 characters"),
    ({"question": "x" * 2001}, "--question is one line of at most 2000 characters"),
    ({"member": 9, "label": "x"}, "case f has no member 9"),
    ({"search": 1, "query": "x"}, "case f has 0 recorded search(es), no search 1"),
])
def test_what_cannot_be_corrected_is_refused_and_nothing_changes(root, case, fields, message):
    before = (cases(root).get("f"), cases(root).members("f"))
    with pytest.raises(CaseError) as refused:
        correct(root, **fields)
    assert str(refused.value) == message
    assert (cases(root).get("f"), cases(root).members("f")) == before


@pytest.mark.parametrize("number", [0, -1, 3])
def test_a_search_is_named_by_its_number_from_1(root, case, number):
    searched(root, "erste")
    searched(root, "zweite")
    with pytest.raises(CaseError, match=f"case f has 2 recorded search\\(es\\), no search {number}"):
        correct(root, search=number, query="x")
    assert [r["query"] for r in cases(root).searches("f")] == ["erste", "zweite"]


def test_the_longest_allowed_fields_are_taken(root, case):
    correct(root, title="x" * 500, question="y" * 2000)
    assert (len(cases(root).get("f")["title"]), len(cases(root).get("f")["question"])) == (500, 2000)


def test_a_member_whose_original_is_hidden_is_not_corrected_and_the_message_points_to_case_remove(root, case,
                                                                                                    capsys):
    before = member(root, 1)
    block(root, before.sha256, capsys)
    assert cli(root, "correct", "f", "--member", "1", "--label", "Neu") == 2
    err = capsys.readouterr().err
    assert err == ("case correct: member 1: its original may not be shown here now (blocked); what names it stays "
                   "hidden and is not corrected. Remove it from the case: case remove f 1 --reason …\n")
    assert "Verband" not in err and before.sha256[:8] not in err
    assert member(root, 1) == before
    shown = cases(root).members_shown("f", authority=AUTHORITY)[0].as_dict()
    assert shown["label"] is None and shown["found_by"] == {"method": before.found_by.method.value}


def test_a_member_whose_original_cannot_be_checked_now_is_not_corrected(root, case, monkeypatch):
    store = cases(root)
    monkeypatch.setattr(store, "show_states", lambda digests, authority: dict.fromkeys(digests, "unavailable"))
    before = member(root, 1)
    with pytest.raises(CaseError, match="member 1: its original cannot be checked now; try again later"):
        store.correct("f", member=1, label="Neu", actor="tester", authority=READ)
    assert member(root, 1) == before


def test_the_case_and_search_fields_need_no_check_of_an_original(root, case, capsys):
    block(root, member(root, 1).sha256, capsys)
    correct(root, title="Neu")
    searched(root)
    correct(root, search=1, query="Rente")
    assert cases(root).get("f")["title"] == "Neu" and cases(root).searches("f")[0]["query"] == "Rente"


# -- the lock, the case seen at the start, the member read again --------------------------------------------------

class Watched:
    """``CaseStore._db`` that hands out connections whose ``execute`` calls ``on(sql)`` first."""

    def __init__(self, monkeypatch, on):
        real = CaseStore._db
        self.on = on

        @contextlib.contextmanager
        def db(store, **kwargs):
            with real(store, **kwargs) as connection:
                yield _Connection(connection, self.on)
        monkeypatch.setattr(CaseStore, "_db", db)


class _Connection:
    def __init__(self, connection, on):
        self._connection, self._on = connection, on

    def execute(self, sql, *args):
        self._on(sql)
        return self._connection.execute(sql, *args)

    def __getattr__(self, name):
        return getattr(self._connection, name)


def test_the_deletion_lock_is_held_from_the_check_to_the_commit(root, case, monkeypatch):
    seen = []
    store = cases(root)
    real = store.show_states

    def checking(digests, authority):
        seen.append(("check", holds_deletion_lock(root)))
        return real(digests, authority)
    monkeypatch.setattr(store, "show_states", checking)
    Watched(monkeypatch, lambda sql: seen.append(("commit", holds_deletion_lock(root))) if sql == "COMMIT" else None)
    store.correct("f", member=1, label="Neu", actor="tester", authority=READ)
    assert seen == [("check", True), ("commit", True)]


def _again(root, name="f"):
    """The case ``name`` deleted and created again, as another process could, without the deletion lock."""
    db = sqlite3.connect(context(root, "fall").directory / "cases.sqlite3", isolation_level=None)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        row = db.execute("SELECT * FROM cases WHERE name = ?", (name,)).fetchone()
        db.execute("DELETE FROM cases WHERE name = ?", (name,))
        db.execute("INSERT INTO case_deletions (name, deleted_at, deleted_by, last_claim, last_link) "
                   "VALUES (?, '2026-12-18T00:00:00+00:00', 'other', 0, 0)", (name,))
        db.execute("INSERT INTO cases VALUES (?, ?, ?, ?, ?, ?, ?)", row)
    finally:
        db.close()


def test_a_case_deleted_and_created_again_before_the_lock_is_not_corrected(root, case, monkeypatch):
    real = case_store.deletion_lock

    @contextlib.contextmanager
    def late(*args, **kwargs):
        _again(root)
        with real(*args, **kwargs):
            yield
    monkeypatch.setattr(case_store, "deletion_lock", late)
    with pytest.raises(CaseError, match="case f was deleted and created again meanwhile; nothing is stored"):
        correct(root, member=1, label="Neu")
    assert cases(root).members("f") == []


def test_a_case_deleted_and_created_again_before_the_transaction_is_not_corrected(root, case, monkeypatch):
    searched(root, "Altersvorsoge")
    Watched(monkeypatch, lambda sql: _again(root) if sql == "BEGIN IMMEDIATE" else None)
    with pytest.raises(CaseError, match="case f was deleted and created again meanwhile; nothing is stored"):
        correct(root, search=1, query="Altersvorsorge")


@pytest.mark.parametrize("meanwhile", ["removed", "other original"])
def test_a_member_changed_between_the_check_and_the_transaction_is_not_corrected(root, case, monkeypatch,
                                                                                    meanwhile):
    store = cases(root)
    real = store.show_states
    other = member(root, 2).sha256

    def and_meanwhile(digests, authority):
        states = real(digests, authority)
        if meanwhile == "removed":
            cases(root).remove("f", 1, reason="falsch", actor="other", authority=AUTHORITY)
        else:
            db = sqlite3.connect(store.path, isolation_level=None)
            db.execute("UPDATE members SET sha256 = ?, role = 'hint' WHERE id = 1", (other,))
            db.close()
        return states
    monkeypatch.setattr(store, "show_states", and_meanwhile)
    with pytest.raises(CaseError, match="member 1 of case f changed meanwhile; nothing is stored"):
        store.correct("f", member=1, label="Neu", actor="tester", authority=READ)
    assert all(m.label != "Neu" for m in cases(root).members("f"))


# -- ended dead before and after its commit while a second process writes (K4 §5.3) --------------------------------

WRITES = 40


def _child_writer(root, started, inside):
    """The second process: records ``WRITES`` searches one by one, each in its own transaction; after the first half
    it waits until the correction is inside its transaction, so the rest wait for its write lock."""
    store = CaseStore(context(root, "fall"))
    for number in range(WRITES):
        if number == WRITES // 2:
            started.set()
            inside.wait(CHILD_LIMIT)
        store.record_search("f", source="zweiter", query=f"q{number}", found=None, taken=0, actor="other")


def _child_correct_and_die(root, when, started, inside):
    """``case correct`` of member 1, ended dead right before or right after its COMMIT."""
    real = CaseStore._db

    class Dying:
        def __init__(self, connection):
            self._connection = connection

        def execute(self, sql, *args):
            if sql == "COMMIT" and when == "before":
                os._exit(9)
            result = self._connection.execute(sql, *args)
            if sql == "BEGIN IMMEDIATE":
                inside.set()
                time.sleep(0.5)                 # the writer now waits for this transaction's lock
            if sql == "COMMIT":
                os._exit(9)
            return result

        def __getattr__(self, name):
            return getattr(self._connection, name)

    @contextlib.contextmanager
    def db(store, **kwargs):
        with real(store, **kwargs) as connection:
            yield Dying(connection)
    CaseStore._db = db
    started.wait(CHILD_LIMIT)
    CaseStore(context(root, "fall")).correct("f", member=1, label="Abgebrochen", actor="tester",
                                             authority=operator_authority("tester", {Operation.READ}))


def _finish(process, code):
    process.join(CHILD_LIMIT)
    if process.is_alive():
        process.kill()
        process.join(5)
        pytest.fail(f"{process.name} did not end within {CHILD_LIMIT} s")
    assert process.exitcode == code, process.name


def _lock_is_free(root) -> bool:
    fd = os.open(Path(os.path.realpath(Path(root) / DELETION_LOCK)), os.O_RDWR)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(fd, fcntl.LOCK_UN)
        return True
    except BlockingIOError:
        return False
    finally:
        os.close(fd)


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_correction_ended_dead_at_its_commit_while_another_process_writes_leaves_one_state(root, case, when):
    before = member(root, 1)
    started, inside = SPAWN.Event(), SPAWN.Event()
    writer = SPAWN.Process(target=_child_writer, args=(root, started, inside), name="writer")
    dying = SPAWN.Process(target=_child_correct_and_die, args=(root, when, started, inside), name="correct")
    writer.start()
    dying.start()
    _finish(dying, 9)
    _finish(writer, 0)
    assert inside.is_set()

    after = member(root, 1)
    if when == "before":
        assert after == before                                          # nothing of it
    else:
        assert after.label == "Abgebrochen"                              # all of it
        assert after.found_by == before.found_by.with_(label_origin="person", corrected_by="tester",
                                                       corrected_at=after.found_by.get("corrected_at"))
        assert (after.id, after.sha256, after.note, after.status) == (before.id, before.sha256, before.note,
                                                                       before.status)
    assert [r["query"] for r in cases(root).searches("f")] == [f"q{n}" for n in range(WRITES)]   # none lost
    db = sqlite3.connect(cases(root).path)
    try:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        db.close()
    assert _lock_is_free(root)
    correct(root, member=1, label="Danach")                            # the next correction goes through
    assert member(root, 1).label == "Danach"
