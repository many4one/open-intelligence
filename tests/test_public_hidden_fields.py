"""What was typed into a case or given to its outputs, and the text of a report, repeats no wording that is hidden in
the public area either (found on 25.12.2026): until then only the wordings hidden in the workspace itself were asked,
while a hidden place of a document counted in both. The rule is the one of typed fields
(``articles.plain_field_obstacles``), so every caller has it: package, order file, coverage page, report, ``case
correct``, the list of released packages and the purpose of a share."""

import sqlite3

import pytest

from open_intelligence.cases import package as package_mod
from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from open_intelligence.knowledge import articles, store as knowledge_store
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion.messages import german
from test_case_package import REPORT, case, cli, fake_pdf, no_network, root  # noqa: F401 - fixtures
from test_p10_falltexte import FIELDS as TYPED, coverage, order, typed
from test_p9_hostile_article import H, carries
from test_p9_hostile_package import FIELDS as GIVEN, pack, stored
from test_research import EVERYTHING


def hide_public(root, *, letter=None, target="claim", reason="privacy"):
    """H hidden in the public area: the text of a claim there or, with ``letter``, a quote of this document."""
    k = KnowledgeStore(context(root, None), EVERYTHING)
    if letter is None:
        number = k.add_claim(H, kind="hypothese", rendering="interpretation", actor="tester")
        k.block("claim", number, reason=reason, actor="tester")
        return f"claim A{number}"
    made = k.add_claim_with_quote("Eigene Aussage dazu.", kind="quellenaussage", rendering="sinngemaess", actor="tester",
                                  sha256=letter, quote=H)
    [evidence] = k.evidence(made["claim"])
    k.block(target, evidence["id"] if target == "evidence" else made["claim"], reason=reason, actor="tester")
    return f"evidence {evidence['id']}"


def told(capsys) -> str:
    said = capsys.readouterr()
    return said.out + said.err


def report(tmp_path) -> str:
    path = tmp_path / "bericht.md"
    path.write_text(REPORT + "\n\n" + H + "\n", encoding="utf-8")
    return str(path)


def in_store(root) -> list[str]:
    """The files of the store that hold H, but for the case database (it was typed there) and the original."""
    return [name for name in carries(stored(root)) if "cases" not in name and "objects" not in name]


@pytest.mark.parametrize("make", [pack, order, coverage], ids=["package", "order file", "coverage page"])
@pytest.mark.parametrize("field", TYPED)
def test_a_text_of_the_case_with_wording_hidden_in_the_public_area_goes_nowhere(root, case, tmp_path, capsys, make,
                                                                               field):
    typed(root, field)
    assert make(root, tmp_path / "vorher") == 0         # nothing is hidden yet
    hidden = hide_public(root)
    told(capsys)
    out = tmp_path / "aus"
    assert make(root, out) != 0
    said = told(capsys)
    named = {"title": "the title of the case", "question": "the question of the case", "query": "the query of search 1",
             "search note": "the note of search 1"}.get(field, f"the {field} of member 1")
    assert f"{named} repeats the wording of hidden {hidden} of the public area" in said and H not in said
    assert not out.exists()


@pytest.mark.parametrize("field", sorted(GIVEN))
def test_a_field_given_to_a_package_is_asked_too(root, case, tmp_path, capsys, field):
    hide_public(root)
    out = tmp_path / "paket"
    assert GIVEN[field](root, out) != 0
    said = told(capsys)
    assert "of the public area" in said and H not in said and not out.exists() and in_store(root) == []


@pytest.mark.parametrize("target", ["claim", "evidence"])
@pytest.mark.parametrize("reason", ["privacy", "other", "editorial_withdrawal"])
def test_a_report_that_repeats_a_quote_hidden_in_the_public_area_is_refused(root, case, tmp_path, capsys, fake_pdf,
                                                                           target, reason):
    from test_case_package import put
    source = put(root, ("Vorab. " + H + " Ende.").encode(), "brief.txt", "dip").sha256
    args = ("--confirm-report-origin", "--report", report(tmp_path))
    assert pack(root, tmp_path / "vorher", "Finanzwende", "Recherche", *args) == 0
    hidden = hide_public(root, letter=source, target=target, reason=reason)
    told(capsys)
    out = tmp_path / "paket"
    assert pack(root, out, "Finanzwende", "Recherche", *args) != 0
    said = told(capsys)
    assert f"it repeats the quote of hidden {hidden} of the public area" in said and H not in said and not out.exists()


@pytest.mark.parametrize("where", ["report", "title"])
def test_wording_hidden_in_the_public_area_while_the_package_is_built_refuses_it(root, case, tmp_path, monkeypatch,
                                                                                capsys, fake_pdf, where):
    build = package_mod._build
    args = ("--confirm-report-origin", "--report", report(tmp_path)) if where == "report" else ()
    if where == "title":
        typed(root, "title")

    def late(*given, **named):
        made = build(*given, **named)
        hide_public(root)
        return made
    monkeypatch.setattr(package_mod, "_build", late)
    told(capsys)
    out = tmp_path / "paket"
    assert pack(root, out, "Finanzwende", "Recherche", *args) != 0
    assert "of the public area" in told(capsys) and not out.exists()
    assert CaseStore(context(root, "fall")).releases("f") == []


def test_nothing_is_stored_that_repeats_it(root, case, capsys):
    hide_public(root)
    assert cli(root, "correct", "f", "--title", H) != 0
    said = told(capsys)
    assert "nothing corrected: the title of the case repeats" in said and "of the public area" in said and H not in said


def test_a_released_package_is_affected_by_wording_hidden_later_in_the_public_area(root, case, tmp_path):
    assert pack(root, tmp_path / "paket", "Finanzwende", H) == 0
    cases = CaseStore(context(root, "fall"))
    assert cases.released("f", EVERYTHING)[0]["holds"]
    hide_public(root)
    [release] = cases.released("f", EVERYTHING)
    assert not release["holds"] and release["purpose"] == "[gesperrt]" and release["recipient"] == "Finanzwende"
    assert any("of the public area" in said for said in release["affected"]) and H not in str(release)


def test_the_same_number_in_both_areas_is_told_apart(root, case):
    """A1 of the workspace is not hidden, A1 of the public area is; a field that repeats both names both."""
    hide_public(root)
    k = KnowledgeStore(context(root, "fall"), EVERYTHING)
    number = k.add_claim(H, kind="hypothese", rendering="interpretation", actor="tester")
    asked = lambda: articles.plain_field_obstacles(k.ctx, EVERYTHING, {"the title": H})     # noqa: E731
    public = "the title repeats the wording of hidden claim A1 of the public area"
    assert number == 1 and asked() == [public]
    k.block("claim", number, reason="privacy", actor="tester")
    assert asked() == ["the title repeats the wording of hidden claim A1", public]


def test_the_public_area_itself_is_asked_once_and_not_called_so(root, case):
    hide_public(root)
    assert articles.plain_field_obstacles(context(root, None), EVERYTHING, {"the title": f"[[ {H}"}) == [
        f"the title {articles.FIELD_MARK}", "the title repeats the wording of hidden claim A1"]


def test_other_texts_go_as_before(root, case, tmp_path):
    """Not hidden there, hidden but too short to search, or a mark in a text a source gave."""
    k = KnowledgeStore(context(root, None), EVERYTHING)
    k.add_claim("Ein offener Satz über den Verband und seine Ziele.", kind="hypothese", rendering="interpretation",
                actor="tester")
    short = k.add_claim("Kurzes Wort", kind="hypothese", rendering="interpretation", actor="tester")
    k.block("claim", short, reason="privacy", actor="tester")
    typed(root, "title", "Ein offener Satz über den Verband und seine Ziele. Kurzes Wort")
    assert pack(root, tmp_path / "paket") == 0
    asked = {"the note": "Quelle [[1]]"}
    assert articles.plain_field_obstacles(context(root, "fall"), EVERYTHING, asked, own=False) == []
    assert len(articles.plain_field_obstacles(context(root, "fall"), EVERYTHING, asked)) == 1


@pytest.mark.parametrize("damage", ["older version", "link", "no database", "marks open"])
def test_what_cannot_be_asked_there_now_is_an_obstacle(root, case, tmp_path, capsys, damage):
    hide_public(root)
    path = context(root, None).directory / "wissen.sqlite3"
    if damage == "older version":
        with sqlite3.connect(path) as db:
            db.execute(f"PRAGMA user_version = {knowledge_store.SCHEMA_VERSION - 1}")
    elif damage == "marks open":
        with sqlite3.connect(path) as db:
            db.execute("UPDATE wording_marks SET mark = NULL")
    elif damage == "link":
        path.rename(path.with_suffix(".weg"))
        path.symlink_to(path.with_suffix(".fehlt"))
    else:
        path.write_bytes(b"keine Datenbank" * 100)
    long = "Ein ganz anderer Satz, lang genug für eine Suche."
    *others, said = articles.plain_field_obstacles(context(root, "fall"), EVERYTHING,
                                                   {"the title": long, "the purpose": long, "the note": " "})
    assert set(others) <= {articles.SHARES_UNREADABLE}
    assert said.startswith("the title and the purpose cannot be checked against wording hidden in the public area")
    assert str(root) not in said and ("'knowledge migrate' without --workspace" in said) == (damage in ("older version", "marks open"))
    out = tmp_path / "paket"
    assert pack(root, out, "Finanzwende", long) != 0 and not out.exists() and str(path) not in told(capsys)


def test_nothing_is_written_in_the_public_area(root, case, tmp_path):
    """Also not what opening it for writing would do at once: bring an older version up to date."""
    hide_public(root)
    path = context(root, None).directory / "wissen.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute(f"PRAGMA user_version = {knowledge_store.SCHEMA_VERSION - 1}")
    before = path.read_bytes()
    typed_in = articles.plain_field_obstacles(context(root, "fall"), EVERYTHING, {"the title": H})
    assert typed_in and path.read_bytes() == before


@pytest.mark.parametrize("english, said", [
    ("the title repeats the wording of hidden claim A7 of the public area",
     "Der Titel wiederholt den Wortlaut der gesperrten Aussage A7 des öffentlichen Bereichs."),
    ("the purpose of the share repeats the quote of hidden evidence 3 of the public area",
     "Der Zweck der Teilung wiederholt das Zitat des gesperrten Belegs 3 des öffentlichen Bereichs."),
    ("nothing shared: the purpose of the share repeats the quote of hidden evidence 3 of the public area",
     "Nichts geteilt: Der Zweck der Teilung wiederholt das Zitat des gesperrten Belegs 3 des öffentlichen Bereichs.")])
def test_the_redaktion_says_it_in_german(english, said):
    assert german(english) == said
