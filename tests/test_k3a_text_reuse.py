"""K3a (#198), T13 (g) and (h): a stored text version is reused, and the Redaktion extracts text only in the job
„Text gewinnen“ (B-19, sections 4.8 and 4.9). Red on the starting point ``e65bf29``.

- **(g)** ``marks.resolve`` does not extract the text of a document again when a text version of it is stored,
  and takes ``text_sha256``, ``tool``, ``tool_version`` and ``chars`` of a quote from that version. Today it
  extracts on every call (``marks.py:103``) and records what today's tool gives. In the Redaktion a document
  without a stored text version is an obstacle of the approval; today the request extracts and approves.
- **(h)** No request of the Redaktion gains the text of an original: one request for **every** route of the
  app, and for the routes that gain text today one with and one without a stored text version. Only the job
  „Text gewinnen“ (started by an upload and by „Verarbeiten“ on the page of a document) may. Today a quote, a
  verbatim claim, an approval with source marks, every status of a claim that rests on an older HTML text
  version, the Verlauf of a case (the two Verlauf requests and a Vorschrift mark of an article) and the text of
  a member of a case are gained inside the request, and the jobs of the preflight and the export gain text too.

Every test marked ``not_yet`` fails today at its assertion (never at an import or in the set-up); the mark goes
with the commit that makes the test pass. The tests without a mark hold already and must keep holding.

**What counts as gaining text.** Every call of ``documents.source_text.text_of``, the one function that turns
the bytes of an original into its text (``pdftotext``, the HTML extraction, a JSON field, UTF-8). It is watched
at every name the product code holds it under: called directly (``cases/store.py``), through ``texts.extract``
(``knowledge/store.py``, ``marks.py``) and under a name of its own a module imported
(``comparison/run.py``: the Verlauf of a case, and through ``knowledge.compute`` the Vorschrift marks).
Reading a **stored** text version (``KnowledgeStore.read_text``) is not gaining text."""

from datetime import datetime, timedelta, timezone
import json
import shutil
import sys
import threading
import time
from types import SimpleNamespace

import pytest
from starlette.routing import Route
from starlette.testclient import TestClient

from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import digest
from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.data.releases import ResearchReleases
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents import source_text
from open_intelligence.knowledge import marks, texts
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion.app import Config, create_app
from test_cases import LAW_V1, LAW_V2
from test_knowledge import AUTHORITY, QUOTE, STATEMENT, put
from test_redaktion_library import EVERYTHING

not_yet = pytest.mark.xfail(strict=True, reason="K3a: this guarantee does not hold yet")

TOKEN = "t" * 43
BASE = "http://127.0.0.1:8123"
PURPOSE = "Weitergabe an die Redaktion"
CASE = "depot"
SECOND = "Zweites Papier des Verbands: Die Verwaltungskosten sollen jedes Jahr veröffentlicht werden."
SECOND_QUOTE = "Verwaltungskosten sollen jedes Jahr veröffentlicht werden"
MARK_QUOTE = "Positivliste um Aktienfonds"
PROVISION = "§ 1"     # a Vorschrift of the Verlauf of the case (LAW_V1, LAW_V2)
PAGE = ('<!doctype html><html lang="de"><head><meta charset="utf-8"><title>Seite</title></head><body>'
        '<p>Der Verband fordert <a href="/d">einen Deckel</a>.</p></body></html>').encode()
FUTURE = (datetime.now(timezone.utc) + timedelta(days=30)).date().isoformat()


def holders_of(function) -> list[tuple[str, str]]:
    """(module, name) of every global of a loaded product module that is ``function``."""
    return sorted((name, key) for name, module in list(sys.modules.items())
                  if name.startswith("open_intelligence.") and module is not None
                  for key, value in list(vars(module).items()) if value is function)


# -- what is watched --------------------------------------------------------------------------------------

class Extractions:
    """Every time the text of an original is gained while it is installed (``extract``): every call of
    ``source_text.text_of``, each with where it ran, in the calling thread (``request``) or in a background job
    the Redaktion started (``job``), and the way it was asked for (the calling functions, innermost first).

    Nothing is replaced: the real function runs. It is watched in ``source_text`` itself, which is where
    ``texts.extract`` and every ``source_text.text_of(…)`` find it, and in every loaded module of the product
    that holds the function under a name of its own (``from … import text_of``): a call by such a name does
    not pass through the attribute of ``source_text``."""

    def __init__(self, monkeypatch, app=None):
        self.extract, self.jobs = [], []
        self._local = threading.local()
        real = source_text.text_of

        def where() -> str:
            return "job" if getattr(self._local, "job", False) else "request"

        def text_of(*args, **kwargs):
            frame, way = sys._getframe(1), []
            while frame is not None and len(way) < 3:
                way.append(frame.f_code.co_name)
                frame = frame.f_back
            self.extract.append((where(), " < ".join(way)))
            return real(*args, **kwargs)
        self.held_by = holders_of(real)
        assert ("open_intelligence.documents.source_text", "text_of") in self.held_by
        for module, name in self.held_by:
            monkeypatch.setattr(sys.modules[module], name, text_of)
        if app is not None:
            self._watch_jobs(monkeypatch, app)

    def _watch_jobs(self, monkeypatch, app) -> None:
        start = app.state.jobs.start

        def started(*args, **kwargs):
            def in_job(work):
                def run(*a, **k):
                    self._local.job = True
                    try:
                        return work(*a, **k)
                    finally:
                        self._local.job = False
                return run
            job = start(*(in_job(a) if callable(a) else a for a in args),
                        **{key: in_job(value) if callable(value) else value for key, value in kwargs.items()})
            self.jobs.append(job)
            return job
        monkeypatch.setattr(app.state.jobs, "start", started)

    def finish(self, wait: float = 20.0) -> None:
        deadline = time.monotonic() + wait
        while any(job.running for job in self.jobs):
            assert time.monotonic() < deadline, "a job did not end"
            time.sleep(0.01)

    def forget(self) -> None:
        self.extract.clear()


# -- the set-up: one store with something for every route --------------------------------------------------

def knowledge_of(root, workspace: str = "fall") -> KnowledgeStore:
    return KnowledgeStore(context(root, workspace), EVERYTHING)


def usable(knowledge, text: str, *, sha256: str, quote: str, case: str = "", kind: str = "quellenaussage") -> int:
    claim = knowledge.add_claim_with_quote(text, kind=kind, rendering="sinngemaess", actor="jutta", sha256=sha256,
                                           quote=quote, case=case)["claim"]
    knowledge.assess(claim, decision="confirmed", note="geprüft", actor="jutta",
                     state=knowledge.status(claim)["state"])
    assert knowledge.status(claim)["usable"]
    return claim


def reviewed(articles, slug: str) -> None:
    for passage in articles.passages(slug):
        fact = passage["label"] in ("tatsache", "quellenaussage")
        basis = "belegt" if passage["claims"] else ("allgemein_bekannt" if fact else "keine_tatsache")
        articles.review(slug, passage["position"], asserts_fact=fact, basis=basis, result="ok", actor="anna")


def written(articles, slug: str, body: str, *, kind: str = "artikel", status: str = "in_review") -> None:
    """An article with every passage reviewed, in review (``status``: ``draft`` leaves it a draft)."""
    articles.create(slug, title=slug.capitalize(), actor="jutta", kind=kind)
    articles.save(slug, body, actor="jutta")
    if status != "draft":
        reviewed(articles, slug)
        articles.set_status(slug, "in_review", actor="jutta")


def key_of(root, sha256: str) -> str:
    """The key (S1, T2 …) a confirmed document of the case has now."""
    return next(key for key, doc in marks.documents(context(root, "fall"), CASE).items() if doc["sha256"] == sha256)


def public_page(root):
    """An HTML original of the public area, as a connector stores it."""
    record = OriginalRecord(PAGE, "sec", "document", "seite.html", "https://example.test/seite.html",
                            "https://example.test/seite.html", "2026-11-24T10:00:00+00:00", "text/html", 200, {})
    return context(root, None).originals().put(record, restrictions=public_restrictions(),
                                               authority=AUTHORITY).retrieval


def build(root) -> SimpleNamespace:
    """The workspace ``fall`` with what the routes of the Redaktion work on. The originals:

    - ``stored``: a confirmed source of the case, its text version stored;
    - ``fresh``: a confirmed source of the case of which **no** text version is stored;
    - ``page``: an HTML original, a source of the case too, with an older text version (its page source) the
      claim ``html`` rests on, and today's text version stored beside it;
    - ``v1``, ``v2``: two Fassungen of a law, the targets of the case (its Verlauf);
    - ``official``: a public original outside the case; ``gone``: one that was deleted after it was quoted.

    Of the articles, ``bericht`` and ``neu`` wait for their approval and cite a quote of ``stored`` and of
    ``fresh``; ``verlauf`` waits too and cites a Vorschrift of the Verlauf; ``fertig`` is approved and cites a public claim; ``seite`` (in review) and ``webseite``
    (approved) cite the claim ``html``; ``entwurf`` is a draft with a comment and a proposal."""
    registry = WorkspaceRegistry(root)
    for name in ("fall", "anderer", "bibliothek"):
        registry.create(name, actor="jutta", purpose="test", protection="standard")
    w = SimpleNamespace(stored=put(root, STATEMENT, "stellungnahme.txt"), fresh=put(root, SECOND, "zweites.txt"),
                        official=put(root, "Amtlich: " + STATEMENT, "amtlich.txt", None), page=public_page(root),
                        gone=put(root, "Zurückgezogen: " + STATEMENT, "zurueckgezogen.txt"))
    cases = CaseStore(context(root, "fall"))
    cases.create(CASE, title="Standarddepot", question="Wer forderte was?", actor="jutta")
    cases.create("ablage", title="Ablage", actor="jutta")
    for original, label in ((w.stored, "Stellungnahme"), (w.fresh, "Zweites Papier"), (w.page, "Seite")):
        cases.add(CASE, original.sha256, role="source", label=label, authority=AUTHORITY, actor="jutta",
                  found_by=FoundBy.of("manual"))
    for text, name, kind, date in ((LAW_V1, "v1.txt", "gesetzentwurf", "2026-01-01"),
                                   (LAW_V2, "v2.txt", "gesetzesbeschluss", "2026-03-01")):
        original = put(root, text, name, None)
        setattr(w, name[:2], original)
        cases.add(CASE, original.sha256, role="target", label=kind, authority=AUTHORITY, actor="jutta",
                  found_by=FoundBy.of("manual", kind=kind, date=date))
    w.member = next(m.id for m in cases.members(CASE) if m.sha256 == w.fresh.sha256)

    knowledge = knowledge_of(root)
    w.first = usable(knowledge, "Der Verband fordert einen Kostendeckel.", sha256=w.stored.sha256, quote=QUOTE,
                     case=CASE)
    w.version = knowledge.text_versions_of(w.stored.sha256)[0]["id"]
    w.open = knowledge.add_claim("Der Verband will die Liste erweitern.", kind="quellenaussage",
                                 rendering="sinngemaess", actor="jutta", case=CASE)
    w.fact = knowledge.add_claim("§ 1 bleibt im Beschluss unverändert.", kind="tatsache", rendering="sinngemaess",
                                 actor="jutta", case=CASE)
    w.public = usable(knowledge, "Amtlich steht der Kostendeckel fest.", sha256=w.official.sha256,
                      quote="Kostendeckel im Standarddepot")
    official = {"sha256": w.official.sha256, "kind": "einordnung"}
    w.own = usable(knowledge, "Die Forderung ist nach unserer Einordnung weitgehend.",
                   quote="auf einen Prozentpunkt festzulegen", **official)
    w.based = usable(knowledge, "Auch andere halten die Kosten für zu hoch.",
                     quote="Positivliste um Aktienfonds zu erweitern", **official)
    w.loose = usable(knowledge, "Die Liste der Fonds ist umstritten.", quote="Positivliste um Aktienfonds",
                     **official)
    w.spare = knowledge.add_claim("Eine Aussage, die gesperrt wird.", kind="einordnung", rendering="interpretation",
                                  actor="jutta")
    w.undecided = knowledge.add_claim_with_quote("Der Verband will einen Prozentpunkt.", kind="quellenaussage",
                                                 rendering="sinngemaess", actor="jutta", sha256=w.stored.sha256,
                                                 quote="einen Prozentpunkt", case=CASE)["claim"]
    w.undecided_state = knowledge.status(w.undecided)["state"]
    w.hidden = knowledge.add_claim_with_quote("Ein Papier wurde zurückgezogen.", kind="quellenaussage",
                                              rendering="sinngemaess", actor="jutta", sha256=w.gone.sha256,
                                              quote="Zurückgezogen")["claim"]
    context(root, "fall").originals().delete(w.gone.retrieval_id, authority=AUTHORITY)

    # the HTML original: a quote on its page source, as text versions of HTML were made before, and today's
    w.html = knowledge.add_claim("Der Verband fordert einen Deckel.", kind="quellenaussage", rendering="sinngemaess",
                                 actor="jutta", case=CASE)
    with pytest.MonkeyPatch.context() as earlier:
        earlier.setattr(source_text, "text_of", lambda r, c, p=None: (c.decode("utf-8"), source_text.PAGE_SOURCE))
        assert knowledge.add_quote(w.html, sha256=w.page.sha256, quote="Der Verband fordert",
                                   actor="jutta")["status"] == "verified"
    assert knowledge.prepare_text(w.page.sha256, actor="jutta")["representation"] == source_text.HTML_TEXT
    knowledge.assess(w.html, decision="confirmed", note="geprüft", actor="jutta",
                     state=knowledge.status(w.html)["state"])
    assert knowledge.status(w.html)["usable"]
    assert [v["superseded"] for v in knowledge.text_versions_of(w.page.sha256)] == [True, False]
    assert knowledge.text_versions_of(w.fresh.sha256) == []

    w.topic = knowledge.add_topic("kosten", title="Kosten", actor="jutta")
    w.link = knowledge.assign(w.topic, "claim", str(w.first), actor="jutta")

    # shares: one given to ``bibliothek``, one received from ``anderer`` that claims here name as their basis
    w.given = knowledge.share([w.first], "bibliothek", purpose=PURPOSE, actor="jutta")[0]["id"]
    theirs = put(root, "Der Verband B lehnt den Kostendeckel für das Standarddepot ausdrücklich ab.", "b.txt",
                 "anderer")
    other = knowledge_of(root, "anderer")
    received = other.share([usable(other, "Verband B ist gegen den Deckel.", sha256=theirs.sha256,
                                   quote="lehnt den Kostendeckel")], "fall", purpose=PURPOSE, actor="jutta")[0]
    w.received = received["uid"]
    w.basis = knowledge.add_basis(w.based, w.received, actor="jutta")["id"]
    knowledge.end_basis(knowledge.add_basis(w.loose, w.received, actor="jutta")["id"], reason="nicht mehr nötig",
                        actor="jutta")
    w.release = ResearchReleases(root).create(["fall", "anderer"], purpose="Vergleich der Positionen",
                                              valid_until=FUTURE, actor="jutta").release_id
    w.other_workspace = next(x.workspace_id for x in registry.list()[0] if x.label == "bibliothek")

    articles = Articles(knowledge)
    w.s1, w.s2, w.t2 = (key_of(root, original.sha256) for original in (w.stored, w.fresh, w.v2))
    heading = "# {}\n\n"
    by_claim = "Der Verband verlangte einen Deckel [[A{}]]. {{: .quellenaussage}}\n"
    by_mark = "\nDazu das Papier: [[{} > \"{}\"]]. {{: .quellenaussage}}\n"
    written(articles, "bericht", heading.format("Bericht") + by_claim.format(w.first)
            + by_mark.format(w.s1, MARK_QUOTE), kind="dossier")
    written(articles, "neu", heading.format("Neu") + by_claim.format(w.first) + by_mark.format(w.s2, SECOND_QUOTE))
    written(articles, "seite", heading.format("Seite") + by_claim.format(w.html))
    written(articles, "verlauf", heading.format("Verlauf") + by_claim.format(w.first)
            + f"\nDas Ziel blieb gleich: [[{PROVISION}]]. {{: .quellenaussage}}\n")
    for slug, claim in (("fertig", w.public), ("webseite", w.html)):
        written(articles, slug, heading.format(slug.capitalize()) + by_claim.format(claim))
        articles.set_status(slug, "approved", actor="anna", purpose=PURPOSE)
        assert articles.approval(slug)["holds"]
    w.draft = heading.format("Entwurf") + by_claim.format(w.first)
    written(articles, "entwurf", w.draft + "\nEin erster Satz. {: .ueberleitung}\n", status="draft")
    articles.save("entwurf", w.draft + "\nEin zweiter Satz. {: .ueberleitung}\n", actor="jutta")
    w.comment = articles.comment("entwurf", "Zu knapp", actor="anna", position=3)
    w.proposal = articles.propose("entwurf", 3, "Ein dritter Satz. {: .ueberleitung}", actor="anna")

    # collections: ``band`` and ``netz`` wait for their approval, ``heft`` and ``web`` are approved
    collections = Collections(articles)
    for slug, part, approved in (("band", "fertig", False), ("heft", "fertig", True), ("netz", "webseite", False),
                                 ("web", "webseite", True)):
        collections.create(slug, title=slug.capitalize(), kind="dossier", actor="jutta")
        collections.save(slug, [(part, None)], actor="jutta")
        if approved:
            collections.approve(slug, purpose=PURPOSE, actor="anna")
    return w


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    root = tmp_path_factory.mktemp("k3a-text") / "store"
    return root, build(root)


@pytest.fixture
def world(prepared, tmp_path):
    """A copy of the prepared store of its own, so a test changes nothing another one reads."""
    root = tmp_path / "store"
    shutil.copytree(prepared[0], root)
    return SimpleNamespace(**vars(prepared[1]), root=root)


def redaktion(world, tmp_path):
    app = create_app(Config(str(world.root), "fall", "jutta", TOKEN, export_dir=str(tmp_path / "exporte"),
                            manage_releases=True))
    client = TestClient(app, base_url=BASE, follow_redirects=False, raise_server_exceptions=False)
    assert client.get(f"/?token={TOKEN}").status_code == 303
    return app, client


def send(app, client, method: str, path: str, fields: dict | None = None, files: dict | None = None):
    if method == "GET":
        return client.get(path)
    return client.post(path, data={"csrf": app.state.config.csrf, **(fields or {})}, files=files,
                       headers={"Origin": BASE})


# -- T13 (g): marks.resolve reuses the stored text version ------------------------------------------------

def body_citing(key: str, quote: str) -> str:
    return f"# Bericht\n\nDer Verband will die [[{key} > \"{quote}\"]]. {{: .quellenaussage}}\n"


@not_yet
def test_t13g_resolving_a_quote_mark_extracts_nothing_when_a_text_version_is_stored(world, monkeypatch):
    knowledge = knowledge_of(world.root)
    spec = f'{world.s1} > "{MARK_QUOTE}"'
    seen = Extractions(monkeypatch)
    resolved, obstacles = marks.resolve(knowledge, body_citing(world.s1, MARK_QUOTE), CASE)
    assert obstacles == [] and resolved[spec]["kind"] == "quote"
    assert seen.extract == [], f"the text of {world.s1} was extracted again, asked by: {seen.extract}"


@not_yet
def test_t13g_a_quote_mark_takes_its_fields_from_the_stored_text_version(world, monkeypatch):
    """The tool has changed since the text version was stored: today it would give another text and names
    another version of itself. The mark is bound to the stored version, not to what today's tool gives."""
    knowledge = knowledge_of(world.root)
    [version] = knowledge.text_versions_of(world.stored.sha256)
    stored_text = knowledge.read_text(version["id"])
    text_of = source_text.text_of
    monkeypatch.setattr(source_text, "text_of", lambda *args, **kwargs: (
        "Vorspann des neuen Werkzeugs. " + text_of(*args, **kwargs)[0], text_of(*args, **kwargs)[1]))
    monkeypatch.setattr(texts, "software_version", lambda: "open-intelligence 99.0 (later)")
    spec = f'{world.s1} > "{MARK_QUOTE}"'
    resolved, obstacles = marks.resolve(knowledge, body_citing(world.s1, MARK_QUOTE), CASE)
    assert obstacles == []
    entry, start = resolved[spec], stored_text.index(MARK_QUOTE)
    found = {field: entry[field] for field in ("text_sha256", "tool", "tool_version", "chars")}
    assert found == {"text_sha256": version["sha256"], "tool": version["tool"],
                     "tool_version": version["tool_version"], "chars": [start, start + len(MARK_QUOTE)]}
    assert digest(stored_text.encode("utf-8")) == entry["text_sha256"]


def all_texts_stored(world) -> None:
    """A text version of every document of the case is stored (as the job „Text gewinnen“ makes them)."""
    knowledge = knowledge_of(world.root)
    for original in (world.fresh, world.v1, world.v2):
        knowledge.prepare_text(original.sha256, actor="jutta")


def texts_made(world) -> dict:
    return {name: len(knowledge_of(world.root).text_versions_of(getattr(world, name).sha256))
            for name in ("fresh", "v1", "v2")}


@not_yet
def test_t13g_resolving_a_vorschrift_mark_extracts_nothing_when_the_text_versions_are_stored(world, monkeypatch):
    """A Vorschrift mark is resolved in the Verlauf of the case (``knowledge.compute``), which reads the text
    of every document of the case. With a text version of each stored, nothing is gained again."""
    all_texts_stored(world)
    knowledge = knowledge_of(world.root)
    seen = Extractions(monkeypatch)
    resolved, obstacles = marks.resolve(knowledge, f"Das Ziel blieb: [[{PROVISION}]]. {{: .quellenaussage}}\n", CASE)
    assert obstacles == [] and resolved[PROVISION]["kind"] == "provision"
    assert seen.extract == [], f"the Verlauf gained text again, (where, way): {seen.extract}"


def test_t13_the_watch_sees_a_call_by_an_imported_name(world, monkeypatch):
    """The watch itself: the Verlauf calls ``text_of`` by a name ``comparison.run`` imported, and that call is
    seen (a watch on ``texts.extract`` or on the attribute of ``source_text`` alone would miss it)."""
    seen = Extractions(monkeypatch)
    assert ("open_intelligence.comparison.run", "text_of") in seen.held_by
    knowledge_of(world.root).compute(CASE, "jutta")
    assert any("load" in way or "compute" in way for _, way in seen.extract), seen.extract


def test_t13g_a_mark_without_a_quote_needs_no_text(world, monkeypatch):
    """Holds today and must keep holding: a mark that names a document alone reads no text at all."""
    seen = Extractions(monkeypatch)
    resolved, obstacles = marks.resolve(knowledge_of(world.root), f"Siehe [[{world.s2}]]. {{: .ueberleitung}}\n",
                                        CASE)
    assert obstacles == [] and resolved[world.s2]["sha256"] == world.fresh.sha256
    assert seen.extract == []


def status_of(world, slug: str) -> str:
    return Articles(knowledge_of(world.root)).version(slug)["status"]


@not_yet
def test_t13g_in_the_redaktion_a_document_without_a_stored_text_version_is_an_obstacle_of_the_approval(
        world, tmp_path, monkeypatch):
    """The article ``neu`` cites a quote of a document of which no text version is stored. The request to
    approve it is refused like any obstacle, extracts nothing and stores neither an approval nor a text
    version; once the text version is there (as the job „Text gewinnen“ makes it), the same request approves."""
    app, client = redaktion(world, tmp_path)
    seen = Extractions(monkeypatch, app)
    fields = {"to": "approved", "purpose": PURPOSE, "case": CASE, "basis_version": "1"}
    answer = send(app, client, "POST", "/artikel/neu/status", fields)
    assert answer.status_code == 400, f"answered {answer.status_code}; the article is now {status_of(world, 'neu')}"
    assert seen.extract == [] and status_of(world, "neu") == "in_review"
    assert knowledge_of(world.root).text_versions_of(world.fresh.sha256) == []
    assert world.s2 in answer.text or "Zweites Papier" in answer.text       # the obstacle names the document
    knowledge_of(world.root).prepare_text(world.fresh.sha256, actor="jutta")
    seen.forget()
    assert send(app, client, "POST", "/artikel/neu/status", fields).status_code == 303
    assert status_of(world, "neu") == "approved" and seen.extract == []


# -- T13 (h): no request of the Redaktion extracts text ----------------------------------------------------

def chosen(world, original, key: str) -> str:
    return json.dumps({"sha256": original.sha256, "pointer": "", "key": key})


def fassung(world) -> str:
    return json.dumps({"key": world.t2, "sha256": world.v2.sha256})


def start_text_job(world, app, client):
    """The job „Text gewinnen“ of ``fresh``, ended: the address of its page."""
    answer = send(app, client, "POST", f"/quelle/{world.fresh.retrieval_id}/verarbeiten")
    assert answer.status_code == 303
    return answer.headers["location"]


def start_preflight(world, app, client):
    answer = send(app, client, "POST", "/artikel/fertig/vorpruefung", {"purpose": PURPOSE, "basis_version": "1"})
    assert answer.status_code == 303
    return answer.headers["location"]


UPLOAD = {"datei": ("gutachten.txt", b"Gutachten: Die Kommission empfiehlt einen Kostendeckel.", "text/plain")}
DRAFT = {"datei": ("notiz.md", "# Notiz\n\nEin Satz. {: .ueberleitung}\n".encode(), "text/markdown")}
STATUS = {"to": "approved", "purpose": PURPOSE, "case": CASE, "basis_version": "1"}
REVIEW = {"asserts_fact": "nein", "basis": "keine_tatsache", "result": "ok", "basis_version": "2"}

# One request for every route, and more where a route has more than one way to a text:
#   (route, what is special about this request, the request for a world, marks)
#   request(w) -> (address, form fields or None[, files])
# ``GAINS``: the request starts the job „Text gewinnen“, which may extract. ``WITH`` / ``WITHOUT``: the document
# the request quotes has a stored text version or has none (then K3a refuses the request, 4.9). The two job
# pages are asked with a job behind them (``start_text_job``, ``start_preflight``).
GAINS, WITH, WITHOUT = "the job „Text gewinnen“", "a text version is stored", "no text version is stored"
EXTRACTS = [not_yet]
ASKS = [
    ("GET /", "", lambda w: ("/", None), EXTRACTS),
    ("GET /faelle", "", lambda w: ("/faelle", None), []),
    ("GET /fall/{name}", "", lambda w: (f"/fall/{CASE}", None), EXTRACTS),
    ("POST /fall/{name}/aussage", "", lambda w: (f"/fall/{CASE}/aussage", {
        "text": "Der Verband will Aktienfonds.", "kind": "quellenaussage", "rendering": "sinngemaess"}), []),
    ("GET /aussage/{id:int}", "a claim quoting a stored text version", lambda w: (f"/aussage/{w.first}", None), []),
    ("GET /aussage/{id:int}", "a claim on an older HTML text version", lambda w: (f"/aussage/{w.html}", None),
     EXTRACTS),
    ("POST /aussage/{id:int}/pruefen", "", lambda w: (f"/aussage/{w.undecided}/pruefen", {
        "decision": "confirmed", "note": "trägt", "state": str(w.undecided_state)}), []),
    ("POST /aussage/{id:int}/beleg", WITH, lambda w: (f"/aussage/{w.open}/beleg", {
        "doc": chosen(w, w.stored, w.s1), "quote": MARK_QUOTE}), EXTRACTS),
    ("POST /aussage/{id:int}/beleg", WITHOUT, lambda w: (f"/aussage/{w.open}/beleg", {
        "doc": chosen(w, w.fresh, w.s2), "quote": SECOND_QUOTE}), EXTRACTS),
    ("POST /aussage/{id:int}/nachpruefen", "", lambda w: (f"/aussage/{w.first}/nachpruefen", {}), []),
    ("POST /aussage/{id:int}/nachpruefen", "a claim on an older HTML text version",
     lambda w: (f"/aussage/{w.html}/nachpruefen", {}), []),
    ("POST /sperren", "", lambda w: ("/sperren", {"kind": "claim", "id": str(w.spare), "claim": str(w.spare),
                                                  "reason": "privacy"}), []),
    ("POST /fall/{name}/woertlich", WITH, lambda w: (f"/fall/{CASE}/woertlich", {
        "doc": chosen(w, w.stored, w.s1), "quote": MARK_QUOTE, "kind": "quellenaussage"}), EXTRACTS),
    ("POST /fall/{name}/woertlich", WITHOUT, lambda w: (f"/fall/{CASE}/woertlich", {
        "doc": chosen(w, w.fresh, w.s2), "quote": SECOND_QUOTE, "kind": "quellenaussage"}), EXTRACTS),
    ("POST /fall/{name}/verlaufsaussage", f"the documents of the case: {WITH}",
     lambda w: (all_texts_stored(w), (f"/fall/{CASE}/verlaufsaussage", {
         "vorschrift": "§ 1", "fassung": fassung(w)}))[1], EXTRACTS),
    ("POST /fall/{name}/verlaufsaussage", f"the documents of the case: {WITHOUT}",
     lambda w: (f"/fall/{CASE}/verlaufsaussage", {"vorschrift": "§ 1", "fassung": fassung(w)}), EXTRACTS),
    ("GET /original/{rid}", "", lambda w: (f"/original/{w.stored.retrieval_id}", None), []),
    ("POST /schutzstufe", "", lambda w: ("/schutzstufe", {"level": "keine_externe_ki"}), []),
    ("POST /aussage/{id:int}/verlauf", f"the documents of the case: {WITH}",
     lambda w: (all_texts_stored(w), (f"/aussage/{w.fact}/verlauf", {
         "vorschrift": "§ 1", "fassung": fassung(w)}))[1], EXTRACTS),
    ("POST /aussage/{id:int}/verlauf", f"the documents of the case: {WITHOUT}",
     lambda w: (f"/aussage/{w.fact}/verlauf", {"vorschrift": "§ 1", "fassung": fassung(w)}), EXTRACTS),
    ("POST /aussage/{id:int}/freigeben", "", lambda w: (f"/aussage/{w.hidden}/freigeben", {
        "bestaetigt": "ja", "note": "eigene Worte"}), []),
    ("GET /quellen", "", lambda w: ("/quellen", None), []),
    ("GET /quellen", "with a search", lambda w: ("/quellen?q=Kostendeckel&stand=text", None), []),
    ("POST /quellen", GAINS, lambda w: ("/quellen", {"titel": "Gutachten", "fall": CASE}, UPLOAD), []),
    ("GET /quellen/auftrag/{id}", "", start_text_job, []),
    ("GET /quelle/{rid}", WITH, lambda w: (f"/quelle/{w.stored.retrieval_id}", None), []),
    ("GET /quelle/{rid}", WITHOUT, lambda w: (f"/quelle/{w.fresh.retrieval_id}", None), []),
    ("GET /quelle/{rid}", "an HTML original with an older text version",
     lambda w: (f"/quelle/{w.page.retrieval_id}", None), []),
    ("POST /quelle/{rid}/verarbeiten", GAINS, lambda w: (f"/quelle/{w.fresh.retrieval_id}/verarbeiten", {}), []),
    ("POST /quelle/{rid}/aussage", WITH, lambda w: (
        f"/quelle/{w.stored.retrieval_id}/aussage", {"text": "Der Verband will die Liste erweitern.", "fall": CASE,
                                                      "kind": "quellenaussage", "rendering": "sinngemaess",
                                                      "quote": MARK_QUOTE}), EXTRACTS),
    ("POST /quelle/{rid}/aussage", WITHOUT, lambda w: (
        f"/quelle/{w.fresh.retrieval_id}/aussage", {"text": "Die Kosten sollen offengelegt werden.", "fall": CASE,
                                                     "kind": "quellenaussage", "rendering": "sinngemaess",
                                                     "quote": SECOND_QUOTE}), EXTRACTS),
    ("POST /quelle/{rid}/woertlich", WITH, lambda w: (
        f"/quelle/{w.stored.retrieval_id}/woertlich", {"quote": MARK_QUOTE, "fall": CASE}), EXTRACTS),
    ("POST /quelle/{rid}/woertlich", WITHOUT, lambda w: (
        f"/quelle/{w.fresh.retrieval_id}/woertlich", {"quote": SECOND_QUOTE, "fall": CASE}), EXTRACTS),
    ("POST /quelle/{rid}/beleg", WITH, lambda w: (
        f"/quelle/{w.stored.retrieval_id}/beleg", {"aussage": str(w.open), "quote": MARK_QUOTE}), EXTRACTS),
    ("POST /quelle/{rid}/beleg", WITHOUT, lambda w: (
        f"/quelle/{w.fresh.retrieval_id}/beleg", {"aussage": str(w.open), "quote": SECOND_QUOTE}), EXTRACTS),
    ("GET /textfassung/{id:int}", "", lambda w: (f"/textfassung/{w.version}?von=0&bis=20", None), []),
    ("GET /pruefungen", "", lambda w: ("/pruefungen", None), EXTRACTS),
    ("GET /exporte", "", lambda w: ("/exporte", None), []),
    ("GET /dossiers", "", lambda w: ("/dossiers", None), []),
    ("GET /artikel", "", lambda w: ("/artikel", None), []),
    ("POST /artikel", "", lambda w: ("/artikel", {"slug": "kosten", "title": "Kosten", "kind": "artikel"}), []),
    ("POST /artikel-import", "", lambda w: ("/artikel-import", {"slug": "notiz", "tools": "", "kind": "notiz"},
                                            DRAFT), []),
    ("GET /artikel/{slug}", "", lambda w: ("/artikel/bericht", None), EXTRACTS),
    ("GET /artikel/{slug}/bearbeiten", "", lambda w: ("/artikel/entwurf/bearbeiten", None), []),
    ("POST /artikel/{slug}/speichern", "", lambda w: ("/artikel/entwurf/speichern", {
        "body": w.draft + "\nEin anderer Satz. {: .ueberleitung}\n", "basis_version": "2"}), []),
    ("GET /artikel/{slug}/passage/{position:int}", "", lambda w: ("/artikel/entwurf/passage/2", None), []),
    ("GET /artikel/{slug}/passage/{position:int}", "a passage citing a claim on an older HTML text version",
     lambda w: ("/artikel/webseite/passage/2", None), EXTRACTS),
    ("POST /artikel/{slug}/passage/{position:int}/pruefen", "", lambda w: ("/artikel/entwurf/passage/3/pruefen",
                                                                          REVIEW), []),
    ("POST /artikel/{slug}/passage/{position:int}/vorschlag", "", lambda w: (
        "/artikel/entwurf/passage/3/vorschlag", {"text": "Ein kurzer Satz. {: .ueberleitung}",
                                                 "basis_version": "2"}), []),
    ("POST /artikel/{slug}/kommentar", "", lambda w: ("/artikel/entwurf/kommentar", {
        "text": "Beleg fehlt", "position": "3", "basis_version": "2"}), []),
    ("POST /kommentar/{id:int}/erledigt", "", lambda w: (f"/kommentar/{w.comment}/erledigt", {
        "back": "/artikel/entwurf/passage/3", "note": "erledigt"}), []),
    ("POST /vorschlag/{id:int}/{decision:str}", "", lambda w: (f"/vorschlag/{w.proposal}/uebernehmen", {
        "slug": "entwurf", "basis_version": "2"}), []),
    ("GET /artikel/{slug}/versionen", "", lambda w: ("/artikel/entwurf/versionen?a=1&b=2", None), []),
    ("POST /artikel/{slug}/wiederherstellen", "", lambda w: ("/artikel/entwurf/wiederherstellen", {
        "number": "1", "basis_version": "2"}), []),
    ("POST /artikel/{slug}/status", "to review", lambda w: ("/artikel/entwurf/status", {
        "to": "in_review", "basis_version": "2"}), []),
    ("POST /artikel/{slug}/status", f"approved, citing a quote of a document: {WITH}",
     lambda w: ("/artikel/bericht/status", STATUS), EXTRACTS),
    ("POST /artikel/{slug}/status", f"approved, citing a quote of a document: {WITHOUT}",
     lambda w: ("/artikel/neu/status", STATUS), EXTRACTS),
    ("POST /artikel/{slug}/status", f"approved, citing a Vorschrift of the Verlauf: {WITH}",
     lambda w: (all_texts_stored(w), ("/artikel/verlauf/status", STATUS))[1], EXTRACTS),
    ("POST /artikel/{slug}/status", f"approved, citing a Vorschrift of the Verlauf: {WITHOUT}",
     lambda w: ("/artikel/verlauf/status", STATUS), EXTRACTS),
    ("POST /artikel/{slug}/status", "approved, citing a claim on an older HTML text version",
     lambda w: ("/artikel/seite/status", {"to": "approved", "purpose": PURPOSE, "basis_version": "1"}), EXTRACTS),
    ("GET /artikel/{slug}/vorschau", "", lambda w: ("/artikel/fertig/vorschau", None), []),
    ("GET /artikel/{slug}/vorschau", "of an article citing a claim on an older HTML text version",
     lambda w: ("/artikel/webseite/vorschau", None), EXTRACTS),
    ("GET /artikel/{slug}/arbeitsfassung.md", "", lambda w: ("/artikel/entwurf/arbeitsfassung.md?kommentare=ja",
                                                            None), []),
    ("GET /artikel/{slug}/export", "", lambda w: ("/artikel/fertig/export", None), []),
    ("GET /artikel/{slug}/export", "of an article citing a claim on an older HTML text version",
     lambda w: ("/artikel/webseite/export", None), EXTRACTS),
    ("POST /artikel/{slug}/export", "the job of the export", lambda w: ("/artikel/fertig/export", {
        "purpose": PURPOSE, "folder": "fertig-export", "basis_version": "1"}), []),
    ("POST /artikel/{slug}/export", "the job of the export, of an article citing a claim on an older HTML text "
                                    "version", lambda w: ("/artikel/webseite/export", {
                                        "purpose": PURPOSE, "folder": "webseite-export", "basis_version": "1"}),
     EXTRACTS),
    ("GET /artikel/{slug}/auftrag/{id}", "", start_preflight, []),
    ("POST /artikel/{slug}/uebernehmen", "", lambda w: ("/artikel/entwurf/uebernehmen", {
        "claim": str(w.public), "after": "2", "basis_version": "2"}), []),
    ("GET /artikel/{slug}/sammelpruefung", "", lambda w: ("/artikel/entwurf/sammelpruefung", None), []),
    ("POST /artikel/{slug}/sammelpruefung", "", lambda w: ("/artikel/entwurf/sammelpruefung", {
        "p3": "nein", "basis_version": "2"}), []),
    ("POST /artikel/{slug}/vorpruefung", "the job of the preflight", lambda w: ("/artikel/fertig/vorpruefung", {
        "purpose": PURPOSE, "basis_version": "1"}), []),
    ("POST /artikel/{slug}/vorpruefung", "the job of the preflight, of an article citing a claim on an older HTML "
                                         "text version", lambda w: ("/artikel/webseite/vorpruefung", {
                                             "purpose": PURPOSE, "basis_version": "1"}), EXTRACTS),
    ("GET /themen", "", lambda w: ("/themen", None), []),
    ("POST /themen", "", lambda w: ("/themen", {"kurzname": "rente", "titel": "Rente"}), []),
    ("GET /eintrag/{id:int}", "", lambda w: (f"/eintrag/{w.topic}", None), []),
    ("POST /eintrag/{id:int}/zuordnen", "", lambda w: (f"/eintrag/{w.topic}/zuordnen", {"art": "fall",
                                                                                         "wert": CASE}), []),
    ("POST /zuordnung/{link:int}/entfernen", "", lambda w: (f"/zuordnung/{w.link}/entfernen", {
        "grund": "falsch zugeordnet", "zurueck": f"/eintrag/{w.topic}"}), []),
    ("POST /quelle/{rid}/thema", "", lambda w: (f"/quelle/{w.stored.retrieval_id}/thema", {
        "thema": str(w.topic)}), []),
    ("POST /quelle/{rid}/fall", "", lambda w: (f"/quelle/{w.stored.retrieval_id}/fall", {
        "zielfall": "ablage", "rolle": "hint"}), []),
    ("POST /quelle/{rid}/fall-entfernen", "", lambda w: (f"/quelle/{w.fresh.retrieval_id}/fall-entfernen", {
        "mitgliedsfall": CASE, "mitglied": str(w.member), "grund": "gehört nicht dazu"}), []),
    ("POST /aussage/{id:int}/thema", "", lambda w: (f"/aussage/{w.public}/thema", {"thema": str(w.topic)}), []),
    ("POST /aussage/{id:int}/widerspruch", "", lambda w: (f"/aussage/{w.public}/widerspruch", {
        "andere": str(w.own), "note": "Deckel ja oder nein"}), []),
    ("GET /recherche", "claims", lambda w: ("/recherche?q=Kostendeckel&was=aussagen", None), EXTRACTS),
    ("GET /recherche", "documents", lambda w: ("/recherche?q=Kostendeckel", None), []),
    ("GET /recherche/freigaben", "", lambda w: ("/recherche/freigaben", None), []),
    ("POST /recherche/freigabe", "", lambda w: ("/recherche/freigabe", {
        "bereich": w.other_workspace, "zweck": "Vergleich", "gueltig_bis": FUTURE}), EXTRACTS),
    ("POST /recherche/freigabe/{release}/widerrufen", "", lambda w: (
        f"/recherche/freigabe/{w.release}/widerrufen", {"grund": "beendet"}), []),
    ("GET /geteilt", "", lambda w: ("/geteilt", None), []),
    ("POST /aussage/{id:int}/grundlage", "", lambda w: (f"/aussage/{w.own}/grundlage", {"teilung": w.received}),
     []),
    ("POST /grundlage/{basis:int}/beenden", "", lambda w: (f"/grundlage/{w.basis}/beenden", {
        "grund": "nicht mehr nötig"}), []),
    ("POST /aussage/{id:int}/grundlage/loesen", "", lambda w: (f"/aussage/{w.loose}/grundlage/loesen", {
        "grund": "eigener Beleg trägt"}), []),
    ("POST /aussage/{id:int}/teilen", "", lambda w: (f"/aussage/{w.public}/teilen", {
        "zielbereich": "bibliothek", "zweck": PURPOSE}), []),
    ("POST /teilung/{share:int}/widerrufen", "", lambda w: (f"/teilung/{w.given}/widerrufen", {
        "grund": "erledigt"}), []),
    ("GET /sammlungen", "", lambda w: ("/sammlungen", None), EXTRACTS),
    ("POST /sammlungen", "", lambda w: ("/sammlungen", {"slug": "reihe", "title": "Reihe", "kind": "dossier"}), []),
    ("GET /sammlung/{slug}", "", lambda w: ("/sammlung/band", None), []),
    ("GET /sammlung/{slug}", "an article in it cites a claim on an older HTML text version",
     lambda w: ("/sammlung/web", None), EXTRACTS),
    ("POST /sammlung/{slug}/speichern", "", lambda w: ("/sammlung/band/speichern", {
        "teile": "fertig:1\nbericht", "basis_version": "1"}), []),
    ("POST /sammlung/{slug}/freigeben", "", lambda w: ("/sammlung/band/freigeben", {
        "purpose": PURPOSE, "basis_version": "1"}), []),
    ("POST /sammlung/{slug}/freigeben", "an article in it cites a claim on an older HTML text version",
     lambda w: ("/sammlung/netz/freigeben", {"purpose": PURPOSE, "basis_version": "1"}), EXTRACTS),
    ("POST /sammlung/{slug}/zurueckziehen", "", lambda w: ("/sammlung/heft/zurueckziehen", {
        "note": "überholt", "basis_version": "1"}), []),
    ("POST /sammlung/{slug}/export", "", lambda w: ("/sammlung/heft/export", {
        "purpose": PURPOSE, "basis_version": "1", "folder": "heft-export"}), []),
    ("POST /sammlung/{slug}/export", "an article in it cites a claim on an older HTML text version",
     lambda w: ("/sammlung/web/export", {"purpose": PURPOSE, "basis_version": "1", "folder": "web-export"}),
     EXTRACTS),
]


def routes_of_the_app(tmp_path) -> set[str]:
    WorkspaceRegistry(tmp_path / "leer").create("fall", actor="jutta", purpose="test", protection="standard")
    app = create_app(Config(str(tmp_path / "leer"), "fall", "jutta", TOKEN))
    return {f"{method} {route.path}" for route in app.routes if isinstance(route, Route)
            for method in sorted(route.methods - {"HEAD"})}


def test_t13h_the_table_of_requests_names_every_route_of_the_app(tmp_path):
    """„Über alle Routen“: a route the app gets later fails here until a request for it stands in ``ASKS``."""
    assert {route for route, *_ in ASKS} == routes_of_the_app(tmp_path)


def _ids():
    return [pytest.param(route, special, request, id=f"{route} ({special})" if special else route, marks=mark)
            for route, special, request, mark in ASKS]


@pytest.mark.parametrize("route, special, request_of", _ids())
def test_t13h_no_request_of_the_redaktion_extracts_text(world, tmp_path, monkeypatch, route, special, request_of):
    """Neither the request itself nor a job it starts gains the text of an original (``Extractions``); the job
    „Text gewinnen“ alone may (and only as a job: never in the request that starts it). A request that needs
    the text of a document without a stored text version makes none either."""
    app, client = redaktion(world, tmp_path)
    seen = Extractions(monkeypatch, app)
    made = request_of(world) if request_of not in (start_text_job, start_preflight) \
        else (request_of(world, app, client), None)
    seen.finish()
    seen.forget()
    before = texts_made(world)
    address, fields, *files = made
    answer = send(app, client, route.split()[0], address, fields, *files)
    seen.finish()
    if special.endswith(WITHOUT):
        assert answer.status_code < 500, f"{route} answered {answer.status_code}"
    else:  # a request the Redaktion carries out, today and with K3a
        assert answer.status_code in (200, 303), f"{route} answered {answer.status_code}"
    allowed = {"job"} if special == GAINS else set()
    outside = [call for call in seen.extract if call[0] not in allowed]
    assert outside == [], f"{route} ({address}) gained text, (where, way): {outside}"
    if special.endswith(WITHOUT):
        assert texts_made(world) == before, "the request stored a text version"


@pytest.mark.parametrize("request_of, original", [
    (lambda w: ("/quellen", {"titel": "Gutachten", "fall": CASE}, UPLOAD), lambda w: digest(UPLOAD["datei"][1])),
    (lambda w: (f"/quelle/{w.fresh.retrieval_id}/verarbeiten", {}), lambda w: w.fresh.sha256)],
    ids=["an upload", "„Verarbeiten“"])
def test_t13h_the_job_text_gewinnen_makes_the_text_version(world, tmp_path, monkeypatch, request_of, original):
    """Holds today and must keep holding: the way to a text version in the Redaktion. The job extracts, the
    request that starts it does not, and afterwards the text version is stored."""
    app, client = redaktion(world, tmp_path)
    seen = Extractions(monkeypatch, app)
    address, fields, *files = request_of(world)
    answer = send(app, client, "POST", address, fields, *files)
    seen.finish()
    assert answer.status_code == 303 and answer.headers["location"].startswith("/quellen/auftrag/")
    assert seen.extract and {where for where, _ in seen.extract} == {"job"}
    [version] = knowledge_of(world.root).text_versions_of(original(world))
    assert not version["superseded"]
