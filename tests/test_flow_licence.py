"""The licence of an article for the public site: chosen by a person, a free one never assumed, bound by the release.

Z1 no release without a licence, and only the strictest is chosen beforehand; Z2 a new version takes the choice over; Z3 a release
holds for its licence only; Z4 releases and packages from before stay as they are; Z5 the package names it once the public
site can read it, and nothing else does."""

import html
import json
import re
import time

import pytest

from open_intelligence.knowledge import flowexport, flowtext
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.export import Exporter, ExportError
from open_intelligence.knowledge.flowexport import Packages
from open_intelligence.knowledge.flowtext import FREE_LICENCE_NOTE, LICENCES
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.editor import PURPOSE, _licence_of
from open_intelligence.redaktion.messages import german

from test_asking import a  # noqa: F401
from test_flow_article import HERE, t  # noqa: F401
from test_flow_export import SEO, change, seen
from test_flowtext import AUTH
from test_lesung import s  # noqa: F401
from test_lesung_redaktion import d  # noqa: F401
from test_redaktion import post
from test_redaktion_library import shown

TURNED_ON = flowexport.LICENCE_IN_PACKAGE         # as the program comes, before a test changes it


@pytest.fixture
def z(t, monkeypatch):  # noqa: F811
    """The article „kosten“, ready for a release, and a public site that reads the licence."""
    monkeypatch.setattr(flowexport, "LICENCE_IN_PACKAGE", True)
    change(t, lambda body: body, seo=SEO)
    return t


def articles(z) -> Articles:
    return Articles(KnowledgeStore(z["ctx"], AUTH))


def number(z) -> str:
    return str(z["texts"].version("kosten")["number"])


def status(z) -> str:
    return z["texts"].version("kosten")["status"]


def release(z, licence=None):
    """As a person does it on the page; without ``licence`` nothing is chosen."""
    page = z["c"].get(HERE).text
    return post(z["c"], f"{HERE}/freigeben", page, basis_version=number(z), bilder=seen(page),
                **({} if licence is None else {"lizenz": licence}))


def before_licences(z, monkeypatch) -> None:
    """A release as it was given before there was a licence."""
    with monkeypatch.context() as m:
        m.setattr(flowtext, "licence_to_bind", lambda given, purpose: None)
        assert release(z).status_code == 303
    assert "licence" not in z["texts"].version("kosten")["approvals"][0]["binding"]


def export(z, folder, licence=None) -> dict:
    Packages(articles(z), licence=licence).export("kosten", folder, purpose=PURPOSE, actor="jutta")
    return json.loads((folder / "paket.json").read_text())


def refused(z, folder, licence=None) -> str:
    with pytest.raises(ExportError) as caught:
        export(z, folder, licence)
    assert not folder.exists()
    return " ".join(german(o) for o in caught.value.obstacles)


def chosen(page: str) -> list[str]:
    return [re.search(r'value="([^"]*)"', radio)[1] for radio in re.findall(r'<input type="radio" name="lizenz"[^>]*>', page)
            if "checked" in radio]


# -- Z1 ----------------------------------------------------------------------------------------------------------------

def test_z1_only_the_strictest_is_chosen_beforehand_and_the_choice_stands_before_the_button(z):
    page = z["c"].get(HERE).text
    assert chosen(page) == ["alle-rechte"] and z["texts"].licence("kosten") is None
    words = html.unescape(page)
    assert all(text in words for text in LICENCES.values()) and words.count(FREE_LICENCE_NOTE) == 2
    assert page.index('name="lizenz" value="cc-by"') < page.index("Gefällt mir – freigeben")


@pytest.mark.parametrize("licence", [None, "", "cc0", "CC-BY"])
def test_z1_without_one_of_the_three_nothing_is_released(z, licence):
    answer = release(z, licence)
    assert answer.status_code == 400 and status(z) == "draft" and z["texts"].version("kosten")["events"] == []
    assert ("keine Lizenz gewählt" if not licence else "diese Lizenz gibt es nicht") in answer.text


def test_z1_what_is_chosen_beforehand_is_released_as_shown_and_saving_makes_no_choice_of_it(z):
    page = z["c"].get(HERE).text
    assert page.count('name="lizenz_vorher" value="alle-rechte"') == 2
    assert "nichts%20zu%20speichern" in saved(z).headers["location"] and z["texts"].licence("kosten") is None
    assert post(z["c"], f"{HERE}/freigeben", page, basis_version=number(z), bilder="", lizenz=chosen(page)[0],
                lizenz_vorher="alle-rechte").status_code == 303
    assert z["texts"].version("kosten")["approvals"][0]["binding"]["licence"] == "alle-rechte"


def test_z1_a_free_licence_is_released_when_chosen_on_the_page_as_it_came(z):
    assert post(z["c"], f"{HERE}/freigeben", z["c"].get(HERE).text, basis_version=number(z), bilder="", lizenz="cc-by",
                lizenz_vorher="alle-rechte").status_code == 303
    assert z["texts"].licence("kosten") == "cc-by"


def test_z1_the_store_holds_to_it_whoever_asks(z):
    store = articles(z)
    store.set_status("kosten", "in_review", actor="jutta")
    with pytest.raises(KnowledgeError, match="keine Lizenz gewählt"):
        store.set_status("kosten", "approved", actor="jutta", purpose=PURPOSE)
    store.set_status("kosten", "approved", actor="jutta", purpose="Weitergabe")     # not for denkgut.eu: as before
    with pytest.raises(KnowledgeError, match="keine Lizenz gewählt"):
        store.set_status("kosten", "approved", actor="jutta", purpose=PURPOSE)


# -- Z2 ----------------------------------------------------------------------------------------------------------------

def test_z2_a_new_version_takes_the_choice_over_and_shows_it(z):
    assert release(z, "cc-by-nc").status_code == 303
    change(z, lambda body: body + "\n\nNoch ein Satz.\n")
    assert status(z) == "draft" and chosen(z["c"].get(HERE).text) == ["cc-by-nc"]
    store = articles(z)
    store.set_status("kosten", "in_review", actor="jutta")
    with pytest.raises(KnowledgeError, match="keine Lizenz gewählt"):       # a way that did not show it
        store.set_status("kosten", "approved", actor="jutta", purpose=PURPOSE)
    assert release(z, "cc-by-nc").status_code == 303


def test_z2_a_page_opened_before_does_not_turn_the_choice_back(z):
    assert saved(z, lizenz="cc-by").status_code == 303
    old = fields_of(z)
    assert saved(z, lizenz="alle-rechte").status_code == 303
    assert saved(z, **old).status_code == 303 and z["texts"].licence("kosten") == "alle-rechte"
    refused_ = saved(z, **{**old, "lizenz": "cc-by-nc"})
    assert refused_.status_code == 400 and "in einem anderen Fenster geändert" in refused_.text
    assert z["texts"].licence("kosten") == "alle-rechte"
    assert saved(z, **{**old, "lizenz": "alle-rechte"}).status_code == 303      # chosen there too: both agree
    assert release(z, "alle-rechte").status_code == 303
    assert saved(z, **{**old, "seo_titel": "Neu"}).status_code == 303           # a new draft
    assert status(z) == "draft" and chosen(z["c"].get(HERE).text) == ["alle-rechte"]


def fields_of(z) -> dict:
    page = z["c"].get(HERE).text
    form = re.search(r'<form id="fliesstext".*?</form>', page, re.S)[0]
    given = dict(re.findall(r'<input type="hidden" name="(basis_version|zitate|lizenz|lizenz_vorher)" value="([^"]*)"', form))
    texts = {name: shown(text).strip("\n") for name, text in
             re.findall(r'<textarea id="text_\d+" name="(text_\d+)"[^>]*>(.*?)</textarea>', form, re.S)}
    return {**texts, **given}


def saved(z, **fields):
    return post(z["c"], f"{HERE}/speichern", z["c"].get(HERE).text, **{**fields_of(z), **fields})


def test_z2_a_choice_for_a_draft_is_kept_when_it_is_saved(z):
    body, before = z["texts"].version("kosten")["body"], number(z)
    assert saved(z, lizenz="cc-by-nc").status_code == 303
    assert (number(z), status(z), chosen(z["c"].get(HERE).text)) == (before, "draft", ["cc-by-nc"])
    assert z["texts"].version("kosten")["body"] == body
    assert saved(z, seo_titel="Neuer Titel", lizenz="cc-by").status_code == 303
    assert number(z) != before and chosen(z["c"].get(HERE).text) == ["cc-by"]
    before = number(z)
    assert saved(z, seo_titel="Noch einer", lizenz="frei").status_code == 400
    assert number(z) == before and z["texts"].licence("kosten") == "cc-by"      # refused as a whole
    with pytest.raises(KnowledgeError, match="diese Lizenz gibt es nicht"):
        z["texts"].choose_licence("kosten", "frei", actor="jutta", basis=int(before))
    assert release(z).status_code == 400 and status(z) == "draft"       # what the page did not show as chosen


# -- Z3 ----------------------------------------------------------------------------------------------------------------

def test_z3_another_licence_than_the_released_one_does_not_go_out_until_released_again(z, tmp_path):
    assert release(z, "cc-by").status_code == 303
    assert "nach der Freigabe geändert" in refused(z, tmp_path / "paket", "alle-rechte")
    assert "nach der Freigabe geändert" in refused(z, tmp_path / "paket", "")
    version = number(z)
    assert release(z, "alle-rechte").status_code == 303 and number(z) == version
    assert "nach der Freigabe geändert" in refused(z, tmp_path / "paket", "cc-by")
    assert export(z, tmp_path / "paket", "alle-rechte")["lizenz"] == "alle-rechte"
    assert release(z, "alle-rechte").status_code == 400         # the same once more is no new release


def test_z3_a_choice_kept_for_a_later_draft_stops_the_version_released_before(z, tmp_path):
    assert release(z, "cc-by").status_code == 303
    before = int(number(z))
    change(z, lambda body: body + "\n\nNoch ein Satz.\n")
    assert Packages(articles(z)).preflight("kosten", purpose=PURPOSE, number=before)["obstacles"] == []
    assert saved(z, lizenz="cc-by-nc").status_code == 303
    said = Packages(articles(z)).preflight("kosten", purpose=PURPOSE, number=before)["obstacles"]
    assert len(said) == 1 and "nach der Freigabe geändert" in said[0]


def test_z3_the_page_asks_for_a_new_release_and_does_not_change_a_released_version(z):
    assert release(z, "cc-by").status_code == 303
    page = z["c"].get(HERE).text
    assert chosen(page) == ["cc-by"] and "Freigabe mit geänderter Lizenz erneuern" in page
    answer = saved(z, lizenz="alle-rechte")
    assert answer.status_code == 400 and "erst mit einer neuen Freigabe" in answer.text
    assert z["texts"].licence("kosten") == "cc-by" and status(z) == "approved"


def test_z3_a_page_opened_before_does_not_release_under_the_earlier_choice(z):
    assert release(z, "cc-by").status_code == 303
    old = {"basis_version": number(z), "bilder": "", "lizenz": "cc-by", "lizenz_vorher": "cc-by"}
    page = z["c"].get(HERE).text
    assert page.count('name="lizenz_vorher" value="cc-by"') == 2
    assert release(z, "alle-rechte").status_code == 303
    answer = post(z["c"], f"{HERE}/freigeben", page, **old)
    assert answer.status_code == 400 and "in einem anderen Fenster geändert" in answer.text
    assert z["texts"].version("kosten")["approvals"][0]["binding"]["licence"] == "alle-rechte"


def test_z3_a_choice_saved_with_the_text_just_before_is_no_change_in_another_window(z):
    """The page opened before any choice; „freigeben“ with unsaved words saves words and choice first."""
    assert saved(z, seo_titel="Neu", lizenz="cc-by").status_code == 303
    answer = post(z["c"], f"{HERE}/freigeben", z["c"].get(HERE).text, basis_version=number(z), bilder="", lizenz="cc-by",
                  lizenz_vorher="alle-rechte")
    assert answer.status_code == 303 and status(z) == "approved"


def test_z3_a_package_whose_release_cannot_be_told_is_not_said_to_have_no_licence():
    assert _licence_of(None, []) is None and _licence_of("weg", [{"uid": "da", "binding": {}}]) is None
    assert _licence_of("da", [{"uid": "da", "binding": {}}]) == ""


def test_z3_the_page_says_with_which_licence_a_package_was_released(z, tmp_path):
    assert release(z, "cc-by").status_code == 303
    export(z, tmp_path / "eins")
    assert "Lizenz CC BY 4.0" in z["c"].get(HERE).text and "jetzigen Freigabe" not in z["c"].get(HERE).text
    assert release(z, "alle-rechte").status_code == 303
    export(z, tmp_path / "zwei")
    words = z["c"].get(HERE).text
    assert "Lizenz CC BY 4.0 (nicht die der jetzigen Freigabe)" in words and words.count("jetzigen Freigabe") == 1
    (tmp_path / "eins").rename(tmp_path / "weg")            # said from the store, not from the folder
    gone = z["c"].get(HERE).text
    assert "Der Ordner ist nicht mehr da" in gone and "Lizenz CC BY 4.0 (nicht" in gone and "ohne Lizenz" not in gone
    assert "Lizenz Alle Rechte vorbehalten" in words


def test_z3_a_release_given_while_the_package_is_made_stops_it(z, tmp_path, monkeypatch):
    assert release(z, "cc-by").status_code == 303
    real = Packages._subject

    def late(self, *args):
        assert release(z, "alle-rechte").status_code == 303
        return real(self, *args)
    monkeypatch.setattr(Packages, "_subject", late)
    assert "neu freigegeben, während" in refused(z, tmp_path / "paket", "cc-by")


def test_z3_the_button_sends_what_is_chosen_on_the_page(z):
    assert release(z, "cc-by").status_code == 303
    page = z["c"].get(HERE).text
    form = re.search(r'<form[^>]*action="/artikel/kosten/export".*?</form>', page, re.S)[0]
    fields = dict(re.findall(r'name="(purpose|folder|basis_version)" value="([^"]*)"', form))
    assert chosen(form) == ["cc-by"]
    started = post(z["c"], "/artikel/kosten/export", page, **fields, lizenz="cc-by-nc")
    for _ in range(600):
        answer = z["c"].get(started.headers["location"], follow_redirects=False)
        if "läuft" not in answer.text:
            break
        time.sleep(0.05)
    assert answer.status_code == 400 and "nach der Freigabe geändert" in answer.text


# -- Z4 ----------------------------------------------------------------------------------------------------------------

def test_z4_a_release_and_a_package_from_before_stay_valid_and_only_a_new_package_asks(z, tmp_path, monkeypatch):
    before_licences(z, monkeypatch)
    with monkeypatch.context() as m:                # the package as it was made then
        m.setattr(flowexport, "LICENCE_IN_PACKAGE", False)
        m.setattr(flowtext, "LICENCES", {None: "", **LICENCES})
        assert "lizenz" not in export(z, tmp_path / "alt")
    old = (tmp_path / "alt" / "paket.json").read_bytes()
    exporter = Exporter(articles(z))
    assert exporter.exports("kosten")[0]["holds"] and articles(z).approval("kosten")["holds"]
    page = z["c"].get(HERE).text
    assert "ohne Lizenz freigegeben" not in page and "Paket vom" in page and "Es gilt nicht mehr" not in page and "Für Denkgut ausgeben</button>" not in page
    assert "Mit dieser Lizenz freigeben" in page and chosen(page) == ["alle-rechte"]
    assert "ohne Lizenz freigegeben" in refused(z, tmp_path / "neu")
    assert release(z, "cc-by-nc").status_code == 303
    assert export(z, tmp_path / "neu")["lizenz"] == "cc-by-nc"
    assert "ohne Lizenz freigegeben" in z["c"].get(HERE).text       # the old package, beside the new one
    assert [e["holds"] for e in exporter.exports("kosten")] == [True, True]
    assert (tmp_path / "alt" / "paket.json").read_bytes() == old


# -- Z5 ----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("licence", ["alle-rechte", "cc-by-nc", "cc-by"])
def test_z5_the_package_names_the_licence_and_neither_text_nor_search_fields_do(z, tmp_path, licence):
    assert release(z, licence).status_code == 303
    found = export(z, tmp_path / "paket")
    assert found["lizenz"] == licence and found["format"] == "open-intelligence/denkgut-paket/v1"
    assert found["seo"] == SEO
    assert licence not in json.dumps({**found, "lizenz": ""}, ensure_ascii=False)
    assert LICENCES[licence] not in z["texts"].version("kosten")["body"]


def test_z5_the_package_names_the_licence_of_the_release_not_one_chosen_for_a_later_draft(z, tmp_path):
    assert release(z, "cc-by").status_code == 303
    before = int(number(z))
    change(z, lambda body: body + "\n\nNoch ein Satz.\n")
    assert saved(z, lizenz="alle-rechte").status_code == 303
    assert z["texts"].licence("kosten") == "alle-rechte" and int(number(z)) > before
    Packages(articles(z), licence="cc-by").export("kosten", tmp_path / "paket", purpose=PURPOSE, actor="jutta", number=before)
    assert json.loads((tmp_path / "paket" / "paket.json").read_text())["lizenz"] == "cc-by"


def test_z5_turned_off_the_package_is_as_before_and_a_person_is_told(z, tmp_path, monkeypatch):
    assert TURNED_ON is True            # since the public site reads it (31.12.2026)
    monkeypatch.setattr(flowexport, "LICENCE_IN_PACKAGE", False)
    assert release(z, "alle-rechte").status_code == 303
    found = export(z, tmp_path / "paket")
    assert "lizenz" not in found
    assert any("Alle Rechte vorbehalten" in hint and "steht noch nicht im Paket" in hint for hint in found["hinweise"])
