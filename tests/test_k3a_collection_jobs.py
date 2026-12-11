"""K3a (#198 4.12 and 4.13), beside the acceptance tests T10 and B-18 in ``test_k3a_redaktion.py``.

- **B-17:** ``Articles.articles()`` says for an approved latest version whether its approval holds now
  (``latest["holds"]``, the answer of ``approval``); a version that is not approved has no such answer.
- **B-18:** the job of a collection. A form waits ``JOB_WAIT_SECONDS`` for it; a job that takes longer is shown
  on its page, which reloads until the job is done and then leads to the result or words the refusal as the
  form did. One job per collection at a time; the page of a job belongs to its collection.
"""

import threading

import pytest

from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.collections import Collections
from open_intelligence.redaktion import collections as redaktion_collections
from test_k3a_redaktion import (PURPOSE, approved_article, block_the_cited_claim, collection, knowledge_of,  # noqa: F401
                                post, redaktion, root, text)


# -- B-17 ----------------------------------------------------------------------------------------------------

def test_the_list_of_articles_says_whether_an_approval_holds(root):
    held, ended = approved_article(root, "steht"), approved_article(root, "endet")
    articles = Articles(knowledge_of(root))
    articles.create("entwurf", title="Entwurf", actor="jutta")
    articles.save("entwurf", "# Entwurf\n\nEin Absatz.\n", actor="jutta")
    articles.create("leer", title="Leer", actor="jutta")
    block_the_cited_claim(root, ended)
    rows = {row["slug"]: row["latest"] for row in Articles(knowledge_of(root)).articles()}
    assert rows == {"steht": {"number": 1, "status": "approved", "holds": True},
                    "endet": {"number": 1, "status": "approved", "holds": False},
                    "entwurf": {"number": 1, "status": "draft"}, "leer": None}
    assert rows["steht"]["holds"] == articles.approval(held.slug)["holds"]


def test_the_lists_show_an_approval_that_holds_and_one_that_does_not_side_by_side(root, tmp_path):
    approved_article(root, "steht")
    block_the_cited_claim(root, approved_article(root, "endet"))
    _, client = redaktion(root, tmp_path)
    page = text(client.get("/artikel").text)
    assert page.count("Freigabe gilt nicht mehr") == 1 and "freigegeben" in page.split("steht")[2]
    overview = text(client.get("/").text)
    assert overview.count("Freigabe gilt nicht mehr") == 1


# -- B-18 ----------------------------------------------------------------------------------------------------

class Held:
    """``Collections.approve`` held when it begins, until the test lets go (never longer than 10 s)."""

    def __init__(self, monkeypatch, name: str = "approve", fails: Exception | None = None):
        self.at_work, self.let_go, work = threading.Event(), threading.Event(), getattr(Collections, name)

        def held(*args, **kwargs):
            self.at_work.set()
            self.let_go.wait(10)
            if fails is not None:
                raise fails
            return work(*args, **kwargs)
        monkeypatch.setattr(Collections, name, held)
        monkeypatch.setattr(redaktion_collections, "JOB_WAIT_SECONDS", 0.05)


def wait_for(client, address: str):
    """The page of a job, asked until the job is done."""
    for _ in range(500):
        page = client.get(address)
        if page.status_code != 200 or 'http-equiv="refresh"' not in page.text:
            return page
        threading.Event().wait(0.02)
    raise AssertionError("the job did not end")


def test_a_long_job_is_shown_on_its_page_until_it_is_done(root, collection, tmp_path, monkeypatch):
    app, client = redaktion(root, tmp_path)
    held = Held(monkeypatch)
    answer = post(app, client, "/sammlung/band/freigeben", purpose=PURPOSE, basis_version="1")
    assert answer.status_code == 303 and answer.headers["location"].startswith("/sammlung/band/auftrag/")
    assert held.at_work.wait(10)
    running = client.get(answer.headers["location"])
    assert running.status_code == 200 and 'http-equiv="refresh"' in running.text
    assert "Freigabe der Sammlung läuft" in text(running.text) and PURPOSE in text(running.text)
    assert not Collections(Articles(knowledge_of(root))).approval("band")["holds"]      # nothing is done yet
    held.let_go.set()
    done = wait_for(client, answer.headers["location"])
    assert done.status_code == 303 and done.headers["location"].split("?")[0] == "/sammlung/band"
    assert "freigegeben" in text(client.get(done.headers["location"]).text)
    assert Collections(Articles(knowledge_of(root))).approval("band")["holds"]


@pytest.mark.parametrize("second", ["freigeben", "export"])
def test_a_second_job_for_the_same_collection_is_refused_while_one_runs(root, collection, tmp_path, monkeypatch,
                                                                        second):
    app, client = redaktion(root, tmp_path)
    held = Held(monkeypatch)
    first = post(app, client, "/sammlung/band/freigeben", purpose=PURPOSE, basis_version="1")
    assert first.status_code == 303 and held.at_work.wait(10)
    refused = post(app, client, f"/sammlung/band/{second}", purpose=PURPOSE, basis_version="1", folder="band-export")
    assert refused.status_code == 400 and "für diese Sammlung läuft schon" in text(refused.text)
    held.let_go.set()
    assert wait_for(client, first.headers["location"]).status_code == 303
    assert not (tmp_path / "exporte" / "band-export").exists()


def test_a_refusal_after_the_wait_is_worded_on_the_page_of_the_job_as_the_form_worded_it(root, collection, tmp_path,
                                                                                        monkeypatch):
    """Without the hold the form answers 400 with the refusal (the purpose is not the one the parts were
    approved for). Held past the wait, the same refusal stands on the page of the job."""
    app, client = redaktion(root, tmp_path)
    direct = post(app, client, "/sammlung/band/freigeben", purpose="Ein anderer Zweck", basis_version="1")
    assert direct.status_code == 400
    held = Held(monkeypatch)
    answer = post(app, client, "/sammlung/band/freigeben", purpose="Ein anderer Zweck", basis_version="1")
    assert answer.status_code == 303 and held.at_work.wait(10)
    held.let_go.set()
    late = wait_for(client, answer.headers["location"])
    assert late.status_code == 400

    def refusal(page) -> str:      # the form's answer also repeats what was typed in; the page of a job has no form
        return text(page.text.split("<main")[1]).split("Eingaben")[0].strip()
    assert refusal(late) == refusal(direct) and "Zweck" in refusal(late)
    assert not Collections(Articles(knowledge_of(root))).approval("band")["holds"]


def test_the_page_of_a_job_belongs_to_its_collection(root, collection, tmp_path, monkeypatch):
    app, client = redaktion(root, tmp_path)
    Collections(Articles(knowledge_of(root))).create("anderer", title="Anderer Band", kind="dossier", actor="jutta")
    answer = post(app, client, "/sammlung/band/freigeben", purpose=PURPOSE, basis_version="1")
    job = answer.headers["location"].rsplit("/", 1)[1]
    for address in (f"/sammlung/anderer/auftrag/{job}", "/sammlung/band/auftrag/unbekannt", f"/artikel/band/auftrag/{job}"):
        page = client.get(address)
        assert page.status_code == 400 and "nicht bekannt" in text(page.text), address


def test_an_input_the_form_refuses_starts_no_job(root, collection, tmp_path, monkeypatch):
    app, client = redaktion(root, tmp_path)
    started = []
    monkeypatch.setattr(app.state.jobs, "start", lambda *args, **kwargs: started.append(args))
    assert post(app, client, "/sammlung/band/export", purpose=PURPOSE, basis_version="1",
                folder="../draussen").status_code == 400
    assert post(app, client, "/sammlung/band/freigeben", purpose=PURPOSE, basis_version="x").status_code == 400
    assert not started


@pytest.mark.parametrize("step", ["freigeben", "export"])
def test_the_job_works_on_the_version_the_form_showed(root, collection, tmp_path, step):
    """The number of the version the page showed goes into the job: a form of a version that is not the latest
    one is refused, and nothing is approved or written."""
    app, client = redaktion(root, tmp_path)
    if step == "export":
        assert post(app, client, "/sammlung/band/freigeben", purpose=PURPOSE, basis_version="1").status_code == 303
    stale = post(app, client, f"/sammlung/band/{step}", purpose=PURPOSE, basis_version="7", folder="band-export")
    assert stale.status_code == 400
    assert Collections(Articles(knowledge_of(root))).approval("band")["holds"] == (step == "export")
    assert not (tmp_path / "exporte" / "band-export").exists()
