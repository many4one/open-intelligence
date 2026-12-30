"""Ways around the one rule of typed fields that an independent reading found on 25.12.2026, for wording hidden in the
workspace and in the public area alike: a block quote over several lines, an encoded address in any text, the address
a document without a link was fetched from, the file name of a report, a wording hidden right before the decision, a
wording without any mark, a quote whose original is no longer permitted; and what the Redaktion says."""

import sqlite3
from urllib.parse import quote

import pytest

from open_intelligence.cases import package as package_mod
from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from open_intelligence.knowledge import articles, store as knowledge_store
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.messages import german
from test_case_package import (AUTHORITY, REPORT, OriginalRecord, WorkspaceRegistry, case, cli, fake_pdf, no_network,  # noqa: F401
                               public_restrictions, root)
from test_p10_falltexte import coverage, order, typed
from test_p9_hostile_article import H
from test_p9_hostile_package import hide, pack
from test_public_hidden_fields import hide_public, told
from test_research import EVERYTHING

AREAS = {"workspace": (hide, ""), "public area": (hide_public, " of the public area")}
HALF = H.index(" zur ")
ENCODED = {"percent": quote(H), "hyphens": H.replace(" ", "-")}


def report(tmp_path, text, name="bericht.md"):
    path = tmp_path / name
    path.write_text(REPORT + "\n\n" + text + "\n", encoding="utf-8")
    return ("--confirm-report-origin", "--report", str(path))


def refused(root, out, capsys, *more, purpose="Recherche") -> str:
    told(capsys)
    assert pack(root, out, "Finanzwende", purpose, *more) != 0 and not out.exists()
    said = told(capsys)
    assert H not in said
    return said


@pytest.mark.parametrize("area", AREAS)
@pytest.mark.parametrize("text", [f"> {H[:HALF]}\n> {H[HALF + 1:]}", f"  >> {H[:HALF]}\n  > > {H[HALF + 1:]}",
                                  f"[Quelle](https://example.test/{ENCODED['percent']})",
                                  f"Siehe https://example.test/{ENCODED['hyphens']} dazu.",
                                  f"Siehe example.test/{ENCODED['percent']} dazu.",
                                  f"\u00a0> {H[:HALF]}\n\u00a0> {H[HALF + 1:]}"],
                         ids=["block quote", "nested quote", "encoded link", "address with hyphens",
                              "address without https", "quote behind a no-break space"])
def test_a_report_shows_no_hidden_wording_in_another_form(root, case, tmp_path, capsys, fake_pdf, area, text):
    hiding, suffix = AREAS[area]
    args = report(tmp_path, text)
    if text.startswith((">", "[")):
        assert pack(root, tmp_path / "vorher", "Finanzwende", "Recherche", *args) == 0
    hiding(root)
    assert f"it repeats the wording of hidden claim A1{suffix}" in refused(root, tmp_path / "aus", capsys, *args)


@pytest.mark.parametrize("area", AREAS)
@pytest.mark.parametrize("field", ["note", "hosting", "note with a link"])
def test_an_encoded_address_in_a_field_is_read_too(root, case, tmp_path, capsys, area, field):
    address = f"Siehe www.example.test/{ENCODED['percent']}"
    if field == "note with a link":
        field, address = "note", f"Siehe [Quelle](https://example.test/{ENCODED['percent']})"
    if field == "note":
        typed(root, "note", address)
    AREAS[area][0](root)
    more = ("--hosting", address) if field == "hosting" else ()
    assert f"the {field}" in refused(root, tmp_path / "aus", capsys, *more)


@pytest.mark.parametrize("written", [
    "BaFin-Rundschreiben_zur_Fondsliste.txt", "www.example.test/?q=BaFin-Rundschreiben+zur+Fondsliste",
    "www.example.test/?q=Rundschreiben+zur+Fondsliste",
    "https://example.test/t?text=BaFin-Rundschreiben%0Azur%20Fondsliste"])
def test_a_wording_with_a_hyphen_is_found_in_names_and_addresses(root, case, written):
    _hidden(root, "BaFin-Rundschreiben zur Fondsliste" if "BaFin" in written else "Rundschreiben zur Fondsliste", None)
    assert articles.plain_field_obstacles(context(root, "fall"), EVERYTHING, {"it": written}, own=False) == [
        "it repeats the wording of hidden claim A1 of the public area"]


@pytest.mark.parametrize("brackets", ["%5B%5B%5BA1%5D%5D", "%5B%E2%80%8B%5Bx"])
def test_brackets_that_only_decoding_makes_are_no_mark(root, case, brackets):
    asked = {"the note": "https://example.test/?q=" + brackets}
    assert articles.plain_field_obstacles(context(root, "fall"), EVERYTHING, asked) == []


@pytest.mark.parametrize("area", AREAS)
@pytest.mark.parametrize("form", ENCODED)
def test_the_address_a_document_was_fetched_from_is_asked(root, case, tmp_path, capsys, area, form):
    address = "https://example.test/" + ENCODED[form]
    stored = context(root, None).originals().put(
        OriginalRecord(b"Ein Brief ohne Belang fuer die Sache.", "dip", "document", "brief", address, address,
                       "2026-11-17T10:00:00+00:00", "text/plain", 200, {}),
        restrictions=public_restrictions(), authority=AUTHORITY).retrieval
    assert cli(root, "add", "f", stored.sha256, "--role", "source", "--label", "Brief") == 0
    assert pack(root, tmp_path / "vorher") == 0
    AREAS[area][0](root)
    said = refused(root, tmp_path / "aus", capsys)
    assert "the link of S" in said and CaseStore(context(root, "fall")).releases("f")[1:] == []


@pytest.mark.parametrize("area", AREAS)
@pytest.mark.parametrize("name", [H[:-1] + ".md", H[:-1].replace(" ", "_") + ".md",
                                  H[:-1].replace(" ", "-", 3).replace("geheimen ", "geheimen_") + ".md"],
                         ids=["as written", "underscores", "mixed"])
def test_the_file_name_of_a_report_is_asked_and_not_repeated(root, case, tmp_path, capsys, fake_pdf, area, name):
    _hidden(root, H[:-1], "fall" if area == "workspace" else None)
    said = refused(root, tmp_path / "aus", capsys, *report(tmp_path, "Nichts weiter.", name))
    assert "the file name of a report" in said and name not in said and H[:-1] not in said


def _hidden(root, wording, area):
    k = KnowledgeStore(context(root, area), EVERYTHING)
    k.block("claim", k.add_claim(wording, kind="hypothese", rendering="interpretation", actor="tester"),
            reason="privacy", actor="tester")


@pytest.mark.parametrize("area", AREAS)
def test_a_wording_of_a_report_hidden_right_before_the_decision_refuses(root, case, tmp_path, capsys, monkeypatch,
                                                                        fake_pdf, area):
    asked, real = [], package_mod._report_obstacles

    def then_hidden(*given):
        real(*given)
        asked.append(1)
        if len(asked) == 2:                 # the last check of the report before the decision has passed
            AREAS[area][0](root)
    monkeypatch.setattr(package_mod, "_report_obstacles", then_hidden)
    said = refused(root, tmp_path / "aus", capsys, *report(tmp_path, H))
    assert "the text of report 1 repeats the wording of hidden claim A1" in said and len(asked) == 2
    assert CaseStore(context(root, "fall")).releases("f") == []


@pytest.mark.parametrize("make", [pack, order, coverage], ids=["package", "order file", "coverage page"])
def test_a_wording_without_any_mark_in_the_public_area_refuses(root, case, tmp_path, capsys, make):
    typed(root, "title")
    hide_public(root)
    path = context(root, None).directory / "wissen.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("DELETE FROM wording_marks")
    told(capsys)
    assert make(root, tmp_path / "aus") != 0 and not (tmp_path / "aus").exists()
    said = told(capsys)
    assert f"the case {articles.PUBLIC_MARKS_WANTING}" in said
    assert "Der Fall: nicht auf Wortlaut" in german(f"the case {articles.PUBLIC_MARKS_WANTING}")


def test_marks_that_cannot_be_asked_are_an_obstacle(root, case):
    hide_public(root)
    path = context(root, None).directory / "wissen.sqlite3"
    path.write_bytes(b"keine Datenbank" * 100)
    [said] = articles.public_marks_obstacles(context(root, "fall"), EVERYTHING)
    assert said.startswith("the case cannot be checked against wording hidden in the public area now")
    # the public area's own marks are asked by its own check (``passing_on_marks``)
    assert articles.public_marks_obstacles(context(root, None), EVERYTHING) == []
    path.unlink()
    assert articles.public_marks_obstacles(context(root, "fall"), EVERYTHING) == []


QUOTED = "Wir schlagen vor"
SHOWN = {"a mark written out as its quote": (f"Der Verband schrieb „{QUOTED}“ in seinem Brief.",
                                             f'Der Verband schrieb [[S1 > "{QUOTED}"]] in seinem Brief.'),
         "a mark written out as its document": ("Nach der Stellungnahme S1 schuldet die Aufsicht eine Antwort.",
                                                "Nach der Stellungnahme [[S1]] schuldet die Aufsicht eine Antwort."),
         "a link with brackets in its address": (
             "Sie hat den Vermerk) nie veröffentlicht.",
             "Sie hat den [Vermerk](https://example.test/Vermerk_(Recht)) nie veröffentlicht."),
         "a page of the package as target": ("die aufsicht hat den geheimen vermerk",
                                             "Siehe [hier](die-aufsicht-hat-den-geheimen-vermerk.html).")}


@pytest.mark.parametrize("area", ["fall", None])
@pytest.mark.parametrize("form", SHOWN)
def test_a_report_is_asked_as_its_page_shows_it(root, case, tmp_path, capsys, fake_pdf, area, form):
    wording, text = SHOWN[form]
    args = report(tmp_path, text)
    assert pack(root, tmp_path / "vorher", "Finanzwende", "Recherche", *args) == 0
    _hidden(root, wording, area)
    said = refused(root, tmp_path / "aus", capsys, *args)
    assert "repeats the wording of hidden claim A1" in said and wording not in said


def test_what_a_page_shows_is_read_part_by_part():
    from open_intelligence.cases.report import shown_texts
    body = ('<h2 id="a">Titel &amp; mehr</h2><p>Ein <strong>fetter</strong> <a href="x.html?a=1&amp;b=2">Link</a>, '
            '<code>x</code></p><ul><li>Eins<ul><li>Zwei</li></ul></li></ul><hr>')
    assert shown_texts(body) == ("Titel & mehr", "Ein fetter Link, x", "Eins", "Zwei", "x.html?a=1&b=2")


def test_no_wording_is_found_across_two_forms(root, case):
    _hidden(root, "nur für den internen Gebrauch bestimmt", None)
    asked = {"it": "> Gebrauch bestimmt und mehr\n\nDas ist nur für den internen"}
    assert articles.plain_field_obstacles(context(root, "fall"), EVERYTHING, asked, own=False) == []


@pytest.mark.parametrize("area", ["fall", None])
def test_the_record_id_of_a_document_is_asked(root, case, tmp_path, capsys, area):
    """The file name of an original imported by hand is its record id, which the result file names."""
    stored = context(root, None).originals().put(
        OriginalRecord(b"Ein Brief ohne Belang fuer die Sache.", "dip", "document", H[:-1] + ".txt",
                       "https://example.test/a", "https://example.test/a", "2026-11-17T10:00:00+00:00", "text/plain",
                       200, {}), restrictions=public_restrictions(), authority=AUTHORITY).retrieval
    assert cli(root, "add", "f", stored.sha256, "--role", "source", "--label", "Brief") == 0
    assert pack(root, tmp_path / "vorher") == 0
    assert H[:-1] in (tmp_path / "vorher" / "ergebnis.json").read_text(encoding="utf-8")
    _hidden(root, H[:-1], area)
    said = refused(root, tmp_path / "aus", capsys)
    assert "the file name or record id of S" in said and H[:-1] not in said


@pytest.mark.parametrize("when", ["before", "right before the decision"])
@pytest.mark.parametrize("named", ["Kurzname", "file name"])
def test_the_names_of_a_report_are_asked_before_the_build_and_by_the_decision(root, case, tmp_path, capsys, monkeypatch,
                                                                             fake_pdf, named, when):
    path = tmp_path / ("geheime-fondsliste-der-aufsicht.md" if named == "file name" else "b.md")
    kurzname = "Kurzname: geheime-fondsliste-der-aufsicht\n" if named == "Kurzname" else ""
    path.write_text(REPORT.replace("---\n", "---\n" + kurzname, 1), encoding="utf-8")
    assert REPORT.startswith("---\n")
    args, built, build = ("--confirm-report-origin", "--report", str(path)), [], package_mod._build
    hide_it = lambda: _hidden(root, "geheime Fondsliste der Aufsicht", None)     # noqa: E731

    def late(*given, **more):
        made = build(*given, **more)
        built.append(1)
        hide_it()
        return made
    monkeypatch.setattr(package_mod, "_build", late)
    if when == "before":
        hide_it()
    said = refused(root, tmp_path / "aus", capsys, *args)
    assert ("the file name of " if named == "file name" else "repeats the wording of hidden claim A1") in said
    assert "geheime" not in said and bool(built) == (when != "before")


def test_marks_made_another_way_in_the_public_area_name_the_way_out(root, case, tmp_path, capsys):
    hide_public(root)
    with sqlite3.connect(context(root, None).directory / "wissen.sqlite3") as db:
        db.execute("UPDATE wording_marks_procedure SET procedure = 'eine andere'")
    way = "'knowledge migrate' without --workspace"
    said = refused(root, tmp_path / "aus", capsys)
    assert way in said and "try again later" not in said
    assert cli(root, "correct", "f", "--title", "Ein neuer Titel, lang genug") != 0 and way in told(capsys)
    asked = articles.plain_field_obstacles(context(root, "fall"), EVERYTHING,
                                           {"the purpose of the share": "Ein Zweck, der lang genug ist."})
    assert "„knowledge migrate“ auf der Kommandozeile, ohne --workspace" in german(asked[-1])


@pytest.mark.parametrize("area", ["fall", None])
def test_a_quote_whose_original_is_no_longer_permitted_is_hidden_though_nobody_read_it_there(root, case, monkeypatch,
                                                                                            area):
    from test_case_package import put
    source = put(root, ("Vorab. " + H + " Ende.").encode(), "brief.txt", "dip").sha256
    KnowledgeStore(context(root, area), EVERYTHING).add_claim_with_quote(
        "Eigene Aussage.", kind="quellenaussage", rendering="sinngemaess", actor="tester", sha256=source, quote=H)
    ask = lambda: articles.plain_field_obstacles(context(root, "fall"), EVERYTHING, {"it": H}, own=False)  # noqa: E731
    assert ask() == []
    real = KnowledgeStore._permission
    monkeypatch.setattr(KnowledgeStore, "_permission", lambda self, sha, cache: ("withdrawn", "not permitted")
                        if sha == source else real(self, sha, cache))
    assert ask() == ["it repeats the quote of hidden evidence 1" + ("" if area else " of the public area")]
    knowledge = KnowledgeStore(context(root, area), EVERYTHING, read_only=True)
    with knowledge._db() as db:
        assert db.execute("SELECT count(*) FROM invalidations").fetchone()[0] == 0      # only read
    assert [what for what, _ in articles.Articles(knowledge)._hidden_texts(record=False)] == [
        "the quote of hidden evidence 1"]


def test_the_purpose_of_a_new_share_is_asked_too(root, case):
    WorkspaceRegistry(root).create("anderer", actor="tester", purpose="test", protection="standard")
    k = KnowledgeStore(context(root, "fall"), EVERYTHING)
    claim = k.add_claim("Eine eigene Aussage ohne Belang.", kind="hypothese", rendering="interpretation", actor="tester")
    hide_public(root)
    with pytest.raises(KnowledgeError) as error:
        k.share([claim], "anderer", purpose=H, actor="tester")
    assert "the purpose of the share repeats the wording of hidden claim A1 of the public area" in str(error.value)
    assert "Zweck der Teilung" in german(str(error.value)) and "öffentlichen Bereichs" in german(str(error.value))


def test_many_fields_are_named_by_the_first_three(root, case):
    hide_public(root)
    with sqlite3.connect(context(root, None).directory / "wissen.sqlite3") as db:
        db.execute(f"PRAGMA user_version = {knowledge_store.SCHEMA_VERSION - 1}")
    long = "Ein ganz anderer Satz, lang genug für eine Suche."
    names = ["the recipient", "the purpose", "the hosting", "the title of the case", "the label of member 1"]
    ask = lambda n: articles.plain_field_obstacles(context(root, "fall"), EVERYTHING, dict.fromkeys(names[:n], long))[-1]  # noqa: E731
    assert ask(5).startswith("the recipient and the purpose and the hosting and 2 more fields cannot be checked")
    assert ask(4).startswith(" and ".join(names[:4]) + " cannot be checked")
    assert german(ask(5)) == (
        "Der Empfänger und der Zweck und der Ort der Veröffentlichung und 2 weitere Angaben: nicht auf Wortlaut "
        "prüfbar, der im öffentlichen Bereich gesperrt ist, weil dessen Wissensdatenbank nicht auf dem heutigen Stand "
        "ist; nichts wurde entschieden. Eine ältere bringt „knowledge migrate“ auf der Kommandozeile, ohne "
        "--workspace, auf den heutigen Stand.")


@pytest.mark.parametrize("field, said", [
    ("the title of the case", "Der Titel des Falls"), ("the question of the case", "Die Frage des Falls"),
    ("the label of member 3", "Die Bezeichnung des Dokuments 3 im Fall"),
    ("the note of member 3", "Die Notiz zum Dokument 3 im Fall"),
    ("the link of member 3", "Der Link des Dokuments 3 im Fall"), ("the query of search 2", "Die Suchanfrage 2"),
    ("the note of search 2", "Die Notiz zur Suche 2"), ("the recipient", "Der Empfänger"),
    ("the hosting", "Der Ort der Veröffentlichung"),
    ("the reason for the full text of S1", "Die Begründung für den vollen Text von S1"),
    ("the link of S1", "Der Link von S1"), ("the text of report 1", "Der Text des Berichts 1"),
    ("the file name of report 1", "Der Dateiname des Berichts 1"),
    ("the file name or record id of S2", "Der Dateiname oder die Kennung von S2")])
def test_every_field_of_a_package_has_a_german_name(field, said):
    assert german(f"{field} repeats the wording of hidden claim A7") == (
        f"{said} wiederholt den Wortlaut der gesperrten Aussage A7.")
    assert german(f"{field} {articles.PUBLIC_UNCHECKED.format('OperationalError')}").startswith(
        f"{said}: derzeit nicht auf Wortlaut prüfbar, der im öffentlichen Bereich gesperrt ist (OperationalError)")
