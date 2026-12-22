"""#207, Paket 6: a title that repeats hidden wording is protected everywhere, not only in lists.

A version title that no passage carries (no ``# `` heading: the article's, or one given beside the body) and the
stored title of an article without a version are asked as a passage is: while they repeat hidden wording they
are shown as ``[gesperrt]``, they stand in the way of an approval and of every export, no output file names them,
and no new title may repeat such wording. Messages name no wording."""

import json

import pytest

from open_intelligence.cli_common import context
from open_intelligence.knowledge.articles import HIDDEN, TITLE_HIDDEN, Articles
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import Exporter, ExportError
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from test_export import AUTHORITY as EXPORT_AUTHORITY
from test_knowledge import AUTHORITY
from test_redaktion import client, root  # noqa: F401 - fixture
from test_shared_use import ON_CLAIM, OWN, RELEASE, approved, based, library
from test_shares import made, share  # noqa: F401 - fixture

SECRET = "Der Vorstand hat die Rückstellung für das Verfahren um vierzig Millionen Euro erhöht."
BODY = "Ein eigener Absatz in eigenen Worten. {: .meinung}\n"


def written(root, authority=AUTHORITY):
    """Workspace ``fall`` with a claim whose wording is ``SECRET`` (not yet blocked)."""
    store = KnowledgeStore(context(root, "fall"), authority)
    return store, store.add_claim(SECRET, kind="quellenaussage", rendering="sinngemaess", actor="jutta"), \
        Articles(store)


def block(store, claim):
    store.block("claim", claim, reason="privacy", actor="jutta")


def approved_without_heading(root):
    """An approved article ``ohne`` whose version takes the article's title ``SECRET`` (no heading)."""
    store, claim, articles = written(root, EXPORT_AUTHORITY)
    articles.create("ohne", title=SECRET, actor="jutta")
    articles.save("ohne", BODY, actor="jutta")
    approved(articles, "ohne")
    assert articles.approval("ohne")["holds"]
    return store, claim, articles


# -- (a) the approval and the export preflight -----------------------------------------------------------------

def test_a_hidden_title_without_heading_stands_in_the_way_of_approval_and_export(root, tmp_path):
    store, claim, articles = approved_without_heading(root)
    block(store, claim)
    problems = articles.problems("ohne")
    assert [p["code"] for p in problems] == ["protected"] and problems[0]["detail"] == "the title is hidden"
    assert not articles.approval("ohne")["holds"]
    exporter = Exporter(articles)
    assert exporter.preflight("ohne", purpose=RELEASE)["obstacles"]
    with pytest.raises(ExportError) as refused:
        exporter.export("ohne", tmp_path / "aus", purpose=RELEASE, actor="jutta")
    assert SECRET not in json.dumps(refused.value.obstacles) and not (tmp_path / "aus").exists()
    assert all(SECRET not in p["problem"] for p in problems)


# -- (b) the protection decision for an output, a block between making and releasing ---------------------------

@pytest.mark.parametrize("purpose", [RELEASE, None])
def test_the_decision_refuses_a_title_hidden_while_the_output_was_made(root, purpose):
    store, claim, articles = approved_without_heading(root)
    subject = articles.output_subject("ohne", purpose=purpose)
    shown, _ = subject.shown()
    assert shown["title"] == SECRET
    block(store, claim)
    obstacles = subject.facts(store.ctx, EXPORT_AUTHORITY).obstacles
    assert any("title of version 1 of ohne was hidden while the output was made" in o for o in obstacles)
    assert all(SECRET not in o for o in obstacles)


def test_a_released_subject_with_a_hidden_title_is_refused_even_if_made_after_the_block(root):
    store, claim, articles = approved_without_heading(root)
    block(store, claim)
    subject = articles.output_subject("ohne", purpose=RELEASE)
    shown, _ = subject.shown()
    assert shown["title"] == HIDDEN
    obstacles = subject.facts(store.ctx, EXPORT_AUTHORITY).obstacles
    assert any("the title of version 1 of ohne is hidden; a released export shows the title" in o for o in obstacles)


def test_an_export_whose_title_is_hidden_after_the_preflight_writes_nothing(root, tmp_path, monkeypatch):
    store, claim, articles = approved_without_heading(root)
    real, done = Exporter._page, []

    def then_blocked(self, *args, **options):
        page = real(self, *args, **options)
        block(KnowledgeStore(context(root, "fall"), EXPORT_AUTHORITY), claim)
        done.append(True)
        return page
    monkeypatch.setattr(Exporter, "_page", then_blocked)
    with pytest.raises(ExportError) as refused:
        Exporter(articles).export("ohne", tmp_path / "aus", purpose=RELEASE, actor="jutta")
    assert done == [True] and not (tmp_path / "aus").exists() and Exporter(articles).exports() == []
    assert any("title" in o for o in refused.value.obstacles) and SECRET not in json.dumps(refused.value.obstacles)


# -- (c) no output file names a hidden title -------------------------------------------------------------------

def test_the_manifest_description_never_names_a_hidden_title(root):
    store, claim, articles = approved_without_heading(root)
    exporter = Exporter(articles)
    check = exporter.preflight("ohne", purpose=RELEASE)
    raw = articles._raw_version("ohne")
    assert exporter._described("ohne", raw, check, RELEASE)["article"]["title"] == SECRET
    block(store, claim)
    described = exporter._described("ohne", raw, check, RELEASE)
    assert described["article"]["title"] == HIDDEN and SECRET not in json.dumps(described, ensure_ascii=False)


def test_a_collection_names_no_hidden_part_title_and_its_export_writes_nothing(root, tmp_path, monkeypatch):
    store, claim, articles = approved_without_heading(root)
    collections = Collections(articles)
    collections.create("band", title="Ein Band", kind="dossier", actor="jutta")
    collections.save("band", [("ohne", None)], actor="jutta")
    assert collections.version("band")["parts"][0]["title"] == SECRET
    collections.approve("band", purpose=RELEASE, actor="anna")
    real, done = Exporter._page, []

    def then_blocked(self, *args, **options):
        page = real(self, *args, **options)
        if not done:
            block(KnowledgeStore(context(root, "fall"), EXPORT_AUTHORITY), claim)
            done.append(True)
        return page
    monkeypatch.setattr(Exporter, "_page", then_blocked)
    with pytest.raises(ExportError) as refused:
        collections.export("band", tmp_path / "aus", purpose=RELEASE, actor="jutta")
    assert done == [True] and not (tmp_path / "aus").exists() and collections.exports() == []
    assert SECRET not in json.dumps(refused.value.obstacles)
    # the part as the collection lists it now: on the command line, in JSON and on its page
    assert collections.version("band")["parts"][0]["title"] == HIDDEN
    assert SECRET not in client(root).get("/sammlung/band").text
    with pytest.raises(ExportError):
        collections.export("band", tmp_path / "zwei", purpose=RELEASE, actor="jutta")
    assert not (tmp_path / "zwei").exists()


# -- (d) an explicit title beside the body ---------------------------------------------------------------------

def test_a_title_given_beside_the_body_that_repeats_hidden_wording_is_refused(root):
    store, claim, articles = written(root)
    articles.create("notiz", title="Notiz", actor="jutta")
    block(store, claim)
    with pytest.raises(KnowledgeError) as refused:
        articles.save("notiz", "Eigene Worte.\n", actor="jutta", title=SECRET)
    assert str(refused.value) == TITLE_HIDDEN and SECRET not in str(refused.value)
    raw = f"---\nTitel: {SECRET}\n---\nEigene Worte.\n".encode()
    with pytest.raises(KnowledgeError) as refused:
        articles.import_markdown(raw, name="notiz.md", slug="notiz", actor="jutta")
    assert str(refused.value) == TITLE_HIDDEN and articles.version("notiz") is None


# -- (e) an article without a version --------------------------------------------------------------------------

def test_the_stored_title_of_an_article_without_version_is_hidden_everywhere(root):
    store, claim, articles = written(root)
    articles.create("leer", title=SECRET, actor="jutta")
    assert [row["title"] for row in articles.articles()] == [SECRET]
    block(store, claim)
    assert [row["title"] for row in articles.articles()] == [HIDDEN]
    assert articles.articles_page(page=1, size=10)["rows"][0]["title"] == HIDDEN
    assert articles.editable("leer") == (None, [], f"# {HIDDEN}\n\n")
    for address in ("/artikel", "/artikel/leer"):
        page = client(root).get(address)
        assert page.status_code == 200 and SECRET not in page.text, address


def test_no_page_of_an_article_without_version_names_its_hidden_title(root):
    """Every page of the article, also the joint review (Sammelprüfung), asks the stored title as the list does."""
    store, claim, articles = written(root)
    articles.create("leer", title=SECRET, actor="jutta")
    block(store, claim)
    pages = client(root)
    for address in ("/artikel/leer/bearbeiten", "/artikel/leer/versionen",
                    "/artikel/leer/sammelpruefung"):
        page = pages.get(address)
        assert page.status_code == 200 and SECRET not in page.text, address
        assert HIDDEN in page.text, address

def test_share_uses_and_dependents_name_no_hidden_title(root, made):
    record = share(root, made["fall"]["claim"])
    knowledge, articles = library(root)
    secret = knowledge.add_claim(SECRET, kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    articles.create("geheim", title=SECRET, actor="jutta")
    articles.save("geheim", f"{OWN} [[G:{record['uid']}]]. {{: .quellenaussage}}\n", actor="jutta")
    assert articles.share_uses()[record["uid"]][0]["title"] == SECRET
    block(knowledge, secret)
    assert [use["title"] for use in articles.share_uses()[record["uid"]]] == [HIDDEN]
    assert [use["title"] for use in articles.dependents()[record["uid"]]["passages"]] == [HIDDEN]
    assert SECRET not in json.dumps([articles.share_uses(), articles.dependents()], ensure_ascii=False)


def test_dependents_through_a_claim_name_no_hidden_title(root, made):
    record, claim, _ = based(root, made)
    knowledge, articles = library(root)
    secret = knowledge.add_claim(SECRET, kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    articles.create("geheim", title=SECRET, actor="jutta")
    articles.save("geheim", f"{ON_CLAIM} [[A{claim}]]. {{: .einordnung}}\n", actor="jutta")
    [use] = articles.dependents()[record["uid"]]["passages"]
    assert (use["via"], use["title"]) == (claim, SECRET)
    block(knowledge, secret)
    [use] = articles.dependents()[record["uid"]]["passages"]
    assert (use["via"], use["title"]) == (claim, HIDDEN)


# -- (f) a new article from a file -----------------------------------------------------------------------------

def test_importing_a_new_article_with_a_hidden_front_matter_title_leaves_nothing_behind(root):
    store, claim, articles = written(root)
    block(store, claim)
    raw = f"---\nTitel: {SECRET}\n---\nEigene Worte in einem Absatz.\n".encode()
    with pytest.raises(KnowledgeError) as refused:
        articles.import_markdown(raw, name="neu.md", slug="neu", actor="jutta")
    assert SECRET not in str(refused.value)
    with pytest.raises(KnowledgeError, match="no article neu"):
        articles.article("neu")
    assert articles.articles() == []


def test_a_new_article_whose_title_runs_into_hidden_wording_with_the_text_leaves_nothing_behind(root):
    """The title alone repeats nothing hidden, the title followed by the text does: refused before the article is
    created."""
    store, claim, articles = written(root)
    block(store, claim)
    first, rest = SECRET.split(" für ")
    rest = f"für {rest}"
    raw = f"---\nTitel: {first}\n---\n{rest}\n".encode()
    with pytest.raises(KnowledgeError) as refused:
        articles.import_markdown(raw, name="neu.md", slug="neu", actor="jutta")
    assert str(refused.value) == TITLE_HIDDEN
    assert articles.articles() == []


# -- (g) a new article ------------------------------------------------------------------------------------------

def test_creating_an_article_with_a_title_that_repeats_hidden_wording_is_refused(root):
    store, claim, articles = written(root)
    block(store, claim)
    with pytest.raises(KnowledgeError) as refused:
        articles.create("neu", title=SECRET, actor="jutta")
    assert "hidden wording" in str(refused.value) and SECRET not in str(refused.value)
    assert articles.articles() == []
    articles.create("neu", title="Eigene Worte", actor="jutta")      # another title is fine
