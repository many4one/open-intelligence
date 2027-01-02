"""A release that holds is not checked again for a page while nothing changed (``knowledge.remembered``).

R1 unchanged: the same answer without a check; R2 whatever changes, by whomever, is seen on the next page; R3 every file
the check opens is watched; R4 only what holds is remembered, and nothing read while it changed; R5 forms, exports and
decisions never ask the memory; R6 the pages say of a release that holds that it holds; R7 a connection handed on
(``blocks.opened_together``) shows a block at once."""

import json
import os
import sqlite3
import sys
import time
from types import SimpleNamespace

import pytest

from open_intelligence.acquisition import deletion
from open_intelligence.data import blocks
from open_intelligence.data.scope import MANIFEST, ScopeContext, WorkspaceRegistry
from open_intelligence.knowledge import remembered, shared
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.export import Exporter, ExportError
from open_intelligence.knowledge.remembered import Remembered
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore, reads_noted

from test_asking import a  # noqa: F401
from test_flow_article import HERE, t, write  # noqa: F401
from test_flow_export import PURPOSE, by_hand, export, linked, p, packages, released  # noqa: F401
from test_lesung import CONSENT, OPEN, RULES, TEXT_PREPARE, s, store_original  # noqa: F401
from test_lesung_redaktion import DEMAND, d, hide_quote  # noqa: F401
from test_redaktion import post
from test_redaktion_library import shown

LAPSED = "Freigabe gilt nicht mehr"


@pytest.fixture
def r(p, monkeypatch):  # noqa: F811
    """The released article, and how often it is checked. The wait for a settled clock has its own test."""
    released(p)
    monkeypatch.setattr(remembered, "SETTLED", -10**18)
    p["asked"], real = [], Articles.problems
    monkeypatch.setattr(Articles, "problems", lambda self, *args, **more: p["asked"].append(1) or real(self, *args, **more))
    p["memory"] = Remembered()
    return p


def page(r, memory=None) -> dict:
    """What a page is told: a store of its own, as every request has."""
    return Articles(KnowledgeStore(r["ctx"], CONSENT), memory or r["memory"]).approval_shown("kosten")


def anew(r) -> dict:
    return Articles(KnowledgeStore(r["ctx"], CONSENT)).approval("kosten")


def text_file(r):
    k = KnowledgeStore(r["ctx"], CONSENT)
    with k._db() as db:
        sha = db.execute("SELECT t.sha256 FROM text_versions t JOIN evidence e ON e.text_version = t.id "
                         "WHERE e.quote = ?", (DEMAND,)).fetchone()[0]
    return k._text_path(sha)


# -- R1 ----------------------------------------------------------------------------------------------------------------

def test_r1_an_unchanged_store_is_checked_once_and_the_answer_is_the_same(r):
    first = page(r)
    assert first["holds"] and len(r["asked"]) == 1
    assert page(r) == first and page(r) == first and len(r["asked"]) == 1
    assert anew(r) == first and len(r["asked"]) == 2        # whoever decides asks anew


def test_r1_another_operator_or_right_is_asked_for_itself(r):
    page(r)
    from test_flowtext import AUTH
    Articles(KnowledgeStore(r["ctx"], AUTH), r["memory"]).approval_shown("kosten")
    assert len(r["asked"]) == 2


# -- R2 ----------------------------------------------------------------------------------------------------------------

def _blocked(r):
    hide_quote(r, "letter", DEMAND)


def _blocked_in_public(r):
    public = ScopeContext.public(r["root"], rules=RULES, public_providers=frozenset({"lobbyregister"}))
    kept = store_original(public, r["k"].ctx.originals().read(r["letter"].retrieval_id, authority=CONSENT)[1].decode(),
                          "letter.txt", provider="lobbyregister", restrictions=OPEN)
    k = KnowledgeStore(public, CONSENT)
    k.stored_text(kept.sha256, "", TEXT_PREPARE)
    assert page(r)["holds"]
    with k._db() as db:
        version = db.execute("SELECT id FROM text_versions").fetchone()[0]
    k.block("text_version", version, reason="legal_requirement", actor="jutta")


def _deleted(r):
    deletion.delete_original(r["ctx"], CONSENT, r["letter"].retrieval_id, actor="jutta")


def _damaged(r):
    path = text_file(r)
    path.chmod(0o600)
    before = path.stat()
    path.write_bytes(path.read_bytes().replace(b"e", b"a", 1))
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))     # the same size and the same time of change


def _text_gone(r):
    text_file(r).unlink()


def _withdrawn(r):
    Articles(KnowledgeStore(r["ctx"], CONSENT)).set_status("kosten", "withdrawn", actor="jutta", note="falsch")


def _forbidden(r):
    """The stored permission of the copy, changed by another program."""
    with sqlite3.connect(r["ctx"].originals().index) as db:
        columns = [c[1] for c in db.execute("PRAGMA table_info(retrievals)")]
        held = next(c for c in columns if "restrict" in c)
        value = db.execute(f"SELECT {held} FROM retrievals WHERE sha256 = ?", (r["letter"].sha256,)).fetchone()[0]
        assert "reference" in value
        db.execute(f"UPDATE retrievals SET {held} = ? WHERE sha256 = ?", (value.replace('"reference"', '"read"'), r["letter"].sha256))
    db.close()


@pytest.mark.parametrize("change", [_blocked, _blocked_in_public, _deleted, _damaged, _text_gone, _withdrawn, _forbidden])
def test_r2_a_change_is_seen_on_the_next_page(r, change):
    assert page(r)["holds"] and page(r)["holds"]
    change(r)
    r["asked"].clear()
    now = page(r)
    assert not now["holds"] and now == anew(r) and len(r["asked"]) == 2


@pytest.mark.parametrize("how", ["revoked", "blocked", "level"])
def test_r2_what_another_workspace_shared_is_asked_there_each_time(r, how):
    """The quote rests on a share, and only the workspace that shared it changes."""
    sentence = "Die Gebühren der Anbieter sind im vergangenen Jahr deutlich gestiegen."
    WorkspaceRegistry(r["root"]).create("quelle", actor="jutta", purpose="test", protection="standard")
    other = ScopeContext.workspace(r["root"], "quelle", rules=RULES)
    kept = store_original(other, f"Anderes. {sentence}\n", "q.txt", provider="lobbyregister", restrictions=OPEN)
    there = KnowledgeStore(other, CONSENT)
    there.stored_text(kept.sha256, "", TEXT_PREPARE)
    claim = there.add_verbatim_claim(sha256=kept.sha256, quote=sentence, actor="jutta")["claim"]
    share, = there.share([claim], "fall", purpose="test", actor="jutta")
    with r["k"]._db() as db:
        cited = db.execute("SELECT claim FROM evidence WHERE quote = ?", (DEMAND,)).fetchone()[0]
    r["k"].add_basis(cited, share["uid"], actor="jutta")
    assert page(r)["holds"] and page(r)["holds"] and not r["memory"]._known
    if how == "revoked":
        there.revoke_share(share["uid"], reason="weg", actor="jutta")
    elif how == "blocked":
        there.block("claim", claim, reason="privacy", actor="jutta")
    else:
        manifest = other.directory / MANIFEST
        manifest.write_text(json.dumps({k: v for k, v in json.loads(manifest.read_text()).items() if k != "protection"}))
    assert not page(r)["holds"]


def test_r2_that_a_share_was_asked_is_noted_even_if_it_gives_nothing(r):
    with reads_noted() as (_, sources):
        shared.standing(r["ctx"], CONSENT, [])
        assert not sources
        shared.standing(r["ctx"], CONSENT, ["00000000-0000-4000-8000-000000000000"])
    assert str(r["root"] / "workspaces") in sources


def test_r2_a_store_that_cannot_be_looked_at_is_asked_again(r, monkeypatch):
    page(r)
    real = os.lstat

    def closed(path, *args, **more):
        if str(path).endswith("cases.sqlite3"):
            raise PermissionError(13, "closed")
        return real(path, *args, **more)
    monkeypatch.setattr(remembered.os, "lstat", closed)
    page(r)
    page(r)
    assert len(r["asked"]) == 3


# -- R3 ----------------------------------------------------------------------------------------------------------------

_opened: list | None = None


def _hook(event, args):
    if _opened is not None and event in ("open", "sqlite3.connect", "os.listdir", "os.scandir") \
            and isinstance(args[0], (str, bytes, os.PathLike)):
        _opened.append(os.fsdecode(args[0]))


def test_r3_every_file_the_check_opens_is_watched(r):
    global _opened
    sys.addaudithook(_hook)
    _opened = []
    try:
        anew(r)
    finally:
        seen, _opened = _opened, None
    root = str(r["root"])
    read = {path.removeprefix("file:").split("?")[0] for path in seen}
    read = {path for path in read if path.startswith(root)}
    page(r)
    (texts, state), = r["memory"]._known.values()
    assert str(text_file(r)) in texts and len(read) >= 4
    assert {path for path in read if path not in state} == set()


# -- R4 ----------------------------------------------------------------------------------------------------------------

def test_r4_a_release_that_does_not_hold_is_asked_each_time(r):
    hide_quote(r, "letter", DEMAND)
    assert not page(r)["holds"] and not page(r)["holds"] and len(r["asked"]) == 2 and not r["memory"]._known


def test_r4_a_change_while_it_is_checked_is_not_remembered(r, monkeypatch):
    real = Articles.approval

    def meanwhile(self, *args, **more):
        answer = real(self, *args, **more)
        hide_quote(r, "letter", DEMAND)
        return answer
    monkeypatch.setattr(Articles, "approval", meanwhile)
    assert page(r)["holds"]
    monkeypatch.setattr(Articles, "approval", real)
    assert not page(r)["holds"]


def test_r4_a_reading_from_before_a_block_is_not_what_is_remembered(r):
    """A list reads the hidden wordings once for all its rows; a block set after that reading must not be missed."""
    sentence = "Dieser eine Satz steht im Artikel und wird gleich danach gesperrt."
    write(r, "Ein dritter Satz der KI.", f"Ein dritter Satz der KI. {sentence}")
    released(r)
    articles = Articles(KnowledgeStore(r["ctx"], CONSENT), r["memory"])
    texts = articles._hidden_texts()
    assert articles.approval("kosten", texts=texts)["holds"]
    claim = r["k"].add_claim(text=sentence, kind="tatsache", actor="jutta", rendering="sinngemaess")
    r["k"].block("claim", claim, reason="privacy", actor="jutta")
    assert articles.approval("kosten", texts=texts)["holds"]            # the old reading knows nothing of it
    assert not articles.approval_shown("kosten", texts=texts)["holds"] and not r["memory"]._known


def test_r4_what_changed_just_now_is_not_remembered_yet(r, monkeypatch):
    monkeypatch.setattr(remembered, "SETTLED", 3600 * 10**9)
    page(r)
    assert not r["memory"]._known
    monkeypatch.setattr(remembered, "SETTLED", 2 * 10**9)
    monkeypatch.setattr(remembered.time, "time_ns", lambda now=time.time_ns(): now + 60 * 10**9)
    page(r)
    assert len(r["memory"]._known) == 1


@pytest.mark.parametrize("how", ["lapsed", "ordinary"])
def test_r4_neither_a_lapsed_release_nor_an_ordinary_article_is_remembered(r, monkeypatch, how):
    if how == "lapsed":         # every approval erased: none is left that could fail to hold
        real = Articles.approval
        monkeypatch.setattr(Articles, "approval", lambda self, *args, **more:
                            {**real(self, *args, **more), "holds": False, "approvals": []})
    else:
        monkeypatch.setattr(remembered, "flowtext", SimpleNamespace(form_of=lambda parser: None))
    page(r)
    assert r["asked"] and not r["memory"]._known


def test_r4_no_wording_is_kept(r):
    page(r)
    assert "Kostendeckel" not in repr(r["memory"]._known) and DEMAND not in repr(r["memory"]._known) \
        and PURPOSE not in repr(r["memory"]._known)


# -- R5 ----------------------------------------------------------------------------------------------------------------

class Wrong(Remembered):
    """A memory that always says that it holds, and counts who asks."""
    asked = 0

    def holds(self, articles, version):
        self.asked += 1
        return True


def test_r5_no_export_and_no_decision_asks_the_memory(r, tmp_path):
    hide_quote(r, "letter", DEMAND)
    assert page(r, Wrong())["holds"]                    # the page would be told so
    made = packages(r)
    made.articles.remembered = wrong = Wrong()
    with pytest.raises(ExportError):
        made.export("kosten", tmp_path / "paket", purpose=PURPOSE, actor="jutta")
    assert made.preflight("kosten", purpose=PURPOSE)["obstacles"] and not (tmp_path / "paket").exists()
    with pytest.raises(KnowledgeError):
        made.articles.set_status("kosten", "approved", actor="jutta", purpose="Noch ein Zweck", licence="cc-by")
    assert wrong.asked == 0


def test_r5_a_form_is_given_no_memory(r):
    from open_intelligence.redaktion.app import shown_by

    class Asked:
        def __init__(self, method):
            self.method, self.app = method, r["c"].app
    while not hasattr(Asked("GET").app, "state"):
        r["c"].app = r["c"].app.app
    assert shown_by(Asked("GET")) is r["c"].app.state.config.remembered and shown_by(Asked("POST")) is None


def test_r5_only_the_pages_hand_a_memory_in():
    """Outside the Redaktion nobody makes or hands on a memory, so no command and no model request can have one."""
    from pathlib import Path
    import open_intelligence
    root = Path(open_intelligence.__file__).parent
    found = {str(f.relative_to(root)) for f in root.rglob("*.py") if "Remembered" in f.read_text() or "shown_by" in f.read_text()}
    assert found == {"knowledge/articles.py", "knowledge/remembered.py", *(f"redaktion/{n}.py" for n in
                                                                          ("app", "books", "collections", "editor", "writing"))}


# -- R6 ----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("address", ["/", "/artikel", "/pruefungen", HERE])
def test_r6_the_pages_say_what_is_true_before_and_after_a_block(r, address):
    page_of = r["c"].get(address)
    assert page_of.status_code == 200 and "gilt nicht mehr" not in shown(page_of.text)
    checked = len(r["asked"])
    r["c"].get(address)
    assert len(r["asked"]) == checked               # nothing changed: not checked again
    hide_quote(r, "letter", DEMAND)
    r["c"].get(address)
    assert len(r["asked"]) > checked
    if address != HERE:
        assert "gilt nicht mehr" in shown(r["c"].get(address).text)


def test_r6_the_packages_of_one_version_alone_are_checked(r, tmp_path):
    export(r, tmp_path, "eins")
    write(r, "Ein dritter", "Ein neuer dritter")
    exporter = Exporter(Articles(KnowledgeStore(r["ctx"], CONSENT)))
    (row,) = exporter.exports("kosten")
    assert exporter.exports("kosten", row["number"]) == [row] and exporter.exports("kosten", row["number"] + 1) == []


# -- R7 ----------------------------------------------------------------------------------------------------------------

def test_r7_a_block_counts_at_once_over_a_connection_handed_on(r, monkeypatch):
    opened, real = [], blocks.sqlite_schema.open_read_only
    monkeypatch.setattr(blocks.sqlite_schema, "open_read_only", lambda path, **more: opened.append(path) or real(path, **more))
    sha = r["letter"].sha256
    k = KnowledgeStore(r["ctx"], CONSENT)
    with k._db() as db:
        version = db.execute("SELECT id FROM text_versions WHERE original_sha256 = ?", (sha,)).fetchone()[0]
    with blocks.opened_together():
        assert not r["ctx"].original_blocked(sha) and not r["ctx"].original_blocked(sha)
        before = len(opened)
        r["ctx"].original_blocked(sha)
        assert len(opened) == before                    # handed on
        k.block("text_version", version, reason="legal_requirement", actor="jutta")
        assert r["ctx"].original_blocked(sha)
    opened.clear()
    r["ctx"].original_blocked(sha)
    assert opened                                       # outside: opened for the question, as ever


def test_r7_a_replaced_database_is_opened_anew_and_every_connection_is_closed(r, monkeypatch):
    k, made, real = KnowledgeStore(r["ctx"], CONSENT), [], blocks.sqlite_schema.open_read_only
    monkeypatch.setattr(blocks.sqlite_schema, "open_read_only", lambda path, **more: made.append(real(path, **more)) or made[-1])
    sha = r["letter"].sha256
    other = k.path.with_name("neu.sqlite3")
    with sqlite3.connect(k.path) as source, sqlite3.connect(other) as target:
        source.backup(target)
    source.close()
    target.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) SELECT 'text_version', id, 'blocked', "
                   "'legal_requirement', '2027-01-02T00:00:00+00:00', 'jutta' FROM text_versions WHERE original_sha256 = ?", (sha,))
    target.commit()
    target.close()
    with blocks.opened_together():
        assert not r["ctx"].original_blocked(sha)
        os.replace(other, k.path)
        assert r["ctx"].original_blocked(sha)
    for db in made:
        with pytest.raises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")


def test_r7_comparing_places_holds_no_state_open(r, monkeypatch):
    """Comparing with a hidden quote whose wording was deleted reads its text, which opens the database again: with a state
    held open meanwhile, a writer of this process would wait for the reader and the reader for it."""
    k, held, real = KnowledgeStore(r["ctx"], CONSENT), [], KnowledgeStore.hidden_place
    monkeypatch.setattr(KnowledgeStore, "hidden_place",
                        lambda self, db, *args, **more: held.append(db.in_transaction) or real(self, db, *args, **more))
    with k._db() as db:
        claim = db.execute("SELECT claim FROM evidence WHERE quote = ?", (DEMAND,)).fetchone()[0]
    assert k.hands_on_hidden(claim, Articles(k)._hidden_texts()) is None
    assert held and not any(held)
