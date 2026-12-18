"""Paket 8, veroeffentlichen-1: a case member whose original may not be shown here now (blocked in the knowledge
layer, here or in the public area; withdrawn: no longer permitted or deleted; or not checkable now) is named
nowhere: its label, note, link, Fundweg detail and identifiers (SHA-256, retrieval id, text field) disappear from
the case page, the document pickers of the case and claim pages, the label search of the case page and
``case show`` (text and ``--json``). They stay stored. The member keeps its row, number, role and status.

One marker word per field: each is visible while nothing is hidden and gone afterwards (synthetic store, no
network)."""

import json
import re
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_knowledge import AUTHORITY, no_network, put  # noqa: E402,F401
from test_library_protection import EVERYTHING, block, refuse  # noqa: E402
from test_redaktion import client, data, root  # noqa: E402,F401

from open_intelligence.acquisition.deletion import delete_original  # noqa: E402
from open_intelligence.cases import cli as case_cli  # noqa: E402
from open_intelligence.cases.store import CaseStore, FoundBy  # noqa: E402
from open_intelligence.cli_common import context  # noqa: E402
from open_intelligence.data.scope import ScopeContext  # noqa: E402


# The one rule of what may be shown is ``ScopeContext.show_states`` (``show_state`` asks it for one original). A test
# that decides the state of single originals replaces it by one question per original (``by_one``); ``REAL_STATE``
# is the stored answer for one.
REAL_STATES = getattr(ScopeContext, "show_states", None)   # None on a tree before Paket 8


def REAL_STATE(self, sha256, operations, *, authority):
    return REAL_STATES(self, [sha256], operations, authority=authority)[sha256]


def by_one(monkeypatch, state):
    monkeypatch.setattr(ScopeContext, "show_states", lambda self, sha256s, operations, *, authority: {
        sha256: state(self, sha256, operations, authority=authority) for sha256 in dict.fromkeys(sha256s)})

LABEL = "Markierwortbeschriftung"
NOTE = "Markierwortnotiz"
LINK = "https://example.test/markierwortlink"
DETAIL = "Markierwortfundweg"
TEXT = "Ein zweites Dokument mit eigenem Wortlaut über Depotkosten."
CHANGES = ("block", "public block", "refuse", "delete", "unavailable")


def cli(root, *argv):
    return case_cli.main([*argv, "--actor", "jutta", "--store", str(root), "--workspace", "fall"])


def hidden_member(root, *, public=False):
    """A second original as source and target of the case, with a marker word in every free field."""
    doc = put(root, TEXT, "zwei.txt", **({"workspace": None} if public else {}))
    cases = CaseStore(context(root, "fall"))
    for role in ("source", "target"):
        cases.add("altersvorsorge", doc.sha256, role=role, label=LABEL, note=NOTE, link=LINK, authority=AUTHORITY,
                  actor="jutta", found_by=FoundBy.of("manual", detail=DETAIL))
    return doc


def change(root, monkeypatch, doc, how):
    if how == "block":
        block(root, doc)
    elif how == "public block":
        block(root, doc, None)
    elif how == "refuse":
        refuse(monkeypatch, doc.retrieval_id)
    elif how == "delete":
        assert delete_original(context(root, "fall"), EVERYTHING, doc.retrieval_id, actor="jutta").complete
    elif how == "unavailable":
        real = ScopeContext.original_blocked

        def unreadable(self, sha256):
            if sha256 == doc.sha256:
                raise sqlite3.OperationalError("database is locked")
            return real(self, sha256)
        monkeypatch.setattr(ScopeContext, "original_blocked", unreadable)
        # the one rule asks the block data once for all originals; here its answer is open for this one only
        by_one(monkeypatch, lambda self, sha256, operations, *, authority:
               "unavailable" if sha256 == doc.sha256 else REAL_STATE(self, sha256, operations, authority=authority))


def views(root, capsys, claim) -> dict[str, str]:
    c = client(root)
    capsys.readouterr()
    assert cli(root, "show", "altersvorsorge") == 0
    text = capsys.readouterr().out
    assert cli(root, "show", "altersvorsorge", "--json") == 0
    as_json = capsys.readouterr().out
    return {"case page": c.get("/fall/altersvorsorge").text, "claim page": c.get(f"/aussage/{claim}").text,
            "case show": text, "case show --json": as_json}


def markers(doc) -> dict[str, str]:
    return {"label": LABEL, "note": NOTE, "link": LINK, "detail": DETAIL, "sha256": doc.sha256[:12],
            "retrieval id": doc.retrieval_id}


# Where each marker stands while nothing is hidden (the claim page names documents only in its pickers).
SHOWN_IN = {"case page": ("label", "link", "sha256"), "claim page": ("label", "sha256"),
            "case show": ("label", "detail", "sha256"), "case show --json": ("label", "note", "link", "detail",
                                                                             "sha256", "retrieval id")}


def _options(page: str) -> list[str]:
    return re.findall(r"<option value='[^']*'>[^<]*</option>", page)


def _member_rows(page: str) -> list[str]:
    """The rows of the document table of a case page (one per member)."""
    table = page[page.index('id="dokumente"'):]
    return re.findall(r"<tr><td>.*?</tr>", table[:table.index("</table>")], re.S)


def test_every_marker_is_visible_while_nothing_is_hidden(root, data, capsys):
    doc = hidden_member(root)
    seen = views(root, capsys, data["claim"])
    for view, fields in SHOWN_IN.items():
        for field in fields:
            assert markers(doc)[field] in seen[view], (view, field)
    # the document picker offers it as S2 and T1, the Fassung picker as T1 (case page and claim page alike)
    assert sum(LABEL in o for o in _options(seen["case page"])) == 3
    assert sum(LABEL in o for o in _options(seen["claim page"])) == 3


@pytest.mark.parametrize("how", CHANGES)
def test_a_member_that_may_not_be_shown_is_named_nowhere(root, data, capsys, monkeypatch, how):
    public = how == "public block"
    doc = hidden_member(root, public=public)
    change(root, monkeypatch, doc, how)
    seen = views(root, capsys, data["claim"])
    for view, page in seen.items():
        for field, marker in markers(doc).items():
            assert marker not in page, (how, view, field)
    # the permitted member stays named, offered and numbered as before
    assert "Verband &lt;b&gt;X&lt;/b&gt;" in seen["case page"] and "Verband <b>X</b>" in seen["case show"]
    assert any("S1 – Verband" in o for o in _options(seen["case page"]))
    assert any("S1 – Verband" in o for o in _options(seen["claim page"]))
    # the hidden member keeps its rows, number and role, and says why it names nothing
    shown = "[derzeit nicht prüfbar]" if how == "unavailable" else "[gesperrt]"
    rows = _member_rows(seen["case page"])
    assert len(rows) == 3 and sum(shown in r for r in rows) == 2 and "<td>S1</td>" in rows[0]
    assert "<td>T1</td>" in rows[2] and "Fassung" in rows[2] and "Stellungnahme" in rows[1]
    assert seen["case show"].count(shown) == 2
    members = json.loads(seen["case show --json"])["members"]
    hidden = [m for m in members if m.get("hidden")]
    assert len(members) == 3 and len(hidden) == 2
    assert {m["role"] for m in hidden} == {"source", "target"}
    assert all(m["uncheckable"] is (how == "unavailable") for m in hidden)
    assert all(m[k] is None for m in hidden for k in ("label", "note", "link", "sha256", "retrieval_id", "pointer"))
    assert all(m["found_by"] == {"method": "manual"} for m in hidden)
    assert not any("hidden" in m for m in members if not m.get("hidden"))


@pytest.mark.parametrize("how", ["block", "refuse"])
def test_the_label_search_does_not_find_a_hidden_member(root, data, capsys, monkeypatch, how):
    doc = hidden_member(root)
    c = client(root)
    before = c.get("/fall/altersvorsorge", params={"q": LABEL.lower()}).text
    assert len(_member_rows(before)) == 2
    change(root, monkeypatch, doc, how)
    after = c.get("/fall/altersvorsorge", params={"q": LABEL.lower()}).text
    assert _member_rows(after) == []
    # the hidden member is still listed without a search
    assert len(_member_rows(c.get("/fall/altersvorsorge").text)) == 3


def test_the_label_stays_stored_and_comes_back_when_the_block_ends(root, data, capsys, monkeypatch):
    doc = hidden_member(root)
    with monkeypatch.context() as m:
        refuse(m, doc.retrieval_id)
        assert LABEL not in views(root, capsys, data["claim"])["case page"]
    stored = CaseStore(context(root, "fall")).members("altersvorsorge")
    assert [m.label for m in stored if m.sha256 == doc.sha256] == [LABEL, LABEL]
    assert all(m.note == NOTE and m.link == LINK and m.found_by.detail == DETAIL for m in stored
               if m.sha256 == doc.sha256)
    assert LABEL in views(root, capsys, data["claim"])["case page"]


def test_the_state_of_an_original_is_asked_once_per_page(root, data, capsys, monkeypatch):
    """Both members of one original are decided by one question (the cost grows with the members of the case)."""
    doc = hidden_member(root)
    cases = CaseStore(context(root, "fall"))
    asked = []
    real = REAL_STATE

    def counting(self, sha256, operations, *, authority):
        asked.append(sha256)
        return real(self, sha256, operations, authority=authority)
    by_one(monkeypatch, counting)
    shown = cases.members_shown("altersvorsorge", authority=AUTHORITY)
    assert asked.count(doc.sha256) == 1 and len(shown) == 3
    assert [s.member.id for s in shown] == [m.id for m in cases.members("altersvorsorge")]


def test_a_picker_does_not_offer_a_hidden_document_but_keeps_the_numbers(root, data, monkeypatch):
    from open_intelligence.knowledge import marks
    doc = hidden_member(root)
    ctx = context(root, "fall")
    assert list(marks.offered_documents(ctx, "altersvorsorge", authority=AUTHORITY)) == ["S1", "S2", "T1"]
    refuse(monkeypatch, doc.retrieval_id)
    assert list(marks.offered_documents(ctx, "altersvorsorge", authority=AUTHORITY)) == ["S1"]
    # the numbering of the case is not moved: S2 and T1 still name the hidden original
    assert list(marks.documents(ctx, "altersvorsorge")) == ["S1", "S2", "T1"]


def test_a_member_that_cannot_be_read_is_named_by_its_label_only_while_it_may_be_shown(root, data, monkeypatch):
    """The message of a member whose original cannot be read (``case compare``, ``case package`` …) names its label
    while the original may be shown here now, and only its number once it may not."""
    from open_intelligence.cases.store import Unreadable
    from open_intelligence.documents import source_text
    doc = hidden_member(root)
    cases = CaseStore(context(root, "fall"))
    member = next(m for m in cases.members("altersvorsorge") if m.sha256 == doc.sha256)
    with monkeypatch.context() as m:   # a reading that fails while the original may be shown: named as before
        def broken(*args, **kwargs):
            raise source_text.OriginalError("cannot be read now")
        m.setattr(source_text, "read_permitted", broken)
        with pytest.raises(Unreadable) as error:
            cases.text(member, authority=AUTHORITY)
        assert LABEL in str(error.value)
    refuse(monkeypatch, doc.retrieval_id)
    with pytest.raises(Unreadable) as error:
        cases.text(member, authority=AUTHORITY)
    assert LABEL not in str(error.value) and f"member {member.id} ([gesperrt])" in str(error.value)
    assert error.value.member is member


@pytest.mark.parametrize("how", ["block", "public block", "refuse", "delete"])
def test_the_message_of_a_hidden_member_names_neither_its_label_nor_its_original(root, data, monkeypatch, how):
    """While the original may not be shown here now, the reason is replaced too: number, marker and the state,
    nothing a store said of the original (its SHA-256 among it)."""
    from open_intelligence.cases.store import Unreadable
    doc = hidden_member(root, public=how == "public block")
    cases = CaseStore(context(root, "fall"))
    member = next(m for m in cases.members("altersvorsorge") if m.sha256 == doc.sha256)
    change(root, monkeypatch, doc, how)
    with pytest.raises(Unreadable) as error:
        cases.text(member, authority=AUTHORITY)
    state = "blocked" if "block" in how else "withdrawn"
    said = str(error.value)
    assert said == f"member {member.id} ([gesperrt]): may not be read here now ({state})"
    assert error.value.reason == f"may not be read here now ({state})"
    for marker in markers(doc).values():
        assert marker not in said


def test_a_member_that_cannot_be_checked_now_says_so_and_names_nothing(root, data, monkeypatch):
    from open_intelligence.cases.store import Unreadable
    from open_intelligence.documents import source_text
    doc = hidden_member(root)
    cases = CaseStore(context(root, "fall"))
    member = next(m for m in cases.members("altersvorsorge") if m.sha256 == doc.sha256)

    def broken(*args, **kwargs):
        raise source_text.OriginalError(f"the text of original {doc.sha256[:12]} cannot be read")
    monkeypatch.setattr(source_text, "read_permitted", broken)
    by_one(monkeypatch, lambda self, sha256, operations, *, authority: "unavailable")
    with pytest.raises(Unreadable) as error:
        cases.text(member, authority=AUTHORITY)
    assert str(error.value) == f"member {member.id} ([derzeit nicht prüfbar]): may not be read here now (unavailable)"


# --- a newer version of a hidden member is named by nothing ----------------------------------------------------------

def versioned_member(root):
    """A member from a source with a newer stored version (not a hand import: those have no versions)."""
    from open_intelligence.acquisition.common import public_restrictions
    from open_intelligence.data.original_store import OriginalRecord

    def stored(text, at):
        record = OriginalRecord(text.encode(), "dip", "drucksache-text", "markierwort-1", "https://example.test/m",
                                "https://example.test/m", at, "text/plain", 200, {})
        return context(root, "fall").originals().put(record, restrictions=public_restrictions(),
                                                      authority=AUTHORITY).retrieval
    old = stored("Die erste Fassung über Depotkosten.", "2026-11-17T10:00:00+00:00")
    new = stored("Die zweite Fassung über Depotkosten, geändert.", "2026-12-01T10:00:00+00:00")
    CaseStore(context(root, "fall")).add("altersvorsorge", old.sha256, role="target", label=LABEL,
                                         authority=AUTHORITY, actor="jutta", found_by=FoundBy.of("manual"))
    return old, new


def newer_views(root, capsys) -> dict[str, str]:
    c = client(root)
    capsys.readouterr()
    assert cli(root, "show", "altersvorsorge") == 0
    text = capsys.readouterr().out
    assert cli(root, "show", "altersvorsorge", "--json") == 0
    return {"case page": c.get("/fall/altersvorsorge").text, "case show": text,
            "case show --json": capsys.readouterr().out}


def test_a_newer_version_is_named_while_the_member_is_shown(root, data, capsys):
    old, new = versioned_member(root)
    seen = newer_views(root, capsys)
    assert "Neuere Fassung" in seen["case page"] and new.sha256[:12] in seen["case page"]
    assert new.sha256[:12] in seen["case show"]
    assert [n["newer_sha256"] for n in json.loads(seen["case show --json"])["newer_versions"]] == [new.sha256]


def test_a_block_between_the_two_passes_names_no_newer_version(root, data, capsys, monkeypatch):
    """The original is blocked just before the members are decided: a newer version found before would name it."""
    old, new = versioned_member(root)
    real = CaseStore.members_shown

    def blocking_first(self, *args, **kwargs):
        if not self.ctx.original_blocked(old.sha256):
            block(root, old)
        return real(self, *args, **kwargs)
    monkeypatch.setattr(CaseStore, "members_shown", blocking_first)
    seen = newer_views(root, capsys)
    for view, page in seen.items():
        assert LABEL not in page and old.sha256[:12] not in page and new.sha256[:12] not in page, view
    assert "Neuere Fassung" not in seen["case page"]
    assert json.loads(seen["case show --json"])["newer_versions"] == []


def test_the_newer_versions_follow_the_states_the_members_were_shown_by(root, data, capsys, monkeypatch):
    """The state of the original changes back after the members were decided: still nothing is named of the newer
    version of a member that the page shows as hidden."""
    old, new = versioned_member(root)
    real_shown, real_state = CaseStore.members_shown, REAL_STATE
    deciding = []

    def flipped(self, sha256, operations, *, authority):
        if deciding and sha256 == old.sha256:
            return "blocked"
        return real_state(self, sha256, operations, authority=authority)

    def shown(self, *args, **kwargs):
        deciding.append(True)
        try:
            return real_shown(self, *args, **kwargs)
        finally:
            deciding.clear()
    by_one(monkeypatch, flipped)
    monkeypatch.setattr(CaseStore, "members_shown", shown)
    seen = newer_views(root, capsys)
    # (the pickers decide by a question of their own, outside the flip: only the members and newer versions count)
    seen["case page"] = "".join(_member_rows(seen["case page"]))
    for view, page in seen.items():
        assert LABEL not in page and old.sha256[:12] not in page and new.sha256[:12] not in page, view
    assert "Neuere Fassung" not in seen["case page"] and "[gesperrt]" in seen["case page"]
    assert json.loads(seen["case show --json"])["newer_versions"] == []
    assert sum(m.get("hidden", False) for m in json.loads(seen["case show --json"])["members"]) == 1


# --- the list of removed documents --------------------------------------------------------------------------------

def _removed(page: str) -> str:
    return page[page.index("Entfernte Dokumente"):]


@pytest.mark.parametrize("how", ["block", "refuse", "unavailable"])
def test_a_removed_document_is_named_by_no_sha256_while_hidden(root, data, monkeypatch, how):
    doc = hidden_member(root)
    cases = CaseStore(context(root, "fall"))
    for member in [m for m in cases.members("altersvorsorge") if m.sha256 == doc.sha256]:
        cases.remove("altersvorsorge", member.id, reason="Markierwortgrund", actor="jutta", authority=AUTHORITY)
    c = client(root)
    before = _removed(c.get("/fall/altersvorsorge").text)
    assert doc.sha256[:12] in before and "Markierwortgrund" in before
    change(root, monkeypatch, doc, how)
    after = _removed(c.get("/fall/altersvorsorge").text)
    assert doc.sha256[:12] not in after and "Markierwortgrund" not in after
    assert after.count("entfernt von jutta") == 2
    notes = cases.removals("altersvorsorge", authority=AUTHORITY)
    assert [(n["sha256"], n["reason"], n["role"]) for n in notes] == [(None, None, "source"), (None, None, "target")]
    mark = "[derzeit nicht prüfbar]" if how == "unavailable" else "[gesperrt]"     # in place of the reason (mark_for)
    assert [n["mark"] for n in notes] == [mark, mark] and after.count("entfernt von jutta") == after.count(mark)
    with sqlite3.connect(cases.path) as db:   # stored as before
        assert {r[0] for r in db.execute("SELECT sha256 FROM member_removals")} == {doc.sha256}


# --- a comparison that cannot read a hidden original ---------------------------------------------------------------

def compare(root, tmp_path, capsys, doc) -> tuple[int, str]:
    from open_intelligence.comparison import cli as compare_cli, run
    order = {"format": run.ORDER_FORMAT, "title": "Markierwortvergleich",
             "sources": [{"label": "Erste", "sha256": doc.sha256}],
             "targets": [{"label": "Zweite", "sha256": doc.sha256}]}
    path = tmp_path / "auftrag.json"
    path.write_text(json.dumps(order), encoding="utf-8")
    capsys.readouterr()
    code = compare_cli.main([str(path), "--actor", "jutta", "--store", str(root), "--workspace", "fall",
                             "--out", str(tmp_path / "aus")])
    return code, capsys.readouterr().err


@pytest.mark.parametrize("how", ["block", "public block", "refuse", "delete"])
def test_a_comparison_names_a_hidden_original_by_its_key_only(root, data, tmp_path, capsys, monkeypatch, how):
    doc = hidden_member(root, public=how == "public block")
    change(root, monkeypatch, doc, how)
    code, said = compare(root, tmp_path, capsys, doc)
    if how == "delete":
        assert code != 0 and said.strip() == "Comparison not possible: document S1 is not stored here"
    else:
        state = "withdrawn" if how == "refuse" else "blocked"
        assert code != 0 and said.strip() == f"Comparison not possible: document S1 may not be read here now ({state})"
    assert doc.sha256[:12] not in said


def test_a_comparison_says_of_an_original_never_stored_here_what_it_says_of_a_deleted_one(root, data, tmp_path,
                                                                                         capsys):
    """A deleted original, once cleaned up, cannot be told from one that was never stored here (a mistyped SHA-256
    in a hand-written order): both are named by their key alone, as not stored here, and neither as withdrawn."""
    from types import SimpleNamespace
    code, said = compare(root, tmp_path, capsys, SimpleNamespace(sha256="f" * 64))
    assert code != 0 and said.strip() == "Comparison not possible: document S1 is not stored here"
    assert "withdrawn" not in said and "f" * 12 not in said


def test_a_comparison_that_fails_on_a_shown_original_says_what_failed(root, data, tmp_path, capsys, monkeypatch):
    """Nothing hidden: the message stays as it was, with the original named."""
    from open_intelligence.documents import source_text
    doc = hidden_member(root)

    def broken(ctx, authority, digest, *args, **kwargs):
        raise source_text.OriginalError(f"the text of original {digest[:12]} cannot be read")
    monkeypatch.setattr("open_intelligence.comparison.run.read_permitted", broken)
    code, said = compare(root, tmp_path, capsys, doc)
    assert code != 0 and said.strip() == f"Comparison not possible: the text of original {doc.sha256[:12]} cannot be read"


# --- round 3: an OSError, an open answer, the refusals of collecting and adding, the package's note ------------------

@pytest.mark.parametrize("how", ["block", "refuse"])
def test_an_os_error_reading_a_hidden_member_names_neither_its_label_nor_its_original(root, data, monkeypatch, how):
    """Reading fails with an OSError (its text may name the file) while the original may not be shown here now: the
    message names the member's number, the marker and the state, as for any other failure."""
    from open_intelligence.cases.store import Unreadable
    from open_intelligence.documents import source_text
    doc = hidden_member(root)
    cases = CaseStore(context(root, "fall"))
    member = next(m for m in cases.members("altersvorsorge") if m.sha256 == doc.sha256)
    change(root, monkeypatch, doc, how)

    def broken(*args, **kwargs):
        raise OSError(f"cannot open {doc.sha256}")
    monkeypatch.setattr(source_text, "read_permitted", broken)
    with pytest.raises(Unreadable) as error:
        cases.text(member, authority=AUTHORITY)
    state = "blocked" if how == "block" else "withdrawn"
    said = str(error.value)
    assert said == f"member {member.id} ([gesperrt]): may not be read here now ({state})"
    for marker in markers(doc).values():
        assert marker not in said


def test_a_comparison_that_cannot_check_an_original_now_names_it_by_its_key_only(root, data, tmp_path, capsys,
                                                                                monkeypatch):
    """The reading fails with a message naming the original while its state is an open answer (``unavailable``):
    the comparison names the document by its key and that state, not by its SHA-256."""
    from open_intelligence.documents import source_text
    doc = hidden_member(root)

    def broken(ctx, authority, digest, *args, **kwargs):
        raise source_text.OriginalError(f"the text of original {digest[:12]} cannot be read")
    monkeypatch.setattr("open_intelligence.comparison.run.read_permitted", broken)
    by_one(monkeypatch, lambda self, sha256, operations, *, authority: "unavailable")
    code, said = compare(root, tmp_path, capsys, doc)
    assert code != 0 and said.strip() == "Comparison not possible: document S1 may not be read here now (unavailable)"
    assert doc.sha256[:12] not in said


@pytest.mark.parametrize("how", ["block", "refuse"])
def test_adding_a_hidden_original_by_hand_names_nothing_of_it(root, data, capsys, monkeypatch, how):
    """``case add`` of an original that may not be read here now: refused, and the message names neither its
    SHA-256 (nor a part of it) nor anything else of it; the person knows what they typed."""
    doc = put(root, TEXT, "zwei.txt")
    change(root, monkeypatch, doc, how)
    capsys.readouterr()
    assert cli(root, "add", "altersvorsorge", doc.sha256, "--role", "source", "--label", LABEL) != 0
    out = capsys.readouterr()
    state = "blocked" if how == "block" else "withdrawn"
    assert out.err == f"case add: an original may not be read here now ({state}); it is not added to a case\n"
    assert doc.sha256[:12] not in out.out + out.err and LABEL not in out.out + out.err


def test_a_collection_reports_each_hidden_original_once_and_names_none(root, data):
    """Two originals that may not be read here now, each proposed twice: two problem lines, one per original, and
    neither names its original."""
    from open_intelligence.cases.intake import Intake, Refused
    first, second = put(root, TEXT, "zwei.txt"), put(root, TEXT + " Noch einer.", "drei.txt")
    block(root, first)
    block(root, second)
    intake = Intake(CaseStore(context(root, "fall")), "altersvorsorge", authority=AUTHORITY, actor="jutta")
    for doc in (first, second, first, second):
        answer = intake.propose({"sha256": doc.sha256}, key=f"k-{doc.sha256}", role="source", label=LABEL,
                                found_by=FoundBy.of("manual"))
        assert isinstance(answer, Refused)
    assert intake.report.problems == ["a document found here is blocked here; it is not added to the case"] * 2
    for doc in (first, second):
        assert doc.sha256[:12] not in "".join(intake.report.problems)


def test_the_draft_bills_of_a_case_report_each_hidden_register_entry_once_and_name_none(root, data):
    from open_intelligence.cases.collect import drafts_of_case, stored_draft_bills
    from open_intelligence.cases.intake import Intake
    cases = CaseStore(context(root, "fall"))
    entries = [put(root, json.dumps({"registerNumber": f"R00000{n}"}), f"eintrag{n}.json") for n in (1, 2)]
    for entry in entries:
        cases.add("altersvorsorge", entry.sha256, role="hint", label=LABEL, authority=AUTHORITY, actor="jutta",
                  found_by=FoundBy.of("lobbyregister"))
        block(root, entry)
    line = "a register entry of the case is blocked here; no draft bill is taken from it"
    assert stored_draft_bills(cases, "altersvorsorge", AUTHORITY).problems == [line, line]
    intake = Intake(cases, "altersvorsorge", authority=AUTHORITY, actor="jutta")
    drafts_of_case(intake)
    drafts_of_case(intake)   # met again in the same run: still once per entry
    assert intake.report.problems == [line, line]
    for entry in entries:
        assert entry.sha256[:12] not in "".join(intake.report.problems)


def test_the_package_names_no_newer_version_of_a_member_it_decided_to_hide(tmp_path, capsys, monkeypatch):
    """The state of a compared member's original is decided once (``CaseStore.members_shown``); it changes back
    afterwards: neither the note of ``case package`` nor its release note names the member or a newer version."""
    import test_p7_neuere_fassung as nf
    root = tmp_path / "p7"
    from open_intelligence.data.scope import WorkspaceRegistry
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    letter = nf.put(root, "Wir schlagen vor: " + nf.SHARED + ". Ende.", provider="lobbyregister", record="sg1")
    law = nf.put(root, "Begründung. " + nf.SHARED.replace("ergeben", "haben") + ". Ende.")
    from open_intelligence.comparison import run as comparison
    order = tmp_path / "order.json"
    order.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "Fall", "settings": {"min_tokens": 8},
                                 "sources": [{"label": "Verband: Stellungnahme", "sha256": letter.sha256}],
                                 "targets": [{"label": LABEL, "sha256": law.sha256}]}))
    assert nf.cli(root, "import", "f", str(order)) == 0
    newer = nf.put(root, "Begründung, berichtigt. " + nf.SHARED + ". Ende.", at=nf.LATE)
    real_shown, real_state = CaseStore.members_shown, REAL_STATE
    deciding = []

    def flipped(self, sha256, operations, *, authority):
        if deciding and sha256 == law.sha256:
            return "blocked"
        return real_state(self, sha256, operations, authority=authority)

    def shown(self, *args, **kwargs):
        deciding.append(True)
        try:
            return real_shown(self, *args, **kwargs)
        finally:
            deciding.clear()
    by_one(monkeypatch, flipped)
    monkeypatch.setattr(CaseStore, "members_shown", shown)
    out = tmp_path / "paket"
    capsys.readouterr()
    assert nf.package(root, out) == 0
    err = capsys.readouterr().err
    assert "case package: note" not in err and LABEL not in err and newer.sha256[:12] not in err
    note = json.loads((out / "freigabe.json").read_text())
    assert "newer_versions" not in note
    assert "Neuere Fassungen" not in (out / "freigabe.html").read_text()


def test_the_package_names_a_newer_version_of_a_shown_member(tmp_path, capsys):
    """Nothing hidden: the note and the release note name it as before."""
    import test_p7_neuere_fassung as nf
    root = tmp_path / "p7"
    from open_intelligence.data.scope import WorkspaceRegistry
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    letter = nf.put(root, "Wir schlagen vor: " + nf.SHARED + ". Ende.", provider="lobbyregister", record="sg1")
    law = nf.put(root, "Begründung. " + nf.SHARED.replace("ergeben", "haben") + ". Ende.")
    from open_intelligence.comparison import run as comparison
    order = tmp_path / "order.json"
    order.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "Fall", "settings": {"min_tokens": 8},
                                 "sources": [{"label": "Verband: Stellungnahme", "sha256": letter.sha256}],
                                 "targets": [{"label": LABEL, "sha256": law.sha256}]}))
    assert nf.cli(root, "import", "f", str(order)) == 0
    nf.put(root, "Begründung, berichtigt. " + nf.SHARED + ". Ende.", at=nf.LATE)
    out = tmp_path / "paket"
    capsys.readouterr()
    assert nf.package(root, out) == 0
    assert f"case package: note: member 2 ({LABEL}): the source has a newer version" in capsys.readouterr().err
    assert [n["label"] for n in json.loads((out / "freigabe.json").read_text())["newer_versions"]] == [LABEL]
