"""The dossier an article is a part of (ADR-082, 31.12.2026): its title, link and introduction are kept once, in the Redaktion.

G1 a person adds one after a question, and its link stays; G2 an article is a part of one, with its number, only in the series
„Dossier“; G3 a choice made in another window is not undone; G4 the package reminds and is not stopped, and names the dossier once
the public site can read it; G5 hidden wording gets out neither in what a dossier is called nor with it; G6 a file nobody wrote
here is no dossier."""

import html
import json
import re

import pytest
from starlette.testclient import TestClient

from open_intelligence import cli_common
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.knowledge import filing, flowexport
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.export import ExportError
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion import writing
from open_intelligence.redaktion.app import Config, create_app
from open_intelligence.redaktion.messages import german

from test_asking import a  # noqa: F401
from test_flow_article import HERE, t  # noqa: F401
from test_flow_export import released
from test_flow_filing import NO_DOSSIER, WORDS, articles, beside, choose, export, filed, z  # noqa: F401
from test_lesung import s  # noqa: F401
from test_lesung_redaktion import d, hide_quote  # noqa: F401
from test_redaktion import BASE, post

TURNED_ON = flowexport.DOSSIER_IN_PACKAGE        # as the program comes, before a test changes it
TO = f"{HERE}/dossier"
GAS = {"titel": "Neue Gaskraftwerke nur für Dunkelflauten?", "adresse": "neue-gaskraftwerke",
       "einleitung": "Wie es dazu kam und wer davon profitiert."}


def forms(page: str) -> dict[str, dict[str, str]]:
    """The forms of the page by what they do, with what their fields hold."""
    found = {}
    for form in page.split(f'action="{TO}"')[1:]:
        form = form.split("</form>")[0]
        fields = {name: html.unescape(value) for name, value in re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)"', form)}
        found[fields["was"]] = {name: value for name, value in fields.items() if name != "csrf"}
    return found


def send(z, was, page=None, **given):
    page = page or z["c"].get(TO).text
    return post(z["c"], TO, page, **{**forms(page)[was], **given})


def add(z, **other) -> str:
    return filed(z).add_dossier(**{**GAS, **other}, actor="jutta")


def gas(z, teil=2) -> None:
    filed(z).choose_dossier("kosten", add(z), teil, actor="jutta")


# -- G1 -----------------------------------------------------------------------------------------------------------------

def test_g1_a_new_dossier_is_shown_once_more_and_added_on_a_yes(z):
    asked = send(z, "anlegen", **GAS, teil="2")
    assert asked.status_code == 200 and "denkgut.eu/dossiers/neue-gaskraftwerke/" in asked.text
    assert "nicht mehr ändern" in asked.text and GAS["einleitung"] in asked.text and filed(z).dossiers() == []       # nothing yet
    given = forms(asked.text)["anlegen"]
    assert [post(z["c"], TO, asked.text, **given).status_code for _ in range(2)] == [303, 303]      # pressed twice
    assert filed(z).dossiers() == [GAS] and filed(z).part("kosten") == {**GAS, "teil": 2}
    page = z["c"].get(HERE).text
    assert GAS["titel"] in html.unescape(page) and "Teil 2" in page and '<div id="dossierwahl">' in page


def test_g1_without_a_link_it_is_made_of_the_title(z):
    asked = send(z, "anlegen", **{**GAS, "adresse": ""}, teil="1")
    assert "denkgut.eu/dossiers/neue-gaskraftwerke-nur-fuer-dunkelflauten/" in asked.text


@pytest.mark.parametrize("given", [
    {"titel": ""}, {"titel": "x" * 101}, {"titel": "a [[A1]]"}, {"titel": "a\u200bb"}, {"einleitung": " "}, {"einleitung": "x" * 401},
    {"einleitung": "[hier](https://x.de)"}, {"adresse": "Neue-Gase"}, {"adresse": "für"}, {"adresse": "a/b"}, {"adresse": "../a"},
    {"adresse": "f1"}, {"adresse": "a" * 81}, {"adresse": "-a"}, {"adresse": "a--b"}, {"titel": "???", "adresse": ""}, {"teil": "0"}, {"teil": "100"}, {"teil": ""}, {"teil": "zwei"}])
def test_g1_what_is_no_dossier_is_refused_and_nothing_is_kept(z, given):
    assert send(z, "anlegen", **{**GAS, "teil": "2", "bestaetigt": "ja", **given}).status_code == 400
    assert filed(z).dossiers() == [] and filed(z).part("kosten") is None


@pytest.mark.parametrize("given", [{"titel": "Ganz anders"}, {"adresse": "anders", "titel": "neue Gaskraftwerke nur für Dunkelflauten"}])
def test_g1_the_same_link_or_almost_the_same_title_is_refused_and_the_one_there_is_named(z, given):
    add(z)
    answer = send(z, "anlegen", **{**GAS, **given}, teil="2")
    assert answer.status_code == 400 and GAS["titel"] in html.unescape(answer.text)
    with pytest.raises(KnowledgeError, match="gibt es schon"):
        add(z, **given)


def test_g1_title_and_introduction_can_change_and_the_link_cannot(z):
    gas(z)
    assert send(z, "aendern", titel="Neuer Titel", einleitung="Neuer Text.", adresse="anders").status_code == 303
    assert filed(z).dossiers() == [{"titel": "Neuer Titel", "einleitung": "Neuer Text.", "adresse": GAS["adresse"]}]
    add(z, titel="Zweites", adresse="zweites")
    filed(z).choose_dossier("kosten", GAS["adresse"], 2, actor="jutta")
    assert "so heißt schon ein anderes" in send(z, "aendern", titel="zweites", einleitung="x").text


# -- G2 -----------------------------------------------------------------------------------------------------------------

def test_g2_an_article_joins_one_that_is_there_and_can_leave_it(z):
    add(z)
    assert send(z, "waehlen", dossier=GAS["adresse"], teil="5").status_code == 303
    assert filed(z).part("kosten") == {**GAS, "teil": 5} and filed(z).of("kosten") == {"reihe": "dossier"}
    assert send(z, "keines").status_code == 303
    assert filed(z).part("kosten") is None
    assert send(z, "waehlen", dossier="gibt-es-nicht", teil="5").status_code == 400
    assert send(z, "waehlen", dossier=GAS["adresse"], teil="").status_code == 400
    assert filed(z).part("kosten") is None


def test_g2_it_counts_only_in_the_series_dossier_and_a_slip_loses_nothing(z):
    gas(z)
    assert choose(z, reihe="kompakt", thema="Energie und Klima").status_code == 303
    page = html.unescape(z["c"].get(HERE).text)         # the script only shows this again: it says what will count then
    assert filed(z).part("kosten") is None and '<div id="dossierwahl" hidden>' in page and GAS["titel"] in page
    assert choose(z, reihe="dossier", thema="Energie und Klima").status_code == 303
    assert filed(z).part("kosten") == {**GAS, "teil": 2}
    assert filed(z).of("kosten") == {"reihe": "dossier", "thema": "Energie und Klima"}
    filed(z).choose_dossier("kosten", GAS["adresse"], 3, actor="jutta")         # and the topic stays
    assert filed(z).of("kosten")["thema"] == "Energie und Klima"


def second(z, teil) -> None:
    articles(z).create("zweiter", title="Zweiter", actor="jutta", flow="feuilleton", body="# Zweiter\n\nEin Satz.\n", tools="Claude")
    filed(z).choose_dossier("zweiter", GAS["adresse"], teil, actor="jutta")


def test_g2_the_numbers_of_the_other_articles_are_shown(z):
    gas(z)
    second(z, 7)
    assert filed(z).taken(but="kosten") == {GAS["adresse"]: [7]} and filed(z).taken(but="zweiter") == {GAS["adresse"]: [2]}
    add(z, titel="Anderes", adresse="anderes")
    filed(z).choose_dossier("kosten", "anderes", 7, actor="jutta")      # the same number in another dossier
    assert filed(z).taken(but="zweiter") == {"anderes": [7]}
    filed(z).choose("zweiter", reihe="kompakt", actor="jutta")
    assert filed(z).taken(but="kosten") == {}
    filed(z).choose("zweiter", reihe="dossier", actor="jutta")
    assert "schon vergeben: Teil 7" in z["c"].get(TO).text


# -- G3 -----------------------------------------------------------------------------------------------------------------

def test_g3_a_page_left_open_does_not_undo_the_later_choice(z):
    gas(z)
    old = z["c"].get(TO).text
    assert send(z, "waehlen", dossier=GAS["adresse"], teil="3").status_code == 303
    for was, given in (("waehlen", {"dossier": GAS["adresse"], "teil": "4"}), ("keines", {}),
                       ("anlegen", {**GAS, "titel": "Anders", "adresse": "anders", "teil": "4"})):
        answer = send(z, was, old, **given)
        assert answer.status_code == 400 and "anderen Fenster" in answer.text
    assert filed(z).part("kosten")["teil"] == 3
    add(z, titel="Anderes", adresse="anderes")
    old = z["c"].get(TO).text
    assert send(z, "waehlen", dossier="anderes", teil="3").status_code == 303           # only the dossier is another
    assert "anderen Fenster" in send(z, "waehlen", old, dossier=GAS["adresse"], teil="4").text


def test_g3_a_format_chosen_in_another_window_is_not_undone(z):
    add(z)
    assert choose(z, reihe="dossier").status_code == 303
    old = z["c"].get(TO).text
    assert choose(z, reihe="kompakt").status_code == 303
    assert "anderen Fenster" in send(z, "waehlen", old, dossier=GAS["adresse"], teil="1").text
    assert filed(z).of("kosten") == {"reihe": "kompakt"}


def test_g3_a_button_pressed_twice_is_no_error(z):
    add(z)
    for was, given in (("waehlen", {"dossier": GAS["adresse"], "teil": "3"}), ("aendern", {"titel": "Neu", "einleitung": "Neu."}), ("keines", {})):
        page = z["c"].get(TO).text
        assert [send(z, was, page, **given).status_code for _ in range(2)] == [303, 303]


def test_g3_leaving_a_dossier_whose_file_cannot_be_read_is_kept(z):
    gas(z)
    page, [file] = z["c"].get(TO).text, (filed(z).root / "dossiers").glob("*.json")
    whole = file.read_text()
    file.write_text("{")
    assert send(z, "keines", page).status_code == 303
    file.write_text(whole)
    assert filed(z).part("kosten") is None


def test_g3_other_words_under_the_same_link_are_not_said_to_be_kept(z):
    pages = [send(z, "anlegen", **{**GAS, **words}, teil="2").text for words in ({}, {"titel": "Ganz anders"}, {"einleitung": "Anders."})]
    assert [post(z["c"], TO, page, **forms(page)["anlegen"]).status_code for page in pages] == [303, 400, 400]
    assert filed(z).dossiers() == [GAS]


def test_g3_of_two_who_add_the_same_link_at_once_one_is_refused(z, monkeypatch):
    late = filed(z)
    monkeypatch.setattr(late, "new_dossier", lambda *given: {**GAS, "titel": "Später"})      # looked before the other wrote
    add(z)
    with pytest.raises(KnowledgeError, match="gibt es schon"):
        late.add_dossier(**GAS, actor="jutta")
    assert filed(z).dossiers() == [GAS]


def test_g3_a_title_changed_in_another_window_is_not_undone(z):
    gas(z)
    old = z["c"].get(TO).text
    assert send(z, "aendern", titel="Neuer Titel", einleitung=GAS["einleitung"]).status_code == 303
    assert "anderen Fenster" in send(z, "aendern", old, titel="Alter Titel", einleitung="x").text
    assert filed(z).dossiers()[0]["titel"] == "Neuer Titel"
    old = z["c"].get(TO).text
    assert send(z, "aendern", titel="Neuer Titel", einleitung="Neu.").status_code == 303           # only the introduction
    assert "anderen Fenster" in send(z, "aendern", old, titel="Neuer Titel", einleitung="x").text


def test_g3_a_release_holds_whatever_is_chosen_later(z, tmp_path):
    released(z)
    before = z["texts"].version("kosten")
    gas(z)
    after = z["texts"].version("kosten")
    assert (after["status"], after["approvals"], after["number"]) == ("approved", before["approvals"], before["number"])


# -- G4 -----------------------------------------------------------------------------------------------------------------

def test_g4_the_package_names_the_dossier_as_it_is_when_it_is_made(z, tmp_path, monkeypatch):
    monkeypatch.setattr(flowexport, "FILING_IN_PACKAGE", True)
    monkeypatch.setattr(flowexport, "DOSSIER_IN_PACKAGE", True)
    gas(z)
    released(z)
    filed(z).change_dossier(GAS["adresse"], titel="Neuer Titel", einleitung="Neu.", actor="jutta")
    found = export(z, tmp_path / "paket")
    assert found["dossier"] == {"adresse": GAS["adresse"], "titel": "Neuer Titel", "einleitung": "Neu.", "teil": 2}
    assert found["format"] == flowexport.FORMAT and not any("Dossier" in hint for hint in found["hinweise"])
    filed(z).choose("kosten", reihe="analyse", actor="jutta")
    assert "dossier" not in export(z, tmp_path / "analyse")


def test_g4_what_is_missing_or_given_twice_is_said_and_stops_nothing(z, tmp_path, monkeypatch):
    monkeypatch.setattr(flowexport, "DOSSIER_IN_PACKAGE", True)
    filed(z).choose("kosten", reihe="dossier", actor="jutta")
    released(z)
    found = export(z, tmp_path / "eins")
    assert "dossier" not in found and NO_DOSSIER in found["hinweise"]
    gas(z)
    second(z, 2)
    assert "Teil 2 ist in diesem Dossier zweimal vergeben." in export(z, tmp_path / "zwei")["hinweise"]


def test_g4_turned_off_the_package_only_tells_a_person(z, tmp_path, monkeypatch):
    assert TURNED_ON is True            # since the public site reads it (31.12.2026)
    monkeypatch.setattr(flowexport, "DOSSIER_IN_PACKAGE", False)
    gas(z)
    released(z)
    found = export(z, tmp_path / "paket")
    assert "dossier" not in found
    assert any(GAS["titel"] in hint and "Teil 2" in hint and "steht noch nicht im Paket" in hint for hint in found["hinweise"])


# -- G5 -----------------------------------------------------------------------------------------------------------------

HIDING = [{"titel": WORDS}, {"einleitung": f"Es heißt, {WORDS} steigen."}]


@pytest.mark.parametrize("given", HIDING)
def test_g5_what_repeats_hidden_wording_is_not_kept(z, given):
    gas(z)
    hide_quote(z, "letter", WORDS)
    new = send(z, "anlegen", **{**GAS, "titel": "Anders", "adresse": "anders", **given}, teil="2")
    changed = send(z, "aendern", **{**GAS, **given})
    assert all(answer.status_code == 400 and "gesperrten Wortlaut" in answer.text for answer in (new, changed))
    assert filed(z).dossiers() == [GAS]


@pytest.mark.parametrize("on", [True, False])
@pytest.mark.parametrize("given", HIDING)
def test_g5_wording_hidden_since_is_shown_nowhere_and_stops_the_package(z, tmp_path, monkeypatch, given, on):
    monkeypatch.setattr(flowexport, "DOSSIER_IN_PACKAGE", on)
    filed(z).choose_dossier("kosten", add(z, **given), 2, actor="jutta")
    released(z)
    export(z, tmp_path / "vorher")
    assert flowexport.content_affected(articles(z), tmp_path / "vorher") == []
    hide_quote(z, "letter", WORDS)
    if on or "titel" in given:          # turned off, the hint names the title only
        assert flowexport.content_affected(articles(z), tmp_path / "vorher")
    assert filed(z).dossiers() == []
    for address in (HERE, TO):
        page = html.unescape(z["c"].get(address).text)
        assert WORDS not in page and "gesperrt" in page
    with pytest.raises(ExportError) as caught:
        export(z, tmp_path / "nachher")
    assert any("des Dossiers wiederholt" in german(obstacle) for obstacle in caught.value.obstacles)
    with pytest.raises(KnowledgeError, match="gibt es nicht"):
        filed(z).choose_dossier("kosten", GAS["adresse"], 3, actor="jutta")
    with pytest.raises(KnowledgeError, match="gibt es nicht"):
        filed(z).change_dossier(GAS["adresse"], titel="Harmlos", einleitung="Kurz.", actor="jutta")
    with pytest.raises(KnowledgeError, match="nicht anzeigen"):
        add(z, titel="Ganz anders", einleitung="Kurz.")


def test_g5_a_link_that_spells_hidden_wording_is_refused_and_hides_the_dossier(z, tmp_path, monkeypatch):
    monkeypatch.setattr(flowexport, "DOSSIER_IN_PACKAGE", True)
    k = articles(z).k
    claim = k.add_claim("Der Umbau dauert viele Jahre", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    link = {"titel": "Umbau", "adresse": "der-umbau-dauert-viele-jahre", "einleitung": "Kurz."}
    filed(z).choose_dossier("kosten", filed(z).add_dossier(**link, actor="jutta"), 1, actor="jutta")
    released(z)
    export(z, tmp_path / "vorher")
    k.block("claim", claim, reason="editorial_withdrawal", actor="jutta")
    assert filed(z).dossiers() == [] and flowexport.content_affected(articles(z), tmp_path / "vorher")
    with pytest.raises(ExportError):
        export(z, tmp_path / "nachher")
    with pytest.raises(KnowledgeError, match="gesperrten Wortlaut"):
        add(z, adresse="wie-der-umbau-dauert-viele-jahre")


def test_g5_the_link_is_compared_as_the_words_it_is_made_of():
    said = filing.dossier_fields({"adresse": "neue-gaskraftwerke"})["the link of the dossier"]
    assert "neue-gaskraftwerke" in said and "neue gaskraftwerke" in said


# -- G6 -----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("data", [b"[]", b"{", b'{"titel": 1}', b'{"titel": "x"}', b"\xff", json.dumps({"titel": "a\u202eb", "einleitung": "x"}).encode()])
def test_g6_a_file_nobody_wrote_here_is_no_dossier(z, tmp_path, data):
    gas(z)
    (beside(z) / filing.FOLDER / filing.DOSSIERS / f"{GAS['adresse']}.json").write_bytes(data)
    assert filed(z).dossiers() == [] and filed(z).part("kosten") is None
    assert z["c"].get(HERE).status_code == z["c"].get(TO).status_code == 200
    released(z)
    assert NO_DOSSIER in export(z, tmp_path / "paket")["hinweise"]


@pytest.mark.parametrize("kept", [{"dossier": "../x", "teil": 2}, {"dossier": "neue-gaskraftwerke", "teil": True},
                                  {"dossier": "neue-gaskraftwerke", "teil": 0}, {"dossier": "neue-gaskraftwerke", "teil": 100}, {"dossier": 5, "teil": 1}, {"dossier": "neue-gaskraftwerke"}])
def test_g6_a_choice_nobody_wrote_here_is_none(z, kept):
    gas(z)
    filed(z)._place("kosten").write_text(json.dumps({"reihe": "dossier", **kept}))
    assert filed(z).part("kosten") is None and z["c"].get(HERE).status_code == 200


def test_g6_a_link_in_place_of_the_folder_is_neither_read_nor_written(z, tmp_path):
    folder = beside(z) / filing.FOLDER
    folder.mkdir(exist_ok=True)
    (tmp_path / "fremd").mkdir()
    (folder / filing.DOSSIERS).symlink_to(tmp_path / "fremd")
    with pytest.raises(KnowledgeError, match="Verknüpfung"):
        add(z)
    assert list((tmp_path / "fremd").iterdir()) == []
    (tmp_path / "fremd" / "neue-gaskraftwerke.json").write_text(json.dumps(GAS))
    assert filed(z).dossiers() == [] and filed(z).dossier(GAS["adresse"]) is None


# -- the page „Dossiers“ (1.1.2027) ---------------------------------------------------------------------------------------

def listing(z) -> str:
    answer = z["c"].get("/dossiers")
    assert answer.status_code == 200
    return html.unescape(answer.text)


def test_the_page_shows_a_dossier_with_its_parts_by_number(z):
    gas(z, teil=10)
    second(z, 2)                                            # made later, and 2 comes before 10
    add(z, titel="Ein leeres", adresse="ein-leeres")
    page = listing(z)
    assert GAS["titel"] in page and GAS["einleitung"] in page and f"denkgut.eu/dossiers/{GAS['adresse']}/" in page
    gas_part = page.split(f"<h2>{GAS['titel']}</h2>")[1].split("</section>")[0]
    assert re.findall(r'<td>(\d+)</td><td><a href="/fliesstext/([\w-]+)">', gas_part) == [("2", "zweiter"), ("10", "kosten")]
    assert "Entwurf" in gas_part
    assert "gehört noch kein Artikel dazu" in page.split("<h2>Ein leeres</h2>")[1].split("</section>")[0]
    assert "Noch keine Artikel" not in page and "Noch kein Dossier" not in page


def test_the_page_says_when_there_is_none(z):
    assert "Noch kein Dossier" in listing(z)


def test_the_page_leaves_out_an_article_of_another_series(z):
    gas(z)
    filed(z).choose("kosten", reihe="kompakt", actor="jutta")
    page = listing(z)
    assert "/fliesstext/kosten" not in page and "gehört noch kein Artikel dazu" in page


def test_the_page_names_no_dossier_that_cannot_be_read_but_counts_its_parts(z):
    gas(z)
    (beside(z) / "einordnung" / "dossiers" / f"{GAS['adresse']}.json").write_text("kaputt", encoding="utf-8")
    page = listing(z)
    assert GAS["titel"] not in page and "1 Artikel gehört zu einem Dossier, das sich gerade nicht anzeigen lässt" in page
    assert "Noch kein Dossier" not in page


@pytest.mark.parametrize("given", HIDING)
def test_the_page_shows_no_dossier_that_repeats_hidden_wording(z, given):
    filed(z).choose_dossier("kosten", add(z, **given), 2, actor="jutta")
    assert "/fliesstext/kosten" in listing(z)
    hide_quote(z, "letter", WORDS)
    page = listing(z)
    assert WORDS not in page and "/fliesstext/kosten" not in page
    assert "1 Artikel gehört zu einem Dossier, das sich gerade nicht anzeigen lässt" in page


def test_the_page_hides_the_title_of_a_part_that_repeats_hidden_wording(z):
    k, said = articles(z).k, "Der Umbau dauert viele Jahre"
    claim = k.add_claim(said, kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    articles(z).create("umbau", title=said, actor="jutta", flow="feuilleton", body=f"# {said}\n\nEin Satz.\n", tools="Claude")
    filed(z).choose_dossier("umbau", add(z), 1, actor="jutta")
    assert said in listing(z)
    k.block("claim", claim, reason="editorial_withdrawal", actor="jutta")
    page = listing(z)
    assert said not in page and "/fliesstext/umbau" in page and "Teile gesperrt" in page


def test_the_page_says_when_the_release_of_a_part_no_longer_holds(z):
    gas(z)
    released(z)
    assert "freigegeben" in listing(z) and "Freigabe gilt nicht mehr" not in listing(z)
    k = articles(z).k
    k.block("claim", k.add_claim("Der erste Satz der KI.", kind="quellenaussage", rendering="sinngemaess", actor="jutta"),
            reason="editorial_withdrawal", actor="jutta")                 # the article says the same
    assert "Freigabe gilt nicht mehr" in listing(z)


def test_the_page_says_that_the_folder_cannot_be_read_and_still_opens(z, monkeypatch):
    gas(z)

    def shut(self):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(filing.Filing, "with_parts", shut)
    page = listing(z)
    assert "lässt sich gerade nicht lesen" in page and "Noch kein Dossier" not in page


def test_the_public_area_has_no_parts_and_says_nothing_about_them(z, monkeypatch):
    add(z)
    area = ScopeContext.public(z["ctx"].root, rules=z["ctx"].rules)
    monkeypatch.setattr(cli_common, "context", lambda store, workspace: area)       # the fixture always gives the workspace
    token = "t" * 40
    public = TestClient(create_app(Config(str(z["ctx"].root), None, "jutta", token)), base_url=BASE, follow_redirects=False)
    assert public.get(f"/?token={token}").status_code == 303
    page = html.unescape(public.get("/dossiers").text)
    assert "<h1>Dossiers</h1>" in page
    assert GAS["titel"] not in page and "Noch kein Dossier" not in page and "diesem Arbeitsbereich" not in page


def test_the_page_says_that_a_choice_cannot_be_read_and_names_no_dossier_empty_for_it(z):
    gas(z)
    own = beside(z) / "einordnung" / z["ctx"].directory.name
    [kept] = own.glob("*.json")
    assert "lässt sich gerade nicht lesen" not in listing(z)
    kept.write_text("kaputt", encoding="utf-8")
    page = listing(z)
    assert "Bei 1 Artikel lässt sich gerade nicht lesen, ob er zu einem Dossier gehört." in page
    assert GAS["titel"] in page and "gehört noch kein Artikel dazu" not in page and "Hier fehlen vielleicht Teile" in page


def test_the_page_says_that_the_folder_of_the_dossiers_cannot_be_listed(z):
    add(z)
    folder = beside(z) / "einordnung" / "dossiers"
    folder.chmod(0o000)
    try:
        page = listing(z)
    finally:
        folder.chmod(0o700)
    assert "Der Ordner mit den Dossiers neben dem Bestand lässt sich gerade nicht lesen" in page
    assert "Noch kein Dossier" not in page and GAS["titel"] in listing(z)


def test_the_page_counts_its_own_texts_as_texts_and_not_as_dossiers(z, monkeypatch):
    add(z)
    for number in range(2):
        articles(z).create(f"eigen-{number}", title=f"Eigener Text {number}", kind="dossier", actor="jutta")
    monkeypatch.setattr(writing, "PAGE_SIZE", 1)
    page = listing(z)
    assert "<strong>2 Texte</strong> · Seite 1 von 2" in page and "2 Dossiers" not in page


def test_the_page_neither_shows_nor_counts_a_part_of_another_workspace(z):
    gas(z)
    WorkspaceRegistry(z["root"]).create("zwei", actor="jutta", purpose="test", protection="standard")
    there = Articles(KnowledgeStore(ScopeContext.workspace(z["root"], "zwei", rules=z["ctx"].rules), articles(z).k.authority))
    there.create("fremder", title="Ein fremder Teil", actor="jutta", flow="feuilleton", body="# Ein fremder Teil\n\nEin Satz.\n", tools="Claude")
    other = filing.Filing(there, beside(z))
    other.choose_dossier("fremder", GAS["adresse"], 3, actor="jutta")
    assert [part["slug"] for part in other.with_parts()[0][0]["teile"]] == ["fremder"]
    before = listing(z)
    assert "/fliesstext/kosten" in before and "fremder" not in before
    (beside(z) / "einordnung" / "dossiers" / f"{GAS['adresse']}.json").unlink()
    assert "1 Artikel gehört zu einem Dossier" in listing(z)           # only the part of this workspace
