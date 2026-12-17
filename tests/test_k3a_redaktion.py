"""K3a (#198): what the Redaktion computes and shows. Red on the starting point ``e65bf29``.

- **T6, the counting run (B-05, section 4.6):** the library ``/quellen`` computes the state of an original (its
  text versions, its search index, whether external AI may process it) only for the rows of the page it shows.
  Today every row of the library is built in full before the page is cut out.
- **T10 (B-17, section 4.12):** the list of articles and the overview show that an approval no longer holds
  when ``Articles.approval()`` says so. Today they show the status that was recorded.
- **B-18 (section 4.13):** approving and exporting a collection is taken on as a background job with the key
  ``sammlung:<slug>``. Today the request does the whole work itself and answers when it is done; meanwhile
  the Redaktion answers nothing else, which one test shows directly with the work held and a second request
  waiting. (How long the work takes is measured elsewhere, ``scripts/audit/measure.py``.)

Every test marked ``not_yet`` fails today at its assertion (never at an import or in the set-up); the mark goes
with the commit that makes the test pass. The tests without a mark hold already and must keep holding.

**Open:** the other parts of T6 (paging the lists of claims, ``/pruefungen`` and ``/exporte`` with blocks and
filters before the limit; the filter ``stand`` with real blocks of text versions) need the address of a page and
its size, which #198 leaves open. They stand at the end of this file as skipped tests („Open proofs“) and are
written before paging is built."""

import html
import re
import threading
import time
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.cli_common import context
from open_intelligence.data import protection
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents.index import DocumentIndex
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion import sources
from open_intelligence.redaktion.app import Config, create_app
from test_knowledge import AUTHORITY, STATEMENT, put

not_yet = pytest.mark.xfail(strict=True, reason="K3a: this guarantee does not hold yet")

TOKEN = "t" * 43
BASE = "http://127.0.0.1:8123"
PURPOSE = "Weitergabe an die Redaktion"
# T10 calls it „nicht mehr freigegeben“; the Korrekturplan (5.2, ``status-anzeige``) and the list of collections,
# which #198 names as the model, call it „Freigabe gilt nicht mehr“. Either says it.
NO_LONGER = re.compile(r"nicht mehr freigegeben|Freigabe gilt nicht mehr")


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="jutta", purpose="test", protection="standard")
    return root


def redaktion(root, tmp_path):
    app = create_app(Config(str(root), "fall", "jutta", TOKEN, export_dir=str(tmp_path / "exporte")))
    client = TestClient(app, base_url=BASE, follow_redirects=False)
    assert client.get(f"/?token={TOKEN}").status_code == 303
    return app, client


def post(app, client, path: str, **fields):
    return client.post(path, data={"csrf": app.state.config.csrf, **fields}, headers={"Origin": BASE})


def text(markup: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def knowledge_of(root) -> KnowledgeStore:
    return KnowledgeStore(context(root, "fall"), AUTHORITY)


def approved_article(root, slug: str = "bericht", kind: str = "dossier") -> SimpleNamespace:
    """An article that cites one usable claim from a public original, every passage reviewed, approved for
    ``PURPOSE``. Of the kind ``dossier``, so it stands in the list of articles and in the list of dossiers."""
    original = put(root, f"Amtlich ({slug}): " + STATEMENT, f"{slug}.txt", None)
    knowledge = knowledge_of(root)
    claim = knowledge.add_claim(f"Der Verband fordert einen Kostendeckel ({slug}).", kind="quellenaussage",
                                rendering="sinngemaess", actor="jutta")
    knowledge.add_quote(claim, sha256=original.sha256, quote="Kostendeckel im Standarddepot", actor="jutta")
    knowledge.assess(claim, decision="confirmed", note="belegt", actor="jutta", state=2)
    articles = Articles(knowledge)
    articles.create(slug, title=f"Bericht {slug}", actor="jutta", kind=kind)
    articles.save(slug, f"# Bericht {slug}\n\nDer Verband verlangte einen Deckel [[A{claim}]]. {{: .quellenaussage}}\n",
                  actor="jutta")
    for passage in articles.passages(slug):
        cited = bool(passage["claims"])
        articles.review(slug, passage["position"], asserts_fact=cited, basis="belegt" if cited else "keine_tatsache",
                        result="ok", actor="jutta")
    articles.set_status(slug, "in_review", actor="jutta")
    articles.set_status(slug, "approved", actor="anna", purpose=PURPOSE)
    assert articles.approval(slug)["holds"]
    return SimpleNamespace(slug=slug, claim=claim, original=original)


# -- T6: the library computes the state of the rows it shows, not of every original ---------------------

class Counted:
    """Which originals the three state computations of a library row were asked for: the text versions
    (``KnowledgeStore.text_versions_of``), the search index (``DocumentIndex.current``) and the decision on
    external AI (``protection.examine_model_request``). Counted at these functions of the domain modules, so
    the count holds however the page calls them; a computation for many originals in one pass does not go
    through them and counts as none."""

    def __init__(self, monkeypatch):
        self.text_versions, self.index, self.external_ai = [], [], []
        versions_of, current, examine = (KnowledgeStore.text_versions_of, DocumentIndex.current,
                                         protection.examine_model_request)

        def text_versions_of(store, sha256):
            self.text_versions.append(sha256)
            return versions_of(store, sha256)

        def index_entry(index, sha256_hex):
            self.index.append(sha256_hex)
            return current(index, sha256_hex)

        def examine_model_request(*args, **kwargs):
            self.external_ai.append(args)
            return examine(*args, **kwargs)
        monkeypatch.setattr(KnowledgeStore, "text_versions_of", text_versions_of)
        monkeypatch.setattr(DocumentIndex, "current", index_entry)
        monkeypatch.setattr(protection, "examine_model_request", examine_model_request)

    def per_kind(self) -> dict[str, int]:
        return {"text versions": len(self.text_versions), "search index": len(self.index),
                "external AI": len(self.external_ai)}


def library_rows(page: str) -> list[str]:
    if '<table class="bibliothek">' not in page:
        return []
    return page.split('<table class="bibliothek">')[1].split("</table>")[0].split("<tr")[2:]


@pytest.fixture
def full_library(root):
    """Ten originals more than one page of the library holds."""
    count = sources.PAGE_SIZE + 10
    for number in range(count):
        put(root, f"Dokument {number}: {STATEMENT}", f"dokument-{number:03}.txt")
    return count


def test_t6_the_library_shows_one_page_and_the_number_of_all_documents(root, full_library, tmp_path):
    """Holds today and must keep holding: the page is cut, the total is right, the second page has the rest."""
    _, client = redaktion(root, tmp_path)
    first, second = client.get("/quellen").text, client.get("/quellen?seite=2").text
    assert len(library_rows(first)) == sources.PAGE_SIZE and len(library_rows(second)) == 10
    for page, number in ((first, 1), (second, 2)):
        assert f"{full_library} von {full_library} Dokumenten" in text(page) and f"Seite {number} von 2" in text(page)


@pytest.mark.parametrize("page, shown", [("/quellen", sources.PAGE_SIZE), ("/quellen?seite=2", 10)],
                         ids=["first page", "second page"])
def test_t6_the_library_computes_the_state_only_for_the_rows_it_shows(root, full_library, tmp_path, monkeypatch,
                                                                     page, shown):
    _, client = redaktion(root, tmp_path)
    counted = Counted(monkeypatch)
    answer = client.get(page)
    assert answer.status_code == 200 and len(library_rows(answer.text)) == shown
    assert all(count <= shown for count in counted.per_kind().values()), \
        f"{shown} rows shown of {full_library} originals, state computed for: {counted.per_kind()}"


def test_t6_an_original_the_page_does_not_show_costs_no_state_computation(root, tmp_path, monkeypatch):
    """The same page with more originals behind it: the first page asks for the state of no original more."""
    _, client = redaktion(root, tmp_path)
    found = []
    for count in (sources.PAGE_SIZE, sources.PAGE_SIZE + 5):
        for number in range(count - len(context(root, "fall").originals().list(authority=AUTHORITY))):
            put(root, f"Dokument {count}/{number}: {STATEMENT}", f"dokument-{count}-{number:03}.txt")
        with monkeypatch.context() as patch:
            counted = Counted(patch)
            assert len(library_rows(client.get("/quellen").text)) == sources.PAGE_SIZE
            found.append(counted.per_kind())
    assert found[0] == found[1], f"with {sources.PAGE_SIZE} originals: {found[0]}; with five more: {found[1]}"


# -- T10: the lists show the approval that holds now, not the recorded status ---------------------------

def block_the_cited_claim(root, article) -> None:
    knowledge_of(root).block("claim", article.claim, reason="privacy", actor="jutta")


def delete_the_original(root, article) -> None:
    assert delete_original(context(root, None), AUTHORITY, article.original.retrieval_id, actor="jutta").complete


ENDINGS = [pytest.param(block_the_cited_claim, id="a cited claim is blocked"),
           pytest.param(delete_the_original, id="the original of a cited claim is deleted")]


def list_row(page: str, slug: str) -> str:
    """The row of an article in the list of articles."""
    return next(text(row.split("</tr>")[0]) for row in page.split("<tr>") if f'href="/artikel/{slug}"' in row)


def overview_line(page: str, slug: str) -> str:
    """The line of an article under „Zuletzt bearbeitete Artikel“ on the overview."""
    return next(text(line.split("</p>")[0]) for line in page.split("<p>") if f'href="/artikel/{slug}"' in line)


def overview_count(page: str, column: str) -> str:
    """The number the overview shows under ``column`` of its table of counts."""
    table = page.split("<table>")[1].split("</table>")[0]
    heads = [text(cell) for cell in re.findall(r"<th>(.*?)</th>", table, flags=re.S)]
    cells = [text(cell) for cell in re.findall(r"<td>(.*?)</td>", table, flags=re.S)]
    return cells[heads.index(column)]


def test_t10_an_approval_that_holds_is_shown_as_approved(root, tmp_path):
    """The control, holding today: while the approval holds, no list says it does not."""
    article = approved_article(root)
    _, client = redaktion(root, tmp_path)
    for address in ("/artikel", "/dossiers"):
        row = list_row(client.get(address).text, article.slug)
        assert "freigegeben" in row and not NO_LONGER.search(row), row
    overview = client.get("/").text
    assert not NO_LONGER.search(overview_line(overview, article.slug))
    assert overview_count(overview, "freigegeben") == "1"


@pytest.mark.parametrize("address", ["/artikel", "/dossiers"])
@pytest.mark.parametrize("ended", ENDINGS)
def test_t10_the_list_of_articles_shows_that_the_approval_no_longer_holds(root, tmp_path, ended, address):
    article = approved_article(root)
    ended(root, article)
    approval = Articles(knowledge_of(root)).approval(article.slug)
    assert approval["status"] == "approved" and not approval["holds"]      # recorded as approved; it holds no more
    _, client = redaktion(root, tmp_path)
    row = list_row(client.get(address).text, article.slug)
    assert NO_LONGER.search(row), f"{address} shows: {row}"


@pytest.mark.parametrize("ended", ENDINGS)
def test_t10_the_overview_shows_that_the_approval_no_longer_holds(root, tmp_path, ended):
    article = approved_article(root)
    ended(root, article)
    assert not Articles(knowledge_of(root)).approval(article.slug)["holds"]
    _, client = redaktion(root, tmp_path)
    line = overview_line(client.get("/").text, article.slug)
    assert NO_LONGER.search(line), f"the overview shows: {line}"


@pytest.mark.parametrize("ended", ENDINGS)
def test_t10_the_overview_counts_only_approvals_that_hold(root, tmp_path, ended):
    """The count „freigegeben“ of the overview is a shown status too: an approval that no longer holds is not
    counted in it. (A reading of „Übersicht zeigt den geltenden Status“; the article ``steht`` is the control.)"""
    article, other = approved_article(root), approved_article(root, "steht")
    ended(root, article)
    assert Articles(knowledge_of(root)).approval(other.slug)["holds"]
    _, client = redaktion(root, tmp_path)
    assert overview_count(client.get("/").text, "freigegeben") == "1"


# -- B-18: approving and exporting a collection is a background job --------------------------------------

class Jobs:
    """Which background jobs the Redaktion started (``app.state.jobs.start``), and whether a watched function
    ran inside one of them or inside the request."""

    def __init__(self, app, monkeypatch):
        self.started, self.calls, self._inside = [], [], threading.local()
        start = app.state.jobs.start

        def started(*args, **kwargs):
            def in_job(work):
                def run(*a, **k):
                    self._inside.job = True
                    try:
                        return work(*a, **k)
                    finally:
                        self._inside.job = False
                return run
            args = tuple(in_job(a) if callable(a) else a for a in args)
            kwargs = {key: in_job(value) if callable(value) else value for key, value in kwargs.items()}
            job = start(*args, **kwargs)
            self.started.append(SimpleNamespace(job=job, names=[a for a in (*args, *kwargs.values())
                                                                if isinstance(a, str)]))
            return job
        monkeypatch.setattr(app.state.jobs, "start", started)

    def watch(self, monkeypatch, owner, name: str) -> None:
        function = getattr(owner, name)

        def watched(*args, **kwargs):
            self.calls.append("job" if getattr(self._inside, "job", False) else "request")
            return function(*args, **kwargs)
        monkeypatch.setattr(owner, name, watched)

    def finish(self, wait: float = 20.0) -> None:
        deadline = time.monotonic() + wait
        while any(item.job.running for item in self.started):
            assert time.monotonic() < deadline, "the job did not end"
            time.sleep(0.02)


@pytest.fixture
def collection(root):
    """The collection ``band`` with one approved article, its first version saved and not yet approved."""
    article = approved_article(root)
    collections = Collections(Articles(knowledge_of(root)))
    collections.create("band", title="Kostenfragen", kind="dossier", actor="jutta")
    collections.save("band", [(article.slug, None)], actor="jutta")
    return collections


def test_b18_approving_a_collection_is_taken_on_as_a_job_and_not_done_by_the_request(root, collection, tmp_path,
                                                                                     monkeypatch):
    app, client = redaktion(root, tmp_path)
    jobs = Jobs(app, monkeypatch)
    jobs.watch(monkeypatch, Collections, "approve")
    answer = post(app, client, "/sammlung/band/freigeben", purpose=PURPOSE, basis_version="1")
    jobs.finish()
    assert answer.status_code == 303, text(answer.text)
    assert jobs.calls and set(jobs.calls) == {"job"}, f"Collections.approve ran in: {jobs.calls}"
    assert [item.names for item in jobs.started if "sammlung:band" in item.names], \
        f"no job with the key sammlung:band; started: {[item.names for item in jobs.started]}"
    assert answer.headers["location"].split("?")[0] != "/sammlung/band"      # the page of the job, not the result
    assert client.get(answer.headers["location"]).status_code in (200, 303)
    # the same result as the synchronous way had
    approval = Collections(Articles(knowledge_of(root))).approval("band")
    assert approval["holds"] and [a["purpose"] for a in approval["approvals"]] == [PURPOSE]


def test_b18_exporting_a_collection_is_taken_on_as_a_job_and_not_done_by_the_request(root, collection, tmp_path,
                                                                                    monkeypatch):
    collection.approve("band", purpose=PURPOSE, actor="anna")
    app, client = redaktion(root, tmp_path)
    jobs = Jobs(app, monkeypatch)
    jobs.watch(monkeypatch, Collections, "export")
    answer = post(app, client, "/sammlung/band/export", purpose=PURPOSE, basis_version="1", folder="band-export")
    jobs.finish()
    assert answer.status_code == 303, text(answer.text)
    assert jobs.calls and set(jobs.calls) == {"job"}, f"Collections.export ran in: {jobs.calls}"
    assert [item.names for item in jobs.started if "sammlung:band" in item.names], \
        f"no job with the key sammlung:band; started: {[item.names for item in jobs.started]}"
    assert answer.headers["location"].split("?")[0] != "/sammlung/band"
    assert client.get(answer.headers["location"]).status_code in (200, 303)
    assert (tmp_path / "exporte" / "band-export" / "index.html").is_file()


@pytest.mark.parametrize("step", ["approve", "export"])
def test_b18_the_redaktion_answers_another_request_while_a_collection_is_approved_or_exported(
        root, collection, tmp_path, monkeypatch, step):
    """The blockade itself. One client inside ``with`` has one event loop for all its requests, as the server
    has. ``Collections.approve`` (or ``export``) is held when it begins, until the test lets go; meanwhile
    another page is asked for. Today the request does the work inside the event loop, so the other page is
    answered only when the work is done."""
    if step == "export":
        collection.approve("band", purpose=PURPOSE, actor="anna")
    app, client = redaktion(root, tmp_path)
    jobs = Jobs(app, monkeypatch)
    at_work, let_go, work, answers = threading.Event(), threading.Event(), getattr(Collections, step), {}

    def held(*args, **kwargs):
        at_work.set()
        let_go.wait(10)                                   # never longer, so nothing can hang
        return work(*args, **kwargs)
    monkeypatch.setattr(Collections, step, held)
    address = "/sammlung/band/" + ("freigeben" if step == "approve" else "export")
    fields = {"purpose": PURPOSE, "basis_version": "1", **({"folder": "band-export"} if step == "export" else {})}
    with client:
        form = threading.Thread(target=lambda: answers.update(form=post(app, client, address, **fields)), daemon=True)
        other = threading.Thread(target=lambda: answers.update(other=client.get("/sammlungen")), daemon=True)
        form.start()
        assert at_work.wait(10), f"Collections.{step} never began"
        other.start()
        other.join(1.0)
        meanwhile = "other" in answers
        let_go.set()
        form.join(20)
        other.join(20)
        jobs.finish()
    assert not form.is_alive() and not other.is_alive()
    assert answers["form"].status_code == 303 and answers["other"].status_code == 200
    assert meanwhile, f"while Collections.{step} was at work, the Redaktion answered no other request"


def test_b18_the_request_way_of_today_gives_the_result_the_job_must_give(root, collection, tmp_path):
    """Holds today: what approving and exporting through the forms store and write. The job of K3a must come
    to the same (T11)."""
    app, client = redaktion(root, tmp_path)
    assert post(app, client, "/sammlung/band/freigeben", purpose=PURPOSE, basis_version="1").status_code == 303
    approval = Collections(Articles(knowledge_of(root))).approval("band")
    assert approval["holds"] and [a["purpose"] for a in approval["approvals"]] == [PURPOSE]
    exported = post(app, client, "/sammlung/band/export", purpose=PURPOSE, basis_version="1", folder="band-export")
    assert exported.status_code == 303, text(exported.text)
    assert (tmp_path / "exporte" / "band-export" / "index.html").is_file()


# == Open proofs ============================================================================================
# Acceptance tests of #198 that are **not written yet**. Each stands here as a skipped test so that every run of
# the suite names it; it is written, red first, before the part of K3a it guards is built, and the skip goes
# with it. A skipped test proves nothing.

def open_proof(what: str, before: str):
    return pytest.mark.skip(reason=f"K3a, Nachweis offen ({what}); zu schreiben vor: {before}")


@open_proof("T6: Sperren und Filter vor der Grenze", "Blättern der Listen (4.6, Arbeitspaket 3)")
def test_t6_open_blocks_and_filters_are_applied_before_the_limit_of_a_page():
    """A blocked claim or a blocked original moves nothing behind the limit of a page and appears on no page: the
    lists of claims, ``/pruefungen`` and ``/exporte``, with real blocks of text versions. Needs the address
    of a page and its size, which #198 leaves open."""
    raise NotImplementedError


def test_t6_the_filter_stand_gives_the_right_rows_with_real_blocks(root, tmp_path):
    """The filter ``stand`` of ``/quellen`` on every page, with text versions blocked in the workspace and in the
    public area: a blocked original is listed under no filter, „mit Textfassung“ lists exactly the originals with a
    text version of this workspace that counts (one of the public area does not count here), „ohne Textfassung“
    exactly the others, and each total is right. Written with the owner's approval of 17.12.2026 (#207, Paket 4);
    the reference is the holdings of the test, not the rows of ``e65bf29``."""
    workspace = KnowledgeStore(context(root, "fall"), AUTHORITY)
    public = KnowledgeStore(context(root, None), AUTHORITY)
    expected = {"text": set(), "ohne-text": set()}
    blocked = set()
    for number in range(2 * sources.PAGE_SIZE + 12):
        name = f"dokument-{number:03}.txt"
        original = put(root, f"Dokument {number}: {STATEMENT}", name)
        if number % 4 == 0:                                     # its text version blocked here
            version = workspace.prepare_text(original.sha256, actor="jutta")
            workspace.block("text_version", version["id"], reason="privacy", actor="jutta")
            blocked.add(name)
        elif number % 4 == 1:                                   # the same bytes in the public area, blocked there
            put(root, f"Dokument {number}: {STATEMENT}", name, workspace=None)
            version = public.prepare_text(original.sha256, actor="jutta")
            public.block("text_version", version["id"], reason="privacy", actor="jutta")
            blocked.add(name)
        elif number % 4 == 2:                                   # a text version of this workspace
            workspace.prepare_text(original.sha256, actor="jutta")
            expected["text"].add(name)
        else:                                                   # a text version of the public area only
            put(root, f"Dokument {number}: {STATEMENT}", name, workspace=None)
            public.prepare_text(original.sha256, actor="jutta")
            expected["ohne-text"].add(name)
    count = len(expected["text"]) + len(expected["ohne-text"])
    _, client = redaktion(root, tmp_path)

    def listed(address):
        rows, page = [], 1
        while True:
            answer = client.get(f"{address}{'&' if '?' in address else '?'}seite={page}")
            assert answer.status_code == 200
            shown = text(answer.text)
            rows += [re.search(r"dokument-\d{3}\.txt", text("<tr" + row)).group(0) for row in library_rows(answer.text)]
            total = re.search(r"\d+ von \d+ Dokumenten", shown).group(0)
            if not re.search(rf"Seite {page} von (?!{page}\b)\d+", shown):
                return rows, total
            page += 1
    everything, total = listed("/quellen")
    assert sorted(everything) == sorted(expected["text"] | expected["ohne-text"])
    assert len(everything) > sources.PAGE_SIZE                  # more than one page
    assert total == f"{count} von {count} Dokumenten" and not set(everything) & blocked
    for stand, wanted in expected.items():
        rows, total = listed(f"/quellen?stand={stand}")
        assert sorted(rows) == sorted(wanted) and len(rows) == len(set(rows))
        assert total == f"{len(wanted)} von {count} Dokumenten"
    assert listed("/quellen?stand=unbekannt") == ([], f"0 von {count} Dokumenten")
