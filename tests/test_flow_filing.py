"""The series and the topic of an article (ADR-082, 31.12.2026): they sort it in on the public site and bind nothing.

F1 a person chooses both on the page, a choice made in another window is not undone; F2 a topic is added once, after a question,
and offered in every workspace; F3 a release holds whatever is chosen later; F4 the package reminds and is not stopped, and names
both once the public site can read them; F5 hidden wording gets out neither as a topic nor with one; F6 a file nobody wrote
here is no choice."""

import html
import json
import re

import pytest

from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.knowledge import filing, flowexport
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.export import ExportError
from open_intelligence.knowledge.filing import TOPICS, Filing
from open_intelligence.knowledge.flowexport import Packages
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.editor import PURPOSE
from open_intelligence.redaktion.messages import german

from test_asking import a  # noqa: F401
from test_flow_article import HERE, t  # noqa: F401
from test_flow_export import SEO, change, released
from test_flowtext import AUTH
from test_lesung import RULES, s  # noqa: F401
from test_lesung_redaktion import d, hide_quote  # noqa: F401
from test_redaktion import post

TURNED_ON = flowexport.FILING_IN_PACKAGE         # as the program comes, before a test changes it
TO = f"{HERE}/einordnung"
NO_DOSSIER = "Noch nicht gewählt: zu welchem Dossier der Artikel gehört. Das geht auf der Seite des Artikels unter „Dossier“."


@pytest.fixture
def z(t):  # noqa: F811
    change(t, lambda body: body, seo=SEO)
    return t


def articles(z) -> Articles:
    return Articles(KnowledgeStore(z["ctx"], AUTH))


def beside(z):
    return Packages(articles(z)).beside


def filed(z) -> Filing:
    return Filing(articles(z), beside(z))


def hidden_fields(page: str) -> dict[str, str]:
    form = page.split(f'action="{TO}"')[1].split("</form>")[0]
    return {name: html.unescape(value) for name, value in re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)"', form)
            if name != "csrf"}


def choose(z, page=None, **given):
    page = page or z["c"].get(HERE).text
    return post(z["c"], TO, page, **{**hidden_fields(page), **given})


def selected(page: str, name: str) -> str | None:
    found = re.search(r'<option value="([^"]*)" selected', page.split(f'<select id="{name}"')[1].split("</select>")[0])
    return found and html.unescape(found[1])


def export(z, folder) -> dict:
    Packages(articles(z)).export("kosten", folder, purpose=PURPOSE, actor="jutta")
    return json.loads((folder / "paket.json").read_text())


# -- F1 -----------------------------------------------------------------------------------------------------------------

def test_f1_both_are_chosen_on_the_page_and_shown_there(z):
    page = z["c"].get(HERE).text
    assert selected(page, "reihe") is None and selected(page, "thema") is None      # nothing is assumed
    number = z["texts"].version("kosten")["number"]
    assert choose(z, reihe="dossier", thema="Energie und Klima").status_code == 303
    page = z["c"].get(HERE).text
    assert (selected(page, "reihe"), selected(page, "thema")) == ("dossier", "Energie und Klima")
    assert z["texts"].version("kosten")["number"] == number
    assert choose(z, reihe="", thema="Energie und Klima").status_code == 303         # and can be taken back
    assert filed(z).of("kosten") == {"thema": "Energie und Klima"}


@pytest.mark.parametrize("given", [{"reihe": "buch", "thema": ""}, {"reihe": "", "thema": "Sport"}])
def test_f1_what_is_not_offered_is_refused(z, given):
    assert choose(z, **given).status_code == 400
    assert filed(z).of("kosten") == {}


@pytest.mark.parametrize("later", [{"reihe": "analyse", "thema": ""}, {"reihe": "", "thema": "Energie und Klima"}])
def test_f1_a_page_left_open_does_not_undo_the_later_choice(z, later):
    old = z["c"].get(HERE).text
    assert choose(z, **later).status_code == 303
    answer = choose(z, old, reihe="kompakt", thema="Geld und Vorsorge")
    assert answer.status_code == 400 and "anderen Fenster" in answer.text
    assert filed(z).of("kosten") == {name: value for name, value in later.items() if value}


# -- F2 -----------------------------------------------------------------------------------------------------------------

def test_f2_a_new_topic_is_shown_beside_the_others_and_added_on_a_yes(z):
    asked = choose(z, reihe="analyse", thema="+", neu="  Wohnen   und Miete ")
    assert asked.status_code == 200 and "Wohnen und Miete" in asked.text and all(name in asked.text for name in TOPICS)
    assert filed(z).topics() == list(TOPICS) and filed(z).of("kosten") == {}         # nothing yet
    done = post(z["c"], TO, asked.text, **hidden_fields(asked.text))
    assert done.status_code == 303
    assert filed(z).topics() == [*TOPICS, "Wohnen und Miete"]
    assert filed(z).of("kosten") == {"reihe": "analyse", "thema": "Wohnen und Miete"}
    assert selected(z["c"].get(HERE).text, "thema") == "Wohnen und Miete"


@pytest.mark.parametrize("name", ["energie und klima", "Klima und Energie", "Energie & Klima", "Energie, Klima", "Klima-Energie"])
def test_f2_almost_the_same_name_is_refused_and_the_one_there_is_named(z, name):
    answer = choose(z, thema="+", neu=name)
    assert answer.status_code == 400 and "Energie und Klima" in html.unescape(answer.text)
    with pytest.raises(KnowledgeError, match="Energie und Klima"):       # not only on the page
        filed(z).add_topic(name, actor="jutta")
    assert filed(z).topics() == list(TOPICS)


@pytest.mark.parametrize("name", ["", " ", "x", "a" * 41, "<b>Wohnen</b>", "[[A1]]", "2027", "und und", "Woh\u200bnen"])
def test_f2_what_is_no_name_of_a_topic_is_refused(z, name):
    assert choose(z, thema="+", neu=name, anlegen="ja").status_code == 400
    assert filed(z).topics() == list(TOPICS)


def test_f2_an_added_topic_counts_for_the_next_one_too(z):
    filed(z).add_topic("Wohnen und Miete", actor="jutta")
    with pytest.raises(KnowledgeError, match="Wohnen und Miete"):
        filed(z).add_topic("Miete, Wohnen", actor="jutta")


def test_f2_the_topics_lie_apart_from_the_workspace_and_the_choice_does_not(z):
    filed(z).add_topic("Wohnen und Miete", actor="jutta")
    filed(z).choose("kosten", thema="Wohnen und Miete", actor="jutta")
    folder, own = beside(z) / filing.FOLDER, z["ctx"].directory.name
    assert {path.parent.name for path in folder.rglob("*.json")} == {filing.ADDED, own}
    assert own not in next((folder / filing.ADDED).glob("*.json")).read_text()


def test_f2_another_workspace_is_offered_the_topic_and_has_its_own_choice(z):
    filed(z).add_topic("Wohnen und Miete", actor="jutta")
    filed(z).choose("kosten", thema="Wohnen und Miete", actor="jutta")
    WorkspaceRegistry(z["root"]).create("zwei", actor="jutta", purpose="test", protection="standard")
    there = Articles(KnowledgeStore(ScopeContext.workspace(z["root"], "zwei", rules=RULES), AUTH))
    there.create("kosten", title="Kosten", actor="jutta", flow="feuilleton", body="# Kosten\n\nEin Satz.\n", tools="Claude")
    other = Filing(there, beside(z))
    assert "Wohnen und Miete" in other.topics() and other.of("kosten") == {}


def test_f2_pressing_the_button_twice_is_no_error_and_a_wrong_series_adds_nothing(z):
    asked = choose(z, reihe="analyse", thema="+", neu="Wohnen und Miete").text
    given = hidden_fields(asked)
    assert post(z["c"], TO, asked, **{**given, "reihe": "buch"}).status_code == 400
    assert filed(z).topics() == list(TOPICS)
    assert [post(z["c"], TO, asked, **given).status_code for _ in range(2)] == [303, 303]


def test_f2_a_choice_stays_when_the_file_of_its_topic_is_gone(z):
    filed(z).add_topic("Wohnen und Miete", actor="jutta")
    filed(z).choose("kosten", thema="Wohnen und Miete", actor="jutta")
    next((beside(z) / filing.FOLDER / filing.ADDED).glob("*.json")).unlink()
    assert selected(z["c"].get(HERE).text, "thema") == "Wohnen und Miete"
    assert choose(z, reihe="analyse", thema="Wohnen und Miete").status_code == 303


# -- F3 -----------------------------------------------------------------------------------------------------------------

def test_f3_a_release_holds_whatever_is_chosen_later(z, tmp_path):
    released(z)
    assert '<p id="einordnungfehlt" class="muted">' in z["c"].get(HERE).text
    before = z["texts"].version("kosten")
    assert choose(z, reihe="kompakt", thema="Geld und Vorsorge").status_code == 303
    after = z["texts"].version("kosten")
    assert (after["status"], after["approvals"], after["number"]) == ("approved", before["approvals"], before["number"])
    assert '<p id="einordnungfehlt" class="muted" hidden>' in z["c"].get(HERE).text
    export(z, tmp_path / "paket")


# -- F4 -----------------------------------------------------------------------------------------------------------------

def test_f4_what_is_missing_is_said_and_stops_nothing(z, tmp_path, monkeypatch):
    monkeypatch.setattr(flowexport, "FILING_IN_PACKAGE", True)
    released(z)
    found = export(z, tmp_path / "eins")
    assert "reihe" not in found and "thema" not in found
    assert any(hint.startswith("Noch nicht gewählt: Format und Thema.") for hint in found["hinweise"])
    filed(z).choose("kosten", reihe="analyse", actor="jutta")
    assert any(hint.startswith("Noch nicht gewählt: Thema.") for hint in export(z, tmp_path / "zwei")["hinweise"])


def test_f4_the_package_names_both_as_they_are_when_it_is_made(z, tmp_path, monkeypatch):
    monkeypatch.setattr(flowexport, "FILING_IN_PACKAGE", True)
    filed(z).choose("kosten", reihe="analyse", thema="Digitales und Daten", actor="jutta")
    released(z)
    filed(z).choose("kosten", reihe="dossier", thema="Energie und Klima", actor="jutta")
    found = export(z, tmp_path / "paket")
    assert (found["reihe"], found["thema"]) == ("dossier", "Energie und Klima")
    assert found["format"] == flowexport.FORMAT
    assert [hint for hint in found["hinweise"] if "gewählt" in hint.lower()] == [NO_DOSSIER]


def test_f4_turned_off_the_package_only_tells_a_person(z, tmp_path, monkeypatch):
    assert TURNED_ON is True            # since the public site reads them (31.12.2026)
    monkeypatch.setattr(flowexport, "FILING_IN_PACKAGE", False)
    filed(z).choose("kosten", reihe="dossier", thema="Energie und Klima", actor="jutta")
    released(z)
    found = export(z, tmp_path / "paket")
    assert "reihe" not in found and "thema" not in found
    assert any("Format Dossier, Thema Energie und Klima" in hint and "steht noch nicht im Paket" in hint
               for hint in found["hinweise"])


@pytest.mark.parametrize("name", ["Kompakt", "dossier", "Sachbuch", "Denkgut Analyse"])
def test_f4_a_topic_is_not_called_like_a_form_which_the_public_site_would_refuse(z, name):
    answer = choose(z, thema="+", neu=name, anlegen="ja")
    assert answer.status_code == 400 and "so heißt schon ein Format" in answer.text
    assert filed(z).topics() == list(TOPICS)


# -- F5 -----------------------------------------------------------------------------------------------------------------

WORDS = "dass die Kosten höchstens"         # of the letter of the association


def test_f5_a_topic_that_repeats_hidden_wording_is_not_added(z):
    filed(z).new_topic(WORDS)           # not hidden yet
    hide_quote(z, "letter", WORDS)
    answer = choose(z, thema="+", neu=WORDS, anlegen="ja")
    assert answer.status_code == 400 and "gesperrten Wortlaut" in answer.text
    assert filed(z).topics() == list(TOPICS)


@pytest.mark.parametrize("at_first", [True, False])
def test_f5_wording_hidden_since_stops_the_package_and_is_said_of_one_handed_out(z, tmp_path, monkeypatch, at_first):
    monkeypatch.setattr(flowexport, "FILING_IN_PACKAGE", at_first)
    filed(z).add_topic(WORDS, actor="jutta")
    filed(z).choose("kosten", reihe="analyse", thema=WORDS, actor="jutta")
    released(z)
    export(z, tmp_path / "vorher")
    assert flowexport.content_affected(articles(z), tmp_path / "vorher") == []
    hide_quote(z, "letter", WORDS)
    assert flowexport.content_affected(articles(z), tmp_path / "vorher")
    for on in (True, False):            # a hint is part of the package too
        monkeypatch.setattr(flowexport, "FILING_IN_PACKAGE", on)
        with pytest.raises(ExportError) as caught:
            export(z, tmp_path / f"nachher-{on}")
        assert any("Das Thema wiederholt" in german(obstacle) for obstacle in caught.value.obstacles)


def test_f5_wording_hidden_since_is_shown_nowhere_and_the_series_can_still_change(z):
    filed(z).add_topic(WORDS, actor="jutta")
    filed(z).choose("kosten", thema=WORDS, actor="jutta")
    hide_quote(z, "letter", WORDS)
    page = z["c"].get(HERE).text
    answers = [page, choose(z, thema="+", neu="Wohnen und Miete").text, choose(z, thema="+", neu=f"{WORDS} ,").text,
               (turned := choose(z, thema="+", neu="Kosten höchstens dass die")).text]
    assert turned.status_code == 400 and "andere Wörter" in turned.text        # said at once, not after the question
    assert not any(WORDS in html.unescape(text) for text in answers)
    assert selected(page, "thema") == filing.LOCKED and "[gesperrt]" in page
    assert choose(z, reihe="analyse", thema=filing.LOCKED).status_code == 303
    assert filed(z).of("kosten") == {"reihe": "analyse", "thema": WORDS}
    assert choose(z, reihe="analyse", thema="Geld und Vorsorge").status_code == 303
    assert filed(z).shown("kosten") == {"reihe": "analyse", "thema": "Geld und Vorsorge"}


def test_f5_a_block_set_while_the_package_is_made_stops_it(z, tmp_path, monkeypatch):
    filed(z).add_topic(WORDS, actor="jutta")
    filed(z).choose("kosten", thema=WORDS, actor="jutta")
    released(z)
    real = Packages._contents

    def meanwhile(self, *given):
        real(self, *given)
        hide_quote(z, "letter", WORDS)
    monkeypatch.setattr(Packages, "_contents", meanwhile)
    with pytest.raises(ExportError):
        export(z, tmp_path / "paket")
    assert not (tmp_path / "paket").exists()


# -- F6 -----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("body", ["kein json", "[]", '{"reihe": "buch", "thema": "<b>x</b>"}', '{"reihe": ["dossier"], "thema": 7}'])
def test_f6_a_file_nobody_wrote_here_is_no_choice(z, body):
    filed(z).choose("kosten", reihe="dossier", actor="jutta")
    filed(z)._place("kosten").write_text(body)
    topics = beside(z) / filing.FOLDER / filing.ADDED
    topics.mkdir()
    (topics / "x.json").write_text(body)
    assert filed(z).of("kosten") == {} and filed(z).topics() == list(TOPICS)
    assert z["c"].get(HERE).status_code == 200


def test_f6_a_linked_folder_is_neither_read_nor_written(z, tmp_path):
    filed(z).choose("kosten", reihe="dossier", actor="jutta")
    folder, away = beside(z) / filing.FOLDER, tmp_path / "woanders"
    folder.rename(away)
    before = {path: path.read_bytes() for path in away.rglob("*.json")}
    folder.symlink_to(away)
    assert before and filed(z).of("kosten") == {}
    with pytest.raises(KnowledgeError, match="Verknüpfung"):
        filed(z).choose("kosten", reihe="analyse", actor="jutta")
    assert {path: path.read_bytes() for path in away.rglob("*.json")} == before


def test_f7_the_page_says_how_many_pages_a_format_has(z):
    """The browser compares the length of the text with these numbers; they are those the choice itself names."""
    page = z["c"].get(HERE).text
    assert re.search(r'<p [^>]*id="laenge" data-seite="1800" data-quellen="Quellen" hidden>', page)
    for key, (least, most) in filing.SERIES_PAGES.items():
        assert f'<option value="{key}" data-von="{least}" data-bis="{most}"' in page
        assert f"({least} bis {most} Seiten," in filing.SERIES_WORDS[key]
    assert re.search(r'<option value="dossier"(?! data-von)', page)
