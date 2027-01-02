"""The page „Fall wechseln“: another area of the store in the running Redaktion.

B1 the areas of the store are offered and the chosen one is open; B2 nothing of the area left is shown or can be changed any
more: a form of an older page, a job, an offer; B3 while a job runs nothing is changed; B4 what is no area opens nothing;
B5 the protection level is that of the area that is open."""

import html
import re
import threading
import time

import pytest

from open_intelligence import cli_common
from open_intelligence.cases.store import CaseStore
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion.app import Config, create_app

from test_cases import put
from test_flowtext import AUTH
from test_redaktion import TOKEN, client, post
from test_redaktion_library import shown


@pytest.fixture
def z(tmp_path):
    """Two areas, each with a case and an article of the same address; the first is open."""
    root, made = tmp_path / "store", {"root": tmp_path / "store"}
    for name, level in (("eins", "standard"), ("zwei", "keine_externe_ki")):
        WorkspaceRegistry(root).create(name, actor="jutta", purpose="test", protection=level)
        ctx = cli_common.context(root, name)
        CaseStore(ctx).create("f", title=f"Fall {name}", actor="jutta")
        made[name] = Articles(KnowledgeStore(ctx, AUTH))
        made[name].create("text", title=f"Text {name}", actor="jutta", flow="feuilleton", body=f"# Text {name}\n\nSatz {name}.\n")
    made["config"] = Config(str(root), "eins", "jutta", TOKEN)
    made["app"] = create_app(made["config"])
    made["c"] = client(root, app=made["app"])
    return made


def change(z, name):
    page = z["c"].get("/bereich").text
    row = next(r for r in page.split("<tr>") if f"<td>{name}</td>" in r)
    return post(z["c"], "/bereich", page, bereich=re.search(r'name="bereich" value="([^"]+)"', row)[1])


# -- B1, B5 ------------------------------------------------------------------------------------------------------------

def test_b1_another_area_is_opened_and_the_way_back(z):
    assert "Fall wechseln" in z["c"].get("/faelle").text and "Fall eins" in shown(z["c"].get("/faelle").text)
    page = shown(z["c"].get("/bereich").text)
    assert all(word in page for word in ("Öffentlicher Bereich", "eins", "zwei", "Standard", "keine externe KI", "geöffnet"))
    answer = change(z, "zwei")
    assert answer.status_code == 200 if answer.history else answer.status_code == 303
    now = shown(z["c"].get("/faelle").text)
    assert "Fall zwei" in now and "Fall eins" not in now
    assert "Satz zwei." in z["c"].get("/fliesstext/text").text and "Satz eins." not in z["c"].get("/fliesstext/text").text
    change(z, "eins")
    assert "Fall eins" in shown(z["c"].get("/faelle").text)
    change(z, "Öffentlicher Bereich")
    assert z["config"].workspace is None and "Fall eins" not in shown(z["c"].get("/faelle").text)


def test_b5_the_level_is_that_of_the_open_area(z):
    assert "Schutzstufe: Standard" in z["c"].get("/").text
    change(z, "zwei")
    assert "Schutzstufe: keine externe KI" in z["c"].get("/").text


# -- B2 ----------------------------------------------------------------------------------------------------------------

def test_b2_a_form_of_a_page_opened_before_changes_nothing(z):
    """Both areas have an article of the same address: without the guard the text would land in the wrong one."""
    old = z["c"].get("/").text
    change(z, "zwei")
    refused = post(z["c"], "/schutzstufe", old, level="keine_externe_ki")
    assert refused.status_code == 403 and "anderen Arbeitsbereich" in refused.text
    refused = post(z["c"], "/fliesstext/text/speichern", old, basis_version="1", text="Aus dem falschen Fenster.")
    assert refused.status_code == 403
    assert [len(z[name].versions("text")) for name in ("eins", "zwei")] == [1, 1]
    change(z, "eins")
    assert "Schutzstufe: Standard" in z["c"].get("/").text
    assert post(z["c"], "/schutzstufe", old, level="standard").status_code != 403       # its own area is open again


def test_b2_an_old_window_fetches_no_quotes_of_the_new_area(z):
    page = z["c"].get("/fliesstext/text").text
    mark = {"X-Bereich": re.search(r'data-bereich="([0-9a-f]+)"', page)[1]}
    assert z["c"].get("/fliesstext/text/zitate", headers=mark).status_code == 200
    change(z, "zwei")
    refused = z["c"].get("/fliesstext/text/zitate", headers=mark)
    assert refused.status_code == 409 and "anderen Arbeitsbereich" in shown(refused.text)
    script = z["c"].get("/skript/fliesstext.js").text
    assert script.count("await fetch(adresse") == 1 and script.count("headers: bereich") == 2
    # What is copied in the editor carries the numbers of quotes: an editor of another area takes the plain words of it only.
    assert "const EIGEN = `application/x-oi-fliesstext-${form.dataset.bereich}`" in script and script.count("x-oi-fliesstext") == 1


def test_b2_an_old_link_with_the_number_of_a_claim_leads_nowhere(z):
    ctx = cli_common.context(z["root"], "eins")
    kept = put(z["root"], "Der Verband fordert einen Deckel für alle Kosten.", "brief.txt")        # public: both areas can read it
    k = KnowledgeStore(ctx, AUTH)
    claim = k.add_claim("Der Verband will einen Deckel.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    k.add_quote(claim, sha256=kept.sha256, quote="Der Verband fordert einen Deckel", actor="jutta")
    links = [html.unescape(link) for link in re.findall(r'href="(/quelle/[^"]*aussage=[^"]*)"', z["c"].get(f"/aussage/{claim}").text)]
    further, replacing = links
    words = lambda link: " ".join(shown(z["c"].get(link).text).split())       # noqa: E731
    assert "Arbeitsbereich eins" in words(further) and "Arbeitsbereich eins" in words(replacing)
    change(z, "zwei")
    assert z["c"].get(further).status_code == 409
    # The link to replace a piece of evidence has no mark of its area (its form is pinned): the page says which area it means.
    page = words(replacing)
    assert f"Aussage A{claim} im Arbeitsbereich zwei" in page and "gehört die Nummer zu einer anderen Aussage" in page


def test_b1_when_the_open_area_is_gone_another_can_be_opened(z):
    z["config"].workspace = "fort"
    assert z["c"].get("/bereich").status_code == 200
    change(z, "zwei")
    assert z["config"].workspace == "zwei"


def test_b2_jobs_and_offers_of_the_area_left_are_gone(z):
    state = z["app"].state
    job = state.jobs.start("preflight", "text", "Zweck", 1, lambda progress: {"geheim": 1})
    while job.running:
        time.sleep(0.01)
    offers = state.offers
    change(z, "zwei")
    assert state.jobs.get(job.id) is None and state.offers is not offers


# -- B3, B4 ------------------------------------------------------------------------------------------------------------

def test_b3_while_a_job_runs_no_other_area_is_opened(z):
    free = threading.Event()
    job = z["app"].state.jobs.start("preflight", "text", "Zweck", 1, lambda progress: free.wait(60) and {})
    try:
        assert "läuft noch" in z["c"].get("/bereich").text
        refused = change(z, "zwei")
        assert refused.status_code == 400 and "läuft noch" in refused.text
        assert z["config"].workspace == "eins" and z["app"].state.jobs.get(job.id) is job
    finally:
        free.set()


@pytest.mark.parametrize("chosen", ["", "fall:zwei", "fall:../../eins", "zwei", "fall:" + "0" * 32])
def test_b4_what_is_no_area_opens_nothing(z, chosen):
    page = z["c"].get("/bereich").text
    assert post(z["c"], "/bereich", page, bereich=chosen).status_code == 400 and z["config"].workspace == "eins"


def test_b4_a_link_alone_opens_nothing(z):
    z["c"].get("/bereich?bereich=oeffentlich")
    assert z["config"].workspace == "eins"
    assert z["c"].post("/bereich", data={"bereich": "oeffentlich"}).status_code == 403 and z["config"].workspace == "eins"


def test_b4_an_area_that_is_gone_meanwhile_is_not_opened(z, monkeypatch):
    page = z["c"].get("/bereich").text
    monkeypatch.setattr("open_intelligence.redaktion.areas.cli_common.context",
                        lambda store, name, real=cli_common.context: real(store, "eins"))
    value = re.search(r"<td>zwei</td>.*?value=\"(fall:[^\"]+)\"", page, re.S)[1]
    assert post(z["c"], "/bereich", page, bereich=value).status_code == 400 and z["config"].workspace == "eins"
