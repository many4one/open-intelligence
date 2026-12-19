"""Paket 10 (#207), Teil A (owner decisions 3 and 4 of 19.12.2026): what was typed into a case (its title and
question, the label, note and link of a member, the query and note of a recorded search) follows the one rule of
typed fields on every output of the case to third parties, not only on its package: ``case order --output`` and
``case coverage --out`` check the whole case as a package does, early (inside the staging, after the subject) and
once more in the decision (``made_from(fields={})``). The member link is checked for hidden wording only, not for
``[[``. A refusal writes nothing and names the field, never the wording."""

import json

import pytest

from open_intelligence.cases import coverage as coverage_mod
from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from test_case_package import case, cli, no_network, root  # noqa: F401 - fixtures
from test_p9_hostile_article import H, carries, files
from test_p9_hostile_package import hide, pack, stored

FIELDS = ("title", "question", "label", "note", "link", "query", "search note")


def typed(root, field, text=H):
    """``text`` typed into ``field`` of case f (before anything is hidden: ``case correct`` refuses hidden wording)."""
    cases = CaseStore(context(root, "fall"))
    if field in ("query", "search note"):
        query, note = (text, "erste Suche") if field == "query" else ("Altersvorsorge", text)
        cases.record_search("f", source="lobbyregister", query=query, found=1, taken=1, actor="tester", note=note)
        return
    if field == "link":      # no command corrects a link; ``case add --link`` and ``case import`` take any text after it
        member = cases.compared("f")[0]
        with cases._db() as db:
            db.execute("UPDATE members SET link = ? WHERE id = ?", ("https://example.test/" + text, member.id))
        return
    option = {"title": ("--title",), "question": ("--question",), "label": ("--member", "1", "--label"),
              "note": ("--member", "1", "--note")}[field]
    assert cli(root, "correct", "f", *option, text) == 0


def order(root, out):
    return cli(root, "order", "f", "--output", str(out))


def coverage(root, out):
    return cli(root, "coverage", "f", "--out", str(out))


WAYS = {"order": (order, "auftrag.json", "no order file: "), "coverage": (coverage, "abdeckung.html",
                                                                          "no coverage page: ")}
NAMED = {"title": "the title of the case", "question": "the question of the case", "label": "the label of member 1",
         "note": "the note of member 1", "link": "the link of member", "query": "the query of search 1",
         "search note": "the note of search 1"}


def beside_the_case(root) -> dict:
    """Every file of the store except the knowledge database (the hidden claim) and the case database (what was typed
    into the case, stored there by design): the records a refusal leaves carry nothing of it."""
    return {name: data for name, data in stored(root).items() if "cases.sqlite3" not in name}


def written(tmp_path) -> dict:
    return {p.name: p.read_bytes() for p in tmp_path.iterdir() if p.is_file()}


@pytest.mark.parametrize("way", sorted(WAYS))
@pytest.mark.parametrize("field", FIELDS)
def test_hidden_wording_typed_into_a_case_reaches_neither_its_order_file_nor_its_coverage_page(
        root, case, tmp_path, capsys, field, way):
    typed(root, field)
    hide(root)
    make, name, refusal = WAYS[way]
    out = tmp_path / "aus" / name
    out.parent.mkdir()
    capsys.readouterr()
    assert make(root, out) != 0
    said = capsys.readouterr()
    assert not out.exists() and written(out.parent) == {}
    assert refusal in said.err and NAMED[field] in said.err
    assert carries({"out": said.out, "err": said.err}) == []
    assert carries(beside_the_case(root)) == []


@pytest.mark.parametrize("way", sorted(WAYS))
@pytest.mark.parametrize("field", FIELDS)
def test_the_case_fields_are_put_out_when_nothing_is_hidden(root, case, tmp_path, field, way):
    """The test above rests on this: without anything hidden, the output is made (and the field reaches it where the
    output carries it)."""
    typed(root, field)
    make, name, _ = WAYS[way]
    out = tmp_path / name
    assert make(root, out) == 0
    assert out.is_file()


def test_the_order_file_carries_every_field_it_names(root, case, tmp_path):
    for field in ("title", "question", "label", "note", "link"):
        typed(root, field, f"{H} ({field})")
    out = tmp_path / "auftrag.json"
    assert order(root, out) == 0
    text = out.read_text(encoding="utf-8")
    assert all(f"{H} ({field})" in text for field in ("title", "label", "note", "link"))


def test_the_link_is_checked_for_hidden_wording_on_the_package_too(root, case, tmp_path, capsys):
    typed(root, "link")
    hide(root)
    out = tmp_path / "paket"
    capsys.readouterr()
    assert pack(root, out) != 0
    assert "no package: the link of member" in capsys.readouterr().err
    assert carries(files(out) if out.is_dir() else {}) == []


@pytest.mark.parametrize("way", sorted(WAYS))
def test_brackets_in_a_link_are_no_obstacle(root, case, tmp_path, way):
    """Owner decision 4: the link is checked for hidden wording only; ``[[`` is a rule for what a person typed as
    text, and a URL may hold brackets."""
    cases = CaseStore(context(root, "fall"))
    member = cases.compared("f")[0]
    with cases._db() as db:
        db.execute("UPDATE members SET link = ? WHERE id = ?", ("https://example.test/a?x=[[1]]", member.id))
    make, name, _ = WAYS[way]
    assert make(root, tmp_path / name) == 0


@pytest.mark.parametrize("way", sorted(WAYS))
def test_a_typed_title_with_a_mark_opening_is_refused(root, case, tmp_path, capsys, way):
    """The ``[[`` rule of typed fields reaches these outputs as it reaches the package (the title of the case)."""
    assert cli(root, "correct", "f", "--title", "Fall [[A1]]") != 0      # refused where it is typed
    cases = CaseStore(context(root, "fall"))
    with cases._db() as db:
        db.execute("UPDATE cases SET title = ? WHERE name = 'f'", ("Fall [[A1]]",))
    make, name, refusal = WAYS[way]
    capsys.readouterr()
    assert make(root, tmp_path / name) != 0
    err = capsys.readouterr().err
    assert refusal + "the title of the case" in err
    assert not (tmp_path / name).exists()


# -- hidden while the output is made: the decision refuses on its own ------------------------------------------------

def _during(monkeypatch, way, action):
    """Run ``action`` once while ``way`` is building its content: after the early check, before the decision."""
    if way == "order":
        original = CaseStore.shown_order

        def shown_order(self, *args, **kwargs):
            action()
            return original(self, *args, **kwargs)
        monkeypatch.setattr(CaseStore, "shown_order", shown_order)
    else:
        original = coverage_mod.build

        def build(*args, **kwargs):
            action()
            return original(*args, **kwargs)
        monkeypatch.setattr(coverage_mod, "build", build)


@pytest.mark.parametrize("way", sorted(WAYS))
@pytest.mark.parametrize("field", FIELDS)
def test_wording_hidden_while_the_output_is_made_is_refused_by_the_decision(root, case, tmp_path, capsys,
                                                                            monkeypatch, field, way):
    typed(root, field)
    _during(monkeypatch, way, lambda: hide(root))
    make, name, _ = WAYS[way]
    out = tmp_path / "aus" / name
    out.parent.mkdir()
    capsys.readouterr()
    assert make(root, out) != 0
    said = capsys.readouterr()
    assert written(out.parent) == {}
    assert NAMED[field] in said.err and carries({"out": said.out, "err": said.err}) == []
    assert carries(beside_the_case(root)) == []


@pytest.mark.parametrize("way", sorted(WAYS))
def test_wording_hidden_and_the_label_corrected_while_the_output_is_made_is_refused(root, case, tmp_path, capsys,
                                                                                    monkeypatch, way):
    """The output was built with the old label; a correction to clean text meanwhile must not let it leave."""
    typed(root, "label")

    def hide_and_correct():
        hide(root)
        assert cli(root, "correct", "f", "--member", "1", "--label", "Verband: Stellungnahme") == 0
    _during(monkeypatch, way, hide_and_correct)
    make, name, _ = WAYS[way]
    out = tmp_path / "aus" / name
    out.parent.mkdir()
    capsys.readouterr()
    assert make(root, out) != 0
    said = capsys.readouterr()
    assert written(out.parent) == {}
    assert carries({"out": said.out, "err": said.err}) == []


# -- without anything hidden: the bytes of before --------------------------------------------------------------------

def test_without_anything_hidden_the_order_file_is_what_case_order_shows(root, case, tmp_path, capsys):
    CaseStore(context(root, "fall")).record_search("f", source="lobbyregister", query="Altersvorsorge", found=3,
                                                   taken=3, actor="tester", note="erste Suche")
    capsys.readouterr()
    assert cli(root, "order", "f") == 0
    shown = capsys.readouterr().out
    out = tmp_path / "auftrag.json"
    assert order(root, out) == 0
    assert out.read_text(encoding="utf-8") == shown
    assert json.loads(shown)["sources"][0]["link"] == "https://www.lobbyregister.bundestag.de/sg1.pdf"
