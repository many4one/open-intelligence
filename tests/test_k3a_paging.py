"""K3a (#198 section 4.6): lists show one page and compute only its rows; the page of an article reads what is
hidden once.

- **Claims of a case** (``/fall/<name>``, ``KnowledgeStore.claims_page``): one page of ``claims(case=…)``.
  Evidence, blocks, permissions and status are read for the rows of the page. A blocked claim keeps its place
  and comes without text, as before; it moves nothing to another page.
- **Exports** (``/exporte``, ``Exporter.exports_page``): one page of ``exports()``; an export the page does not
  show is not checked again.
- **Editor:** one status question for the cited claims.
- **Page of an article and of a passage** (``Articles.page``): version, passages, reviews, comments, problems,
  notices, approval and proposals from one reading of the hidden wordings, each as the method of its name gives it.

The address of a page is ``?seite=<n>`` and a page has ``PAGE_SIZE`` rows, as in the library. The review list
``/pruefungen`` and the overview are not part of this step (they need the state of every claim; decided
separately)."""

import re

import pytest

from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.export import Exporter
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion import app as redaktion_app
from open_intelligence.redaktion import writing
from test_k3a_hidden_once import SECRET, Readings, blocked, written  # noqa: F401
from test_k3a_redaktion import PURPOSE, approved_article, knowledge_of, redaktion, root, text  # noqa: F401

SIZES = [1, 2, 3, 50]


def claim(store, words: str, **more) -> int:
    return store.add_claim(words, kind="quellenaussage", rendering="sinngemaess", actor="jutta", **more)


@pytest.fixture
def cases(root):
    """Seven claims in the case ``depot`` (the third blocked), two in ``rente``, two without a case, and one of a
    case ``alt`` that was deleted and made again (it belongs to no case now)."""
    store, cases = knowledge_of(root), CaseStore(context(root, "fall"))
    for name in ("depot", "rente", "alt"):
        cases.create(name, title=name.title(), actor="jutta")
    made = {"depot": [claim(store, f"Im Depot gilt Regel {n}.", case="depot") for n in range(1, 4)],
            "rente": [claim(store, "Die Rente steigt.", case="rente")],
            "": [claim(store, "Eine Aussage ohne Fall.")]}
    made["depot"] += [claim(store, f"Im Depot gilt Regel {n}.", case="depot") for n in range(4, 6)]
    made["rente"] += [claim(store, "Die Rente sinkt.", case="rente")]
    made[""] += [claim(store, "Noch eine Aussage ohne Fall.")]
    claim(store, "Eine alte Aussage.", case="alt")
    made["depot"] += [claim(store, f"Im Depot gilt Regel {n}.", case="depot") for n in range(6, 8)]
    store.block("claim", made["depot"][2], reason="privacy", actor="jutta")
    from test_k3a_page_cost import EVERYTHING
    cases.delete("alt", authority=EVERYTHING, actor="jutta")
    cases.create("alt", title="Alt, neu", actor="jutta")
    made["alt"] = []
    return made


# -- claims of a case ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("case", ["depot", "rente", "alt", "", "unbekannt"])
def test_the_pages_of_the_claims_are_the_list_cut_into_pages(root, cases, case, size):
    store = knowledge_of(root)
    whole = store.claims(case=case)
    assert [c["id"] for c in whole] == cases.get(case, [])
    pages = max(1, -(-len(whole) // size))
    for number in range(1, pages + 1):
        page = store.claims_page(case=case, page=number, size=size)
        assert page["rows"] == whole[(number - 1) * size:number * size]
        assert (page["total"], page["page"], page["pages"]) == (len(whole), number, pages)


@pytest.mark.parametrize("asked,shown", [(0, 1), (-3, 1), (4, 4), (5, 4), (10 ** 9, 4)])
def test_a_page_that_does_not_exist_is_the_nearest_one(root, cases, asked, shown):
    page = knowledge_of(root).claims_page(case="depot", page=asked, size=2)
    assert page["page"] == shown and page["pages"] == 4 and page["rows"]


def test_a_blocked_claim_keeps_its_place_and_shows_nothing(root, cases):
    """Size 2: the blocked third claim is the first row of page 2, without text; the rows after it are where
    they are in the whole list."""
    store = knowledge_of(root)
    page = store.claims_page(case="depot", page=2, size=2)
    assert [c["id"] for c in page["rows"]] == cases["depot"][2:4]
    assert page["rows"][0]["text"] is None and page["rows"][0]["hidden"] and page["rows"][1]["text"]
    assert "Regel 3" not in str([store.claims_page(case="depot", page=n, size=2) for n in range(1, 5)])


class Read:
    """Which claims were read as rows (``_claim_row``), brought up to date (``_sweep``) and asked for their
    status (``statuses``)."""

    def __init__(self, monkeypatch):
        self.rows, self.swept, self.statuses = [], [], []
        row, sweep, statuses = KnowledgeStore._claim_row, KnowledgeStore._sweep, KnowledgeStore.statuses

        def claim_row(store, db, claim_id, present=None):
            self.rows.append(claim_id)
            return row(store, db, claim_id, present)

        def swept(store, ids, *args, **kwargs):
            self.swept += list(ids)
            return sweep(store, ids, *args, **kwargs)

        def asked(store, ids):
            ids = list(ids)
            self.statuses.append(ids)
            return statuses(store, ids)
        monkeypatch.setattr(KnowledgeStore, "_claim_row", claim_row)
        monkeypatch.setattr(KnowledgeStore, "_sweep", swept)
        monkeypatch.setattr(KnowledgeStore, "statuses", asked)


def test_a_page_reads_only_its_claims(root, cases, monkeypatch):
    store = knowledge_of(root)
    read = Read(monkeypatch)
    store.claims_page(case="depot", page=2, size=2)
    assert read.rows == cases["depot"][2:4] and set(read.swept) == set(cases["depot"][2:4])


def claim_rows(page: str) -> list[str]:
    table = page.split('<h2 id="aussagen">')[1].split("</table>")[0]
    return [text(row.split(">", 1)[1]) for row in table.split("<tr")[2:]]


def test_the_page_of_a_case_shows_one_page_of_its_claims(root, cases, tmp_path, monkeypatch):
    monkeypatch.setattr(redaktion_app, "PAGE_SIZE", 2)
    _, client = redaktion(root, tmp_path)
    read = Read(monkeypatch)
    first = client.get("/fall/depot")
    assert first.status_code == 200
    assert [row.split()[0] for row in claim_rows(first.text)] == [f"A{n}" for n in cases["depot"][:2]]
    assert "7 Aussagen · Seite 1 von 4" in text(first.text)
    assert 'href="/fall/depot?seite=2#aussagen"' in first.text and "vorige Seite" not in first.text
    assert read.statuses == [cases["depot"][:2]] and set(read.rows) == set(cases["depot"][:2])
    second = client.get("/fall/depot?seite=2")
    rows = claim_rows(second.text)
    assert [row.split()[0] for row in rows] == [f"A{n}" for n in cases["depot"][2:4]]
    assert "[gesperrt]" in rows[0] and "Regel 3" not in second.text and "Regel 4" in rows[1]
    assert 'seite=1#aussagen' in second.text and 'seite=3#aussagen' in second.text
    last = client.get("/fall/depot?seite=99")
    assert [row.split()[0] for row in claim_rows(last.text)] == [f"A{cases['depot'][6]}"]
    assert "nächste Seite" not in last.text


@pytest.mark.parametrize("address", ["/fall/depot?seite=x", "/fall/depot?seite=", "/fall/depot?seite=-1",
                                     "/fall/depot?seite=1e3", "/fall/depot?seite=２"])
def test_an_address_without_a_plain_page_number_shows_the_first_page(root, cases, tmp_path, monkeypatch, address):
    monkeypatch.setattr(redaktion_app, "PAGE_SIZE", 2)
    _, client = redaktion(root, tmp_path)
    page = client.get(address)
    assert page.status_code == 200 and "Seite 1 von 4" in text(page.text)


def test_a_case_with_one_page_of_claims_shows_no_paging(root, cases, tmp_path):
    _, client = redaktion(root, tmp_path)
    page = client.get("/fall/depot")
    assert len(claim_rows(page.text)) == 7 and "Seite 1 von" not in text(page.text) and "seite=" not in page.text
    assert "Noch keine Aussagen." in text(client.get("/fall/alt").text)


def test_the_search_in_the_documents_of_a_case_stays_in_the_address_of_the_next_page(root, cases, tmp_path,
                                                                                    monkeypatch):
    monkeypatch.setattr(redaktion_app, "PAGE_SIZE", 2)
    _, client = redaktion(root, tmp_path)
    assert 'href="/fall/depot?q=gutachten&amp;seite=2#aussagen"' in client.get("/fall/depot?q=Gutachten").text


# -- exports -------------------------------------------------------------------------------------------------

@pytest.fixture
def exported(root, tmp_path):
    """Five exports of three approved articles; the claim of the second article is blocked afterwards, so its
    two exports no longer hold."""
    from test_k3a_page_cost import EVERYTHING
    articles = Articles(KnowledgeStore(context(root, "fall"), EVERYTHING))
    made = [approved_article(root, slug) for slug in ("eins", "zwei", "drei")]
    for number, slug in enumerate(["eins", "zwei", "drei", "zwei", "eins"]):
        Exporter(articles).export(slug, tmp_path / "aus" / f"{number}-{slug}", purpose=PURPOSE, actor="jutta")
    knowledge_of(root).block("claim", made[1].claim, reason="privacy", actor="jutta")
    return made


@pytest.mark.parametrize("size", SIZES)
def test_the_pages_of_the_exports_are_the_list_cut_into_pages(root, exported, size):
    from test_k3a_page_cost import EVERYTHING
    exporter = Exporter(Articles(KnowledgeStore(context(root, "fall"), EVERYTHING)))   # may pass sources on
    whole = exporter.exports()
    assert [(e["slug"], e["holds"]) for e in whole] == [("eins", True), ("zwei", False), ("drei", True),
                                                        ("zwei", False), ("eins", True)]
    assert [e["id"] for e in whole] == sorted(e["id"] for e in whole)        # in the order they were made
    assert [e["out_dir"].rsplit("/", 1)[1] for e in whole] == ["0-eins", "1-zwei", "2-drei", "3-zwei", "4-eins"]
    pages = max(1, -(-len(whole) // size))
    for number in range(1, pages + 1):
        page = exporter.exports_page(page=number, size=size)
        assert page["rows"] == whole[(number - 1) * size:number * size]
        assert (page["total"], page["page"], page["pages"]) == (5, number, pages)
    assert exporter.exports_page(page=99, size=size)["page"] == pages
    assert exporter.exports("zwei") == [e for e in whole if e["slug"] == "zwei"]


def test_no_export_is_one_empty_page(root):
    assert Exporter(Articles(knowledge_of(root))).exports_page(page=1, size=50) == {
        "rows": [], "total": 0, "page": 1, "pages": 1}


def test_the_list_of_exports_shows_one_page_and_checks_only_its_exports(root, exported, tmp_path, monkeypatch):
    monkeypatch.setattr(writing, "PAGE_SIZE", 2)
    _, client = redaktion(root, tmp_path)
    checked, affected = [], Exporter._affected

    def counted(exporter, manifest, slug, number, purpose):
        checked.append(slug)
        return affected(exporter, manifest, slug, number, purpose)
    monkeypatch.setattr(Exporter, "_affected", counted)
    first = client.get("/exporte")
    assert first.status_code == 200 and "5 Exporte · Seite 1 von 3" in text(first.text)
    assert checked == ["eins", "zwei"] and text(first.text).count("betroffen") == 1
    assert 'href="/exporte?seite=2"' in first.text and "vorige Seite" not in first.text
    del checked[:]
    last = client.get("/exporte?seite=3")
    assert checked == ["eins"] and 'href="/exporte?seite=2"' in last.text and "nächste Seite" not in last.text
    assert "betroffen" not in text(last.text)


# -- editor --------------------------------------------------------------------------------------------------

def test_the_editor_asks_once_for_the_status_of_the_cited_claims(root, tmp_path, monkeypatch):
    made = approved_article(root)
    store = knowledge_of(root)
    other = claim(store, "Eine zweite Aussage, noch nicht geprüft.")
    Articles(store).save(made.slug, f"# Bericht\n\nErstens [[A{made.claim}]] und zweitens [[A{other}]]. "
                         "{: .quellenaussage}\n", actor="jutta")
    _, client = redaktion(root, tmp_path)
    read = Read(monkeypatch)
    page = client.get(f"/artikel/{made.slug}/bearbeiten")
    assert page.status_code == 200
    assert read.statuses == [[made.claim, other]]
    shown = text(page.text)
    assert re.search(rf"A{made.claim} : .*? verwendbar", shown) and f"A{made.claim} : Der Verband" in shown
    assert re.search(rf"A{other} : Eine zweite Aussage, noch nicht geprüft\. nicht verwendbar", shown)


# -- the page of an article and of a passage -----------------------------------------------------------------

@pytest.mark.parametrize("state", ["written", "blocked"])
@pytest.mark.parametrize("slug", ["bericht", "notiz"])
def test_the_page_of_an_article_is_what_each_method_gives_on_its_own(root, request, state, slug):
    request.getfixturevalue(state)
    articles = Articles(knowledge_of(root))
    page = articles.page(slug)
    assert page["version"] == articles.version(slug) and page["passages"] == articles.passages(slug)
    assert page["reviews"] == articles.reviews(slug) and page["problems"] == articles.problems(slug)
    assert page["notices"] == articles.notices(slug) and page["batch"] == articles.batch_candidates(slug)
    assert page["approval"] == articles.approval(slug) and page["proposals"] == articles.proposals(slug)
    assert page["comments"] == articles.comments(slug)
    assert page["commented"] == {number: articles.passages(slug, number)
                                 for number in {c["number"] for c in page["comments"]}}
    if state == "blocked":
        assert SECRET not in str(page)


def test_an_article_without_a_version_has_an_empty_page(root):
    articles = Articles(knowledge_of(root))
    articles.create("leer", title="Leer", actor="jutta")
    assert articles.page("leer") == {"version": None, "passages": [], "reviews": {}, "problems": [], "notices": [],
                                     "batch": [], "approval": None, "proposals": [], "comments": [], "commented": {}}


@pytest.mark.parametrize("address", ["/artikel/bericht", "/artikel/bericht/passage/2", "/artikel/notiz"])
def test_the_pages_of_an_article_read_the_hidden_wordings_once(root, blocked, tmp_path, monkeypatch, address):
    _, client = redaktion(root, tmp_path)
    readings = Readings(monkeypatch)
    page = client.get(address)
    assert page.status_code == 200 and SECRET not in page.text
    assert readings.count == 1, f"{address} read the hidden wordings {readings.count} times"


def test_the_page_of_an_article_shows_comments_of_earlier_versions(root, written, tmp_path):
    """The open comments on versions 1 and 2 stand on the page of version 3, with the passage they are at now
    where the wording still stands."""
    _, client = redaktion(root, tmp_path)
    shown = text(client.get("/artikel/bericht").text)
    for words in ("Zur ersten Fassung, zweiter Absatz.", "Zur ersten Fassung im Ganzen.",
                  "Zur zweiten Fassung, zweiter Absatz."):
        assert words in shown


def test_a_way_out_still_reads_anew(root, tmp_path, monkeypatch):
    """The check of a recorded export is no part of the one reading: with one export the page reads twice."""
    from test_k3a_page_cost import EVERYTHING
    made = approved_article(root)
    Exporter(Articles(KnowledgeStore(context(root, "fall"), EVERYTHING))).export(
        made.slug, tmp_path / "aus", purpose=PURPOSE, actor="jutta")
    _, client = redaktion(root, tmp_path)
    readings = Readings(monkeypatch)
    assert client.get(f"/artikel/{made.slug}").status_code == 200
    assert readings.count == 2


# -- the claims offered for taking over on the page of an article ---------------------------------------------

@pytest.fixture
def offered(root):
    """An article with its usable claim (A1), then a claim nobody confirmed, a blocked one, and a second usable
    claim of a second article."""
    first = approved_article(root)
    store = knowledge_of(root)
    open_, hidden = claim(store, "Eine Aussage, die niemand bestätigt hat."), claim(store, "Eine gesperrte Aussage.")
    store.block("claim", hidden, reason="privacy", actor="jutta")
    second = approved_article(root, "zweiter")
    return {"usable": [first.claim, second.claim], "open": open_, "hidden": hidden, "slug": first.slug}


def options(page: str) -> list[tuple[str, bool, str]]:
    """(number, can be chosen, words) of every claim the page offers."""
    select = page.split('<select id="uclaim"')[1].split("</select>")[0]
    return [(value, not disabled, text(words)) for value, disabled, words in
            re.findall(r'<option value="(\d+)"( disabled)?>(.*?)</option>', select, flags=re.S)]


def test_the_page_of_an_article_offers_one_page_of_claims(root, offered, tmp_path, monkeypatch):
    monkeypatch.setattr(writing, "PAGE_SIZE", 3)
    _, client = redaktion(root, tmp_path)
    read = Read(monkeypatch)
    first = client.get(f"/artikel/{offered['slug']}")
    shown = options(first.text)
    assert [(number, free) for number, free, _ in shown] == [
        (str(offered["usable"][0]), True), (str(offered["open"]), False), (str(offered["hidden"]), False)]
    assert shown[1][2].endswith("niemand bestätigt hat. (nicht verwendbar)")
    assert shown[2][2] == f"A{offered['hidden']}: [gesperrt]" and "Eine gesperrte Aussage" not in first.text
    assert "Seite 1 von 2, 4 Aussagen" in text(first.text)
    assert f'href="/artikel/{offered["slug"]}?seite=2#uebernehmen"' in first.text
    wanted = [offered["usable"][0], offered["open"], offered["hidden"]]
    assert wanted in read.statuses and not [ids for ids in read.statuses if offered["usable"][1] in ids]
    second = client.get(f"/artikel/{offered['slug']}?seite=2")
    assert [(number, free) for number, free, _ in options(second.text)] == [(str(offered["usable"][1]), True)]
    assert "nächste Seite" not in second.text.split('id="uebernehmen"')[1]


def test_what_the_page_offers_is_what_the_whole_list_says(root, offered, tmp_path):
    """One page holds all four: usable exactly where ``usable_claims`` says so."""
    _, client = redaktion(root, tmp_path)
    shown = options(client.get(f"/artikel/{offered['slug']}").text)
    usable = {str(c["id"]) for c in knowledge_of(root).usable_claims()}
    assert {number for number, free, _ in shown if free} == usable == {str(n) for n in offered["usable"]}
    assert "Seite 1 von" not in text(client.get(f"/artikel/{offered['slug']}").text)


def test_a_workspace_without_claims_offers_none(root, tmp_path):
    articles = Articles(knowledge_of(root))
    articles.create("leer", title="Leer", actor="jutta")
    _, client = redaktion(root, tmp_path)
    page = client.get("/artikel/leer")
    assert page.status_code == 200 and "Noch keine Aussage." in text(page.text) and "uclaim" not in page.text


@pytest.fixture
def draft(root, offered):
    articles = Articles(knowledge_of(root))
    articles.create("entwurf", title="Entwurf", actor="jutta")
    articles.save("entwurf", "# Entwurf\n\nEin Absatz. {: .meinung}\n", actor="jutta")
    return offered


def take_over(root, tmp_path, **fields):
    from test_k3a_redaktion import post
    app, client = redaktion(root, tmp_path)
    return post(app, client, "/artikel/entwurf/uebernehmen", basis_version="1", **fields)


def cited(root) -> list[int]:
    return sorted({c for p in Articles(knowledge_of(root)).passages("entwurf") for c in p["claims"]})


def test_a_claim_is_taken_over_by_its_number(root, draft, tmp_path):
    answer = take_over(root, tmp_path, nummer=str(draft["usable"][1]))
    assert answer.status_code == 303 and cited(root) == [draft["usable"][1]]


def test_a_claim_is_taken_over_from_the_list(root, draft, tmp_path):
    answer = take_over(root, tmp_path, claim=str(draft["usable"][0]), nummer="")
    assert answer.status_code == 303 and cited(root) == [draft["usable"][0]]


def test_a_number_typed_in_counts_before_the_list(root, draft, tmp_path):
    answer = take_over(root, tmp_path, claim=str(draft["usable"][0]), nummer=f" {draft['usable'][1]} ")
    assert answer.status_code == 303 and cited(root) == [draft["usable"][1]]


@pytest.mark.parametrize("which", ["open", "hidden", "none", "words", "nothing"])
def test_a_claim_that_may_not_be_used_is_refused_whatever_way_it_is_named(root, draft, tmp_path, which):
    number = {"open": str(draft["open"]), "hidden": str(draft["hidden"]), "none": "99999", "words": "A1",
              "nothing": ""}[which]
    for fields in ({"nummer": number}, {"claim": number}):
        answer = take_over(root, tmp_path, **fields)
        assert answer.status_code == 400, fields
        assert "Eine gesperrte Aussage" not in answer.text
    assert cited(root) == [] and Articles(knowledge_of(root)).version("entwurf")["number"] == 1


@pytest.mark.parametrize("size", SIZES)
def test_the_pages_of_all_claims_are_the_whole_list_cut_into_pages(root, cases, size):
    """``case`` ``None``: every claim, with and without a case, also the one of the deleted case."""
    store = knowledge_of(root)
    whole = store.claims()
    assert len(whole) == 12
    for number in range(1, -(-len(whole) // size) + 1):
        page = store.claims_page(case=None, page=number, size=size)
        assert page["rows"] == whole[(number - 1) * size:number * size] and page["total"] == 12
